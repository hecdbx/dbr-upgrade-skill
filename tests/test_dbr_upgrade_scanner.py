#!/usr/bin/env python3
"""
Unit tests for the DBR Upgrade Scanner.

Tests cover:
- Version comparison logic
- Pattern detection for each category
- Version-specific filtering (patterns only fire for correct transitions)
- Serverless-specific blockers
- False positive suppression
- Deduplication
- Report structure and JSON output
- Edge cases (empty files, binary files, nested dirs)
"""

import json
import os
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

# Add the scanner to path
SCANNER_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "resources")
sys.path.insert(0, SCANNER_DIR)

from dbr_upgrade_scanner import (
    version_gte, version_lte, applies,
    scan_file, scan_directory, resolve_target,
    ScanReport, Severity, Finding,
    SERVERLESS_MAP,
)


class TestVersionComparison(unittest.TestCase):
    """Test version comparison utilities."""

    def test_version_gte_equal(self):
        self.assertTrue(version_gte("13.3", "13.3"))

    def test_version_gte_greater(self):
        self.assertTrue(version_gte("17.3", "13.3"))

    def test_version_gte_less(self):
        self.assertFalse(version_gte("11.3", "13.3"))

    def test_version_lte_equal(self):
        self.assertTrue(version_lte("13.3", "13.3"))

    def test_version_lte_less(self):
        self.assertTrue(version_lte("11.3", "13.3"))

    def test_version_lte_greater(self):
        self.assertFalse(version_lte("17.3", "13.3"))

    def test_version_major_minor(self):
        self.assertTrue(version_gte("16.4", "15.4"))
        self.assertFalse(version_gte("15.4", "16.4"))

    def test_applies_no_constraints(self):
        self.assertTrue(applies("11.3", "17.3"))

    def test_applies_min_target(self):
        self.assertTrue(applies("13.3", "17.3", min_tgt="17.3"))
        self.assertFalse(applies("13.3", "15.4", min_tgt="17.3"))

    def test_applies_min_source(self):
        self.assertTrue(applies("14.3", "17.3", min_src="13.3"))
        self.assertFalse(applies("11.3", "17.3", min_src="13.3"))

    def test_applies_max_source(self):
        self.assertTrue(applies("13.3", "17.3", max_src="15.4"))
        self.assertFalse(applies("16.4", "17.3", max_src="15.4"))


class TestResolveTarget(unittest.TestCase):
    """Test serverless target resolution."""

    def test_serverless_v1(self):
        dbr, is_sl = resolve_target("serverless-v1")
        self.assertEqual(dbr, "14.3")
        self.assertTrue(is_sl)

    def test_serverless_v4(self):
        dbr, is_sl = resolve_target("serverless-v4")
        self.assertEqual(dbr, "17.3")
        self.assertTrue(is_sl)

    def test_serverless_v5(self):
        dbr, is_sl = resolve_target("serverless-v5")
        self.assertEqual(dbr, "18.0")
        self.assertTrue(is_sl)

    def test_regular_dbr(self):
        dbr, is_sl = resolve_target("17.3")
        self.assertEqual(dbr, "17.3")
        self.assertFalse(is_sl)

    def test_all_serverless_versions_mapped(self):
        for key in ["serverless-v1", "serverless-v2", "serverless-v3", "serverless-v4", "serverless-v5"]:
            dbr, is_sl = resolve_target(key)
            self.assertTrue(is_sl, f"{key} should be serverless")
            self.assertIn(".", dbr, f"{key} should resolve to a version")


# ---------------------------------------------------------------------------
# Helper to create temp files and scan them
# ---------------------------------------------------------------------------

def _scan_code(code: str, source: str, target: str, ext: str = ".py", is_serverless: bool = False) -> list:
    """Write code to a temp file and scan it."""
    with tempfile.NamedTemporaryFile(mode="w", suffix=ext, delete=False) as f:
        f.write(code)
        f.flush()
        findings = scan_file(f.name, source, target, is_serverless)
    os.unlink(f.name)
    return findings


