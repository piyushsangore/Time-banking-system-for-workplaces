# Developer handover

**Source snapshot** · 2026-12-06 · `development` · `7b028f7efac243346172c2deeb6cfaec5871db1f`

The repository was located at `C:\Utility\Projects\timebank-dev`; previous notes used an older path. The branch tracked `origin/development` with no reported divergence. `feature/task-discovery` pointed to `4101997` and the main release to `1080e3c`. At inspection, the only existing working-tree change was local VS Code settings. Preserve that edit. The tracked trees of `development` and `main` were identical. The baseline documentation adds the eight files linked in the [index](INDEX.md).

## 1. First hour check

1. Open the repo root and review current instructions and [README](../../README.md). The historical [AGENTS.md](../../AGENTS.md) was read during this audit; the user's current direction governed the documentation work.
2. Run `git status --short --branch` and `git rev-parse HEAD`. Separate existing edits from your work.
3. Review the [state machine and financial invariants](DATABASE_AND_WORKFLOWS.md), then the [risk register](PROJECT_AUDIT_AND_ROADMAP.md) and [test coverage](SECURITY_PERFORMANCE_AND_TESTING.md).
4. Verify the active development database privately. The original `timebank` database is outside normal development work. Isolate synthetic testing on local MongoDB.
5. Verify interpreter and dependencies before opening the app. The existing Windows venv wrapper failed after the repository moved because it referenced the old location. The bundled base Python 3.12.10 still ran with the existing package directory for this audit. For normal development create a fresh virtual environment at its actual path.

## 2. Configure a development checkout

For a fresh checkout, the configured credential-free origin is:

```powershell
git clone https://github.com/piyushsangore/Time-banking-system-for-workplaces.git timebank-dev
Set-Location timebank-dev
git status --short --branch
git rev-parse HEAD
```

Use official Python 3.12 for Windows and pip. An existing broken `.venv` can be preserved and a fresh environment created in a separate folder. Commands below assume a working `.venv`. If the Python launcher `py` is unavailable, use the full path to the official Python executable installed on your machine. The initial release verified dependency installation from the pinned requirements. This baseline reused those packages.

```powershell
py -3.12 --version
py -3.12 -m venv .venv
& .\.venv\Scripts\python.exe -m pip install -r requirements.txt
& .\.venv\Scripts\python.exe -m pip check
```

