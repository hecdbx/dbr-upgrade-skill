#!/usr/bin/env python3
"""
DBR Upgrade Scanner — Automated code analysis for Databricks Runtime upgrades.

Scans Python, SQL, Scala, and Jupyter notebook (.ipynb) files for patterns that
break or change behavior across DBR version transitions. Outputs a structured
JSON report.

Usage:
    python3 dbr_upgrade_scanner.py --source-dbr 13.3 --target-dbr 17.3 --path /path/to/code
    python3 dbr_upgrade_scanner.py --source-dbr 15.4 --target-dbr serverless-v4 --path /path/to/code
    python3 dbr_upgrade_scanner.py --source-dbr 13.3 --target-dbr 17.3 --path /path/to/code --output report.json

Requirements: Python 3.9+ (no external dependencies)
"""

import argparse
import json
import os
import re
import sys
from dataclasses import dataclass, field, asdict
from enum import Enum
from pathlib import Path
from typing import Optional


class Severity(str, Enum):
    BLOCKER = "BLOCKER"
    WARNING = "WARNING"
    INFO = "INFO"
    SERVERLESS_BLOCKER = "SERVERLESS_BLOCKER"


@dataclass
class Finding:
    file: str
    line: int
    severity: str
    category: str
    transition: str
    message: str
    pattern_matched: str
    fix_suggestion: str


@dataclass
class ScanReport:
    source_dbr: str
    target_dbr: str
    files_scanned: int = 0
    findings: list = field(default_factory=list)

    @property
    def blockers(self):
        return [f for f in self.findings if f.severity in (Severity.BLOCKER.value, Severity.SERVERLESS_BLOCKER.value)]

    @property
    def warnings(self):
        return [f for f in self.findings if f.severity == Severity.WARNING.value]

    @property
    def info(self):
        return [f for f in self.findings if f.severity == Severity.INFO.value]

    def to_dict(self):
        return {
            "source_dbr": self.source_dbr,
            "target_dbr": self.target_dbr,
            "files_scanned": self.files_scanned,
            "summary": {
                "blockers": len(self.blockers),
                "warnings": len(self.warnings),
                "info": len(self.info),
                "total": len(self.findings),
            },
            "findings": [asdict(f) for f in self.findings],
        }


# ---------------------------------------------------------------------------
# Pattern definitions: (regex, severity, category, message, fix_suggestion)
# Each pattern is tagged with the transitions where it applies.
# Transitions are tuples of (min_source, max_source, min_target) meaning:
#   "applies when source >= min_source AND source <= max_source AND target >= min_target"
# Use None for unbounded.
# ---------------------------------------------------------------------------

LTS_VERSIONS = ["11.3", "13.3", "14.3", "15.4", "16.4", "17.3", "18.0"]
SERVERLESS_MAP = {
    "serverless-v1": "14.3",
    "serverless-v2": "15.4",
    "serverless-v3": "16.4",
    "serverless-v4": "17.3",
    "serverless-v5": "18.0",
}


def version_gte(a: str, b: str) -> bool:
    """Compare DBR versions: is a >= b?"""
    def parse(v):
        parts = v.split(".")
        return tuple(int(p) for p in parts)
    return parse(a) >= parse(b)


def version_lte(a: str, b: str) -> bool:
    return version_gte(b, a)


def applies(source: str, target: str, min_src=None, max_src=None, min_tgt=None) -> bool:
    """Check if a pattern applies to a given source->target transition."""
    if min_src and not version_gte(source, min_src):
        return False
    if max_src and not version_lte(source, max_src):
        return False
    if min_tgt and not version_gte(target, min_tgt):
        return False
    return True


# ---------------------------------------------------------------------------
# SQL Patterns
# ---------------------------------------------------------------------------