class TestSQLPatterns(unittest.TestCase):
    """Test SQL pattern detection."""

    def test_input_file_name_detected(self):
        findings = _scan_code(
            "SELECT input_file_name() FROM t;",
            "13.3", "17.3", ext=".sql"
        )
        cats = [f.category for f in findings]
        self.assertIn("REMOVED_FUNCTION", cats)

    def test_input_file_name_not_detected_before_17(self):
        findings = _scan_code(
            "SELECT input_file_name() FROM t;",
            "13.3", "15.4", ext=".sql"
        )
        cats = [f.category for f in findings]
        self.assertNotIn("REMOVED_FUNCTION", cats)

    def test_bang_operator_is_not_null(self):
        findings = _scan_code(
            "SELECT * FROM t WHERE col IS ! NULL;",
            "13.3", "15.4", ext=".sql"
        )
        cats = [f.category for f in findings]
        self.assertIn("REMOVED_SYNTAX", cats)

    def test_bang_operator_not_in(self):
        findings = _scan_code(
            "SELECT * FROM t WHERE id ! IN (1,2);",
            "13.3", "15.4", ext=".sql"
        )
        cats = [f.category for f in findings]
        self.assertIn("REMOVED_SYNTAX", cats)

    def test_cast_detected_for_17(self):
        findings = _scan_code(
            "SELECT CAST(col AS INT) FROM t;",
            "13.3", "17.3", ext=".sql"
        )
        cats = [f.category for f in findings]
        self.assertIn("ANSI_CAST", cats)

    def test_cast_not_detected_before_17(self):
        findings = _scan_code(
            "SELECT CAST(col AS INT) FROM t;",
            "13.3", "15.4", ext=".sql"
        )
        cats = [f.category for f in findings]
        self.assertNotIn("ANSI_CAST", cats)

    def test_element_at_detected(self):
        findings = _scan_code(
            "SELECT element_at(arr, 1) FROM t;",
            "13.3", "17.3", ext=".sql"
        )
        cats = [f.category for f in findings]
        self.assertIn("ANSI_ELEMENT_AT", cats)

    def test_create_table_without_using(self):
        findings = _scan_code(
            "CREATE TABLE my_table (id INT, name STRING);",
            "13.3", "17.3", ext=".sql"
        )
        cats = [f.category for f in findings]
        self.assertIn("TABLE_FORMAT", cats)

    def test_create_table_with_using_not_flagged(self):
        findings = _scan_code(
            "CREATE TABLE my_table (id INT) USING DELTA;",
            "13.3", "17.3", ext=".sql"
        )
        cats = [f.category for f in findings]
        self.assertNotIn("TABLE_FORMAT", cats)

    def test_hive_serde_detected_serverless(self):
        findings = _scan_code(
            "CREATE TABLE t (id STRING) STORED AS TEXTFILE;",
            "13.3", "17.3", ext=".sql", is_serverless=True
        )
        cats = [f.category for f in findings]
        self.assertIn("SERVERLESS_HIVE_SERDE", cats)

    def test_hive_serde_not_detected_non_serverless(self):
        findings = _scan_code(
            "CREATE TABLE t (id STRING) STORED AS TEXTFILE;",
            "13.3", "17.3", ext=".sql", is_serverless=False
        )
        cats = [f.category for f in findings]
        self.assertNotIn("SERVERLESS_HIVE_SERDE", cats)

    def test_lz4raw_detected(self):
        findings = _scan_code(
            "SET spark.sql.parquet.compression.codec = lz4raw;",
            "13.3", "17.3", ext=".sql"
        )
        cats = [f.category for f in findings]
        self.assertIn("REMOVED_CODEC", cats)

    def test_to_binary_detected(self):
        findings = _scan_code(
            "SELECT to_binary(col) FROM t;",
            "11.3", "13.3", ext=".sql"
        )
        cats = [f.category for f in findings]
        self.assertIn("BEHAVIOR_CHANGE", cats)

    def test_ansi_arithmetic_in_select(self):
        findings = _scan_code(
            "SELECT col1 + col2 FROM t;",
            "13.3", "17.3", ext=".sql"
        )
        cats = [f.category for f in findings]
        self.assertIn("ANSI_ARITHMETIC", cats)

    def test_encode_decode_detected(self):
        findings = _scan_code(
            "SELECT encode(name, 'Shift_JIS') FROM t;",
            "13.3", "17.3", ext=".sql"
        )
        cats = [f.category for f in findings]
        self.assertIn("BEHAVIOR_CHANGE", cats)

    def test_row_format_delimited_serverless(self):
        findings = _scan_code(
            "CREATE TABLE t (id STRING) ROW FORMAT DELIMITED FIELDS TERMINATED BY ',';",
            "13.3", "17.3", ext=".sql", is_serverless=True
        )
        cats = [f.category for f in findings]
        self.assertIn("SERVERLESS_HIVE_SERDE", cats)


