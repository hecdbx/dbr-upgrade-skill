# Serverless Compute Migration Guide

## Serverless Environment Versions

| Env Version | Release | End of Support | Python | Databricks Connect | Ubuntu | JDK | Equivalent DBR |
|---|---|---|---|---|---|---|---|
| **v1** | Mar 2024 | Mar 2027 | 3.10.12 | 14.3.7 | 22.04 | — | ~14.3 LTS |
| **v2** | Nov 2024 | Nov 2027 | 3.11.10 | 15.4.5 | 22.04 | — | ~15.4 LTS |
| **v3** | Jun 2025 | Jun 2028 | 3.12.3 | 16.4.2 | 24.04 | — | ~16.4 LTS |
| **v4** | Aug 2025 | Aug 2028 | 3.12.3 | 17.3.2 | 24.04 | JDK 17 | ~17.3 LTS |
| **v5** | Feb 2026 | Feb 2029 | 3.12.3 | 18.x | 24.04 | JDK 21 | ~18.x |

When migrating to serverless, first identify which environment version to target, then treat it as a migration to the equivalent DBR **plus** the serverless-specific restrictions below.

---

## Hard Restrictions (All Serverless Versions)

These are absolute blockers — code using any of these patterns **will not work** on serverless.

### 1. No Init Scripts
**What breaks:** Custom environment setup, package installation via scripts, system library installation.
**Migration:**
```python
# BEFORE: init script installs packages
# (dbfs:/databricks/init/install_packages.sh)
# pip install some-package

# AFTER: Notebook-scoped libraries
%pip install some-package
```
For complex environments, use environment dependencies in job definitions.

### 2. No Custom Spark Configurations
**What breaks:** Any `spark.conf.set()` or SparkSession `.config()` calls with non-allowlisted configs.
**Migration:**
```python
# BEFORE
spark.conf.set("spark.sql.shuffle.partitions", "200")
spark.conf.set("spark.databricks.delta.optimizeWrite.enabled", "true")

# AFTER: Use SQL SET for supported configs
spark.sql("SET spark.sql.shuffle.partitions = 200")
# Many configs are auto-tuned on serverless — remove manual tuning
```
**Supported configs on serverless (subset):**
- `spark.sql.shuffle.partitions`
- `spark.sql.ansi.enabled`
- `spark.sql.sources.default`
- Time zone settings
- Most Delta table properties via SQL

### 3. No RDD APIs (Spark Connect Only)
**What breaks:** Any `sparkContext`, `sc.`, `.parallelize()`, `.textFile()`, RDD transformations.
**Migration:**
```python
# BEFORE: RDD
rdd = spark.sparkContext.parallelize([1, 2, 3])
result = rdd.map(lambda x: x * 2).collect()

# AFTER: DataFrame
from pyspark.sql.functions import col
df = spark.createDataFrame([(1,), (2,), (3,)], ["value"])
result = df.select((col("value") * 2).alias("result")).collect()
```

```python
# BEFORE: RDD from text file
rdd = sc.textFile("/path/to/file.txt")
lines = rdd.filter(lambda line: "error" in line).collect()

# AFTER: DataFrame
df = spark.read.text("/path/to/file.txt")
lines = df.filter(df.value.contains("error")).collect()
```

### 4. No R or Scala Notebooks
**What breaks:** Notebooks with `%r` or `%scala` magic commands.
**Migration:** Rewrite in Python or SQL. For Scala UDFs, consider Python UDFs or SQL functions.

### 5. No DBFS Mounts
**What breaks:** Any path using `/mnt/`, `dbfs:/mnt/`, `/dbfs/mnt/`.
**Migration:**
```python
# BEFORE
df = spark.read.parquet("/mnt/rawdata/events")
df.write.parquet("/mnt/processed/events")

# AFTER: Unity Catalog Volumes
df = spark.read.parquet("/Volumes/catalog/schema/raw_volume/events")
df.write.parquet("/Volumes/catalog/schema/processed_volume/events")

# AFTER: Unity Catalog Tables (preferred)
df = spark.read.table("catalog.schema.events_raw")
df.write.mode("overwrite").saveAsTable("catalog.schema.events_processed")
```

### 6. No JAR Libraries in Notebooks
**What breaks:** `%jar` magic, `spark.install_jar()`, notebook-scoped JARs.
**Migration:** JARs are allowed in **job tasks** but not interactive notebooks. Use Python equivalents or SQL functions.

### 7. No Hive SerDe Tables
**What breaks:** Tables created with `STORED AS TEXTFILE/SEQUENCEFILE/RCFILE/ORC/AVRO/PARQUET` or `ROW FORMAT SERDE/DELIMITED`.
**Migration:**
```sql
-- Convert to Delta
CREATE TABLE catalog.schema.new_table
USING DELTA
AS SELECT * FROM old_hive_table;
```