SQL_PATTERNS = [
    # ANSI mode — arithmetic overflow (→17.3+)
    # Only match SQL-like arithmetic in SELECT/WHERE/SET/UPDATE/INSERT contexts
    {
        "regex": r"(?i)(?:SELECT|WHERE|SET|WHEN|THEN|AND|OR|HAVING|ON|VALUES)\s+.*\b(\w+)\s*(\+|-|\*|/)\s*(\w+)\b",
        "severity": Severity.WARNING,
        "category": "ANSI_ARITHMETIC",
        "min_tgt": "17.3",
        "message": "ANSI mode ON by default in 17.3+. Arithmetic overflow now throws exceptions instead of wrapping. Use TRY_ADD/TRY_SUBTRACT/TRY_MULTIPLY/TRY_DIVIDE for safe operations.",
        "fix": "Replace `a + b` with `TRY_ADD(a, b)`, `a - b` with `TRY_SUBTRACT(a, b)`, etc. if overflow is possible.",
        "skip_if": r"(?i)\btry_(add|subtract|multiply|divide)\b",
    },
    # ANSI mode — CAST (→17.3+)
    {
        "regex": r"(?i)\bCAST\s*\(",
        "severity": Severity.WARNING,
        "category": "ANSI_CAST",
        "min_tgt": "17.3",
        "message": "ANSI mode ON by default in 17.3+. Invalid CAST now throws exceptions instead of returning NULL. Use TRY_CAST for safe conversion.",
        "fix": "Replace `CAST(x AS type)` with `TRY_CAST(x AS type)` where input may be invalid.",
    },
    # input_file_name() removed (→17.3+)
    {
        "regex": r"(?i)\binput_file_name\s*\(\s*\)",
        "severity": Severity.BLOCKER,
        "category": "REMOVED_FUNCTION",
        "min_tgt": "17.3",
        "message": "input_file_name() is removed in Spark 4.0 / DBR 17.3+.",
        "fix": "Replace with `_metadata.file_name`.",
    },
    # Bang operator (→15.4+)
    {
        "regex": r"(?i)\bIS\s+!\s+NULL\b|!\s+IN\s*\(|!\s+BETWEEN\b|\bIF\s+!\s+EXISTS\b",
        "severity": Severity.BLOCKER,
        "category": "REMOVED_SYNTAX",
        "min_tgt": "15.4",
        "message": "The `!` operator as NOT synonym is removed in DBR 15.4+. Use `NOT` keyword.",
        "fix": "Replace `IS ! NULL` with `IS NOT NULL`, `! IN` with `NOT IN`, `! BETWEEN` with `NOT BETWEEN`, `IF ! EXISTS` with `IF NOT EXISTS`.",
    },
    # format_string 0-based indexing (→17.3+)
    {
        "regex": r"(?i)\bformat_string\s*\(",
        "severity": Severity.WARNING,
        "category": "BEHAVIOR_CHANGE",
        "min_tgt": "17.3",
        "message": "format_string() 0-based argument indexing removed in Spark 4.0. Must use 1-based indexing.",
        "fix": "Review format_string() calls and adjust argument indexing from 0-based to 1-based.",
    },
    # to_binary malformed input (→13.3+)
    {
        "regex": r"(?i)\bto_binary\s*\(",
        "severity": Severity.WARNING,
        "category": "BEHAVIOR_CHANGE",
        "min_tgt": "13.3",
        "message": "to_binary() now throws errors for malformed input in 13.3+. Use try_to_binary() instead.",
        "fix": "Replace `to_binary(x)` with `try_to_binary(x)`.",
    },
    # CREATE TABLE without USING (→17.3+)
    {
        "regex": r"(?i)\bCREATE\s+TABLE\b(?!.*\b(USING|STORED\s+AS)\b)",
        "severity": Severity.WARNING,
        "category": "TABLE_FORMAT",
        "min_tgt": "17.3",
        "message": "CREATE TABLE without USING clause now uses spark.sql.sources.default (not Hive) in Spark 4.0.",
        "fix": "Add explicit `USING DELTA` or set `spark.sql.legacy.createHiveTableByDefault=true`.",
    },
    # Hive SerDe tables (serverless blocker)
    {
        "regex": r"(?i)\bSTORED\s+AS\s+(TEXTFILE|SEQUENCEFILE|RCFILE|ORC|AVRO|PARQUET)\b|\bROW\s+FORMAT\s+(SERDE|DELIMITED)\b",
        "severity": Severity.SERVERLESS_BLOCKER,
        "category": "SERVERLESS_HIVE_SERDE",
        "min_tgt": None,
        "message": "Hive SerDe tables are not supported on serverless compute.",
        "fix": "Convert to Delta tables using `CREATE TABLE new_table USING DELTA AS SELECT * FROM old_table`.",
        "serverless_only": True,
    },
    # lz4raw codec (→17.3+)
    {
        "regex": r"(?i)\blz4raw\b",
        "severity": Severity.BLOCKER,
        "category": "REMOVED_CODEC",
        "min_tgt": "17.3",
        "message": "The `lz4raw` Parquet compression codec is removed in Spark 4.0. Use `lz4_raw`.",
        "fix": "Replace `lz4raw` with `lz4_raw` in all compression codec settings.",
    },
    # encode/decode restricted charsets (→17.3+)
    {
        "regex": r"(?i)\b(encode|decode)\s*\(",
        "severity": Severity.WARNING,
        "category": "BEHAVIOR_CHANGE",
        "min_tgt": "17.3",
        "message": "encode()/decode() charset support restricted to 7 standard charsets in Spark 4.0.",
        "fix": "Verify charset used is one of: US-ASCII, ISO-8859-1, UTF-8, UTF-16BE, UTF-16LE, UTF-16, UTF-32.",
    },
    # CREATE VIEW with column types (→15.4+)
    {
        "regex": r"(?i)\bCREATE\s+(OR\s+REPLACE\s+)?VIEW\b[^;]*\b(INT|STRING|DOUBLE|FLOAT|BOOLEAN|DATE|TIMESTAMP|DECIMAL|BIGINT|SMALLINT|TINYINT|BINARY|ARRAY|MAP|STRUCT)\b",
        "severity": Severity.WARNING,
        "category": "REMOVED_SYNTAX",
        "min_tgt": "15.4",
        "message": "Column type specifications in CREATE VIEW are no longer supported in DBR 15.4+.",
        "fix": "Remove column type annotations from CREATE VIEW statements.",
    },
    # element_at ANSI (→17.3+)
    {
        "regex": r"(?i)\belement_at\s*\(",
        "severity": Severity.WARNING,
        "category": "ANSI_ELEMENT_AT",
        "min_tgt": "17.3",
        "message": "element_at() throws ArrayIndexOutOfBoundsException in ANSI mode (default in 17.3+).",
        "fix": "Replace with `TRY_ELEMENT_AT()` for safe access.",
    },
    # array_insert negative index (→14.3+)
    {
        "regex": r"(?i)\barray_insert\s*\(",
        "severity": Severity.WARNING,
        "category": "BEHAVIOR_CHANGE",
        "min_tgt": "14.3",
        "message": "array_insert() negative indexes are now 1-based in 14.3+. Set spark.sql.legacy.negativeIndexInArrayInsert=true to revert.",
        "fix": "Review array_insert() calls with negative indexes.",
    },
]

