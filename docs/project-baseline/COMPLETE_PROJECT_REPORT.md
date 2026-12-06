# Timebank technical baseline

**Source verification** · 2026-12-06 · `development` · `7b028f7efac243346172c2deeb6cfaec5871db1f`

This report describes the application checked out at the source commit above. The `main` release commit `1080e3c` has the same Git tree. The checkout was found under `C:\Utility\Projects\timebank-dev`. Its pre-existing VS Code settings edit is outside the application baseline. [Documentation index](INDEX.md)

## 1. Product and objectives

Timebank gives coworkers a shared place to ask for help, find work that matches their skills, and recognize completed contributions. Conventional task lists can record assignments and status. Timebank also reserves and settles a credit reward and keeps a history of the resulting balance changes. A new account receives 10 credits. Posting locks in the offered reward by deducting it from the creator's available balance. An eligible coworker claims the work, and the creator settles it after delivery. Credits are integer units of exchange. The estimated duration in minutes is a separate discovery field, and there is no automatic minutes-to-credits conversion.

This solves discovery, basic accountability, and visibility into recorded credit movements. It gives helpers and creators a shared task state and a record of who claimed it. The application has no messaging, evidence or delivery workflow, dispute adjudication, or tools that prove equal participation. Open registration supports a shared board in a trusted development setting. Institution membership, organizational isolation, moderation and production operations would need separate design.

| Objective | Implementation and boundary |
| --- | --- |
| Authenticate and protect user records | bcrypt passwords, signed browser cookies, hashed server-side session records, owner-scoped reads and writes, CSRF on mutations |
| Offer and discover work | Title, description, reward, duration, timezone-aware deadline and up to five keywords. Indexed Live Browse and private Created/Accepted histories |
| Preserve consistent credits | Conditional debit, compare-and-set task transitions, deterministic ledger events and majority-acknowledged transactions |
| Recover overdue work | Independent expiry worker processes live items. Creators resolve overdue accepted items explicitly |
| Keep UI usable and bounded | Shared Jinja layout, responsive Bootstrap/CSS, lazy description modal, numbered paging and older cursor links |
| Make maintenance possible | Separate development DB selection, offline projection repair, optional timings and tests with disposable MongoDB |

## 2. Architecture and component boundaries

The system is a **layered modular monolith**. Flask is the server-rendered application and the worker imports the same models within a separate Python process. Routes coordinate requests, templates display data, and model functions own business transactions. These roles resemble MVC, without a formal MVC abstraction or components deployed as independent services.

```mermaid
flowchart LR
    Browser["Browser: Jinja HTML, CSS, JavaScript"] -->|HTTP, forms, JSON queries| Flask["Flask app and blueprints"]
    Flask --> Security["CSRF and current account"]
    Flask --> Routes["Auth, tasks, history and discovery"]
    Routes --> Views["Jinja templates and shared macros"]
    Views --> Browser
    Routes --> Models["User, task, ledger and discovery logic"]
    Security --> DAL["PyMongo connection and transaction wrapper"]
    Models --> DAL
    DAL --> Store[("MongoDB replica set")]
    Launcher["Development launcher"] --> Flask
    Launcher --> Worker["Independent expiry worker"]
    Worker --> Models
```

| Component | Inputs and outputs | Responsiblity and trade-off |
| --- | --- | --- |
| Application factory and hooks | Environment, Flask requests and responses | Wires blueprints, Jinja helpers, polite error pages, no-store policy, request instrumentation and maintenance CLI commands. |
| Account and security layer | Form fields, signed cookie, DB session record | Binds the account to the request after expiry and account checks. Revocation adds a durable record and an indexed read path. |
| Task/application layer | Authenticated identity, fixed sort/filter values, form strings | Parses browser times and inputs, calls model operations and returns HTML, JSON, or a flash and redirect. |
| Business logic | Validated account/task IDs, operation and transaction session | Selects legal transitions, conditional balance and state changes, ledger event, and cache/counter writes. |
| Query and presentation | User scope, filter state, projected rows | Numbered controls and exact count are predictable for users. Count plus fetch adds work and does not promise stable snapshots. |
| Worker and launcher | CLI flags, deadline clock, child exit signals | Poll separately from HTTP serving. Unified launcher is for development and does not supervise an unattended service. |

```mermaid
flowchart TD
    A["app.py"] --> B["routes.auth_routes"]
    A --> C["routes.task_routes"]
    A --> S["security.py"]
    B --> U["models.user_model"]
    C --> P["pagination.py"]
    C --> T["models.task_model"]
    T --> K["models.task_discovery"]
    T --> L["models.credit_model"]
    U --> L
    W["expiry_worker.py"] --> T
    K --> D["database.py"]
    T --> D
    L --> D
    U --> D
    S --> D
    D --> E["config.py"]
```

