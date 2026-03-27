# Complete Breaking Changes by DBR Version Transition

## DBR 11.3 → 13.3 (Spark 3.3→3.4, Delta 2.1→2.4, Python 3.9→3.10)

### Spark SQL
- `to_binary()` throws on malformed input → use `try_to_binary()`
- `split()` ignores trailing empty strings when regex is empty
- In ANSI mode, accessing non-existent map keys returns NULL instead of throwing
- BinaryType no longer supported in CSV datasources
- `INSERT INTO` with explicit column lists auto-fills missing columns with defaults/NULL
- Bloom filter joins enabled by default
- v1 identifiers include `spark_catalog` as catalog name
- Partition spec validation in ALTER PARTITION follows `spark.sql.storeAssignmentPolicy`

### DBR-Specific
- **Implicit casting enforcement**: `spark.sql.storeAssignmentPolicy` (ANSI default) enforced in MERGE INTO and UPDATE. Overflowing values throw errors instead of storing NULL. Widen column types to fix.
- **Parquet TimestampNTZ inference**: `int64` timestamp columns with `isAdjustedToUTC=false` default to `TIMESTAMP_NTZ`. Set `spark.sql.parquet.inferTimestampNTZ.enabled=false` to retain old behavior.

### Spark Core
- **log4j 1.x → 2.x**: Rewrite all log4j.properties to log4j2.properties syntax
- RocksDB default for hybrid store when `spark.history.store.hybridStore.enabled=true`

### Python 3.9 → 3.10
- `match`/`case` syntax added (no breakage, new feature)
- `distutils` deprecated (still usable, fully removed in 3.12)
- `typing` changes: `Union[X, Y]` can be written as `X | Y`
- Parenthesized context managers allowed

### Key Library Changes
| Library | 11.3 | 13.3 | Breaking? |
|---|---|---|---|
| pandas | 1.3.4 | 1.4.4 | Minor: `DataFrame.append()` deprecated |
| numpy | 1.20.3 | 1.21.5 | Minor |
| scikit-learn | 0.24.2 | 1.1.1 | Yes: API renames, deprecated estimators |
| MLflow | 1.27.0 | 2.2.0 | Yes: Major registry API changes |
| PyArrow | 7.0.0 | 8.0.0 | Minor |

---

## DBR 13.3 → 14.3 (Spark 3.4→3.5, Delta 2.4→3.1)

### Spark SQL
- JDBC pushdown options (`pushDownAggregate`, `pushDownLimit`, `pushDownOffset`, `pushDownTableSample`) default to `true`
- Thrift server interrupts tasks on cancel. Set `spark.sql.thriftServer.interruptOnCancel=false` to revert
- `array_insert` negative indexes now 1-based. Set `spark.sql.legacy.negativeIndexInArrayInsert=true` to revert
- `spark.sql.optimizer.canChangeCachedPlanOutputPartitioning` enabled by default

### DBR-Specific
- **Hive auxiliary JARs** via `hive.aux.jars.path` no longer supported
- **Hive .hiverc** global init file no longer functions for ThriftServer
- **Legacy datetime rebasing** configs removed; system defaults to CORRECTED
- **CTE precedence** default changed to CORRECTED

### Delta Lake 2.4 → 3.1
- Major version: table features support expanded
- Protocol changes may be triggered by new operations
- Column mapping improvements

### Key Library Changes
| Library | 13.3 | 14.3 | Breaking? |
|---|---|---|---|
| pandas | 1.4.4 | 1.5.3 | Minor |
| numpy | 1.21.5 | 1.23.5 | Minor |
| MLflow | 2.2.0 | 2.9.1 | Moderate: autologging changes |

---

## DBR 14.3 → 15.4 (Spark 3.5→3.5, Delta 3.1→3.2, Python 3.10→3.11)

### DBR-Specific (same Spark version)
- **VARIANT type in UDFs**: Using VARIANT as argument/return throws exception
- **`!` syntax removed**: `IF ! EXISTS`, `IS ! NULL`, `! IN`, `! BETWEEN` → must use `NOT`
- **CREATE VIEW**: Column type specs, NOT NULL constraints, DEFAULT values no longer supported
- **JDBC null calendar**: `spark.sql.legacy.jdbc.useNullCalendar` now `true` by default
- **View schema binding**: Regular casting instead of BINDING mode
- **CHECK constraint errors**: Return `UNRESOLVED_COLUMN.WITH_SUGGESTION` instead of `INTERNAL_ERROR`
- **Photon Base64**: Now matches Spark's exception handling