# ---------------------------------------------------------------------------
# Spark Config Patterns
# ---------------------------------------------------------------------------

CONFIG_PATTERNS = [
    # Legacy rebase configs removed (→17.3+)
    {
        "regex": r"spark\.sql\.legacy\.parquet\.(int96RebaseModeIn(Write|Read)|datetimeRebaseModeIn(Write|Read))",
        "severity": Severity.BLOCKER,
        "category": "REMOVED_CONFIG",
        "min_tgt": "17.3",
        "message": "Legacy parquet rebase configs removed in Spark 4.0. Use non-legacy equivalents (drop 'legacy.' from name).",
        "fix": "Replace `spark.sql.legacy.parquet.X` with `spark.sql.parquet.X`.",
    },
    {
        "regex": r"spark\.sql\.legacy\.avro\.datetimeRebaseModeIn(Write|Read)",
        "severity": Severity.BLOCKER,
        "category": "REMOVED_CONFIG",
        "min_tgt": "17.3",
        "message": "Legacy avro rebase configs removed in Spark 4.0. Use non-legacy equivalents.",
        "fix": "Replace `spark.sql.legacy.avro.X` with `spark.sql.avro.X`.",
    },
    # ANSI mode config
    {
        "regex": r"spark\.sql\.ansi\.enabled.*false",
        "severity": Severity.INFO,
        "category": "ANSI_CONFIG",
        "min_tgt": "17.3",
        "message": "spark.sql.ansi.enabled is true by default in 17.3+. Explicitly setting to false is a temporary workaround; plan to fix ANSI violations.",
        "fix": "This is acceptable as a transition step. Plan to remove this override and fix ANSI violations.",
    },
    # ORC compression default change (→17.3+)
    {
        "regex": r"spark\.sql\.orc\.compression\.codec.*snappy",
        "severity": Severity.INFO,
        "category": "DEFAULT_CHANGE",
        "min_tgt": "17.3",
        "message": "Default ORC compression changed from snappy to zstd in Spark 4.0. Explicit 'snappy' setting will keep old behavior.",
        "fix": "No action needed if explicitly set. Consider switching to zstd for better compression.",
    },
    # CTE precedence (→17.3+)
    {
        "regex": r"spark\.sql\.legacy\.ctePrecedencePolicy",
        "severity": Severity.WARNING,
        "category": "REMOVED_CONFIG",
        "min_tgt": "17.3",
        "message": "spark.sql.legacy.ctePrecedencePolicy default changed to CORRECTED in Spark 4.0.",
        "fix": "Remove this config. Verify CTE queries produce expected results with CORRECTED precedence.",
    },
    # Hive aux jars (→14.3+)
    {
        "regex": r"hive\.aux\.jars\.path",
        "severity": Severity.BLOCKER,
        "category": "REMOVED_CONFIG",
        "min_tgt": "14.3",
        "message": "hive.aux.jars.path is no longer supported in DBR 14.3+.",
        "fix": "Use cluster libraries or init scripts to install JARs.",
    },
    # merge.materializeSource none (→16.4+)
    {
        "regex": r"merge\.materializeSource.*none",
        "severity": Severity.BLOCKER,
        "category": "REMOVED_CONFIG",
        "min_tgt": "16.4",
        "message": "Setting merge.materializeSource to 'none' is forbidden in DBR 16.4+.",
        "fix": "Remove this setting or set to 'auto'.",
    },
    # Auto Loader incremental listing default (→17.3+)
    {
        "regex": r"cloudFiles\.useIncrementalListing",
        "severity": Severity.WARNING,
        "category": "DEFAULT_CHANGE",
        "min_tgt": "17.3",
        "message": "cloudFiles.useIncrementalListing default changed from 'auto' to 'false' in 17.3+.",
        "fix": "If you rely on incremental listing, explicitly set to 'true'.",
    },
    # Serverless — custom spark configs
    {
        "regex": r"spark\.conf\.set\s*\(|\.config\s*\(\s*[\"']spark\.",
        "severity": Severity.SERVERLESS_BLOCKER,
        "category": "SERVERLESS_SPARK_CONFIG",
        "min_tgt": None,
        "message": "Most custom Spark configurations are not supported on serverless compute.",
        "fix": "Remove custom Spark configs. Use SQL SET for the limited set of supported configs.",
        "serverless_only": True,
    },
]

