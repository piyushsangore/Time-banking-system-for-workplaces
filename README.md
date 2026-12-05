# Timebank — Workplace Time Banking System

Timebank is a workplace web application for exchanging help using credits. Its goal is to make it easy for coworkers to request help, find work that matches their skills, and track the credits they earn and spend. Employees can post and accept tasks, and helpers earn the offered reward when the creator confirms completion. Timebank preserves task history and records credit movements in a transactional ledger.

This development release supports a shared workplace task board and open account registration. Employee verification, organization-level isolation, administration and production deployment are future work.

## Contents

- [Features](#features)
- [Technology and architecture](#technology-and-architecture)
- [Quick start on Windows](#quick-start-on-windows)
- [Using Timebank](#using-timebank)
- [Task and credit lifecycle](#task-and-credit-lifecycle)
- [Database design](#database-design)
- [Security and performance](#security-and-performance)
- [Testing](#testing)
- [Troubleshooting](#troubleshooting)
- [Development and release practices](#development-and-release-practices)

## Features

| Area | Capabilities |
| --- | --- |
| Accounts | Registration, sign-in, session-based authentication and logout |
| Dashboard | Available balance, task actions and credit history |
| Task creation | Title, description, positive credit reward, duration in whole minutes, deadline and up to five optional keywords |
| Browse | Eligible live tasks, popularity-ranked searchable keyword filters, Match all/any, sorting, numbered pagination and on-demand description dialogs |
| My Tasks | Separate Created and Accepted views, status and historical keyword filters, sorting and pagination |
| Task lifecycle | Acceptance, completion, cancellation, expiry and overdue incomplete-task refunds |
| Credit history | Earned, spent and refunded entries, running balance after each movement, pagination |
| User experience | Responsive monochromatic interface, local Manrope and DM Sans fonts, toast notifications, Timebank branding and a public Guide |
| Reliability | Atomic credit settlement, transactional live-task cache, independent expiry worker and server-side session revocation |

Browse Tasks, My Tasks and Credit History default to 10 records per page. Select 20 or All to show more. All displays up to 50 and shows a notice if there are more matches. Numbered navigation covers the first 5,000 matches. Concurrent changes can shift numbered pages. Existing Browse and Credit History cursor links work with supported page sizes.

## Technology and architecture

| Layer | Technology |
| --- | --- |
| Frontend | HTML, CSS, Bootstrap, JavaScript, Jinja templates |
| Backend | Python 3.12, Flask |
| Database | MongoDB Atlas or a compatible MongoDB replica set, PyMongo |
| Background processing | Independent Python expiry worker |
| Version control | Git and GitHub |
| Testing | Python unittest, isolated MongoDB replica set, browser verification |

```mermaid
flowchart TD
    U[Browser] --> F[Flask application]
    F --> A[Authentication, session and CSRF checks]
    A --> R[User, task and credit routes]
    R --> M[Models and transaction layer]
    M --> D[(MongoDB replica set)]
    W[Independent expiry worker] --> M
```

Flask handles browser requests, validates the authenticated user and checks the requested operation. MongoDB transactions commit related task, cache, credit and ledger changes together or roll them back together. The expiry worker runs in a separate process and uses the same settlement rules.

## Quick start on Windows

### 1. Prerequisites

- Windows PowerShell and [Git for Windows](https://git-scm.com/download/win).
- [Python 3.12 for Windows](https://www.python.org/downloads/windows/) with the Python launcher, `venv` and pip.
- A MongoDB Atlas deployment or local replica set supporting multi-document transactions.
- A database user with the permissions necessary for the selected database and its indexes; network access to the deployment must be permitted.

Check your tools:

```powershell
git --version
py -3.12 --version
```

If the Python launcher is unavailable, use the full path to your official Python 3.12 executable instead.

### 2. Clone or open the repository

Clone the repository from GitHub.

```powershell
git clone https://github.com/piyushsangore/Time-banking-system-for-workplaces.git timebank-dev
Set-Location timebank-dev
```

For an existing clone, open its root directory. The root for this release includes `app.py`, `expiry_worker.py`, `run_timebank.py` and `requirements.txt`. Pre-merge reviewers should use the `feature/task-discovery` working tree. New clones follow the repository's published default branch.

### 3. Create the virtual environment and install dependencies

```powershell
py -3.12 -m venv .venv
& .\.venv\Scripts\python.exe -m pip install -r requirements.txt
& .\.venv\Scripts\python.exe -m pip check
```

If `.venv` already works, reuse it rather than recreating it. The commands in this guide call its Python directly, so PowerShell activation is not required.

### 4. Configure MongoDB and environment variables

In MongoDB Atlas, create or select a deployment that supports transactions. In **Database & Network Access**, add your current IP address to the project's access list and create a dedicated database user. Give the user `readWrite` on `timebank_db` through **Specific Privileges** if available. This permits the app's data operations and index initialization in that database. From the deployment's **Connect** menu, choose **Drivers** and copy the Python connection string. [Atlas connection guide](https://www.mongodb.com/docs/atlas/connect-to-database-deployment/) · [Atlas database user privileges](https://www.mongodb.com/docs/atlas/security-add-mongodb-users/)

Copy the example only if `.env` does not exist:

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
notepad .env
```

Configure the actual variables in `.env` (the values below are placeholders, not usable credentials):

```dotenv
MONGO_URI=mongodb+srv://<database-user>:<encoded-password>@<cluster-host>/?retryWrites=true&w=majority
MONGO_DB_NAME=timebank_db
SECRET_KEY=<strong-random-secret>
SESSION_COOKIE_SECURE=0
FLASK_DEBUG=0
TIMEBANK_TIMING=0
```

Generate a random Flask secret locally:

```powershell
& .\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_hex(32))"
```

Use the generated value for `SECRET_KEY` and keep it private and stable across restarts. Changing it invalidates existing signed cookies. Encode special characters in the username and password when placing them in the URI. Use `SESSION_COOKIE_SECURE=0` for local HTTP and `1` on HTTPS. `FLASK_DEBUG=1` enables debugging if you start Flask manually. `TIMEBANK_TIMING=1` enables request timing and request IDs for troubleshooting.

Use `timebank_db` for development. Preserve the original `timebank` database. Process environment variables take precedence over `.env`. This check lists overrides by name without printing their values.

```powershell
'MONGO_DB_NAME', 'MONGO_URI', 'SECRET_KEY' | ForEach-Object {
    if (Test-Path "Env:$_") { "Inherited setting: $_" }
}
```

Clear or correct unexpected overrides in each startup terminal. Keep `.env`, credential-bearing URIs, session tokens and private recovery files out of Git.

### 5. Initialize the database (first setup or required upgrade)

Stop every Flask and expiry-worker instance connected to `timebank_db` before offline initialization. From the repository root, run the following commands one at a time and check each result before proceeding.

```powershell
$env:MONGO_DB_NAME = 'timebank_db'
& .\.venv\Scripts\python.exe test_db.py
& .\.venv\Scripts\python.exe -m flask --app app init-credit-history
& .\.venv\Scripts\python.exe -m flask --app app init-task-discovery --offline
& .\.venv\Scripts\python.exe -m flask --app app init-performance
```

| Command | Purpose |
| --- | --- |
| `test_db.py` | Checks the MongoDB connection and transaction-capable topology and lists collection names. A new database may be empty. |
| `init-credit-history` | Creates the index used to read each user's credit ledger in date order. |
| `init-task-discovery --offline` | Creates discovery indexes, seeds keywords, refreshes the live-task cache and reconciles live keyword counts. |
| `init-performance` | Creates the session TTL index and the creator and acceptor history indexes. |

Check the output of every command and stop if one fails. Do not continue with a partially initialized database. The offline discovery command must not run concurrently with task writers. For older deployments, inspect migration requirements (including legacy duration formats) before attempting reconciliation. Do not reset or copy existing balances merely to initialize the database.

The initialization commands do not need to be rerun for every normal application launch. Reconciliation is an explicit maintenance operation.

### 6. Start Timebank

Start the development app and worker together from the repository root.

```powershell
& .\.venv\Scripts\python.exe run_timebank.py
```

The launcher uses the same virtual-environment Python and database configuration for both processes. It defaults to `timebank_db`, refuses a conflicting database setting and disables Flask's debug reloader. Both processes write output to the launch terminal. If either exits, the launcher stops its sibling. Database initialization is a separate one-time step.

Open [http://127.0.0.1:5000](http://127.0.0.1:5000) in your browser.

**Manual alternative** (two PowerShell windows, both opened in the repository root):

Window 1:

```powershell
$env:MONGO_DB_NAME = 'timebank_db'
$env:FLASK_DEBUG = '0'
& .\.venv\Scripts\python.exe app.py
```

Window 2:

```powershell
$env:MONGO_DB_NAME = 'timebank_db'
& .\.venv\Scripts\python.exe expiry_worker.py --interval 60
```

To stop, press **Ctrl+C** once in the launcher terminal and wait for the prompt to return. For manual startup, press **Ctrl+C** in each terminal. Wait for both processes to exit before offline maintenance. Use Flask's development server locally.

## Using Timebank

1. Register a test account. Under current rules, new accounts receive 10 credits, with an initial ledger entry.
2. Sign in and open the Dashboard to see your available balance.
3. Post a task: enter a title, description, reward, duration in minutes, future deadline and optionally up to five keywords. The reward is reserved immediately.
4. From another account, open Browse Tasks. Use filters and sorting to locate the task, read the full description and accept it.
5. Open My Tasks. Created Tasks is the default view; Accepted Tasks shows work you have taken on.
6. As the creator, confirm completion when the work is delivered. The helper receives the reserved reward.
7. Open Credit History to inspect recorded credit movements. The public Guide explains the same workflows in user-friendly language.
8. Log out. Protected pages and revoked sessions require authentication again.

Browse excludes your own tasks, already assigned work and tasks past their deadlines. Credits, deadline, posting date and duration can be sorted in either direction. Keywords support Match all and Match any, and a new keyword is created only when its associated task is successfully posted.

## Task and credit lifecycle

| State or transition | Credit behavior |
| --- | --- |
| Post → Live | Reserve the offered credits from the creator |
| Live → Accepted | No credit movement; remove the task from Browse |
| Accepted → Completed | Pay the helper exactly once |
| Live → Cancelled | Refund the creator exactly once |
| Live → Expired | Refund the creator exactly once when processed by the worker |
| Accepted → Overdue | Derived from the deadline; no automatic refund or payment |
| Overdue accepted → Incomplete | Creator may mark incomplete; refund the creator, do not pay the helper |

An overdue accepted task can still be marked completed if the creator confirms delivery. Terminal tasks remain in history; cancellation is not a destructive deletion.

**Example:** Two users start with 10 credits. The creator posts a 4-credit task and has 6 available. The helper accepts without a balance change. Completion pays the helper 4, leaving balances of 6 and 14. If instead the creator marks overdue accepted work incomplete, the creator returns to 10 and the helper stays at 10.

### Expiration while offline

The worker checks overdue live tasks immediately on startup, then at the configured interval (60 seconds by default), in bounded batches (up to 50 tasks per pass). If Flask is stopped but the worker is running, refunds can continue. If both are offline, no automatic refund occurs until the worker restarts. Browse still excludes tasks whose deadlines have passed. A keyword's stored live count may temporarily include overdue tasks awaiting settlement; do not interpret it as a guarantee of currently available work.

## Database design

| Collection or data | Responsibility |
| --- | --- |
| `users` | Account identity, password hashes and available credit balance |
| `tasks` | Authoritative task records and lifecycle history |
| `credit_transactions` | Append-only application ledger, signed credit amounts and balance after each movement |
| `live_tasks_cache` | Indexed projection of live task data used for Browse and expiry candidates |
| `keywords` | Normalized keyword catalogue, historical posting popularity and stored live-task counts |
| `auth_sessions` | Hashed session identifiers, user references and expiration timestamps. The TTL index cleans up expired records. |

The task collection remains authoritative for eligibility and settlement. Cache changes, applicable keyword updates, credit movements and ledger insertion are coordinated with source changes in transactions. The cache may be repaired through the guarded offline initializer. TTL cleanup is appropriate for expired sessions, not for task settlement, because expiring a task requires a coordinated refund and ledger entry.

The credit ledger uses deterministic event identities to prevent duplicate reservations or settlements. Transactions are linked to users and tasks through identifiers rather than ever-growing embedded transaction arrays. User history is retrieved using indexes and only the authenticated user's records are exposed. The ledger records verified movements from its introduction; it is not a reconstructed lifetime history for legacy accounts.

## Security and performance

- Passwords are hashed with bcrypt. Protected routes validate the current session and enforce task ownership, task state and ledger privacy.
- POST-only state-changing browser actions and CSRF validation.
- Atomic balance checks, task transitions, refunds and payouts.
- Sessions expire after 12 hours. Flask uses signed cookies with HttpOnly and SameSite=Lax. Logout revokes the current session in MongoDB and clears its authentication state in the cookie. Other independently signed-in devices keep their sessions.
- Private responses use `no-store`, and browser-restored pages revalidate. Static CSS, scripts, fonts and logos remain cacheable.
- Indexed task and ledger queries, bounded pagination, creator/acceptor-specific history queries, and on-demand descriptions reduce initial page payload.
- The independent expiry worker avoids making routine page reads responsible for financial settlement.

### Known limitations

- The reported intermittent Browse HTTP 503 has not been conclusively diagnosed. Simulated failures now provide a retry message and a request ID/exception category in diagnostic logs.
- Local benchmarks do not establish Atlas or live CDN latency. Some server-side routes became slower even when browser loading improved.
- Prior Chrome checks covered keyboard use and selected automated accessibility checks. Other browsers, physical devices and screen readers remain unverified.
- The application is not yet a multi-tenant or production-hardened service. Employee verification, tenant isolation, administration, deployment supervision, HTTPS, backups, monitoring and abuse prevention require further work.
- Any historical credential exposed in Git history must be rotated or revoked if still active; moving it to `.env` does not remove the exposure.

## Testing

Use a disposable loopback replica set for integration tests. Install [MongoDB Community Server](https://www.mongodb.com/docs/manual/tutorial/install-mongodb-on-windows/) and [mongosh](https://www.mongodb.com/docs/mongodb-shell/install/), and make `mongod` and `mongosh` available from PowerShell. Create a fresh data directory and start MongoDB in one terminal.

```powershell
$testData = Join-Path ([IO.Path]::GetTempPath()) ("timebank-mongo-" + [guid]::NewGuid())
New-Item -ItemType Directory -Path $testData
mongod --dbpath $testData --bind_ip 127.0.0.1 --port 27018 --replSet timebankTest
```

Open another PowerShell terminal and connect with `mongosh "mongodb://127.0.0.1:27018/?directConnection=true"`. In mongosh, initialize the replica set and check that it becomes primary.

```javascript
rs.initiate({ _id: 'timebankTest', members: [{ _id: 0, host: '127.0.0.1:27018' }] })
db.hello().isWritablePrimary
```

When the check returns `true`, exit mongosh. From the repository root in PowerShell, run the suite.

```powershell
$env:TIMEBANK_TEST_MONGO_URI = 'mongodb://127.0.0.1:27018/?replicaSet=timebankTest'
& .\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

The integration suite requires a loopback URI and creates and drops its own randomly named test database. If the variable is unset, MongoDB integration tests are skipped. Stop the local test server with **Ctrl+C** in its terminal once testing is complete.

Manual smoke test with two disposable accounts: register, post a future task, browse, filter, sort, open its description, accept, complete and check both balances. Repeat for cancellation, expiry and overdue incomplete refunds. Verify all three pagination selectors and the 50-record cap, then log out and test Back, refresh, direct protected URLs and a second tab. Verify the launcher starts both processes and stops them without leaving an orphan worker.

## Troubleshooting

| Symptom | What to check |
| --- | --- |
| `py` is not recognized | Install official Python 3.12 with the Windows launcher, or use its full executable path. |
| Virtual environment is broken | Check which Python created it; recreate using official Python 3.12 if necessary. |
| Missing Python package | Run the requirements installation using `.venv` Python. |
| MongoDB authentication or connection error | Verify URI, password encoding, database privileges, IP access list, network and deployment health. Do not print secrets. |
| Transactions fail on a local database | Confirm it is a healthy replica set, not a standalone server. |
| Browse shows no tasks | Post a valid future task from a different account; check filters, deadline and cache initialization. |
| Browse returns 503 | Retry, record the request ID, and review server logs for the actual exception. |
| Refund appears delayed | Confirm the independent worker is running and connected to the same database; inspect its output. |
| Login is rejected after an upgrade | Initialize required session indexes and sign in again. |
| Port 5000 already in use | Stop the previous local Flask instance, then rerun the launcher. |
| Launcher refuses the database name | Correct the active `MONGO_DB_NAME` override or local `.env` to `timebank_db`. |
| Index initialization fails | Stop writers, confirm the intended database and permissions, and resolve the reported error before continuing. |

## Development and release practices

Read `AGENTS.md` and `AGENT_CHANGELOG.md` before modifying the project. Keep changes focused, reuse the existing transaction and security mechanisms, and document technical decisions and actual test results. Use an approved feature branch and protect `main`. Never publish `.env`, virtual environments, private test fixtures or credentials. Review staged changes before committing; do not rewrite shared Git history without explicit agreement.

Before merging, verify the final README against the actual configuration and commands, run the regression suite against isolated MongoDB, check the launcher on Windows and review the staged diff. Use pull requests for integration where available.

Timebank uses Flask, PyMongo, Bootstrap 5.3.3, Manrope and DM Sans. The locally hosted fonts include their [Manrope](static/fonts/manrope-OFL.txt) and [DM Sans](static/fonts/dm-sans-OFL.txt) SIL Open Font License notices. The repository currently has no project-wide license file.