### Python 3.10 → 3.11
- Exception groups (`ExceptionGroup`, `except*`)
- `tomllib` added to stdlib
- Faster CPython (10-60% speedup)
- `locale.resetlocale()` deprecated

### Key Library Changes
| Library | 14.3 | 15.4 | Breaking? |
|---|---|---|---|
| Python | 3.10.12 | 3.11.11 | Moderate |
| scikit-learn | 1.1.1 | 1.3.0 | Minor: deprecation warnings |
| MLflow | 2.9.1 | 2.11.4 | Minor |
| PyArrow | N/A | 14.0.1 | N/A |

---

## DBR 15.4 → 16.4 (Spark 3.5.0→3.5.2, Delta 3.2→3.3.1, Python 3.11→3.12, Java 8→17)

### DBR-Specific
- **Scala dual images**: Ships both 2.12 and 2.13. Starting DBR 17, only 2.13. Test now!
- **Scala 2.13 incompatibilities**: HashMap/Set may order differently; API parameter/return types differ
- **Data source cache options**: Now respects options on every read (previously cached first plan)
- **JSON/Variant path**: Leading whitespace/tabs in `variant_get`/`get_json_object` paths now considered
- **MERGE materializeSource**: Setting to `none` now forbidden
- **Redaction rules**: Relocated from analyzer to optimizer phase
- **Json4s**: Downgraded from 4.0.7 to 3.7.0-M11

### Python 3.11 → 3.12
- **`distutils` fully removed** — use `setuptools` or `packaging`
- **`imp` module removed** — use `importlib`
- f-string changes (more flexible nesting)
- Deprecated `unittest` methods removed
- `asyncio.coroutine` decorator removed

### Java 8 → 17 (JDK upgrade)
- **Module system**: Some internal JDK APIs no longer accessible by default
- **Removed APIs**: `sun.misc.Unsafe` partially, `javax.xml.bind` moved to separate module
- **JAR compatibility**: JARs compiled for Java 8 generally work, but JARs using removed internal APIs will fail
- Review all custom JARs for compatibility

### Key Library Changes
| Library | 15.4 | 16.4 | Breaking? |
|---|---|---|---|
| Python | 3.11.11 | 3.12.3 | Yes: distutils/imp removed |
| Java | Zulu 8 | Zulu 17 | Yes: module system, removed APIs |
| scikit-learn | 1.3.0 | 1.4.2 | Minor |
| MLflow | 2.11.4 | 2.14.1 | Minor |

---

## DBR 16.4 → 17.3 (Spark 3.5→4.0, Delta 3.3→4.0) — LARGEST BREAKING CHANGE

### ANSI Mode ON by Default
- `spark.sql.ansi.enabled` = `true` by default
- **Arithmetic overflow** → exception (not wrap)
- **Invalid CAST** → exception (not null)
- **INSERT type mismatch** → exception (not silent truncation)
- **Array index OOB** → exception (not null)
- **Map missing key** → exception (not null)
- `element_at`, `elt` → ArrayIndexOutOfBoundsException
- `make_date`, `make_timestamp`, `make_interval` → exception on invalid inputs
- `to_date`, `to_timestamp` → fail on unparseable strings
- `parse_url` → IllegalArgumentException
- **Safe alternatives**: `try_cast`, `try_add`, `try_divide`, `try_multiply`, `try_subtract`, `try_to_number`, `try_to_binary`, `try_element_at`

### Removed Functions
- **`input_file_name()`** → use `_metadata.file_name`
- **`!` operator** fully removed as NOT synonym
- **`format_string()` 0-based indexing** → must use 1-based

### Removed/Changed Configs
- `spark.sql.legacy.parquet.int96RebaseModeInWrite/Read` → drop `legacy.` prefix
- `spark.sql.legacy.parquet.datetimeRebaseModeInWrite` → drop `legacy.` prefix
- `spark.sql.legacy.avro.datetimeRebaseModeInWrite/Read` → drop `legacy.` prefix
- `spark.sql.orc.compression.codec` default: snappy → zstd
- `spark.sql.maxSinglePartitionBytes` default: Long.MaxValue → 128m
- `spark.sql.legacy.ctePrecedencePolicy` default: EXCEPTION → CORRECTED
- `spark.sql.legacy.timeParserPolicy` default: EXCEPTION → CORRECTED