# ---------------------------------------------------------------------------
# Python Patterns
# ---------------------------------------------------------------------------

PYTHON_PATTERNS = [
    # distutils (removed in 3.12 → DBR 16.4+)
    {
        "regex": r"\bfrom\s+distutils\b|\bimport\s+distutils\b",
        "severity": Severity.BLOCKER,
        "category": "PYTHON_REMOVED",
        "min_tgt": "16.4",
        "message": "distutils is fully removed in Python 3.12 (DBR 16.4+).",
        "fix": "Replace with `setuptools` or `packaging`. E.g., `from packaging.version import Version`.",
    },
    # imp module (removed in 3.12 → DBR 16.4+)
    {
        "regex": r"\bimport\s+imp\b|\bfrom\s+imp\s+import\b",
        "severity": Severity.BLOCKER,
        "category": "PYTHON_REMOVED",
        "min_tgt": "16.4",
        "message": "The `imp` module is removed in Python 3.12 (DBR 16.4+).",
        "fix": "Replace with `importlib`. E.g., `importlib.reload(module)`.",
    },
    # RDD usage (serverless blocker)
    {
        "regex": r"\bsparkContext\b|\bsc\.\w+|\brdd\b.*\.(map|flatMap|filter|reduce|collect|foreach|mapPartitions)\b|\.parallelize\s*\(|\.textFile\s*\(",
        "severity": Severity.SERVERLESS_BLOCKER,
        "category": "SERVERLESS_RDD",
        "min_tgt": None,
        "message": "RDD APIs are not supported on serverless compute (Spark Connect only).",
        "fix": "Rewrite using DataFrame/Dataset APIs or Spark SQL.",
        "serverless_only": True,
    },
    # DBFS mounts (serverless blocker)
    {
        "regex": r"/mnt/\w+|dbfs:/mnt/|/dbfs/mnt/",
        "severity": Severity.SERVERLESS_BLOCKER,
        "category": "SERVERLESS_DBFS_MOUNT",
        "min_tgt": None,
        "message": "DBFS mounts are not supported on serverless compute.",
        "fix": "Replace with Unity Catalog volumes: `/Volumes/catalog/schema/volume/path`.",
        "serverless_only": True,
    },
    # Init scripts (serverless blocker)
    {
        "regex": r"init_scripts|init-scripts|dbfs:/databricks/init|/databricks/init",
        "severity": Severity.SERVERLESS_BLOCKER,
        "category": "SERVERLESS_INIT_SCRIPT",
        "min_tgt": None,
        "message": "Init scripts are not supported on serverless compute.",
        "fix": "Use notebook-scoped libraries (`%pip install`) or environment dependencies.",
        "serverless_only": True,
    },
    # Cache API (serverless blocker)
    {
        "regex": r"\.cache\s*\(\s*\)|\.persist\s*\(",
        "severity": Severity.SERVERLESS_BLOCKER,
        "category": "SERVERLESS_CACHE",
        "min_tgt": None,
        "message": "DataFrame/SQL cache APIs throw exceptions on serverless compute.",
        "fix": "Remove .cache()/.persist() calls. Use temp views or restructure logic.",
        "serverless_only": True,
    },
    # Streaming triggers other than AvailableNow (serverless blocker)
    {
        "regex": r"\.trigger\s*\(\s*(continuous|processingTime|Trigger\.ProcessingTime|Trigger\.Continuous)",
        "severity": Severity.SERVERLESS_BLOCKER,
        "category": "SERVERLESS_STREAMING_TRIGGER",
        "min_tgt": None,
        "message": "Only Trigger.AvailableNow is supported for streaming on serverless.",
        "fix": "Replace with `.trigger(availableNow=True)`.",
        "serverless_only": True,
    },
    # log4j 1.x imports (→13.3+)
    {
        "regex": r"org\.apache\.log4j\.",
        "severity": Severity.BLOCKER,
        "category": "LOG4J_MIGRATION",
        "min_tgt": "13.3",
        "message": "log4j 1.x migrated to 2.x in DBR 13.3+. log4j 1.x APIs are removed.",
        "fix": "Migrate to log4j 2.x or SLF4J APIs. Rewrite log4j.properties to log4j2.properties.",
    },
    # MLflow 1.x API patterns (→14.3+)
    {
        "regex": r"transition_model_version_stage|mlflow\.register_model|mlflow\.pyfunc\.log_model\b(?!.*registered_model_name)",
        "severity": Severity.WARNING,
        "category": "MLFLOW_API",
        "min_tgt": "14.3",
        "message": "MLflow API has significant changes from 1.x to 2.x. Model registry and tracking APIs restructured.",
        "fix": "Review MLflow 2.x migration guide. Use `mlflow.models` API for model management.",
    },
    # Scala JavaConverters (→17.3+)
    {
        "regex": r"scala\.collection\.JavaConverters",
        "severity": Severity.BLOCKER,
        "category": "SCALA_213",
        "min_tgt": "17.3",
        "message": "scala.collection.JavaConverters deprecated in Scala 2.13 (required in DBR 17.3+).",
        "fix": "Replace with `scala.jdk.CollectionConverters`.",
    },
    # Pandas deprecated APIs
    {
        "regex": r"\.append\s*\(\s*(pd\.DataFrame|DataFrame|\{|\w+_pdf|\w+_df)",
        "severity": Severity.WARNING,
        "category": "PANDAS_DEPRECATED",
        "min_tgt": "17.3",
        "message": "DataFrame.append() is removed in pandas 2.0+ (DBR 17.3 ships pandas 2.2).",
        "fix": "Replace with `pd.concat([df1, df2])`.",
    },
    # Pandas inplace with CoW
    {
        "regex": r"\.drop\s*\([^)]*inplace\s*=\s*True|\.rename\s*\([^)]*inplace\s*=\s*True|\.fillna\s*\([^)]*inplace\s*=\s*True",
        "severity": Severity.WARNING,
        "category": "PANDAS_COW",
        "min_tgt": "17.3",
        "message": "pandas 2.x enables Copy-on-Write. inplace operations may behave differently.",
        "fix": "Replace `df.method(inplace=True)` with `df = df.method()`.",
    },
    # numpy deprecated type aliases
    {
        "regex": r"\bnp\.(bool|int|float|complex|object|str)\b(?!\s*[_(])",
        "severity": Severity.WARNING,
        "category": "NUMPY_DEPRECATED",
        "min_tgt": "17.3",
        "message": "numpy type aliases (np.bool, np.int, np.float, etc.) removed in numpy 2.0+ (DBR 17.3).",
        "fix": "Replace with Python builtins (bool, int, float) or explicit numpy types (np.int64, np.float64).",
    },
    # VARIANT type in UDFs (→15.4+)
    {
        "regex": r"(?i)VariantType|variant_get.*udf|@udf.*variant",
        "severity": Severity.WARNING,
        "category": "VARIANT_UDF",
        "min_tgt": "15.4",
        "message": "Using VARIANT type as UDF argument/return value throws exception in DBR 15.4+.",
        "fix": "Convert VARIANT to/from string before passing to UDFs.",
    },
    # Environment variables in serverless
    {
        "regex": r"os\.environ\[|os\.environ\.get\s*\(|os\.getenv\s*\(",
        "severity": Severity.WARNING,
        "category": "SERVERLESS_ENV_VARS",
        "min_tgt": None,
        "message": "Environment variables set via cluster config are not available on serverless. Use widgets instead.",
        "fix": "Replace with `dbutils.widgets.get('param_name')` or notebook parameters.",
        "serverless_only": True,
    },
    # UDF internet access (serverless warning)
    {
        "regex": r"@udf[^}]*requests\.|@udf[^}]*urllib|@udf[^}]*http",
        "severity": Severity.SERVERLESS_BLOCKER,
        "category": "SERVERLESS_UDF_NETWORK",
        "min_tgt": None,
        "message": "UDFs cannot access the internet on serverless compute.",
        "fix": "Move network calls outside UDFs. Pre-fetch data and broadcast to UDFs.",
        "serverless_only": True,
    },
]