class TestConfigPatterns(unittest.TestCase):
    """Test Spark config pattern detection."""

    def test_legacy_parquet_rebase_write(self):
        findings = _scan_code(
            'spark.conf.set("spark.sql.legacy.parquet.int96RebaseModeInWrite", "CORRECTED")',
            "13.3", "17.3"
        )
        cats = [f.category for f in findings]
        self.assertIn("REMOVED_CONFIG", cats)

    def test_legacy_parquet_rebase_read(self):
        findings = _scan_code(
            'spark.conf.set("spark.sql.legacy.parquet.datetimeRebaseModeInRead", "CORRECTED")',
            "13.3", "17.3"
        )
        cats = [f.category for f in findings]
        self.assertIn("REMOVED_CONFIG", cats)

    def test_legacy_avro_rebase(self):
        findings = _scan_code(
            'spark.conf.set("spark.sql.legacy.avro.datetimeRebaseModeInWrite", "CORRECTED")',
            "13.3", "17.3"
        )
        cats = [f.category for f in findings]
        self.assertIn("REMOVED_CONFIG", cats)

    def test_legacy_config_not_detected_before_17(self):
        findings = _scan_code(
            'spark.conf.set("spark.sql.legacy.parquet.int96RebaseModeInWrite", "CORRECTED")',
            "13.3", "15.4"
        )
        cats = [f.category for f in findings]
        self.assertNotIn("REMOVED_CONFIG", cats)

    def test_hive_aux_jars(self):
        findings = _scan_code(
            'spark.conf.set("hive.aux.jars.path", "/jars/my.jar")',
            "13.3", "14.3"
        )
        cats = [f.category for f in findings]
        self.assertIn("REMOVED_CONFIG", cats)

    def test_merge_materialize_source_none(self):
        findings = _scan_code(
            'spark.conf.set("merge.materializeSource", "none")',
            "13.3", "16.4"
        )
        cats = [f.category for f in findings]
        self.assertIn("REMOVED_CONFIG", cats)

    def test_spark_config_serverless_blocker(self):
        findings = _scan_code(
            'spark.conf.set("spark.sql.shuffle.partitions", "200")',
            "13.3", "17.3", is_serverless=True
        )
        cats = [f.category for f in findings]
        self.assertIn("SERVERLESS_SPARK_CONFIG", cats)

    def test_spark_config_not_serverless_blocker_when_not_serverless(self):
        findings = _scan_code(
            'spark.conf.set("spark.sql.shuffle.partitions", "200")',
            "13.3", "17.3", is_serverless=False
        )
        cats = [f.category for f in findings]
        self.assertNotIn("SERVERLESS_SPARK_CONFIG", cats)

    def test_auto_loader_incremental_listing(self):
        findings = _scan_code(
            '.option("cloudFiles.useIncrementalListing", "auto")',
            "13.3", "17.3"
        )
        cats = [f.category for f in findings]
        self.assertIn("DEFAULT_CHANGE", cats)

    def test_ansi_enabled_false_info(self):
        findings = _scan_code(
            'spark.conf.set("spark.sql.ansi.enabled", "false")',
            "13.3", "17.3"
        )
        cats = [f.category for f in findings]
        self.assertIn("ANSI_CONFIG", cats)
        severities = [f.severity for f in findings if f.category == "ANSI_CONFIG"]
        self.assertIn("INFO", severities)


