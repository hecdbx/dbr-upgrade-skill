# DBR Upgrade Scanner

Automated code scanner for Databricks Runtime (DBR) version migrations. Detects breaking changes, deprecated APIs, and incompatible patterns across all DBR LTS versions and serverless environment versions.

## Features

- **60+ detection rules** covering SQL, Python, Scala, Spark configs, streaming, Delta protocol, and ML libraries
- **All LTS transitions**: 11.3 / 13.3 / 14.3 / 15.4 / 16.4 / 17.3 / 18.0
- **Serverless migration**: detects RDD usage, DBFS mounts, init scripts, unsupported configs, cache APIs, and more
- **Jupyter notebook support**: parses `.ipynb` files, extracting Python, SQL, and Scala cells with magic command detection
- **Version-aware filtering**: only flags issues relevant to your specific source-to-target transition
- **Zero dependencies**: pure Python 3.9+, no pip install required
- **Structured output**: human-readable console report + JSON for automation

## Supported Version Transitions

| LTS Version | Spark | Delta Lake | Python | Java | Scala |
|---|---|---|---|---|---|
| 11.3 LTS | 3.3.0 | 2.1.0 | 3.9 | Zulu 8 | 2.12 |
| 13.3 LTS | 3.4.1 | 2.4.0 | 3.10 | Zulu 8 | 2.12 |
| 14.3 LTS | 3.5.0 | 3.1.0 | 3.10 | Zulu 8 | 2.12 |
| 15.4 LTS | 3.5.0 | 3.2.0 | 3.11 | Zulu 8 | 2.12 |
| 16.4 LTS | 3.5.2 | 3.3.1 | 3.12 | Zulu 17 | 2.12/2.13 |
| 17.3 LTS | 4.0.0 | 4.0.0 | 3.12 | Zulu 17 | 2.13 only |

| Serverless Env | Equivalent DBR | Python |
|---|---|---|
| v1 | ~14.3 | 3.10 |
| v2 | ~15.4 | 3.11 |
| v3 | ~16.4 | 3.12 |
| v4 | ~17.3 | 3.12 |
| v5 | ~18.0 | 3.12 |

## Usage

```bash
# Scan for upgrade from DBR 13.3 to 17.3
python3 resources/dbr_upgrade_scanner.py \
  --source-dbr 13.3 \
  --target-dbr 17.3 \
  --path /path/to/code

# Scan for serverless migration
python3 resources/dbr_upgrade_scanner.py \
  --source-dbr 15.4 \
  --target-dbr serverless-v4 \
  --path /path/to/notebooks

# Save JSON report
python3 resources/dbr_upgrade_scanner.py \
  --source-dbr 11.3 \
  --target-dbr 16.4 \
  --path ./src \
  --output report.json
```

## What It Detects

### Severity Levels

| Severity | Meaning |
|---|---|
| **BLOCKER** | Code will fail at runtime or produce wrong results |
| **WARNING** | Behavior change that may affect correctness in edge cases |
| **INFO** | Deprecation or style change; code still works |
| **SERVERLESS_BLOCKER** | Pattern incompatible with serverless compute |

### Detection Categories

| Category | Examples |
|---|---|
| **ANSI mode** (17.3+) | Arithmetic overflow, invalid CAST, array OOB now throw exceptions |
| **Removed functions** | `input_file_name()` (use `_metadata.file_name`) |
| **Removed syntax** | `!` operator as NOT synonym (use `NOT`) |
| **Removed configs** | `spark.sql.legacy.parquet.*RebaseMode*` configs |
| **Python removals** | `distutils` (3.12), `imp` module (3.12) |
| **Scala 2.13** | `JavaConverters` (use `jdk.CollectionConverters`), collection ordering |
| **log4j migration** | log4j 1.x to 2.x (13.3+) |
| **pandas 2.x** | `.append()` removed, Copy-on-Write behavior |
| **numpy 2.x** | Type aliases removed (`np.bool`, `np.int`, `np.float`) |
| **MLflow 2.x** | Stage-based model transitions deprecated |
| **Delta protocol** | Irreversible table feature upgrades |
| **Streaming** | Checkpoint compatibility, trigger restrictions |
| **Serverless** | RDD APIs, DBFS mounts, init scripts, cache, custom Spark configs, env vars, Hive SerDe |

### File Types Scanned

`.py`, `.sql`, `.scala`, `.java`, `.ipynb`, `.properties`, `.yaml`, `.yml`, `.json`, `.cfg`, `.conf`

## Example Output

```
======================================================================
DBR UPGRADE SCAN REPORT: 13.3 → 17.3
======================================================================
Files scanned: 6
Total findings: 89
  BLOCKERS:            26
  WARNINGS:            60
  INFO:                3
======================================================================

--- BLOCKERS (Must Fix) ---

  [BLOCKER] src/etl_pipeline.py:7
    Category: REMOVED_CONFIG
    Code:     spark.conf.set("spark.sql.legacy.parquet.int96RebaseModeInWrite", "CORRECTED")
    Issue:    Legacy parquet rebase configs removed in Spark 4.0.
    Fix:      Replace `spark.sql.legacy.parquet.X` with `spark.sql.parquet.X`.

  [BLOCKER] src/queries.sql:19
    Category: REMOVED_FUNCTION
    Code:     SELECT input_file_name() FROM my_table;
    Issue:    input_file_name() is removed in Spark 4.0 / DBR 17.3+.
    Fix:      Replace with `_metadata.file_name`.
```

## Project Structure

```
.
├── resources/
│   └── dbr_upgrade_scanner.py      # Automated scanner (700+ lines)
├── references/
│   ├── BREAKING_CHANGES.md          # Complete changes by version transition
│   ├── CODE_PATTERNS.md             # Regex patterns for manual scanning
│   ├── SERVERLESS_MIGRATION.md      # Serverless restrictions and migration guide
│   └── LIBRARY_VERSIONS.md          # Python/Java/Scala/ML library matrix
├── tests/
│   └── test_dbr_upgrade_scanner.py  # 98 unit tests
├── examples/                        # Sample DBR 12.2 codebase for testing
│   ├── etl_pipeline.py
│   ├── streaming_pipeline.py
│   ├── sql_queries.sql
│   ├── ml_training.py
│   ├── scala_utils.scala
│   ├── log4j.properties
│   ├── test_notebook.ipynb
│   └── init_scripts/
└── SKILL.md                         # Claude Code skill definition
```

## Running Tests

```bash
cd tests && python3 -m unittest test_dbr_upgrade_scanner -v
```

## Reference Documentation

- [BREAKING_CHANGES.md](references/BREAKING_CHANGES.md) — Every breaking change across all LTS transitions
- [SERVERLESS_MIGRATION.md](references/SERVERLESS_MIGRATION.md) — Complete serverless compute migration guide with 15 restriction categories
- [CODE_PATTERNS.md](references/CODE_PATTERNS.md) — Grep-ready regex patterns for manual code review
- [LIBRARY_VERSIONS.md](references/LIBRARY_VERSIONS.md) — Full library version matrix including ML runtime

## License

MIT