# ---------------------------------------------------------------------------
# Streaming Patterns
# ---------------------------------------------------------------------------

STREAMING_PATTERNS = [
    # Checkpoint downgrade risk
    {
        "regex": r"checkpointLocation|checkpoint_location|\.option\s*\(\s*[\"']checkpointLocation",
        "severity": Severity.WARNING,
        "category": "STREAMING_CHECKPOINT",
        "min_tgt": "13.3",
        "message": "Streaming checkpoint format may not be backward-compatible. Once upgraded, checkpoints cannot be used with older DBR versions.",
        "fix": "Test with a fresh checkpoint on the target DBR. Keep old checkpoints as backup. If changelog checkpointing was enabled, cannot downgrade below 13.3.",
    },
    # foreachBatch (review for API changes)
    {
        "regex": r"\.foreachBatch\s*\(",
        "severity": Severity.INFO,
        "category": "STREAMING_FOREACH_BATCH",
        "min_tgt": "17.3",
        "message": "Review foreachBatch logic for Spark 4.0 API compatibility.",
        "fix": "Ensure foreachBatch function uses DataFrame APIs compatible with target Spark version.",
    },
]

# ---------------------------------------------------------------------------
# Delta Patterns
# ---------------------------------------------------------------------------

DELTA_PATTERNS = [
    # CONVERT TO DELTA (protocol check)
    {
        "regex": r"(?i)\bCONVERT\s+TO\s+DELTA\b",
        "severity": Severity.INFO,
        "category": "DELTA_PROTOCOL",
        "min_tgt": "13.3",
        "message": "CONVERT TO DELTA may upgrade the table protocol. Verify reader/writer versions are compatible with all clients.",
        "fix": "Run `DESCRIBE DETAIL table` after conversion to check protocol versions.",
    },
    # Table features that may bump protocol
    {
        "regex": r"(?i)\bALTER\s+TABLE\s+\w+\s+SET\s+TBLPROPERTIES\s*\([^)]*delta\.enableDeletionVectors|delta\.enableRowTracking|delta\.enableChangeDataFeed|delta\.columnMapping\.mode",
        "severity": Severity.WARNING,
        "category": "DELTA_PROTOCOL_UPGRADE",
        "min_tgt": "13.3",
        "message": "Enabling Delta table features upgrades the protocol version irreversibly. Older clients may not read the table.",
        "fix": "Verify all consumers support the new protocol version before enabling features.",
    },
]