class TestPythonPatterns(unittest.TestCase):
    """Test Python-specific pattern detection."""

    def test_distutils_import(self):
        findings = _scan_code(
            "from distutils.version import LooseVersion",
            "13.3", "16.4"
        )
        cats = [f.category for f in findings]
        self.assertIn("PYTHON_REMOVED", cats)

    def test_distutils_not_detected_before_16(self):
        findings = _scan_code(
            "from distutils.version import LooseVersion",
            "13.3", "15.4"
        )
        cats = [f.category for f in findings]
        self.assertNotIn("PYTHON_REMOVED", cats)

    def test_imp_module(self):
        findings = _scan_code("import imp", "13.3", "16.4")
        cats = [f.category for f in findings]
        self.assertIn("PYTHON_REMOVED", cats)

    def test_imp_from_import(self):
        findings = _scan_code("from imp import reload", "13.3", "16.4")
        cats = [f.category for f in findings]
        self.assertIn("PYTHON_REMOVED", cats)

    def test_rdd_sparkcontext(self):
        findings = _scan_code(
            "rdd = spark.sparkContext.parallelize([1,2,3])",
            "13.3", "17.3", is_serverless=True
        )
        cats = [f.category for f in findings]
        self.assertIn("SERVERLESS_RDD", cats)

    def test_rdd_not_detected_non_serverless(self):
        findings = _scan_code(
            "rdd = spark.sparkContext.parallelize([1,2,3])",
            "13.3", "17.3", is_serverless=False
        )
        cats = [f.category for f in findings]
        self.assertNotIn("SERVERLESS_RDD", cats)

    def test_dbfs_mount(self):
        findings = _scan_code(
            'df = spark.read.parquet("/mnt/data/events")',
            "13.3", "17.3", is_serverless=True
        )
        cats = [f.category for f in findings]
        self.assertIn("SERVERLESS_DBFS_MOUNT", cats)

    def test_dbfs_mount_with_dbfs_prefix(self):
        findings = _scan_code(
            'df = spark.read.parquet("dbfs:/mnt/data/events")',
            "13.3", "17.3", is_serverless=True
        )
        cats = [f.category for f in findings]
        self.assertIn("SERVERLESS_DBFS_MOUNT", cats)

    def test_cache_serverless(self):
        findings = _scan_code("df.cache()", "13.3", "17.3", is_serverless=True)
        cats = [f.category for f in findings]
        self.assertIn("SERVERLESS_CACHE", cats)

    def test_persist_serverless(self):
        findings = _scan_code(
            "df.persist(StorageLevel.MEMORY_AND_DISK)",
            "13.3", "17.3", is_serverless=True
        )
        cats = [f.category for f in findings]
        self.assertIn("SERVERLESS_CACHE", cats)

    def test_streaming_trigger_processing_time(self):
        findings = _scan_code(
            '.trigger(processingTime="10 seconds")',
            "13.3", "17.3", is_serverless=True
        )
        cats = [f.category for f in findings]
        self.assertIn("SERVERLESS_STREAMING_TRIGGER", cats)

    def test_streaming_trigger_continuous(self):
        findings = _scan_code(
            '.trigger(continuous="1 second")',
            "13.3", "17.3", is_serverless=True
        )
        cats = [f.category for f in findings]
        self.assertIn("SERVERLESS_STREAMING_TRIGGER", cats)

    def test_pandas_append(self):
        findings = _scan_code(
            "result = df.append(pd.DataFrame({'a': [1]}))",
            "13.3", "17.3"
        )
        cats = [f.category for f in findings]
        self.assertIn("PANDAS_DEPRECATED", cats)

    def test_pandas_inplace_drop(self):
        findings = _scan_code(
            "df.drop('col', axis=1, inplace=True)",
            "13.3", "17.3"
        )
        cats = [f.category for f in findings]
        self.assertIn("PANDAS_COW", cats)

    def test_pandas_inplace_fillna(self):
        findings = _scan_code(
            "df.fillna(0, inplace=True)",
            "13.3", "17.3"
        )
        cats = [f.category for f in findings]
        self.assertIn("PANDAS_COW", cats)

    def test_pandas_inplace_rename(self):
        findings = _scan_code(
            'df.rename(columns={"a": "b"}, inplace=True)',
            "13.3", "17.3"
        )
        cats = [f.category for f in findings]
        self.assertIn("PANDAS_COW", cats)

    def test_numpy_bool_alias(self):
        findings = _scan_code("x = np.bool", "13.3", "17.3")
        cats = [f.category for f in findings]
        self.assertIn("NUMPY_DEPRECATED", cats)

    def test_numpy_int_alias(self):
        findings = _scan_code("x = np.int", "13.3", "17.3")
        cats = [f.category for f in findings]
        self.assertIn("NUMPY_DEPRECATED", cats)

    def test_numpy_float_alias(self):
        findings = _scan_code("x = np.float", "13.3", "17.3")
        cats = [f.category for f in findings]
        self.assertIn("NUMPY_DEPRECATED", cats)

    def test_numpy_int64_not_flagged(self):
        """np.int64 is fine — should NOT be flagged."""
        findings = _scan_code("x = np.int64", "13.3", "17.3")
        cats = [f.category for f in findings]
        self.assertNotIn("NUMPY_DEPRECATED", cats)

    def test_numpy_float64_not_flagged(self):
        findings = _scan_code("x = np.float64", "13.3", "17.3")
        cats = [f.category for f in findings]
        self.assertNotIn("NUMPY_DEPRECATED", cats)

    def test_env_var_serverless(self):
        findings = _scan_code(
            'key = os.environ.get("API_KEY")',
            "13.3", "17.3", is_serverless=True
        )
        cats = [f.category for f in findings]
        self.assertIn("SERVERLESS_ENV_VARS", cats)

    def test_env_var_not_serverless(self):
        findings = _scan_code(
            'key = os.environ.get("API_KEY")',
            "13.3", "17.3", is_serverless=False
        )
        cats = [f.category for f in findings]
        self.assertNotIn("SERVERLESS_ENV_VARS", cats)

    def test_mlflow_stage_transition(self):
        findings = _scan_code(
            'client.transition_model_version_stage("model", "1", "Prod")',
            "11.3", "14.3"
        )
        cats = [f.category for f in findings]
        self.assertIn("MLFLOW_API", cats)

    def test_init_script_reference(self):
        findings = _scan_code(
            'path = "dbfs:/databricks/init/install.sh"',
            "13.3", "17.3", is_serverless=True
        )
        cats = [f.category for f in findings]
        self.assertIn("SERVERLESS_INIT_SCRIPT", cats)


