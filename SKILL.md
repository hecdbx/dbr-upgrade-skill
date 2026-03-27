---
name: dbr-upgrade
description: Comprehensive DBR (Databricks Runtime) upgrade assistant. Scans code for breaking changes, refactors incompatible patterns, and generates migration plans for any source-to-destination DBR version pair including serverless environment versions. Use when upgrading DBR versions, migrating to serverless, or assessing upgrade risk.
user-invocable: true
---

# DBR Upgrade Assistant

Scans customer code for breaking changes, refactors incompatible patterns, and generates migration plans for any DBR version upgrade path — including migration to serverless compute.

**Announce at start:** "I'm using the DBR upgrade skill to analyze your code and generate a migration plan for your target runtime version."

## Overview

This skill handles the complete DBR upgrade lifecycle:

```
1. ASSESS    → Identify source/target versions, scope of code to scan
2. SCAN      → Run automated code scanner for breaking changes
3. ANALYZE   → Prioritize issues by severity and blast radius
4. REFACTOR  → Apply safe code transformations with before/after diffs
5. VALIDATE  → Verify fixes compile/run, check for regressions
6. DOCUMENT  → Generate migration report with checklist
```

**Reference files** (progressive disclosure — only read when needed for a specific version transition):
- `references/BREAKING_CHANGES.md` — Complete breaking changes by version transition
- `references/CODE_PATTERNS.md` — Regex patterns and detection rules for automated scanning
- `references/SERVERLESS_MIGRATION.md` — Serverless environment versions, restrictions, and migration patterns
- `references/LIBRARY_VERSIONS.md` — Python, Java, Scala, ML library version matrix across all DBR versions
- `resources/dbr_upgrade_scanner.py` — Automated Python scanner for code analysis

---

## Step 1: ASSESS — Identify Upgrade Path

### Determine Source and Target Versions

Ask the user for:
1. **Source DBR version** (current runtime)
2. **Target DBR version** or "serverless" (desired runtime)
3. **Code location** — workspace path, repo, or local directory
4. **Languages used** — Python, SQL, Scala, or mixed
5. **Features in use** — Streaming, DLT, ML, Unity Catalog, Photon

### Version Mapping Reference

| LTS Version | Spark | Delta Lake | Python | Java | Scala |
|---|---|---|---|---|---|
| **11.3 LTS** | 3.3.0 | 2.1.0 | 3.9 | Zulu 8 | 2.12 |
| **13.3 LTS** | 3.4.1 | 2.4.0 | 3.10 | Zulu 8 | 2.12 |
| **14.3 LTS** | 3.5.0 | 3.1.0 | 3.10 | Zulu 8 | 2.12 |
| **15.4 LTS** | 3.5.0 | 3.2.0 | 3.11 | Zulu 8 | 2.12 |
| **16.4 LTS** | 3.5.2 | 3.3.1 | 3.12 | Zulu 17 | 2.12/2.13 |
| **17.3 LTS** | 4.0.0 | 4.0.0 | 3.12 | Zulu 17 | 2.13 only |

| Serverless Env | Maps To ~DBR | Python | Databricks Connect |
|---|---|---|---|
| **v1** | ~14.3 | 3.10 | 14.3.x |
| **v2** | ~15.4 | 3.11 | 15.4.x |
| **v3** | ~16.4 | 3.12 | 16.4.x |
| **v4** | ~17.3 | 3.12 | 17.3.x |
| **v5** | ~18.x | 3.12 | 18.x |

### Identify Transitions Required

Map the source→target to one or more LTS-to-LTS transitions. Always upgrade through consecutive LTS versions:

```
11.3 → 13.3 → 14.3 → 15.4 → 16.4 → 17.3
```

For serverless, map the environment version to its equivalent DBR and use that as the target.

---

## Step 2: SCAN — Automated Code Analysis

### Run the Scanner

Use the automated scanner to identify breaking changes in the codebase:

```bash
python3 resources/dbr_upgrade_scanner.py \
  --source-dbr 13.3 \
  --target-dbr 16.4 \
  --path /path/to/code \
  --output /tmp/dbr_upgrade_report.json
```

The scanner checks for:
- **SQL patterns** — ANSI mode violations, removed functions, changed syntax
- **Spark config patterns** — Removed/renamed configs, changed defaults
- **Python patterns** — Deprecated APIs, version-incompatible code
- **Scala patterns** — Collection changes, removed APIs
- **Streaming patterns** — Checkpoint incompatibilities, state store changes
- **Delta patterns** — Protocol incompatibilities, deprecated operations
- **Library patterns** — API changes in pandas, MLflow, scikit-learn, etc.
- **Serverless blockers** — Init scripts, RDD usage, DBFS mounts, etc.

### Manual Scan Checklist

If the scanner cannot be run (e.g., code is in notebooks), manually check for patterns by reading `references/CODE_PATTERNS.md` and searching the code.

**For each version transition in the upgrade path**, read the relevant section of `references/BREAKING_CHANGES.md` and check every listed breaking change against the customer's code.

---

## Step 3: ANALYZE — Prioritize Issues

Classify each finding into severity tiers:

| Severity | Description | Action |
|---|---|---|
| **BLOCKER** | Code will fail at runtime or produce wrong results | Must fix before upgrade |
| **WARNING** | Behavior change that may affect correctness in edge cases | Review and fix if applicable |
| **INFO** | Deprecation or style change; code still works but should be updated | Fix opportunistically |
| **SERVERLESS_BLOCKER** | Pattern incompatible with serverless compute | Must refactor for serverless |

### Key Blocker Categories by Transition

**Any → 17.3+ (Spark 4.0):**
- ANSI mode now ON by default — arithmetic overflow, invalid CAST, array OOB all throw exceptions
- `input_file_name()` removed — must use `_metadata.file_name`
- `!` operator removed as NOT synonym
- Scala 2.12 no longer supported
- Major pandas (→2.2), numpy (→2.1), MLflow (→2.20) API changes

**Any → Serverless:**
- No init scripts
- No custom Spark configs (most)
- No RDD APIs
- No R or Scala notebooks
- No DBFS mounts
- No JAR libraries in notebooks
- No global/session temp views sharing
- No Hive SerDe tables
- No UDF internet access
- DataFrame/SQL cache APIs throw exceptions
- Only `Trigger.AvailableNow` for streaming
- Must use Unity Catalog for all data access

---

## Step 4: REFACTOR — Apply Code Transformations

For each finding, apply the appropriate transformation. Always show before/after diffs.

### ANSI Mode Transformations (Critical for → 17.3+)

```sql
-- BEFORE: Silent overflow
SELECT col1 + col2 FROM table

-- AFTER: Safe arithmetic
SELECT TRY_ADD(col1, col2) FROM table
```

```sql
-- BEFORE: Silent null on bad cast
SELECT CAST(col AS INT) FROM table

-- AFTER: Safe cast
SELECT TRY_CAST(col AS INT) FROM table
```

```sql
-- BEFORE: Silent null on missing key
SELECT map_col['missing_key'] FROM table

-- AFTER: Safe access
SELECT TRY_ELEMENT_AT(map_col, 'missing_key') FROM table
```

```sql
-- BEFORE: Removed function
SELECT input_file_name() FROM table

-- AFTER: Metadata column
SELECT _metadata.file_name FROM table
```

```sql
-- BEFORE: Bang operator
SELECT * FROM t WHERE col IS ! NULL
SELECT * FROM t WHERE col ! IN (1,2,3)

-- AFTER: NOT keyword
SELECT * FROM t WHERE col IS NOT NULL
SELECT * FROM t WHERE col NOT IN (1,2,3)
```

### Python Transformations

```python
# BEFORE (pre-3.12): distutils usage
from distutils.version import LooseVersion

# AFTER: packaging library
from packaging.version import Version
```

```python
# BEFORE: imp module (removed in 3.12)
import imp
imp.reload(module)

# AFTER: importlib
import importlib
importlib.reload(module)
```

### Spark Config Transformations

```python
# BEFORE: Legacy rebase configs (removed in 17.3)
spark.conf.set("spark.sql.legacy.parquet.int96RebaseModeInWrite", "CORRECTED")

# AFTER: Non-legacy equivalent
spark.conf.set("spark.sql.parquet.int96RebaseModeInWrite", "CORRECTED")
```

### Serverless Transformations

```python
# BEFORE: RDD API
rdd = spark.sparkContext.parallelize([1, 2, 3])
df = rdd.toDF()

# AFTER: DataFrame API
df = spark.createDataFrame([(1,), (2,), (3,)], ["value"])
```

```python
# BEFORE: DBFS mount
df = spark.read.parquet("/mnt/data/table")

# AFTER: Unity Catalog volume
df = spark.read.parquet("/Volumes/catalog/schema/volume/table")
```

```python
# BEFORE: Cache API (throws on serverless)
df.cache()
df.count()

# AFTER: Remove cache or use temp view
df.createOrReplaceTempView("cached_data")
spark.sql("SELECT count(*) FROM cached_data")
```

```python
# BEFORE: Streaming with continuous trigger
query = df.writeStream.trigger(continuous="1 second").start()

# AFTER: Serverless-compatible trigger
query = df.writeStream.trigger(availableNow=True).start()
```

### Scala 2.12 → 2.13 Transformations

```scala
// BEFORE: Scala 2.12 collection conversion
import scala.collection.JavaConverters._
list.asScala

// AFTER: Scala 2.13
import scala.jdk.CollectionConverters._
list.asScala
```

```scala
// BEFORE: HashMap ordering assumption
val map = HashMap("a" -> 1, "b" -> 2)
map.head  // Assumed to be "a"

// AFTER: Use explicit ordering
val map = LinkedHashMap("a" -> 1, "b" -> 2)
map.head  // Guaranteed "a"
```

### log4j 1.x → 2.x Transformation (for 11.3 → 13.3+)