# ---------------------------------------------------------------------------
# Scala/Java Patterns
# ---------------------------------------------------------------------------

SCALA_PATTERNS = [
    # JavaConverters (→17.3+ / Scala 2.13)
    {
        "regex": r"scala\.collection\.JavaConverters",
        "severity": Severity.BLOCKER,
        "category": "SCALA_213",
        "min_tgt": "17.3",
        "message": "scala.collection.JavaConverters deprecated in Scala 2.13 (required in DBR 17.3+).",
        "fix": "Replace with `scala.jdk.CollectionConverters`.",
    },
    # log4j 1.x imports (→13.3+)
    {
        "regex": r"org\.apache\.log4j\.",
        "severity": Severity.BLOCKER,
        "category": "LOG4J_MIGRATION",
        "min_tgt": "13.3",
        "message": "log4j 1.x migrated to 2.x in DBR 13.3+. log4j 1.x APIs are removed.",
        "fix": "Migrate to log4j 2.x or SLF4J APIs.",
    },
    # HashMap ordering assumptions (→17.3+ / Scala 2.13)
    {
        "regex": r"HashMap\(.*\)\.(head|toList|toSeq)",
        "severity": Severity.WARNING,
        "category": "SCALA_213_ORDERING",
        "min_tgt": "17.3",
        "message": "HashMap/HashSet ordering may differ in Scala 2.13. Do not rely on iteration order.",
        "fix": "Use LinkedHashMap/ListMap for order-dependent operations.",
    },
    # Scala 2.12 to[Collection] syntax (→17.3+)
    {
        "regex": r"\.to\[(List|Vector|Set|Map|Array|Seq)\]",
        "severity": Severity.WARNING,
        "category": "SCALA_213_SYNTAX",
        "min_tgt": "17.3",
        "message": "`.to[Collection]` syntax changed in Scala 2.13. Use `.to(Collection)` instead.",
        "fix": "Replace `.to[List]` with `.to(List)`, `.to[Set]` with `.to(Set)`, etc.",
    },
]


# ---------------------------------------------------------------------------
# Scanner Engine
# ---------------------------------------------------------------------------

ALL_PATTERN_SETS = [
    ("SQL", SQL_PATTERNS),
    ("CONFIG", CONFIG_PATTERNS),
    ("PYTHON", PYTHON_PATTERNS),
    ("SCALA", SCALA_PATTERNS),
    ("STREAMING", STREAMING_PATTERNS),
    ("DELTA", DELTA_PATTERNS),
]

FILE_EXTENSIONS = {
    ".py": ["SQL", "CONFIG", "PYTHON", "STREAMING", "DELTA"],
    ".sql": ["SQL", "DELTA"],
    ".scala": ["SQL", "CONFIG", "SCALA", "STREAMING", "DELTA"],
    ".java": ["CONFIG", "SCALA"],
    ".ipynb": ["SQL", "CONFIG", "PYTHON", "STREAMING", "DELTA"],
    ".properties": ["CONFIG"],
    ".cfg": ["CONFIG"],
    ".conf": ["CONFIG"],
    ".yaml": ["CONFIG"],
    ".yml": ["CONFIG"],
    ".json": ["CONFIG"],
    ".r": [],  # R not scanned (not supported on serverless anyway)
}


