# Library Version Matrix Across DBR Versions

## Core Runtime

| Component | 11.3 LTS | 13.3 LTS | 14.3 LTS | 15.4 LTS | 16.4 LTS | 17.3 LTS |
|---|---|---|---|---|---|---|
| **Spark** | 3.3.0 | 3.4.1 | 3.5.0 | 3.5.0 | 3.5.2 | 4.0.0 |
| **Delta Lake** | 2.1.0 | 2.4.0 | 3.1.0 | 3.2.0 | 3.3.1 | 4.0.0 |
| **Python** | 3.9.21 | 3.10.12 | 3.10.12 | 3.11.11 | 3.12.3 | 3.12.3 |
| **Scala** | 2.12.14 | 2.12.15 | 2.12.15 | 2.12.15 | 2.12/2.13 | 2.13 only |
| **Java** | Zulu 8 | Zulu 8 | Zulu 8 | Zulu 8 | Zulu 17 | Zulu 17 |

## Python Data Libraries

| Library | 11.3 | 13.3 | 14.3 | 15.4 | 16.4 | 17.3 | Key Breaking Changes |
|---|---|---|---|---|---|---|---|
| **pandas** | 1.3.4 | 1.4.4 | 1.5.3 | 1.5.3 | 1.5.3 | 2.2.3 | 2.0: `append()` removed, Copy-on-Write, dtype changes |
| **numpy** | 1.20.3 | 1.21.5 | 1.23.5 | 1.23.5 | 1.26.4 | 2.1.3 | 2.0: type aliases removed (np.bool, np.int, etc.) |
| **PyArrow** | 7.0.0 | 8.0.0 | — | 14.0.1 | — | 19.0.1 | Generally backward compatible |
| **scikit-learn** | 0.24.2 | 1.1.1 | 1.1.1 | 1.3.0 | 1.4.2 | 1.6.1 | 1.0: major rename/deprecation cycle |
| **scipy** | 1.7.3 | 1.10.1 | 1.10.1 | 1.11.4 | 1.13.0 | 1.14.1 | Generally backward compatible |
| **cloudpickle** | — | — | 3.0.0 | 3.0.0 | 3.0.0 | 3.0.0 | — |

## ML Runtime Libraries

| Library | 11.3 ML | 13.3 ML | 14.3 ML | 15.4 ML | 16.4 ML | Key Breaking Changes |
|---|---|---|---|---|---|---|
| **MLflow** | 1.27.0 | 2.5.0 | 2.9.2 | 2.13.1 | 2.21.3 | 2.0: model registry API restructured |
| **TensorFlow** | — | 2.11.1 | 2.14.1 | 2.16.1 | 2.17.0 | 2.16: Keras 3 default |
| **PyTorch** | — | 1.13.1 | 2.0.1 | 2.3.1 | 2.6.0 | 2.0: `torch.compile` default, API changes |
| **XGBoost** | — | 1.7.6 | 1.7.6 | 2.0.3 | 2.0.3 | 2.0: sklearn API changes |
| **Transformers** | — | 4.30.2 | 4.36.1 | 4.41.2 | 4.50.2 | Frequent: tokenizer/model loading changes |
| **LightGBM** | — | 3.3.5 | 4.1.0 | 4.3.0 | 4.5.0 | 4.0: API changes |
| **CUDA** | — | 11.7 | 11.8 | 12.1 | 12.6 | GPU driver compatibility |

## ML Deprecations Timeline

| Deprecated Feature | Deprecated In | Removed In | Replacement |
|---|---|---|---|
| Petastorm | 15.4 ML | — | Mosaic Streaming |
| spark-tensorflow-distributor | 15.4 ML | — | Ray |
| XGBoost4J-Spark (Scala) | 16.4 ML | — | Python `xgboost.spark` |
| MLflow model stages | 14.3+ | — | MLflow model aliases |

## Python Standard Library Changes

### Python 3.9 → 3.10 (DBR 11.3 → 13.3)
- `match`/`case` syntax added
- `distutils` deprecated
- `typing.Union[X, Y]` → `X | Y`
- `zip()` gets `strict` parameter
- Parenthesized context managers

### Python 3.10 → 3.11 (DBR 14.3 → 15.4)
- `ExceptionGroup` and `except*` syntax
- `tomllib` in stdlib
- 10-60% faster CPython
- `locale.resetlocale()` deprecated
- `asyncio.coroutine` deprecated

### Python 3.11 → 3.12 (DBR 15.4 → 16.4)
- **`distutils` fully removed** (use `setuptools`/`packaging`)
- **`imp` module removed** (use `importlib`)
- f-string nesting improvements
- Deprecated `unittest` methods removed
- `asyncio.coroutine` removed
- Type parameter syntax (`type X = ...`)
- `sys.last_type`, `sys.last_value`, `sys.last_traceback` deprecated

## Java Version Changes

### Java 8 → 17 (DBR 15.4 → 16.4)
- **Module system (JPMS)**: Internal APIs gated by modules
- **Removed**: `javax.xml.bind` (moved to external), `javax.annotation`, parts of `sun.misc.Unsafe`
- **Behavioral**: Stronger encapsulation, sealed classes, records, pattern matching
- **JAR compatibility**: JARs compiled for Java 8 generally work. JARs using removed internal APIs (sun.*, com.sun.*) will fail.
- **GC changes**: G1 remains default, ZGC available

### Custom JAR Verification Steps
```bash
# Check if a JAR uses removed APIs
jdeps --jdk-internals your-library.jar

# Check compiled Java version
javap -v -cp your-library.jar com.example.Main | grep "major version"
# Java 8 = 52, Java 11 = 55, Java 17 = 61
```

## Scala Version Changes

### Scala 2.12 → 2.13 (DBR 16.4 dual → 17.3 2.13-only)
| Feature | 2.12 | 2.13 |
|---|---|---|
| Collections | `JavaConverters` | `jdk.CollectionConverters` |
| HashMap/Set ordering | Deterministic-ish | Different hash algorithm |
| `to[Collection]` | Available | Use `.to(Collection)` |
| Type inference | Looser | Stricter |
| Binary compatibility | — | Not backward compatible |

**All custom JARs must be recompiled for Scala 2.13 when moving to DBR 17.3+.**