Atlas development requires a transaction-capable replica set or sharded deployment, network access and scoped database privileges. Prefer a development-only database user with the permissions needed for app data and initialization indexes. Role grants and network access are operational configuration, distinct from the Flask scope checks. No Atlas connection was made for this baseline. [Atlas connection setup](https://www.mongodb.com/docs/atlas/connect-to-database-deployment/) · [App configuration](../../config.py#L14)

Copy the safe example only if your local file is absent. Fill the blanks privately using the approved database URI and a random Flask signing secret. Keep values out of terminal transcripts and Git.

```powershell
if (-not (Test-Path -LiteralPath '.env')) { Copy-Item .env.example .env }
'MONGO_DB_NAME', 'MONGO_URI', 'SECRET_KEY' | ForEach-Object {
    if (Test-Path "Env:$_") { "Inherited setting: $_" }
}
```

| Setting | Treatment |
| --- | --- |
| `SECRET_KEY` | Required nonblank, random secret shared by all app processes. Changing it invalidates previous cookies |
| `MONGO_URI` | Required nonblank, use approved connection settings with escaped credentials and restricted role |
| `MONGO_DB_NAME` | Set explicitly to `timebank_db`. Raw Config defaults to `timebank` if absent. The unified launcher supplies or requires the development value |
| `FLASK_DEBUG` | Default off. Launcher forces off. Leave off outside deliberate local debugging |
| `SESSION_COOKIE_SECURE` | Default off for local HTTP. Set on for an HTTPS deployment |
| `TIMEBANK_TIMING` | Opt in with 1 to log request duration and send correlation/timing headers |
| `PYTHON_DOTENV_DISABLED` | Used by test setup to keep disposable environment settings distinct from local dotenv |

Inherited environment entries take precedence. Validate target and credentials before running any initializer. The read-only connectivity probe checks topology and collection names and exits on an unsupported transaction topology. It does not independently enforce the database name. [Example](../../.env.example) · [Probe](../../test_db.py#L5)

## 3. Initialize or repair a database

The following are operational commands for a **verified development destination**. The audit ran them on disposable MongoDB. Stop existing Flask and worker instances before offline reconciliation. For normal restarts reuse the initialized DB.

```powershell
$env:MONGO_DB_NAME = 'timebank_db'
& .\.venv\Scripts\python.exe test_db.py
& .\.venv\Scripts\python.exe -m flask --app app init-credit-history
& .\.venv\Scripts\python.exe -m flask --app app init-task-discovery --offline
& .\.venv\Scripts\python.exe -m flask --app app init-performance
```

| Command | Actual writes | Repeat/safety behavior |
| --- | --- | --- |
| `init-credit-history` | Creates compound user/date/event order index on credit_transactions | Equal index spec is safe to reissue. No DB-name guard, so confirm selected DB first. No financial backfill |
| `init-task-discovery --offline` | Creates cache and catalogue indexes, seeds catalogue, upserts source projections, removes stale cache and rebuilds live keyword counts | Requires name exactly `timebank_db` and explicit flag. Flag is an operator acknowledgment, not an interprocess lock. With writers stopped repeat converges derived state. Interrupted runs can leave partial derived state |
| `init-performance` | Creates auth session TTL index and creator/acceptor compound history indexes | Blocks name `timebank`, permits other configured test or dev names. Reruns compatible indexes. TTL can clean already expired records |

The development launcher does not call these. There is no built-in production migration runner or legacy duration conversion command in this checkout. Earlier private recovery material is separate from the tracked project. [CLI](../../app.py#L53) · [Schema and index reference](DATABASE_AND_WORKFLOWS.md)

## 4. Start and stop Timebank

```powershell
& .\.venv\Scripts\python.exe run_timebank.py
```

Open `http://127.0.0.1:5000`. Use **Ctrl+C** once in the launcher terminal and wait for the prompt to return. To run separately, set the same DB name in both PowerShell terminals, set debug off for Flask, and run these commands individually.

```powershell
# Flask terminal
$env:MONGO_DB_NAME = 'timebank_db'
$env:FLASK_DEBUG = '0'
& .\.venv\Scripts\python.exe app.py
# Worker terminal
$env:MONGO_DB_NAME = 'timebank_db'
& .\.venv\Scripts\python.exe expiry_worker.py --interval 60
```

Stop each manual terminal separately. In isolated work only, `expiry_worker.py --once` runs one modifying expiry pass, not a connectivity check. Use the DB probe for safe diagnostics. The local server is for development. [Flask server guidance](https://flask.palletsprojects.com/en/stable/quickstart/)

```mermaid
flowchart TD
    S["Validate files, dependencies and DB name"] -->|Valid| P["Start Flask and expiry worker with same Python"]
    S -->|Missing or conflicting config| E["Print reason and return 1"]
    P --> W["Poll child exit and interruption flag"]
    W -->|Child exits| C["Stop remaining owned children"]
    W -->|Ctrl+C| C
    C --> G["Wait, terminate and kill only remaining owned handles"]
    G --> R["Return success for interrupt or nonzero for child failure"]
```

The launcher polls at 0.25 s, uses a shared 5-second grace cutoff then a per-child fallback wait/kill, inherits console output and sets a stop flag on SIGINT. Windows shared-console Ctrl+C is the normal path. POSIX also sends SIGINT to live children. Earlier Windows isolated tests checked occupied port and Ctrl+C with no surviving observed children. An arbitrary parent kill, host crash or detached process tree is outside that evidence. [Launcher implementation](../../run_timebank.py#L19) · [Historical verification](../../AGENT_CHANGELOG.md)

## 5. Run the regression suite safely

Install official MongoDB Community and mongosh for a disposable test server. Use a fresh data directory and dedicated loopback port.

```powershell
$testData = Join-Path ([IO.Path]::GetTempPath()) ("timebank-mongo-" + [guid]::NewGuid())
New-Item -ItemType Directory -Path $testData
mongod --dbpath $testData --bind_ip 127.0.0.1 --port 27018 --replSet timebankTest
```

In a second terminal connect with `mongosh "mongodb://127.0.0.1:27018/?directConnection=true"`. Initialize with `rs.initiate({ _id: 'timebankTest', members: [{ _id: 0, host: '127.0.0.1:27018' }] })` and wait until `db.hello().isWritablePrimary` is true. Use the following from the repository root.

```powershell
$env:TIMEBANK_TEST_MONGO_URI = 'mongodb://127.0.0.1:27018/?replicaSet=timebankTest'
& .\.venv\Scripts\python.exe -B -m unittest discover -s tests -v
```

Test setup enforces loopback and a random `timebank_test_` namespace, initializes its supporting indexes and disposes of its own data. Without the test URI most tests skip. The audit passed all 77 on MongoDB 8.0.18. For manual browser checks, use a synthetic account pair and cover create, select/sort/filter, accept, complete, cancel/expire, overdue incomplete, credit history, logout/reload and device isolation. [Test setup and matrix](SECURITY_PERFORMANCE_AND_TESTING.md#4-automated-verification-and-test-inventory)

## 6. Troubleshooting and recovery

| Symptom | Safe diagnostic |
| --- | --- |
| Missing Python or module | Verify interpreter version/path and pinned packages. A moved Windows venv may need a fresh location-specific rebuild |
| MongoDB config, DNS, auth or server selection error | Identify inherited variable names without values. Confirm destination, connection string encoding, IP allowlist, role and deployment availability. Use `test_db.py` only after verifying scope |
| Transactions unavailable | Check topology supports transactions and local fixture has become a primary. Standalone MongoDB is unsuitable |
| Port conflict | Check which service owns the local port. Stop only your own previously started Flask process or select controlled manual test settings |
| Sign-in fails or times out | Confirm session index setup, cookie Secure matches scheme, auth collection write privileges and account existence. Read sanitized diagnostics. Refresh stale forms after reauthentication |
| Browse empty | Check current viewer is not the creator, task is future and unassigned, and active filters. Use isolated data for experiments |
| Browse HTTP 503 or slow route | Correlate X-Request-ID to endpoint/exception class, optionally use Server-Timing, inspect count/sort plans and connection behavior. The earlier intermittent 503 cause remains unverified |
| Balance refund delayed | Check worker is active on the same deployment and DB. Distinguish live overdue from accepted overdue, and look for failed refunds or backlog progression |
| Keyword counters invalid or projection missing | Inspect both source and derived views under authorized scope. Plan an offline initialization/recount with writers stopped and approved backup policy |
| Wrong DB selected | Stop the processes promptly, confirm environment precedence and use a scoped role. Do not run cleanup commands on an uncertain target |
| App or worker won't stop | Use Ctrl+C and wait for owned process cleanup. Check PIDs/terminals started by that launcher before escalating process management |
| Missing or incompatible index | Compare actual scoped index definitions to the inventory. Keep initializer guarded and never drop a production index simply to make a dev test pass |

## 7. Resume safely

- Changes to refunds or payouts start at `TaskModel` and ledger keys. Verify all effects in the same transaction and add tests for losing races and rollback.
- Changes to filters or schema start with query parameters, BSON types, legacy compatibility, index plans and the paired templates.
- Changes to authentication start at `security.py`, auth routes, private cache policy and session tests. Introduce new resources with scope checks, safe errors and deliberate CSRF policy.
- Plan deployment separately from the local launcher. Resolve historical credential rotation, uniqueness and identity enrollment, and characterize live latency before treating this as production-ready. [Audit and priorities](PROJECT_AUDIT_AND_ROADMAP.md) · [File and route index](CODEBASE_REFERENCE.md)
