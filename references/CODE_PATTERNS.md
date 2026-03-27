# Code Patterns — Detection Rules for Manual Scanning

Use these patterns when the automated scanner cannot be run (e.g., code in notebooks, non-standard file formats).

## How to Use

For each version transition in your upgrade path, search the codebase for the listed patterns. Each pattern includes:
- **Search regex** — for grep/ripgrep
- **Applies to** — file types to search
- **Severity** — BLOCKER, WARNING, INFO, or SERVERLESS_BLOCKER
- **Transition** — which version boundary triggers this

---

## ANSI Mode Patterns (→ 17.3+)

### Unsafe Arithmetic
```regex
\b(\w+)\s*(\+|-|\*|/)\s*(\w+)\b
```
**Applies to:** .sql, .py (SQL strings)
**Severity:** WARNING
**Note:** Only a concern if operands can overflow. Check column types (TINYINT, SMALLINT, INT most at risk).

### Unsafe CAST
```regex
(?i)\bCAST\s*\(
```
**Applies to:** .sql, .py
**Severity:** WARNING
**Fix pattern:** Replace with `TRY_CAST(`

### Map Key Access
```regex
(?i)\w+\s*\[\s*['"][^'"]+['"]\s*\]
```
**Applies to:** .sql
**Severity:** WARNING
**Note:** Missing key now throws instead of returning NULL.

### Array Element Access
```regex
(?i)\belement_at\s*\(
```
**Applies to:** .sql, .py
**Severity:** WARNING
**Fix pattern:** Replace with `TRY_ELEMENT_AT(`

---

## Removed Functions & Syntax (→ 17.3+)

### input_file_name()
```regex
(?i)\binput_file_name\s*\(\s*\)
```
**Severity:** BLOCKER
**Fix:** `_metadata.file_name`

### Bang Operator (→ 15.4+)
```regex
(?i)\bIS\s+!\s+NULL\b
(?i)\b!\s+IN\s*\(
(?i)\b!\s+BETWEEN\b
(?i)\bIF\s+!\s+EXISTS\b
```
**Severity:** BLOCKER
**Fix:** Replace `!` with `NOT`

### format_string 0-based (→ 17.3+)
```regex
(?i)\bformat_string\s*\(
```
**Severity:** WARNING
**Note:** Check if using 0-based argument references; must change to 1-based.

### lz4raw Codec (→ 17.3+)
```regex
(?i)\blz4raw\b
```
**Severity:** BLOCKER
**Fix:** Replace with `lz4_raw`

---

## Removed/Changed Spark Configs

### Legacy Rebase Configs (→ 17.3+)
```regex
spark\.sql\.legacy\.parquet\.(int96RebaseModeIn(Write|Read)|datetimeRebaseModeIn(Write|Read))
spark\.sql\.legacy\.avro\.datetimeRebaseModeIn(Write|Read)
```
**Severity:** BLOCKER
**Fix:** Drop `legacy.` from the config name.

### Hive Aux JARs (→ 14.3+)
```regex
hive\.aux\.jars\.path
```
**Severity:** BLOCKER

### MERGE materializeSource (→ 16.4+)
```regex
merge\.materializeSource.*none
```
**Severity:** BLOCKER

### Auto Loader Incremental Listing (→ 17.3+)
```regex
cloudFiles\.useIncrementalListing
```
**Severity:** WARNING
**Note:** Default changed from `auto` to `false`.

---

## Python Patterns

### distutils (→ 16.4+ / Python 3.12)
```regex
\bfrom\s+distutils\b
\bimport\s+distutils\b
```
**Severity:** BLOCKER

### imp Module (→ 16.4+ / Python 3.12)
```regex
\bimport\s+imp\b
\bfrom\s+imp\s+import\b
```
**Severity:** BLOCKER

### pandas DataFrame.append (→ 17.3+ / pandas 2.x)
```regex
\.append\s*\(\s*(pd\.DataFrame|DataFrame|\{)
```
**Severity:** WARNING
**Fix:** `pd.concat([df1, df2])`

### pandas inplace Operations (→ 17.3+ / pandas 2.x CoW)
```regex
inplace\s*=\s*True
```
**Severity:** WARNING

### numpy Type Aliases (→ 17.3+ / numpy 2.x)
```regex
\bnp\.(bool|int|float|complex|object|str)\b
```
**Severity:** WARNING
**Fix:** Use Python builtins or explicit types (np.int64, np.float64)

---

## Scala Patterns

### JavaConverters (→ 17.3+ / Scala 2.13)
```regex
scala\.collection\.JavaConverters
```
**Severity:** BLOCKER
**Fix:** `scala.jdk.CollectionConverters`

