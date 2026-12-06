# Timebank project baseline

| Snapshot | Verified value |
| --- | --- |
| Analysis date | 2026-12-06 |
| Source branch | `development` |
| Source commit | `7b028f7efac243346172c2deeb6cfaec5871db1f` |
| Source tree | `bd1a97ea293e203b81bec5f102c4235189717303`, also present on local `main` |
| Reviewed scope | 50 tracked project files, including 16 Python modules, 15 HTML/Jinja templates, 6 application JS files and tracked project assets/docs |
| Python reference | 86 functions/methods and 7 classes across 15 non-suite modules, including nested callbacks; test suite catalogued separately |
| HTTP and DB | 20 Flask URL rules including static and two aliases, 6 collections, 11 custom indexes plus 6 built-in indexes |
| Current test run | 77 passed, 0 failed, 0 skipped · Windows Python 3.12.10 and a disposable MongoDB 8.0.18 replica set |
| Other verification | Flask registry and indexes checked locally. Browser/launcher results and benchmarks are historical. Live Atlas and production environment unverified |

This knowledge base documents the checked-out application. A pre-existing local editor-settings change was observed and preserved. Line links point to the recorded source revision. The prior workspace path had moved, and the relocated venv wrapper retained its old interpreter path. [Handover](DEVELOPER_HANDOVER.md)

## Recommended reading order

1. **[Complete Project Report](COMPLETE_PROJECT_REPORT.md)** for the objectives, architectural model, end-to-end behavior and development trajectory.
2. **[Developer Handover](DEVELOPER_HANDOVER.md)** for setup, the verified Git origin, startup/shutdown and recovery commands.
3. **[Database and Workflows](DATABASE_AND_WORKFLOWS.md)** for schema, indexes, credit accounting, state machine, transactions and consistency.
4. **[Codebase Reference](CODEBASE_REFERENCE.md)** for the actual tree, function signatures, routes, contextual dependencies and frontend contracts.
5. **[Security, Performance and Testing](SECURITY_PERFORMANCE_AND_TESTING.md)** for the threat model, measured trade-offs, traceability and full test inventory.
6. **[Project Audit and Roadmap](PROJECT_AUDIT_AND_ROADMAP.md)** for findings, design decisions and future priorities.
7. **[Viva and Interview Guide](VIVA_AND_INTERVIEW_GUIDE.md)** for concepts and 54 project-specific questions with answers.

## Find an answer

| Need | Start here |
| --- | --- |
| Rebuild a venv, start the app and safely scope local testing | [Handover](DEVELOPER_HANDOVER.md) |
| Follow a request to the exact route, method or template | [Codebase Reference](CODEBASE_REFERENCE.md) |
| Determine when a task can charge, refund or pay | [Database and Workflows](DATABASE_AND_WORKFLOWS.md#5-acceptance-and-credit-settlement) |
| Explain a stale cache row, worker restart or ambiguous duration | [Automatic expiry](DATABASE_AND_WORKFLOWS.md#6-automatic-expiry-and-repair) · [Audit findings](PROJECT_AUDIT_AND_ROADMAP.md#1-findings) |
| Validate logout, access policy or a benchmark claim | [Security, Performance and Testing](SECURITY_PERFORMANCE_AND_TESTING.md) |
| Choose the next production or multi-institution work | [Prioritized roadmap](PROJECT_AUDIT_AND_ROADMAP.md#3-proposed-roadmap) |
| Present the project in a viva or technical interview | [Viva and Interview Guide](VIVA_AND_INTERVIEW_GUIDE.md) |

## Evidence labels

- **Verified in source code** refers to behavior traced to the recorded files and functions.
- **Verified through automated testing** refers to the current isolated unittest run. Runtime route/index observations are listed explicitly.
- **Previously documented result** refers to the changelog, earlier performance data and earlier isolated browser/launcher checks. **Verified through browser testing** applies to those dated earlier Chrome runs, not a fresh run in this audit.
- **Inferred architectural reasoning** covers expected scale behavior and reconstructed trade-offs from code and measured examples.
- **Unverified** covers current Atlas data/index state, production controls and latency, historical credential rotation and other environments.
- **Proposed future improvement** labels work that is outside this source snapshot.

The three places to confirm a detail are the [source reference](CODEBASE_REFERENCE.md), [test evidence](SECURITY_PERFORMANCE_AND_TESTING.md), and [repository change log](../../AGENT_CHANGELOG.md). This package avoids production data and private configuration.