def _extract_notebook_cells(filepath: str) -> list[tuple[int, str, str]]:
    """Extract code cells from a Jupyter notebook (.ipynb).

    Returns a list of (global_line_offset, language, source_text) tuples.
    The global_line_offset maps cell lines back to an approximate position
    in the original notebook JSON for reporting purposes.

    Handles:
    - Python code cells
    - SQL cells (identified by %%sql / %sql magic or cell metadata)
    - Scala cells (identified by %%scala / %scala magic)
    - Databricks-style magic commands (%python, %sql, %scala, %r)
    """
    try:
        with open(filepath, "r", encoding="utf-8", errors="replace") as f:
            nb = json.load(f)
    except (OSError, IOError, json.JSONDecodeError):
        return []

    cells = nb.get("cells", [])
    results = []
    # Track approximate line offset within the JSON file.
    # Each cell header is ~4 JSON lines; we count source lines to accumulate.
    line_offset = 1

    for cell in cells:
        cell_type = cell.get("cell_type", "")
        source_lines = cell.get("source", [])
        if isinstance(source_lines, str):
            source_lines = source_lines.splitlines(True)

        if cell_type not in ("code", "raw"):
            line_offset += len(source_lines) + 4
            continue

        source_text = "".join(source_lines)
        if not source_text.strip():
            line_offset += len(source_lines) + 4
            continue

        # Detect language from magic commands or cell metadata
        lang = "python"  # default
        first_line = source_lines[0].strip() if source_lines else ""

        if first_line.startswith(("%%sql", "%sql", "-- MAGIC %sql")):
            lang = "sql"
        elif first_line.startswith(("%%scala", "%scala", "-- MAGIC %scala", "# MAGIC %scala")):
            lang = "scala"
        elif first_line.startswith(("%%r", "%r", "# MAGIC %r")):
            lang = "r"
            line_offset += len(source_lines) + 4
            continue  # skip R cells

        # For Databricks notebooks exported as .ipynb, handle MAGIC lines
        # Strip magic prefixes so patterns can match the actual code
        cleaned_lines = []
        for line in source_lines:
            stripped = line
            for prefix in ("# MAGIC %sql ", "# MAGIC %python ", "# MAGIC %scala ",
                           "# MAGIC ", "-- MAGIC %sql ", "-- MAGIC "):
                if stripped.lstrip().startswith(prefix):
                    stripped = stripped.lstrip()[len(prefix):]
                    break
            cleaned_lines.append(stripped)

        results.append((line_offset, lang, "".join(cleaned_lines)))
        line_offset += len(source_lines) + 4

    return results


def resolve_target(target: str) -> tuple[str, bool]:
    """Resolve target to (dbr_version, is_serverless)."""
    if target.startswith("serverless"):
        return SERVERLESS_MAP.get(target, "17.3"), True
    return target, False


def _scan_lines(filepath: str, lines: list[str], line_offset: int,
                applicable_sets: list[str], source: str, target: str,
                is_serverless: bool) -> list[Finding]:
    """Scan a list of lines against applicable pattern sets."""
    findings = []
    for set_name, patterns in ALL_PATTERN_SETS:
        if set_name not in applicable_sets:
            continue
        for pat in patterns:
            serverless_only = pat.get("serverless_only", False)
            if serverless_only and not is_serverless:
                continue

            min_tgt = pat.get("min_tgt")
            min_src = pat.get("min_src")
            max_src = pat.get("max_src")

            if min_tgt and not is_serverless and not applies(source, target, min_src, max_src, min_tgt):
                continue
            if min_tgt and is_serverless and not version_gte(target, min_tgt):
                continue

            regex = re.compile(pat["regex"])
            skip_regex = re.compile(pat["skip_if"]) if pat.get("skip_if") else None

            for i, line in enumerate(lines, line_offset):
                if regex.search(line):
                    if skip_regex and skip_regex.search(line):
                        continue
                    findings.append(Finding(
                        file=filepath,
                        line=i,
                        severity=pat["severity"].value if isinstance(pat["severity"], Severity) else pat["severity"],
                        category=pat["category"],
                        transition=f"{source} → {target}" + (" (serverless)" if is_serverless else ""),
                        message=pat["message"],
                        pattern_matched=line.strip()[:200],
                        fix_suggestion=pat.get("fix", ""),
                    ))
    return findings


def scan_file(filepath: str, source: str, target: str, is_serverless: bool) -> list[Finding]:
    """Scan a single file for breaking change patterns.

    For .ipynb files, extracts code cells and scans each cell with the
    appropriate pattern sets based on the cell's language (python/sql/scala).
    """
    findings = []
    ext = Path(filepath).suffix.lower()
    applicable_sets = FILE_EXTENSIONS.get(ext, [])

    if not applicable_sets:
        return findings

    # --- Jupyter notebook handling ---
    if ext == ".ipynb":
        cells = _extract_notebook_cells(filepath)
        if not cells:
            return findings

        lang_to_sets = {
            "python": ["SQL", "CONFIG", "PYTHON", "STREAMING", "DELTA"],
            "sql": ["SQL", "DELTA"],
            "scala": ["SQL", "CONFIG", "SCALA", "STREAMING", "DELTA"],
        }

        for line_offset, lang, cell_source in cells:
            cell_sets = lang_to_sets.get(lang, [])
            if not cell_sets:
                continue
            cell_lines = cell_source.splitlines(True)
            findings.extend(_scan_lines(
                filepath, cell_lines, line_offset,
                cell_sets, source, target, is_serverless,
            ))
        return findings

    # --- Regular file handling ---
    try:
        with open(filepath, "r", encoding="utf-8", errors="replace") as f:
            lines = f.readlines()
    except (OSError, IOError):
        return findings

    return _scan_lines(filepath, lines, 1, applicable_sets, source, target, is_serverless)