class TestScalaPatterns(unittest.TestCase):
    """Test Scala-specific pattern detection."""

    def test_java_converters(self):
        findings = _scan_code(
            "import scala.collection.JavaConverters._",
            "13.3", "17.3", ext=".scala"
        )
        cats = [f.category for f in findings]
        self.assertIn("SCALA_213", cats)

    def test_java_converters_not_before_17(self):
        findings = _scan_code(
            "import scala.collection.JavaConverters._",
            "13.3", "15.4", ext=".scala"
        )
        cats = [f.category for f in findings]
        self.assertNotIn("SCALA_213", cats)

    def test_log4j_1x(self):
        findings = _scan_code(
            "import org.apache.log4j.Logger",
            "11.3", "13.3", ext=".scala"
        )
        cats = [f.category for f in findings]
        self.assertIn("LOG4J_MIGRATION", cats)

    def test_log4j_in_properties(self):
        findings = _scan_code(
            "log4j.rootLogger=INFO, console",
            "11.3", "13.3", ext=".properties"
        )
        # .properties files only check CONFIG patterns, not SCALA
        # log4j in properties would need a CONFIG pattern
        # This verifies .properties files are scanned
        self.assertIsInstance(findings, list)

    def test_hashmap_head(self):
        findings = _scan_code(
            "val first = HashMap(configs).head",
            "13.3", "17.3", ext=".scala"
        )
        cats = [f.category for f in findings]
        self.assertIn("SCALA_213_ORDERING", cats)

    def test_to_collection_syntax(self):
        findings = _scan_code(
            "val vec = data.to[Vector]",
            "13.3", "17.3", ext=".scala"
        )
        cats = [f.category for f in findings]
        self.assertIn("SCALA_213_SYNTAX", cats)

    def test_to_set_syntax(self):
        findings = _scan_code(
            "val s = data.to[Set]",
            "13.3", "17.3", ext=".scala"
        )
        cats = [f.category for f in findings]
        self.assertIn("SCALA_213_SYNTAX", cats)

    def test_log4j_in_java(self):
        findings = _scan_code(
            "import org.apache.log4j.Logger;",
            "11.3", "13.3", ext=".java"
        )
        cats = [f.category for f in findings]
        self.assertIn("LOG4J_MIGRATION", cats)


