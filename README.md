# PR: Add `/dbr-upgrade` skill to fe-workflows

## Summary

- Adds a comprehensive DBR (Databricks Runtime) upgrade assistant skill that scans customer code for breaking changes, refactors incompatible patterns, and generates migration plans
- Supports all LTS version pairs (11.3 through 18.0) and serverless environment versions (v1-v5)
- Includes an automated Python scanner (700+ lines, 60+ detection rules) with zero external dependencies
- Addresses the #1 customer pain point identified from Slack analysis: DBR upgrade breaking changes

## Type of Change

- [x] New feature: `/dbr-upgrade` skill for automated DBR version migration analysis
- [ ] Bug fix
- [ ] Enhancement to existing feature
- [ ] Breaking change

## AI Assistance

This skill was developed using Claude Code (Opus) with the following approach:
- Research phase: Searched Databricks docs, Spark migration guides, and release notes across all LTS versions via web search
- Analyzed Slack conversations to identify the most common customer pain points with DBR upgrades
- Iteratively built and tested the scanner, fixing false positives (ANSI arithmetic regex narrowing) and detection gaps (Scala patterns, MLflow regex, pandas append regex)
- Unit test suite developed and run to 98/98 pass rate

## Testing

### Unit Tests: 98/98 pass
```
Ran 98 tests in 0.090s — OK
```

Test coverage across 13 test classes:
- TestVersionComparison (11 tests)
- TestResolveTarget (5 tests)
- TestSQLPatterns (17 tests)
- TestConfigPatterns (10 tests)
- TestPythonPatterns (22 tests)
- TestScalaPatterns (9 tests)
- TestStreamingPatterns (2 tests)
- TestDeltaPatterns (2 tests)
- TestDirectoryScanning (7 tests)
- TestEmptyAndEdgeCases (6 tests)
- TestServerlessCombined (2 tests)
- TestSeverityCounts (1 test)
- TestComplexCodebase (3 integration tests)

### Integration Test: Complex DBR 12.2 Codebase
Scanned 6 files (Python, SQL, Scala, properties, shell) totaling 570+ lines:

| Target | Blockers | Warnings | Info | Total |
|---|---|---|---|---|
| DBR 18.0 (classic) | 26 | 60 | 3 | 89 |
| Serverless v5 | 65 | 68 | 3 | 136 |

### Example Prompts Tested
- "Scan my customer's code for breaking changes when upgrading from DBR 13.3 to 17.3"
- "We need to migrate our notebooks from DBR 14.3 to serverless compute, what will break?"

## Files Changed

### New files (skill)
- `plugins/fe-workflows/skills/dbr-upgrade/SKILL.md` — Main skill definition (6-step workflow)
- `plugins/fe-workflows/skills/dbr-upgrade/resources/dbr_upgrade_scanner.py` — Automated scanner
- `plugins/fe-workflows/skills/dbr-upgrade/references/BREAKING_CHANGES.md` — Version-by-version breaking changes
- `plugins/fe-workflows/skills/dbr-upgrade/references/CODE_PATTERNS.md` — Manual scan patterns
- `plugins/fe-workflows/skills/dbr-upgrade/references/SERVERLESS_MIGRATION.md` — Serverless migration guide
- `plugins/fe-workflows/skills/dbr-upgrade/references/LIBRARY_VERSIONS.md` — Library version matrix

### Modified files
- `plugins/fe-workflows/.claude-plugin/plugin.json` — Version bump 1.2.9 → 1.3.0
- `.claude-plugin/marketplace.json` — Version bump 1.2.9 → 1.3.0
- `evals/test-cases/skill-routing.yaml` — Added 2 eval test cases

## Related Issues

Addresses the #1 customer pain point from Slack analysis (last 2 months): DBR/Runtime upgrade breaking changes affecting customers including Live Nation, Toyota, Claritas, Capital One, Altana, and others.