[Factory and blueprints](../../app.py#L18) · [Request authorization](../../security.py#L55) · [Codebase reference](CODEBASE_REFERENCE.md)

## 3. Technology choices

| Technology | Purpose and location | Suitability and limitation |
| --- | --- | --- |
| Python 3.12 and Flask 3.1.3 | Routes, CLI, worker, test client | Small application and shared Python logic. The bundled Flask server is a local development server. |
| Jinja 3.1.6 and MarkupSafe 3.0.3 | Server-rendered views and escaping | Shared layouts/forms and same-origin requests keep the frontend small. Full list navigation re-renders the page. |
| BSON, MongoDB and PyMongo 4.16.0 | Documents, indexed lookups and replica-set transactions | Task shapes and projections fit document storage. Relationships and data invariants still require application enforcement and suitable indexes. |
| bcrypt 5.0.0 | User password hash and check | Adaptive password hashing with generated salt. Cost matters for login capacity and inputs are limited to 72 UTF-8 bytes. |
| python-dotenv 1.2.4 | Local environment configuration | Makes development setup repeatable. Runtime environment overrides local settings, so destination verification matters. |
| Werkzeug, Click, itsdangerous, Blinker, colorama, dnspython | Flask serving/utilities/CLI/cookie signing/signals, Windows CLI support and MongoDB SRV resolution | Direct framework or driver dependencies pinned alongside the application packages. They are not application modules. |
| HTML, CSS, Bootstrap 5.3.3 and JavaScript | Forms, layout, dropdowns, modal, toasts and session UX | Server-rendered pages and a few targeted same-origin fetches fit the interaction needs. Bootstrap loads from a CDN and some interactions depend on JS. |
| Manrope, DM Sans and local SVG | Typography and branding in `static` | Local WOFF2 avoids a font CDN dependency. Preserve the two OFL files if redistributing the fonts. |
| unittest, Git and GitHub | Regression suite and release history | The integration tests use real transaction-capable MongoDB. Browser and performance checks are separate evidence, with no committed automation for those workflows. |

The suitability judgments are architectural reasoning. The code establishes use and boundaries. [Package pins](../../requirements.txt) · [Base layout](../../templates/base.html) · [Flask development server](https://flask.palletsprojects.com/en/stable/quickstart/)

## 4. Data and integrity

| Collection | Source of truth and key relation |
| --- | --- |
| `users` | Account identity, password hash and current available balance. Tasks reference users by creator/acceptor. |
| `tasks` | Authoritative lifecycle and eligibility. BSON ObjectId identifies task and canonical owner references. |
| `credit_transactions` | Recorded balance movements. Per-user index supports private newest-first history. |
| `live_tasks_cache` | Derived live projection keyed by the same task ID. Read by Browse and by the expiry candidate query. |
| `keywords` | Normalized catalogue, historical use count and derived stored-live count. Task documents store normalized keyword keys. |
| `auth_sessions` | Revocable hashed session IDs tied to accounts. Expiry checked during authorization, and TTL handles cleanup. |

Registration creates a user and registration event atomically. Posting matches a sufficient balance and commits the debit, task, cache row, keyword increments and reservation event together. Acceptance changes only task ownership/state and discovery data. A terminal settlement credits exactly one recipient and inserts exactly one event for the task. The settlement event ID spans all terminal settlement types. Competing operations also require the authoritative state at their conditional update. An error during the group rolls back its writes.

The MongoDB client is reused within each process. Per-operation sessions use `with_transaction` with majority write concern. The callback may be retried by PyMongo. That guarantee covers committed database effects, with a stable task/event ID inside one call. Two independent posting requests can still create separate tasks. Numbered views read count and rows separately and can shift when work is posted, accepted, or expired. [Connection and transaction wrapper](../../database.py#L8) · [Posting transaction](../../models/task_model.py#L49) · [Ledger IDs](../../models/credit_model.py#L6) · [Data dictionaries and detailed workflows](DATABASE_AND_WORKFLOWS.md) · [PyMongo transactions](https://www.mongodb.com/docs/languages/python/pymongo-driver/current/crud/transactions/)

## 5. How a user moves through the system

1. **Register or sign in.** The account is validated and the server starts a 12-hour authentication record. Registration awards ten credits and signing in leaves balances unchanged. The dashboard shows available credits and entry points.
2. **Post a task.** The browser prepares the timezone offset and sends the reward, integer duration and optional keyword selection. The model checks a future deadline and reserves the credits. A success flash takes the user back to the dashboard.
3. **Browse and claim.** The cache query excludes the viewer's tasks and past deadlines, supports two tag match modes and multiple sorts, and returns bounded result pages. The description dialog queries the authoritative task only when opened. Acceptance again validates the live state, deadline, owner and absence of an acceptor.
4. **Resolve.** The creator may complete an accepted task, including overdue accepted work. Before acceptance the creator can cancel a live item. Past-deadline cancellation of a still-live task applies expiry policy. After the deadline an accepted task can be marked incomplete by the creator, refunding the creator. Helpers see history without creator-only controls.
5. **Review and log out.** The ledger displays earned, spent and refunded events with the balance after each event. Logout removes the current server record. Browser Back/Forward restores revalidate and a same-origin channel prompts other tabs to reload. Separate device sessions remain independent.

The worker independently scans at most 50 overdue cache candidates per default batch, applies source-record checks and settles each candidate in its own transaction. The first pass runs immediately and default subsequent intervals are 60 seconds. While the worker is offline, Browse and acceptance still enforce deadlines. The refund awaits processing or an eligible creator action. Accepted overdue work has no automatic refund. [Route and view map](CODEBASE_REFERENCE.md) · [State machine and examples](DATABASE_AND_WORKFLOWS.md)

## 6. Frontend and operational model

All views extend the common layout. The core macros encapsulate CSRF forms, keyword choices, pagination and description dialogs. Default Bootstrap behavior is customized by the Timebank CSS. The UI includes keyboard focus, a skip link, accessible labels, narrow-screen navigation, a mobile ledger layout and reduced-motion rules. Implementation and historical accessibility checks provide evidence for specific behaviors without establishing conformance across browsers and assistive technology.

Operation is a Windows-oriented development setup. The launcher loads settings, restricts the DB name, disables Flask reloading, supervises its two child processes and leaves initialization separate. A connection probe and three CLI commands support database setup and offline cache repair. The relocated checkout's existing Python wrapper references the former path. See the handover for a fresh environment and safe operator commands. [Stylesheet](../../static/app.css) · [Launcher](../../run_timebank.py) · [Developer handover](DEVELOPER_HANDOVER.md)

## 7. Security, performance and tests

**Verified in source code.** Password hashing, CSRF, revocation, owner-scoped queries, signed cookies and HTTP cache controls are in the repository. Browser controls give immediate feedback and the server repeats the checks. Bounded results, batch author/tag resolution, lazy descriptions and a dedicated live projection avoid repeated or unnecessarily large fetches. Filtering and exact counts can still scan data, and the default history indexes primarily serve the newest sort. No unique email index is declared in the schema setup. An application-level duplicate lookup can race, and identity enrollment remains open.

**Previously documented result.** A 5,000-task local fixture measured My Tasks median Flask time at 195.55 ms before and 17.77 ms after category-specific indexed paging. Browse server median rose from 5.09 to 29.92 ms with exact counts while median Chrome load fell from about 103 to 74 ms. The fixture used a loopback MongoDB 8.0.18 replica set and locally served pinned Bootstrap. Production capacity and the reported intermittent Atlas-related experience remain unverified. The prior release verified Chrome mobile and desktop pagination and logout, and Windows Ctrl+C and occupied-port cleanup.

**Automated verification for this baseline.** See the current run and per-case inventory in the security and testing volume. The test environment is distinct from Atlas. [Test evidence, benchmarks and threat model](SECURITY_PERFORMANCE_AND_TESTING.md) · [Historical notes](../../AGENT_CHANGELOG.md)

## 8. Development history

| Phase | Evidence and rationale | Outcome or residual boundary |
| --- | --- | --- |
| Initial site and config | Initial March 2026 history and URI removal commit `609df76`. Earlier engineering phases are summarized retrospectively in the changelog. | Current config is environment-based. Confirm rotation of the historical credential separately. |
| Secure credit foundation | `d67f0f3` and retrospective 18- and 35-test results cover conditional debits, settlement, cancellation, deadline handling and worker. | Side effects stay within one transaction per task operation. |
| Ledger, authorization, HEAD handling | December 4 changelog documents creator-only settlement, incomplete work, owner history, POST and CSRF. Suite rose to 51 and then 52. | History begins when recording began. Earlier balance changes remain outside the ledger. |
| Development isolation, live projection, keywords | December 4 entries describe guarded development initialization, parallel read path and 63 tests. | Cache and counts require explicit downtime for reconciliation. |
| Integer duration and live counts | December 5 phase added numeric sorting and counter rollback checks. Reported 69 tests and conservative conversion of explicit-unit legacy values. | Ambiguous legacy values were preserved in the earlier operation. Current Atlas data was not reread for this audit. |
| Design and performance | December 5 phases document shared layout, modal, accessibility, lazy descriptions, history indexes, session revocation and bounded pagination. Reported 70 then 77 tests. | Numbered pages trade exact counts for extra queries. The intermittent Browse 503 root cause was not established. |
| Release | December 6 changelog, feature commit `4101997`, development merge `7b028f7`, and main release `1080e3c`. | Windows launcher and 10/20/All made the final development experience reproducible. Current baseline leaves source unchanged. |

The changelog records intermediate implementations that predate the consolidated feature commit. Test counts and benchmarks apply to their own runs. [Change history](../../AGENT_CHANGELOG.md) · [Decisions and forensic limitations](PROJECT_AUDIT_AND_ROADMAP.md)

## 9. Maturity and next decisions

This is a functioning single-board development release with substantial transactional coverage and a documented local launch procedure. Before treating it as a workplace production service, close identity and deployment gaps, confirm historical credential rotation, plan operations and data recovery, and choose the institution isolation policy. Changes to credit, lifecycle and cache paths should start with the workflow and test inventories. Changes to presentation should start with the template and JavaScript maps. [Prioritized engineering audit](PROJECT_AUDIT_AND_ROADMAP.md) · [Codebase reference](CODEBASE_REFERENCE.md) · [Viva and interview material](VIVA_AND_INTERVIEW_GUIDE.md)