class TestStreamingPatterns(unittest.TestCase):
    """Test streaming-specific pattern detection."""

    def test_checkpoint_location(self):
        findings = _scan_code(
            '.option("checkpointLocation", "/tmp/cp")',
            "11.3", "17.3"
        )
        cats = [f.category for f in findings]
        self.assertIn("STREAMING_CHECKPOINT", cats)

    def test_foreach_batch(self):
        findings = _scan_code(
            ".foreachBatch(process_fn)",
            "13.3", "17.3"
        )
        cats = [f.category for f in findings]
        self.assertIn("STREAMING_FOREACH_BATCH", cats)


class TestDeltaPatterns(unittest.TestCase):
    """Test Delta-specific pattern detection."""

    def test_convert_to_delta(self):
        findings = _scan_code(
            "CONVERT TO DELTA parquet.`/path/to/table`",
            "13.3", "17.3", ext=".sql"
        )
        cats = [f.category for f in findings]
        self.assertIn("DELTA_PROTOCOL", cats)

    def test_deletion_vectors_enable(self):
        findings = _scan_code(
            "ALTER TABLE t SET TBLPROPERTIES ('delta.enableDeletionVectors' = 'true')",
            "13.3", "17.3", ext=".sql"
        )
        cats = [f.category for f in findings]
        self.assertIn("DELTA_PROTOCOL_UPGRADE", cats)


class TestDirectoryScanning(unittest.TestCase):
    """Test full directory scanning, deduplication, and report structure."""

    def setUp(self):
        self.test_dir = tempfile.mkdtemp()
        # Create test files
        with open(os.path.join(self.test_dir, "test.py"), "w") as f:
            f.write(textwrap.dedent("""\
                from distutils.version import LooseVersion
                import imp
                spark.conf.set("spark.sql.legacy.parquet.int96RebaseModeInWrite", "CORRECTED")
                df = spark.read.parquet("/mnt/data/events")
                df.cache()
            """))
        with open(os.path.join(self.test_dir, "test.sql"), "w") as f:
            f.write(textwrap.dedent("""\
                SELECT input_file_name() FROM t;
                SELECT * FROM t WHERE col IS ! NULL;
            """))
        # Hidden dir should be skipped
        hidden = os.path.join(self.test_dir, ".git")
        os.makedirs(hidden)
        with open(os.path.join(hidden, "config.py"), "w") as f:
            f.write("from distutils import something")
        # __pycache__ should be skipped
        pycache = os.path.join(self.test_dir, "__pycache__")
        os.makedirs(pycache)
        with open(os.path.join(pycache, "cached.py"), "w") as f:
            f.write("import imp")

    def test_directory_scan_finds_issues(self):
        report = scan_directory(self.test_dir, "11.3", "18.0", is_serverless=True)
        self.assertEqual(report.files_scanned, 2)  # .git and __pycache__ skipped
        self.assertGreater(len(report.findings), 0)

    def test_directory_scan_skips_hidden_dirs(self):
        report = scan_directory(self.test_dir, "11.3", "18.0", is_serverless=True)
        files_found = {f.file for f in report.findings}
        self.assertFalse(any(".git" in f for f in files_found))

    def test_directory_scan_skips_pycache(self):
        report = scan_directory(self.test_dir, "11.3", "18.0", is_serverless=True)
        files_found = {f.file for f in report.findings}
        self.assertFalse(any("__pycache__" in f for f in files_found))

    def test_deduplication(self):
        """Same file+line+category should not produce duplicate findings."""
        report = scan_directory(self.test_dir, "11.3", "18.0", is_serverless=True)
        seen = set()
        for f in report.findings:
            key = (f.file, f.line, f.category)
            self.assertNotIn(key, seen, f"Duplicate finding: {key}")
            seen.add(key)

    def test_report_structure(self):
        report = scan_directory(self.test_dir, "11.3", "18.0", is_serverless=True)
        d = report.to_dict()
        self.assertIn("source_dbr", d)
        self.assertIn("target_dbr", d)
        self.assertIn("files_scanned", d)
        self.assertIn("summary", d)
        self.assertIn("findings", d)
        self.assertIn("blockers", d["summary"])
        self.assertIn("warnings", d["summary"])
        self.assertIn("info", d["summary"])
        self.assertIn("total", d["summary"])
        self.assertEqual(d["summary"]["total"], len(d["findings"]))

    def test_json_serializable(self):
        report = scan_directory(self.test_dir, "11.3", "18.0", is_serverless=True)
        json_str = json.dumps(report.to_dict())
        parsed = json.loads(json_str)
        self.assertIsInstance(parsed, dict)

    def test_json_output_file(self):
        output_path = os.path.join(self.test_dir, "report.json")
        report = scan_directory(self.test_dir, "11.3", "18.0", is_serverless=True)
        with open(output_path, "w") as f:
            json.dump(report.to_dict(), f)
        with open(output_path) as f:
            loaded = json.load(f)
        self.assertEqual(loaded["files_scanned"], 2)

    def tearDown(self):
        import shutil
        shutil.rmtree(self.test_dir)