### 8. No DataFrame/SQL Cache
**What breaks:** `.cache()`, `.persist()`, `CACHE TABLE`.
**Migration:**
```python
# BEFORE
df.cache()
df.count()  # Materialize cache
result = df.filter(...)

# AFTER: Use temp views or restructure
df.createOrReplaceTempView("my_data")
result = spark.sql("SELECT * FROM my_data WHERE ...")

# Or simply re-read (serverless is fast)
result = df.filter(...)
```

### 9. Streaming: Only Trigger.AvailableNow
**What breaks:** `Trigger.ProcessingTime`, `Trigger.Continuous`, `Trigger.Once` (deprecated).
**Migration:**
```python
# BEFORE
query = (df.writeStream
    .trigger(processingTime="10 seconds")
    .start())

# AFTER
query = (df.writeStream
    .trigger(availableNow=True)
    .start())
```

### 10. No UDF Internet Access
**What breaks:** UDFs that call external APIs, download data, or make HTTP requests.
**Migration:**
```python
# BEFORE: Network call inside UDF
@udf
def enrich(id):
    import requests
    return requests.get(f"https://api.example.com/{id}").json()

# AFTER: Pre-fetch and broadcast
import requests
lookup_data = {r["id"]: r for r in requests.get("https://api.example.com/all").json()}
broadcast_data = spark.sparkContext.broadcast(lookup_data)

@udf
def enrich(id):
    return broadcast_data.value.get(id)

# Note: broadcast won't work on serverless either (sparkContext)
# Best approach: load lookup data as a table and JOIN
lookup_df = spark.read.table("catalog.schema.lookup_table")
result = df.join(lookup_df, "id")
```

### 11. No Environment Variables (from cluster config)
**What breaks:** `os.environ`, `os.getenv()` for cluster-configured env vars.
**Migration:**
```python
# BEFORE
import os
api_key = os.environ["API_KEY"]

# AFTER: Use widgets or secrets
api_key = dbutils.widgets.get("api_key")
# Or
api_key = dbutils.secrets.get(scope="my_scope", key="api_key")
```

### 12. No Global Temp Views Sharing
**What breaks:** `createGlobalTempView` / `global_temp.view_name` across notebooks.
**Migration:** Use Unity Catalog tables or schema-level temp views within a single session.

### 13. Local DataFrame Size Limit: 128 MB
**What breaks:** `spark.createDataFrame()` with large local data.
**Migration:** Write data to a volume first, then read:
```python
# BEFORE (may fail if > 128 MB)
df = spark.createDataFrame(large_list)

# AFTER
import pandas as pd
pdf = pd.DataFrame(large_list)
pdf.to_parquet("/tmp/data.parquet")
# Upload to volume, then read
df = spark.read.parquet("/Volumes/catalog/schema/volume/data.parquet")
```

### 14. No Spark UI
**What breaks:** Links to Spark UI for debugging.
**Migration:** Use Query Profile in the Databricks UI for performance analysis.

### 15. ANSI SQL is Default
**Note:** ANSI mode is enabled by default on serverless (same as DBSQL). This applies even for serverless environment versions that map to pre-17.3 DBR.

---

## Migration Checklist: Classic → Serverless

```
Pre-Migration:
- [ ] Inventory all init scripts — plan replacements
- [ ] Inventory all custom Spark configs — identify which are needed
- [ ] Search for RDD API usage — plan DataFrame rewrites
- [ ] Search for DBFS mount paths — map to UC volumes
- [ ] Search for cache/persist calls — plan removal
- [ ] Check streaming triggers — switch to AvailableNow
- [ ] Check for R/Scala notebooks — plan Python rewrites
- [ ] Check for Hive SerDe tables — plan Delta conversion
- [ ] Check UDFs for network calls — plan refactoring
- [ ] Check env var usage — switch to widgets/secrets
- [ ] Verify all data access through Unity Catalog

Migration:
- [ ] Convert init script packages to %pip install
- [ ] Remove unsupported Spark configs
- [ ] Rewrite RDD code as DataFrames
- [ ] Replace DBFS mount paths with UC volumes
- [ ] Remove cache/persist calls
- [ ] Update streaming triggers
- [ ] Convert Hive tables to Delta
- [ ] Refactor UDFs with network calls

Validation:
- [ ] Run on serverless dev cluster
- [ ] Verify query results match classic compute
- [ ] Check performance (serverless auto-tunes many settings)
- [ ] Verify streaming jobs complete successfully
- [ ] Monitor for runtime exceptions
```

---

## Serverless Benefits (Talking Points for Customers)

- **No cluster management** — no waiting for cluster startup
- **Auto-scaling** — scales to zero when idle
- **Auto-tuned** — Spark configs optimized automatically
- **Latest security patches** — always up to date
- **Simplified billing** — pay per DBU consumed
- **Faster startup** — sub-second for warehouses, seconds for jobs