### HashMap Ordering Assumptions
```regex
HashMap\(.*\)\.head
HashMap\(.*\)\.toList
```
**Severity:** WARNING
**Note:** HashMap ordering may differ in Scala 2.13.

---

## log4j Patterns (→ 13.3+)

### log4j 1.x API Usage
```regex
org\.apache\.log4j\.
```
**Severity:** BLOCKER
**Fix:** Migrate to log4j2 or SLF4J

### log4j 1.x Properties Format
```regex
^log4j\.rootLogger=
^log4j\.appender\.
```
**Applies to:** .properties files
**Severity:** BLOCKER
**Fix:** Rewrite to log4j2.properties format

---

## Serverless-Specific Patterns

### RDD APIs
```regex
\bsparkContext\b
\bsc\.\w+
\.parallelize\s*\(
\.textFile\s*\(
\brdd\b.*\.(map|flatMap|filter|reduce|collect|foreach|mapPartitions)\b
```
**Severity:** SERVERLESS_BLOCKER

### DBFS Mounts
```regex
/mnt/\w+
dbfs:/mnt/
/dbfs/mnt/
```
**Severity:** SERVERLESS_BLOCKER
**Fix:** `/Volumes/catalog/schema/volume/path`

### Init Scripts
```regex
init_scripts
init-scripts
dbfs:/databricks/init
/databricks/init
```
**Severity:** SERVERLESS_BLOCKER

### Cache/Persist
```regex
\.cache\s*\(\s*\)
\.persist\s*\(
```
**Severity:** SERVERLESS_BLOCKER

### Non-AvailableNow Streaming Triggers
```regex
\.trigger\s*\(\s*(continuous|processingTime|Trigger\.ProcessingTime|Trigger\.Continuous)
```
**Severity:** SERVERLESS_BLOCKER
**Fix:** `.trigger(availableNow=True)`

### Custom Spark Configs
```regex
spark\.conf\.set\s*\(
\.config\s*\(\s*["']spark\.
```
**Severity:** SERVERLESS_BLOCKER
**Note:** Most custom configs unsupported on serverless.

### Environment Variables (cluster-set)
```regex
os\.environ\[
os\.environ\.get\s*\(
os\.getenv\s*\(
```
**Severity:** WARNING (SERVERLESS)
**Fix:** Use `dbutils.widgets.get()` or notebook parameters.

### R or Scala Notebooks
```regex
^# MAGIC %r\b
^# MAGIC %scala\b
```
**Severity:** SERVERLESS_BLOCKER
**Note:** Only Python and SQL supported on serverless.

### Global/Session Temp Views
```regex
global_temp\.
createGlobalTempView
```
**Severity:** SERVERLESS_BLOCKER
**Note:** Global temp views not shared across sessions on serverless.

---

## Streaming Patterns

### Checkpoint Location (all upgrades)
```regex
checkpointLocation
checkpoint_location
\.option\s*\(\s*["']checkpointLocation
```
**Severity:** WARNING
**Note:** Verify checkpoint compatibility with target DBR. Cannot downgrade after changelog checkpointing enabled (13.3+).

### foreachBatch (→ 17.3+)
```regex
\.foreachBatch\s*\(
```
**Severity:** INFO
**Note:** Review for Spark 4.0 API compatibility.

---

## Delta Patterns

### Protocol-Upgrading Operations
```regex
(?i)delta\.enableDeletionVectors
(?i)delta\.enableRowTracking
(?i)delta\.enableChangeDataFeed
(?i)delta\.columnMapping\.mode
```
**Severity:** WARNING
**Note:** These are irreversible protocol upgrades. Verify all readers support the new protocol.

### CONVERT TO DELTA
```regex
(?i)\bCONVERT\s+TO\s+DELTA\b
```
**Severity:** INFO
**Note:** May upgrade table protocol. Check protocol after conversion.

---

## ML/MLflow Patterns

### MLflow 1.x Stage Transitions (→ 14.3+)
```regex
transition_model_version_stage
```
**Severity:** WARNING
**Note:** MLflow 2.x restructured model registry API.

### Petastorm (→ 15.4+ ML deprecated)
```regex
\bfrom\s+petastorm\b
\bimport\s+petastorm\b
```
**Severity:** WARNING
**Fix:** Use Mosaic Streaming.

### spark-tensorflow-distributor (→ 15.4+ ML deprecated)
```regex
\bfrom\s+spark_tensorflow_distributor\b
```
**Severity:** WARNING
**Fix:** Use Ray for distributed training.

### XGBoost4J-Spark (→ 16.4+ ML deprecated)
```regex
\bxgboost4j-spark\b
\bml\.dmlc\.xgboost4j\.scala\b
```
**Severity:** WARNING
**Fix:** Use Python `xgboost.spark` API.