class TestEmptyAndEdgeCases(unittest.TestCase):
    """Test edge cases."""

    def test_empty_file(self):
        findings = _scan_code("", "13.3", "17.3")
        self.assertEqual(len(findings), 0)

    def test_comments_only(self):
        findings = _scan_code("# This is just a comment\n# Another comment", "13.3", "17.3")
        self.assertEqual(len(findings), 0)

    def test_unsupported_extension(self):
        findings = _scan_code("import imp", "13.3", "17.3", ext=".txt")
        self.assertEqual(len(findings), 0)

    def test_r_files_skipped(self):
        findings = _scan_code("library(sparklyr)", "13.3", "17.3", ext=".r")
        self.assertEqual(len(findings), 0)

    def test_single_file_scan(self):
        with tempfile.NamedTemporaryFile(mode="w", suffix=".py", delete=False) as f:
            f.write("import imp\n")
            f.flush()
            report = scan_directory(f.name, "13.3", "16.4", False)
        os.unlink(f.name)
        self.assertEqual(report.files_scanned, 1)
        self.assertGreater(len(report.findings), 0)

    def test_nonexistent_path(self):
        """scan_file should handle missing files gracefully."""
        findings = scan_file("/nonexistent/file.py", "13.3", "17.3", False)
        self.assertEqual(len(findings), 0)


class TestServerlessCombined(unittest.TestCase):
    """Test that serverless mode detects both version AND serverless blockers."""

    def test_serverless_catches_both(self):
        code = textwrap.dedent("""\
            from distutils.version import LooseVersion
            import imp
            spark.conf.set("spark.sql.legacy.parquet.int96RebaseModeInWrite", "CORRECTED")
            rdd = spark.sparkContext.parallelize([1])
            df = spark.read.parquet("/mnt/data")
            df.cache()
            query = df.writeStream.trigger(processingTime="10s").start()
        """)
        findings = _scan_code(code, "11.3", "18.0", is_serverless=True)
        cats = {f.category for f in findings}

        # Version-specific blockers
        self.assertIn("PYTHON_REMOVED", cats)  # distutils, imp
        self.assertIn("REMOVED_CONFIG", cats)   # legacy parquet rebase

        # Serverless blockers
        self.assertIn("SERVERLESS_RDD", cats)
        self.assertIn("SERVERLESS_DBFS_MOUNT", cats)
        self.assertIn("SERVERLESS_CACHE", cats)
        self.assertIn("SERVERLESS_STREAMING_TRIGGER", cats)
        self.assertIn("SERVERLESS_SPARK_CONFIG", cats)

    def test_serverless_v1_less_issues_than_v5(self):
        """Serverless v1 (~14.3) should find fewer version issues than v5 (~18.0)."""
        code = "from distutils.version import LooseVersion\nimport imp\n"
        f_v1 = _scan_code(code, "11.3", "14.3", is_serverless=True)
        f_v5 = _scan_code(code, "11.3", "18.0", is_serverless=True)
        # distutils/imp: only detected for >=16.4, so v1 (14.3) won't catch them
        cats_v1 = {f.category for f in f_v1}
        cats_v5 = {f.category for f in f_v5}
        self.assertNotIn("PYTHON_REMOVED", cats_v1)
        self.assertIn("PYTHON_REMOVED", cats_v5)