```properties
# BEFORE: log4j 1.x (log4j.properties)
log4j.rootLogger=INFO, console
log4j.appender.console=org.apache.log4j.ConsoleAppender
log4j.appender.console.layout=org.apache.log4j.PatternLayout
log4j.appender.console.layout.ConversionPattern=%d{yy/MM/dd HH:mm:ss} %p %c{1}: %m%n

# AFTER: log4j 2.x (log4j2.properties)
rootLogger.level=INFO
rootLogger.appenderRef.console.ref=ConsoleAppender
appender.console.type=Console
appender.console.name=ConsoleAppender
appender.console.layout.type=PatternLayout
appender.console.layout.pattern=%d{yy/MM/dd HH:mm:ss} %p %c{1}: %m%n
```

---

## Step 5: VALIDATE — Verify Changes

### Validation Checklist

After applying refactors:

1. **Syntax check** — Ensure all modified files parse correctly
   ```bash
   # Python
   python3 -m py_compile modified_file.py

   # SQL — use sqlglot for offline validation
   pip install sqlglot && python3 -c "import sqlglot; sqlglot.parse('SELECT TRY_CAST(1 AS INT)', dialect='databricks')"
   ```

2. **Unit tests** — Run existing test suite if available

3. **Dry run on target DBR** — If the customer has a dev workspace:
   - Create a cluster with the target DBR version
   - Run modified notebooks/jobs against sample data
   - Check for runtime exceptions

4. **Streaming checkpoint compatibility** — If streaming jobs exist:
   - Verify checkpoint version compatibility (see `references/BREAKING_CHANGES.md` streaming section)
   - Plan for potential checkpoint reset if state schema changed
   - Test with a fresh checkpoint first

5. **Delta protocol check** — Verify table protocol versions are compatible:
   ```sql
   DESCRIBE DETAIL catalog.schema.table
   -- Check minReaderVersion and minWriterVersion
   ```

---

## Step 6: DOCUMENT — Generate Migration Report

Generate a structured migration report as a Google Doc or markdown file containing:

### Report Structure

```markdown
# DBR Upgrade Report: {source} → {target}
**Customer:** {name}
**Date:** {date}
**Prepared by:** {SA name}

## Executive Summary
- Source: DBR {version} | Target: DBR {version} (or Serverless Env {version})
- Files scanned: {count}
- Issues found: {blockers} blockers, {warnings} warnings, {info} info
- Estimated effort: {hours} hours

## Upgrade Path
{source} → {intermediate LTS versions} → {target}

## Breaking Changes Found

### Blockers (Must Fix)
| # | File | Line | Issue | Fix Applied |
|---|------|------|-------|-------------|
| 1 | ... | ... | ... | ... |

### Warnings (Review Required)
| # | File | Line | Issue | Recommendation |
|---|------|------|-------|----------------|
| 1 | ... | ... | ... | ... |

### Info (Opportunistic)
| # | File | Line | Issue | Note |
|---|------|------|-------|------|
| 1 | ... | ... | ... | ... |

## Configuration Changes Required
| Config | Old Value | New Value | Reason |
|--------|-----------|-----------|--------|
| ... | ... | ... | ... |

## Library Updates Required
| Library | Current | Required | Breaking API Changes |
|---------|---------|----------|---------------------|
| ... | ... | ... | ... |

## Streaming Job Migration Plan
{Only if streaming jobs exist}

## Delta Protocol Compatibility
{Table protocol version check results}

## Pre-Upgrade Checklist
- [ ] All blocker issues fixed
- [ ] Unit tests pass on target DBR
- [ ] Streaming checkpoints validated
- [ ] Delta table protocols compatible
- [ ] Init scripts migrated (if going serverless)
- [ ] DBFS mounts replaced with UC volumes (if going serverless)
- [ ] Library dependencies updated in requirements.txt
- [ ] Spark configs reviewed for removed/renamed settings
- [ ] Rollback plan documented

## Rollback Plan
{Steps to revert if upgrade causes issues}
```

---

## Quick Reference: Most Common Upgrade Blockers

### Top 10 Issues Across All Upgrades

1. **ANSI mode (→17.3+)** — Arithmetic overflow, invalid CAST, array OOB now throw exceptions
2. **`input_file_name()` removed (→17.3+)** — Replace with `_metadata.file_name`
3. **Python version bump** — `distutils` removed (3.12), `imp` removed (3.12), f-string changes
4. **Scala 2.12 dropped (→17.3+)** — Must recompile JARs for 2.13, update collection imports
5. **log4j 1.x → 2.x (→13.3+)** — Rewrite log4j.properties to log4j2 format
6. **Legacy Spark configs removed** — `spark.sql.legacy.parquet.*RebaseMode*` configs must drop `legacy.` prefix
7. **Java 8 → 17 (→16.4+)** — JDK module system, removed APIs, JAR compatibility
8. **Delta protocol upgrades** — Enabling table features is irreversible, may block older readers
9. **Streaming checkpoint format** — Changelog checkpointing can't downgrade below 13.3
10. **Serverless restrictions** — No init scripts, no RDD, no DBFS mounts, no custom Spark configs

---

## Related Skills

- `/databricks-troubleshooting` — Systematic troubleshooting for Databricks issues
- `/performance-tuning` — Optimize workload performance after upgrade
- `/databricks-workspace-files` — Pull notebooks from workspace for scanning
- `/databricks-query` — Execute validation queries on target cluster