### Table Creation
- `CREATE TABLE` without USING/STORED AS uses `spark.sql.sources.default` (not Hive)
- Set `spark.sql.legacy.createHiveTableByDefault=true` to revert

### Other Changes
- `lz4raw` codec removed → use `lz4_raw`
- `encode()`/`decode()` charset restricted to 7 standard charsets
- Map keys `-0.0` normalized to `0.0`
- `sentences()` uses specified Locale instead of Locale.US
- `hive-llap-common` dependency removed

### JDBC Type Mapping Changes
| Database | Column Type | Old Spark Type | New Spark Type |
|---|---|---|---|
| PostgreSQL | TIMESTAMP WITH TZ | TimestampNTZType | TimestampType |
| MySQL | TIMESTAMP | TimestampNTZType | TimestampType |
| MySQL | SMALLINT | IntegerType | ShortType |
| MySQL | FLOAT | DoubleType | FloatType |
| MySQL | BIT(n>1) | LongType | BinaryType |
| Oracle | TimestampType write | TIMESTAMP | TIMESTAMP WITH LOCAL TZ |
| MS SQL | TINYINT | IntegerType | ShortType |
| MS SQL | DATETIMEOFFSET | StringType | TimestampType |
| DB2 | SMALLINT | IntegerType | ShortType |
| DB2 | BooleanType write | CHAR(1) | BOOLEAN |

### Auto Loader
- `cloudFiles.useIncrementalListing` default changed from `auto` to `false`

### Scala 2.13 Only
- Scala 2.12 dropped entirely
- `scala.collection.JavaConverters` → `scala.jdk.CollectionConverters`
- Collection ordering may differ (HashMap, HashSet)
- Stricter type inference

### Delta Lake 4.0
- Protocol changes
- New table features

### Key Library Changes
| Library | 16.4 | 17.3 | Breaking? |
|---|---|---|---|
| Spark | 3.5.2 | 4.0.0 | **Yes: Major** |
| Delta | 3.3.1 | 4.0.0 | **Yes: Major** |
| Scala | 2.12/2.13 | 2.13 only | **Yes** |
| pandas | 1.5.3 | 2.2.3 | **Yes: append removed, CoW, dtype changes** |
| numpy | 1.26.4 | 2.1.3 | **Yes: type aliases removed** |
| scikit-learn | 1.4.2 | 1.6.1 | Minor |
| MLflow | 2.14.1 | 2.20.4 | Moderate |

---

## Structured Streaming Compatibility Notes

| Feature | Min DBR | Compatibility Note |
|---|---|---|
| State metadata recording | 14.2+ | Backward compatible; ignored on < 14.2 |
| Changelog checkpointing | 13.3+ | Once enabled, cannot run on < 13.3 |
| Checkpoint v2 | 16.4+ | Enables micro-batch/real-time switching |
| RocksDB state store | All | Configure via `spark.sql.streaming.stateStore.providerClass` |

### Changes Requiring New Checkpoint
- Number/type of input sources changed
- Stateful operation types changed
- State schema changed
- Output sink type changed
- Subscribed Kafka topics or Auto Loader paths changed

---

## Delta Lake Protocol Version Reference

| Feature | minWriter | minReader | Min DBR |
|---|---|---|---|
| CHECK constraints | 3 | 1 | All |
| Change data feed | 4 | 1 | All |
| Generated columns | 4 | 1 | All |
| Column mapping | 5 | 2 | All |
| Identity columns | 6 | 1 | All |
| Row tracking | 7 | 1 | 14.3+ |
| Deletion vectors | 7 | 3 | 12.2+ |
| TimestampNTZ | 7 | 3 | 13.3+ |
| Liquid clustering | 7 | 3 | 13.3+ |
| Type widening | 7 | 3 | 15.4+ |
| Variant | 7 | 3 | 15.4+ |
| Collations | 7 | 3 | 16.1+ |

**Protocol upgrades are irreversible** (unless you explicitly drop the feature in DBR 14.0+).