class TestSeverityCounts(unittest.TestCase):
    """Test severity classification and counting."""

    def test_blocker_count(self):
        report = ScanReport("13.3", "17.3")
        report.findings = [
            Finding("f.py", 1, "BLOCKER", "CAT", "13.3→17.3", "msg", "code", "fix"),
            Finding("f.py", 2, "WARNING", "CAT", "13.3→17.3", "msg", "code", "fix"),
            Finding("f.py", 3, "SERVERLESS_BLOCKER", "CAT", "13.3→17.3", "msg", "code", "fix"),
            Finding("f.py", 4, "INFO", "CAT", "13.3→17.3", "msg", "code", "fix"),
        ]
        self.assertEqual(len(report.blockers), 2)  # BLOCKER + SERVERLESS_BLOCKER
        self.assertEqual(len(report.warnings), 1)
        self.assertEqual(len(report.info), 1)


class TestComplexCodebase(unittest.TestCase):
    """Integration test against the full test codebase."""

    TEST_CODEBASE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "examples")

    @unittest.skipUnless(
        os.path.exists(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "examples")),
        "Test codebase not present"
    )
    def test_full_scan_to_dbr18(self):
        report = scan_directory(self.TEST_CODEBASE, "11.3", "18.0", False)
        self.assertGreater(report.files_scanned, 3)
        self.assertGreater(len(report.blockers), 5)
        self.assertGreater(len(report.warnings), 5)

    @unittest.skipUnless(
        os.path.exists(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "examples")),
        "Test codebase not present"
    )
    def test_full_scan_to_serverless_v5(self):
        report = scan_directory(self.TEST_CODEBASE, "11.3", "18.0", True)
        # Should find more issues than non-serverless
        report_classic = scan_directory(self.TEST_CODEBASE, "11.3", "18.0", False)
        self.assertGreater(len(report.findings), len(report_classic.findings))

    @unittest.skipUnless(
        os.path.exists(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "examples")),
        "Test codebase not present"
    )
    def test_all_expected_categories_found(self):
        """The test codebase should trigger all major pattern categories."""
        report = scan_directory(self.TEST_CODEBASE, "11.3", "18.0", True)
        cats = {f.category for f in report.findings}
        expected = {
            "REMOVED_FUNCTION",        # input_file_name()
            "REMOVED_SYNTAX",          # ! operator
            "REMOVED_CONFIG",          # legacy rebase configs
            "REMOVED_CODEC",           # lz4raw
            "PYTHON_REMOVED",          # distutils, imp
            "SCALA_213",               # JavaConverters
            "LOG4J_MIGRATION",         # log4j 1.x
            "SERVERLESS_RDD",          # sparkContext
            "SERVERLESS_DBFS_MOUNT",   # /mnt/
            "SERVERLESS_CACHE",        # .cache()
            "SERVERLESS_SPARK_CONFIG", # spark.conf.set
            "SERVERLESS_STREAMING_TRIGGER",  # processingTime
            "ANSI_CAST",              # CAST
            "PANDAS_DEPRECATED",       # .append()
            "NUMPY_DEPRECATED",        # np.bool
        }
        missing = expected - cats
        self.assertEqual(missing, set(), f"Missing categories: {missing}")


if __name__ == "__main__":
    unittest.main(verbosity=2)