def scan_directory(path: str, source: str, target: str, is_serverless: bool) -> ScanReport:
    """Scan an entire directory tree."""
    report = ScanReport(source_dbr=source, target_dbr=target + (" (serverless)" if is_serverless else ""))
    path_obj = Path(path)

    if path_obj.is_file():
        report.files_scanned = 1
        report.findings = scan_file(str(path_obj), source, target, is_serverless)
        return report

    for root, dirs, files in os.walk(path):
        # Skip hidden dirs, venvs, node_modules, __pycache__
        dirs[:] = [d for d in dirs if not d.startswith(".") and d not in ("__pycache__", "node_modules", "venv", ".venv", "env")]
        for fname in files:
            ext = Path(fname).suffix.lower()
            if ext in FILE_EXTENSIONS:
                filepath = os.path.join(root, fname)
                report.files_scanned += 1
                report.findings.extend(scan_file(filepath, source, target, is_serverless))

    # Deduplicate: same file + line + category
    seen = set()
    deduped = []
    for f in report.findings:
        key = (f.file, f.line, f.category)
        if key not in seen:
            seen.add(key)
            deduped.append(f)
    report.findings = deduped

    return report


def print_report(report: ScanReport, output_path: Optional[str] = None):
    """Print human-readable report and optionally save JSON."""
    print(f"\n{'='*70}")
    print(f"DBR UPGRADE SCAN REPORT: {report.source_dbr} → {report.target_dbr}")
    print(f"{'='*70}")
    print(f"Files scanned: {report.files_scanned}")
    print(f"Total findings: {len(report.findings)}")
    print(f"  BLOCKERS:            {len(report.blockers)}")
    print(f"  WARNINGS:            {len(report.warnings)}")
    print(f"  INFO:                {len(report.info)}")
    print(f"{'='*70}\n")

    if report.blockers:
        print("--- BLOCKERS (Must Fix) ---\n")
        for f in report.blockers:
            print(f"  [{f.severity}] {f.file}:{f.line}")
            print(f"    Category: {f.category}")
            print(f"    Code:     {f.pattern_matched}")
            print(f"    Issue:    {f.message}")
            print(f"    Fix:      {f.fix_suggestion}")
            print()

    if report.warnings:
        print("--- WARNINGS (Review Required) ---\n")
        for f in report.warnings:
            print(f"  [{f.severity}] {f.file}:{f.line}")
            print(f"    Category: {f.category}")
            print(f"    Code:     {f.pattern_matched}")
            print(f"    Issue:    {f.message}")
            print(f"    Fix:      {f.fix_suggestion}")
            print()

    if report.info:
        print("--- INFO (Opportunistic) ---\n")
        for f in report.info:
            print(f"  [{f.severity}] {f.file}:{f.line}")
            print(f"    Category: {f.category}")
            print(f"    Code:     {f.pattern_matched}")
            print(f"    Issue:    {f.message}")
            print()

    if output_path:
        with open(output_path, "w") as f:
            json.dump(report.to_dict(), f, indent=2)
        print(f"\nJSON report saved to: {output_path}")


def main():
    parser = argparse.ArgumentParser(
        description="Scan code for DBR upgrade breaking changes",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  %(prog)s --source-dbr 13.3 --target-dbr 17.3 --path ./src
  %(prog)s --source-dbr 15.4 --target-dbr serverless-v4 --path ./notebooks
  %(prog)s --source-dbr 11.3 --target-dbr 16.4 --path . --output report.json

Supported DBR versions: 11.3, 13.3, 14.3, 15.4, 16.4, 17.3, 18.0
Serverless targets: serverless-v1 (~14.3), serverless-v2 (~15.4),
                    serverless-v3 (~16.4), serverless-v4 (~17.3), serverless-v5 (~18.0)
        """,
    )
    parser.add_argument("--source-dbr", required=True, help="Source DBR version (e.g., 13.3)")
    parser.add_argument("--target-dbr", required=True, help="Target DBR version or serverless-vN (e.g., 17.3, serverless-v4)")
    parser.add_argument("--path", required=True, help="Path to code directory or file to scan")
    parser.add_argument("--output", help="Output JSON report path (optional)")

    args = parser.parse_args()

    if not os.path.exists(args.path):
        print(f"Error: Path '{args.path}' does not exist.", file=sys.stderr)
        sys.exit(1)

    target_dbr, is_serverless = resolve_target(args.target_dbr)
    report = scan_directory(args.path, args.source_dbr, target_dbr, is_serverless)
    print_report(report, args.output)

    # Exit code: 1 if blockers found, 0 otherwise
    sys.exit(1 if report.blockers else 0)


if __name__ == "__main__":
    main()
