# Codebase reference

**Verified in source code** · 2026-12-06 · `development` · `7b028f7efac243346172c2deeb6cfaec5871db1f`

Line links refer to this source tree. The 50-path inventory counts tracked files including docs, settings, source, tests, assets and licenses. Generated files, virtual environments, local configuration, private recovery files and empty local directories are excluded. [Baseline index](INDEX.md)

## 1. Project tree and file responsibilities

The compact tree uses relative paths for nested files.

```text
timebank-dev/
├── .env.example
├── .gitignore
├── .vscode/settings.json
├── AGENTS.md
├── AGENT_CHANGELOG.md
├── README.md
├── app.py
├── config.py
├── database.py
├── diagnostics.py
├── expiry_worker.py
├── models/credit_model.py
├── models/task_discovery.py
├── models/task_model.py
├── models/user_model.py
├── pagination.py
├── requirements.txt
├── routes/auth_routes.py
├── routes/task_routes.py
├── run_timebank.py
├── security.py
├── static/app.css
├── static/fonts/dm-sans-OFL.txt
├── static/fonts/dm-sans-latin.woff2
├── static/fonts/manrope-OFL.txt
├── static/fonts/manrope-latin.woff2
├── static/notifications.js
├── static/post_task.js
├── static/private_page.js
├── static/task_deadlines.js
├── static/task_description.js
├── static/task_keywords.js
├── static/timebank.svg
├── templates/_actions.html
├── templates/_keyword_picker.html
├── templates/_pagination.html
├── templates/_task_deadline.html
├── templates/_task_description.html
├── templates/base.html
├── templates/browse_tasks.html
├── templates/credit_history.html
├── templates/dashboard.html
├── templates/error.html
├── templates/guide.html
├── templates/login.html
├── templates/my_tasks.html
├── templates/post_task.html
├── templates/register.html
├── test_db.py
└── tests/test_transactions.py
```

### Root

| File | Responsibility |
| --- | --- |
| [`.env.example`](../../.env.example) | Safe configuration template. Blank secret and URI and explicit development defaults. |
| [`.gitignore`](../../.gitignore) | Excludes local dotenv files, virtual environments, caches, IDE output and logs. The already-tracked VS Code settings file is an exception in practice. |
| [`AGENTS.md`](../../AGENTS.md) | Historical repository development guidance, read for context. Current user instructions supersede its prior workflow requirements for this audit. |
| [`AGENT_CHANGELOG.md`](../../AGENT_CHANGELOG.md) | Prior phase evidence, decisions, limitations and measured verification. |
| [`README.md`](../../README.md) | Public project introduction, Windows runbook, test setup and licensing notes. |
| [`app.py`](../../app.py) | Flask factory, request hooks, public routes, error page and three database commands. |
| [`config.py`](../../config.py) | Environment loading and default settings. |
| [`database.py`](../../database.py) | Process-local PyMongo client and collection handles. Shared majority-acknowledged transaction boundary. |
| [`diagnostics.py`](../../diagnostics.py) | Privacy-conscious database failure logging with request correlation. |
| [`expiry_worker.py`](../../expiry_worker.py) | Independent command-line expiry loop and one-pass mode. |
| [`pagination.py`](../../pagination.py) | Shared bounded page/count logic and redirect-state handling. |
| [`requirements.txt`](../../requirements.txt) | Twelve exact dependency pins for Flask/PyMongo, bcrypt, dotenv and supporting packages. |
| [`run_timebank.py`](../../run_timebank.py) | Development launcher and controlled child process shutdown. |
| [`security.py`](../../security.py) | CSRF, revocable sessions, request account checks and access decorator. |
| [`test_db.py`](../../test_db.py) | Read-only connectivity/topology probe. This root script supplies no unittest cases. |

### .vscode

| File | Responsibility |
| --- | --- |
| [`.vscode/settings.json`](../../.vscode/settings.json) | Tracked editor preferences for Python. Existing local changes are outside this analysis. |

### models

| File | Responsibility |
| --- | --- |
| [`models/credit_model.py`](../../models/credit_model.py) | Deterministic ledger event construction and insertion. |
| [`models/task_discovery.py`](../../models/task_discovery.py) | Keyword normalization, counts, materialized live cache, keyset bounds and offline repair. |
| [`models/task_model.py`](../../models/task_model.py) | Task authority, reservation, lifecycle transitions, refund, payout and expiry batches. |
| [`models/user_model.py`](../../models/user_model.py) | Account document, bcrypt, user lookup and transactional signup bonus. |

### routes

| File | Responsibility |
| --- | --- |
| [`routes/auth_routes.py`](../../routes/auth_routes.py) | Register, login and logout form orchestration and status flashes. |
| [`routes/task_routes.py`](../../routes/task_routes.py) | Dashboard, posting, discovery and keyword APIs, history and lifecycle actions. |

### static

| File | Responsibility |
| --- | --- |
| [`static/app.css`](../../static/app.css) | Local fonts, design tokens, focus styling, layout and responsive components. |
| [`static/fonts/dm-sans-OFL.txt`](../../static/fonts/dm-sans-OFL.txt) | DM Sans SIL Open Font License notice. |
| [`static/fonts/dm-sans-latin.woff2`](../../static/fonts/dm-sans-latin.woff2) | Locally served DM Sans Latin glyph asset. |
| [`static/fonts/manrope-OFL.txt`](../../static/fonts/manrope-OFL.txt) | Manrope SIL Open Font License notice. |
| [`static/fonts/manrope-latin.woff2`](../../static/fonts/manrope-latin.woff2) | Locally served Manrope Latin glyph asset. |
| [`static/notifications.js`](../../static/notifications.js) | Bootstraps toasts and cleanup on pages with flash messages. |
| [`static/post_task.js`](../../static/post_task.js) | Client balance and local deadline checks for posting. |
| [`static/private_page.js`](../../static/private_page.js) | Browser history obscuring/reload and shared-tab logout. |
| [`static/task_deadlines.js`](../../static/task_deadlines.js) | Formats server-rendered timestamps in the viewer's local timezone. |
| [`static/task_description.js`](../../static/task_description.js) | Authorized lazy modal fetch and text rendering. |
| [`static/task_keywords.js`](../../static/task_keywords.js) | Dynamic shared keyword picker, selection, lookup and search. |
| [`static/timebank.svg`](../../static/timebank.svg) | Clock mark shared by header, toast and favicon route. |

### templates

| File | Responsibility |
| --- | --- |
| [`templates/_actions.html`](../../templates/_actions.html) | Shared POST action and CSRF input macros. |
| [`templates/_keyword_picker.html`](../../templates/_keyword_picker.html) | Shared dropdown/details picker, current hidden keyword values and catalogue endpoint. |
| [`templates/_pagination.html`](../../templates/_pagination.html) | Bounded numbered navigation, range and page-size controls. |
| [`templates/_task_deadline.html`](../../templates/_task_deadline.html) | ISO timestamp, UTC fallback or unavailable label. |
| [`templates/_task_description.html`](../../templates/_task_description.html) | Description trigger and shared accessible modal shell. |
| [`templates/base.html`](../../templates/base.html) | Common document, navigation, flash and page-specific script/overlay blocks. |
| [`templates/browse_tasks.html`](../../templates/browse_tasks.html) | Live results, keyword filters, sorting and accept actions. |
| [`templates/credit_history.html`](../../templates/credit_history.html) | Private ledger filters, running balances and navigation. |
| [`templates/dashboard.html`](../../templates/dashboard.html) | Current balance and links into main workflows. |
| [`templates/error.html`](../../templates/error.html) | Styled HTTP exception view. |
| [`templates/guide.html`](../../templates/guide.html) | Public how-to and frequently asked questions. |
| [`templates/login.html`](../../templates/login.html) | Sign-in form. |
| [`templates/my_tasks.html`](../../templates/my_tasks.html) | Owner-specific history tabs, statuses and lifecycle form controls. |
| [`templates/post_task.html`](../../templates/post_task.html) | Task entry form with estimated duration, deadline and keywords. |
| [`templates/register.html`](../../templates/register.html) | Signup form and password confirmation. |

### tests

| File | Responsibility |
| --- | --- |
| [`tests/test_transactions.py`](../../tests/test_transactions.py) | Configuration subprocess tests and real-database integration suite. |

## 2. HTTP and command surface

The Flask runtime registry returned **20 URL rules**. These are 19 application rules and Flask's one static rule. The two task aliases share endpoint functions. GET rules include automatic HEAD, and Flask adds OPTIONS. HEAD on login, registration and posting avoids executing writes. POST mutations require form CSRF even when the account guard will later reject the session. [App hooks](../../app.py#L30)

| URL rule | Declared methods | Endpoint | Access and result |
| --- | --- | --- | --- |
| `/static/<path:filename>` | GET | `static` | Flask static file, standard caching behavior |
| `/` | GET | `home` | Public redirect to login |
| `/guide` | GET | `guide` | Public HTML Guide, current session checked if present |
| `/favicon.ico` | GET | `favicon` | Public SVG through favicon alias |
| `/register` | GET, POST | `auth.register` | Public signup form or validation, transactional registration and session |
| `/login` | GET, POST | `auth.login` | Public sign-in form or credential verification |
| `/logout` | POST | `auth.logout` | Protected CSRF POST revokes session and renders logout after redirect |
| `/tasks/<task_id>/description` | GET | `tasks.task_description` | Protected JSON. Creator, acceptor or currently eligible live task |
| `/dashboard` | GET | `tasks.dashboard` | Protected dashboard and current balance |
| `/tasks/post` | GET, POST | `tasks.post_task` | Protected form and CSRF reservation workflow |
| `/post-task` | GET, POST | `tasks.post_task` | Protected form and CSRF reservation workflow |
| `/tasks/keywords` | GET | `tasks.keyword_options` | Protected read-only catalogue JSON, exact or paged search |
| `/tasks/browse` | GET | `tasks.browse_tasks` | Protected filtered live projection with legacy cursor support |
| `/browse-tasks` | GET | `tasks.browse_tasks` | Protected filtered live projection with legacy cursor support |
| `/accept-task/<task_id>` | POST | `tasks.accept_task` | Protected CSRF claim and return to Browse |
| `/complete-task/<task_id>` | POST | `tasks.complete_task` | Protected CSRF payout by creator |
| `/cancel-task/<task_id>` | POST | `tasks.cancel_task` | Protected CSRF live refund by creator |
| `/incomplete-task/<task_id>` | POST | `tasks.mark_incomplete` | Protected CSRF overdue accepted refund by creator |
| `/tasks/mine` | GET | `tasks.my_tasks` | Protected owner-scoped Created or Accepted view |
| `/credits/history` | GET | `tasks.credit_history` | Protected private ledger and legacy cursor |

Database CLI commands are `init-credit-history`, `init-task-discovery --offline`, and `init-performance`. HTTP errors route through the common HTML renderer; JSON-returning handlers explicitly produce JSON for their handled errors. [CLI and error handler](../../app.py#L53) · [Handover](DEVELOPER_HANDOVER.md)

## 3. Python function and class reference

Signatures are taken from the source. The inventory counts **86 Python functions/methods and 7 classes** across 15 non-suite Python files, including nested callbacks and the connection-probe script. The test suite is the sixteenth Python module and has its own 77-case inventory. Each row identifies the relevant input, output, dependency or failure semantics. [Test inventory](SECURITY_PERFORMANCE_AND_TESTING.md)

### app.py

121 lines. Imports and dependencies include `click`, `config`, `database`, `flask`, `logging`, `models.task_discovery`, `pymongo.errors`, `routes.auth_routes`, `routes.task_routes`, `secrets`, `security`, `time`, `werkzeug.exceptions`.

| Definition | Arguments | Behavior and result |
| --- | --- | --- |
| [`create_app`](../../app.py#L18) | None | Creates Flask from Config, installs hooks and Jinja helper, registers blueprints and CLI, returns WSGI app. Import constructs the module-level app. |
| [`create_app.secure_request`](../../app.py#L30) | None | Initializes request user context and private-response marker. Optionally creates timing ID/start timestamp. Calls global CSRF guard before handler. |
| [`create_app.response_headers`](../../app.py#L41) | `response` | Adds no-store to marked replies and request/timing headers when present. Logs elapsed time and endpoint with optional instrumentation. Returns the same response. |
| [`create_app.init_credit_history`](../../app.py#L54) | None | CLI creates the nonunique user/date/event-order index on ledger. Converts driver failures to Click errors by class name. |
| [`create_app.init_task_discovery`](../../app.py#L67) | `offline` | CLI confirms target is exactly timebank_db and requires offline flag. Creates discovery indexes/seed data and refreshes derived cache and counts. Returns counts via console. |
| [`create_app.init_performance`](../../app.py#L80) | None | CLI blocks target timebank and creates session TTL and two owner-history indexes. Raises sanitized ClickException on failures. |
| [`create_app.home`](../../app.py#L93) | None | Returns redirect to sign-in for the public root route. |
| [`create_app.guide`](../../app.py#L97) | None | Checks any current account for signed-in navigation, then renders Guide. Session database failure can surface as 503. |
| [`create_app.favicon`](../../app.py#L102) | None | Returns the local SVG through Flask static-file handling. |
| [`create_app.render_http_error`](../../app.py#L106) | `problem` | Preserves HTTPException status and response headers, replacing the body with the shared error template. |

### config.py

20 lines. Imports and dependencies include `dotenv`, `os`.

| Definition | Arguments | Behavior and result |
| --- | --- | --- |
| [`required_env`](../../config.py#L7) | `name: str` | Reads and strips a named environment setting. Raises RuntimeError when missing/blank without echoing content. |
| [`Config`](../../config.py#L14) | Class | Import-time settings container. dotenv seeds missing variables. SECRET_KEY and MONGO_URI required; database fallback is timebank. Boolean controls configure debugging, HTTPS cookies and optional timings. |

### database.py

26 lines. Imports and dependencies include `config`, `pymongo`, `pymongo.errors`, `pymongo.write_concern`.

| Definition | Arguments | Behavior and result |
| --- | --- | --- |
| [`run_transaction`](../../database.py#L24) | `callback` | Starts a client session using the shared MongoClient and returns the driver transaction callback result. Driver may retry the callback or commit. Majority write concern applies to this group. |

### diagnostics.py

14 lines. Imports and dependencies include `flask`, `secrets`.

| Definition | Arguments | Behavior and result |
| --- | --- | --- |
| [`log_database_failure`](../../diagnostics.py#L6) | `operation, error` | Associates a request-local ID with a MongoDB error if absent. Logs operation, endpoint, exception type, numeric code and timeout flag. Avoids raw driver message and payload. |

### expiry_worker.py

43 lines. Imports and dependencies include `argparse`, `datetime`, `logging`, `models.task_model`, `pymongo.errors`, `time`.

| Definition | Arguments | Behavior and result |
| --- | --- | --- |
| [`main`](../../expiry_worker.py#L9) | None | Parses interval and one-pass flags, validates positive interval, runs an immediate batch through TaskModel and loops after sleeping. Retains prior cursor on batch-read error, logs failed candidates, returns one-pass failure status or 0 on interrupt. |

### models/credit_model.py

20 lines. Imports and dependencies include `database`, `datetime`.

| Definition | Arguments | Behavior and result |
| --- | --- | --- |
| [`record_credit`](../../models/credit_model.py#L6) | `user_id, task_id, transaction_type, amount, balance_after, session` | Inserts a credit movement in the caller's transaction. Derives deterministic registration, reservation or terminal settlement ID, stores signed amount, snapshot and timestamp. Duplicate IDs propagate and can abort the group. |

### models/task_discovery.py

170 lines. Imports and dependencies include `database`, `datetime`, `itertools`, `pymongo`, `pymongo.errors`, `unicodedata`.

| Definition | Arguments | Behavior and result |
| --- | --- | --- |
| [`KeywordWriteConflict`](../../models/task_discovery.py#L26) | Class | DuplicateKeyError subtype for unlabeled concurrent keyword upsert conflict, handled by posting retry loop. |
| [`KeywordCountError`](../../models/task_discovery.py#L30) | Class | ValueError subtype reporting inconsistent live keyword data, converted into a domain error by task code. |
| [`keyword_text`](../../models/task_discovery.py#L37) | `value` | Returns NFKC-normalized text with whitespace collapsed and trimmed. |
| [`normalize_keyword`](../../models/task_discovery.py#L41) | `value` | Returns normalized lowercase-equivalent key and display label. Raises ValueError for length, prohibited characters or lack of alphanumeric content. |
| [`normalize_keywords`](../../models/task_discovery.py#L51) | `values` | Returns insertion-ordered key-to-label map for values. Rejects duplicate normalized keys. |
| [`record_keyword_use`](../../models/task_discovery.py#L61) | `selected, session` | Validates existing live counters, loops keys sorted, upserts first display and increments history/live counters in the supplied session. Preserves transient retry labels and wraps unlabeled duplicate races. |
| [`decrement_live_keyword_counts`](../../models/task_discovery.py#L82) | `keywords, session` | Decrements one per distinct sorted key with a positive int predicate. Raises when any expected key cannot be decremented so the transaction rolls back. |
| [`cache_projection`](../../models/task_discovery.py#L93) | `task` | Copies allowed fields, sets source ID, fills missing/invalid created_at from ObjectId, converts or zeroes invalid credits and supplies an empty keyword array if needed. |
| [`after_position`](../../models/task_discovery.py#L109) | `field, direction, position` | Returns no condition for empty position, otherwise an OR range on field then ID. Uses matching greater-than/less-than direction. |
| [`reconcile_cache`](../../models/task_discovery.py#L117) | None | Streams authoritative cacheable tasks and upserts projections in batches. Scans cached IDs and removes stale ones. Returns copied and removed counts. Requires offline consistency. |
| [`initialize_discovery`](../../models/task_discovery.py#L138) | None | Creates cache rank/sort/tag indexes and seeds catalogue rows if absent. Calls cache repair and live-count recount, returns repair counts. |
| [`reconcile_live_keyword_counts`](../../models/task_discovery.py#L154) | None | Sets live counts to zero, aggregates distinct string keys from source live records, and writes rebuilt counts. Preserves existing historical popularity. |

### models/task_model.py

284 lines. Imports and dependencies include `bson`, `bson.errors`, `database`, `datetime`, `models.credit_model`, `models.task_discovery`, `pymongo`, `pymongo.errors`, `re`.

| Definition | Arguments | Behavior and result |
| --- | --- | --- |
| [`task_user_references`](../../models/task_model.py#L21) | `user_id` | Normalizes the input as ObjectId and returns it alongside a case-insensitive anchored regex for its legacy string representation. |
| [`TaskCreditError`](../../models/task_model.py#L26) | Class | Domain exception for ineligible task or invalid balance/reward. Task routes flash controlled messages and preserve atomic rollback. |
| [`_positive_credits`](../../models/task_model.py#L30) | `value` | Returns strictly positive whole credits within signed-64-bit range. Rejects booleans, bad types, parse failures or range overflow. |
| [`TaskModel`](../../models/task_model.py#L43) | Class | Business-service class with model helpers and transactional operations. Uses source task predicates rather than trusting a view. |
| [`TaskModel._to_object_id`](../../models/task_model.py#L45) | `value` | Converts string IDs to ObjectId and returns other values untouched. Invalid strings raise InvalidId. |
| [`TaskModel.create_task`](../../models/task_model.py#L49) | `cls, creator_id, title: str, description: str, credits: int \| str \| None, duration, deadline: datetime, keywords=()` | Validates keyword limit/duplicates, reward, integer duration and aware future deadline. Builds stable task metadata. Runs post callback, retries eligible keyword conflict, returns task document on commit. |
| [`TaskModel.create_task.post`](../../models/task_model.py#L89) | `session` | Conditional account debit and append, then inserts source/cache, records keyword use and inserts negative event using the same session. Raises on insufficient credit or write failure. |
| [`TaskModel.live_query`](../../models/task_model.py#L114) | `viewer_id, field='created_at', *, keywords=(), match='all'` | Builds a bounded-list eligibility filter for the viewer, MongoDB future-time/type expression, optional Match All/Any and duration type guard. |
| [`TaskModel.get_live_tasks`](../../models/task_model.py#L126) | `cls, viewer_id, field='created_at', direction=-1, *, keywords=(), match='all', after=None` | Applies optional legacy cursor, sorts by field and ID and returns a Mongo cursor limited to 21 projection rows with description excluded. |
| [`TaskModel.accept_task`](../../models/task_model.py#L132) | `cls, task_id, acceptor_id` | Normalizes task/helper IDs and runs acceptance transaction. Returns updated task or None. |
| [`TaskModel.accept_task.accept`](../../models/task_model.py#L136) | `session` | Conditionally marks a live, future, unassigned source task accepted by another user, then drops its live projection/counters. Leaves ledger and balances unchanged. |
| [`TaskModel.complete_task`](../../models/task_model.py#L155) | `cls, task_id, creator_id` | Normalizes task ID and invokes completion transaction. Successful return is implicit None; domain errors are propagated. |
| [`TaskModel.complete_task.complete`](../../models/task_model.py#L158) | `session` | Loads source, verifies stored creator and accepted status, conditionally changes state, pays helper with ledger, deletes any stale cache row. Missing recipient or moved state aborts. |
| [`TaskModel.cancel_task`](../../models/task_model.py#L180) | `cls, task_id, creator_id` | Builds creator-owned, live, unassigned and valid-deadline predicate. Returns actual cancelled/expired committed status. |
| [`TaskModel.cancel_task.cancel`](../../models/task_model.py#L190) | `session` | Uses an update-pipeline expression to choose expired versus cancelled with MongoDB clock and calls the common refund helper. Raises if no eligible match. |
| [`TaskModel.mark_incomplete`](../../models/task_model.py#L200) | `cls, task_id, creator_id` | Builds creator-owned, accepted, assigned and overdue predicate, runs incomplete transaction and returns implicit None. |
| [`TaskModel.mark_incomplete.incomplete`](../../models/task_model.py#L210) | `session` | Refunds and marks eligible accepted task incomplete. Raises on missing match. |
| [`TaskModel.expire_old_tasks`](../../models/task_model.py#L217) | `cls, now, *, after=None, batch_size=50` | Selects up to batch_size due cache IDs ordered by deadline/ID after cursor. Runs a transaction per ID and counts domain/DB errors. Returns next position or None plus failure count. |
| [`TaskModel.expire_old_tasks.expire`](../../models/task_model.py#L223) | `task_id, session` | Attempts authoritative due-live refund. On no match, reads source eligibility and refreshes or removes stale projection. Uses supplied transaction session. |
| [`TaskModel._refund_task`](../../models/task_model.py#L245) | `cls, filters, status, session` | Applies conditional status pipeline, validates/refunds creator and records corresponding ledger event. Removes projection and live counts when source-state filter is live, otherwise deletes projection only. Returns updated task or None. |
| [`TaskModel._remove_live_task`](../../models/task_model.py#L261) | `task, session` | Decrements distinct live counters inside transaction, mapping count errors to TaskCreditError, then deletes task projection. |
| [`TaskModel._credit_user`](../../models/task_model.py#L269) | `cls, recipient_id, task, transaction_type, session` | Validates recipient and amount, increments account balance, captures returned balance and writes event. Missing/invalid recipient aborts the transaction. |

### models/user_model.py

58 lines. Imports and dependencies include `bcrypt`, `bson`, `database`, `datetime`, `models.credit_model`.

| Definition | Arguments | Behavior and result |
| --- | --- | --- |
| [`UserModel`](../../models/user_model.py#L10) | Class | Small wrapper around account dict. Owns bcrypt helper and lookup and creation operations. |
| [`UserModel.__init__`](../../models/user_model.py#L11) | `self, data: dict` | Stores input account dictionary for properties and checks. |
| [`UserModel._id`](../../models/user_model.py#L15) | `self` | Returns wrapped account identifier, possibly None for a malformed document. |
| [`UserModel.password_hash`](../../models/user_model.py#L19) | `self` | Returns wrapped password hash, falling back to empty string for legacy absence. |
| [`UserModel._hash_password`](../../models/user_model.py#L23) | `password: str` | Generates bcrypt salt and hashes UTF-8 password, returning decoded string. Routes enforce bcrypt byte limit. |
| [`UserModel.create_user`](../../models/user_model.py#L29) | `cls, name: str, email: str, password: str` | Builds the account and timestamp, normalizes email, hashes password and grants 10 credits. Calls transaction and returns UserModel. Authentication session is managed by route afterward. |
| [`UserModel.create_user.register`](../../models/user_model.py#L40) | `session` | Inserts account and positive registration event with shared transaction session. |
| [`UserModel.find_user_by_email`](../../models/user_model.py#L48) | `cls, email: str` | Normalizes email for find_one and wraps the result, or returns None. |
| [`UserModel.verify_password`](../../models/user_model.py#L52) | `self, password: str` | Returns false when hash absent, otherwise verifies stored and supplied UTF-8 bytes via bcrypt. |

### pagination.py

71 lines. Imports and dependencies include `flask`, `urllib.parse`, `werkzeug.datastructures`.

| Definition | Arguments | Behavior and result |
| --- | --- | --- |
| [`page_options`](../../pagination.py#L13) | None | Reads page and size from Flask query. Returns integer page and supported size, aborting with 400 for invalid encodings or values. |
| [`Pagination`](../../pagination.py#L22) | Class | Represents total, capped visible results, effective page and next/previous support. Class exposes choices and All cap to template. |
| [`Pagination.__init__`](../../pagination.py#L26) | `self, options, total` | Calculates capped shown/limit/last/number/offset from parsed options and count. Clamps out-of-range page. |
| [`Pagination.links`](../../pagination.py#L36) | `self` | Yields first, last and current-adjacent page numbers, with None for gaps. |
| [`get_page`](../../pagination.py#L46) | `collection, query, order, options, projection=None` | Uses count_documents and sorted projection with skip and limit. Retries one empty non-first slice after concurrent data changes. Returns rows and Pagination metadata. |
| [`list_query`](../../pagination.py#L59) | `filters, pagination` | URL-encodes current filters and page, retaining repeated list values. |
| [`return_to_list`](../../pagination.py#L63) | `endpoint` | Reads bounded form-carried return state and parses a limited number of fields. Drops unknown keys and redirects to fixed endpoint. Falls back to plain endpoint for malformed input. |

### routes/auth_routes.py

103 lines. Imports and dependencies include `database`, `diagnostics`, `flask`, `models.user_model`, `pymongo`, `pymongo.errors`, `re`, `security`.

| Definition | Arguments | Behavior and result |
| --- | --- | --- |
| [`register`](../../routes/auth_routes.py#L20) | None | GET/HEAD renders signup. POST validates fields, lower-level email lookup, transactional signup and session creation. Flashes controlled messages and redirects. A failed session write can follow successful registration. |
| [`login`](../../routes/auth_routes.py#L63) | None | GET/HEAD renders login and consumes signed-out marker. POST requires nonempty credentials, searches by normalized email under read timeout, checks bcrypt and rotates session. Returns login/dashboard redirect or 503 for DB error. |
| [`logout`](../../routes/auth_routes.py#L94) | None | Protected POST uses global CSRF and active session decorator, revokes current record then clears cookie auth state and sets logout flash and browser broadcast marker. Returns 503 when revocation is unconfirmed. |

### routes/task_routes.py

408 lines. Imports and dependencies include `bson.errors`, `bson.objectid`, `database`, `datetime`, `diagnostics`, `flask`, `models.task_discovery`, `models.task_model`, `pagination`, `pymongo.errors`, `re`, `security`.

| Definition | Arguments | Behavior and result |
| --- | --- | --- |
| [`keyword_labels`](../../routes/task_routes.py#L39) | `keys` | Returns key-to-display mapping using projected batch find, or empty mapping with no lookup when no keys. |
| [`task_description`](../../routes/task_routes.py#L48) | `task_id` | Validates ID and authenticated access. Looks up only the description in the source, with ownership or future unassigned live predicate. Returns JSON text, 404 for unavailable or 503 on DB error. |
| [`dashboard`](../../routes/task_routes.py#L72) | None | Renders Dashboard with request-scoped account projection. |
| [`post_task`](../../routes/task_routes.py#L79) | None | Renders posting form with duration maximum. On POST trims fields, validates local deadline offset, calls reservation transaction, and redirects with success/failure. Current account determines creator. |
| [`keyword_options`](../../routes/task_routes.py#L128) | None | Provides read-only GET exact normalized lookup or escaped substring search with optional live availability, fixed rank/limit and bounded offset. Handles invalid input as JSON 400 and DB failure as JSON 503. |
| [`browse_tasks`](../../routes/task_routes.py#L159) | None | Validates sort, match, keywords and legacy typed cursor. Queries live projection, then batches creator and label enrichment. Renders bounded list or distinct 503 with safe diagnostic. |
| [`accept_task`](../../routes/task_routes.py#L229) | `task_id` | Routes claims to source transaction with current user as helper, maps declined or invalid/conflicting outcomes to messages, redirects back to Browse with approved state. |
| [`complete_task`](../../routes/task_routes.py#L249) | `task_id` | Routes creator payout to model and handles invalid IDs, TaskCreditError and driver failure. Redirects to My Tasks. |
| [`cancel_task`](../../routes/task_routes.py#L266) | `task_id` | Routes eligible creator cancellation and flashes cancel or expiry according to model result. Redirects to My Tasks. |
| [`mark_incomplete`](../../routes/task_routes.py#L286) | `task_id` | Routes overdue accepted refund and shows recipient policy in success message. Redirects to My Tasks. |
| [`my_tasks`](../../routes/task_routes.py#L303) | None | Whitelists category/status/sort and validates terms, scopes one owner field, counts and retrieves projected rows, sets derived overdue. Returns filtered view or 503. |
| [`credit_history`](../../routes/task_routes.py#L352) | None | Whitelists type group, scopes events to current user, validates cursor anchor when present, retrieves sorted page and authorized titles. Renders available balance and events, or 503 on DB failure. |

### run_timebank.py

111 lines. Imports and dependencies include `__future__`, `dotenv`, `os`, `pathlib`, `signal`, `subprocess`, `sys`, `time`.

| Definition | Arguments | Behavior and result |
| --- | --- | --- |
| [`stop_children`](../../run_timebank.py#L19) | `children: list[tuple[str, subprocess.Popen]]` | Signals live direct children on POSIX, waits against shared grace deadline, then terminates/kills stragglers through owned Popen handles and waits. Windows relies on shared console interruption before fallback. |
| [`main`](../../run_timebank.py#L45) | None | Validates expected files, dotenv dependency/settings and timebank_db. Disables reload, inherits same environment/output, starts same-Python app and worker. Polls both and passes failure or normal interrupt status, always cleans up. |
| [`main.request_stop`](../../run_timebank.py#L75) | `_signum, _frame` | SIGINT handler records intent in nonlocal variable. Avoids interrupting child registration and cleanup. |

### security.py

88 lines. Imports and dependencies include `database`, `datetime`, `diagnostics`, `flask`, `functools`, `hashlib`, `pymongo`, `pymongo.errors`, `secrets`.

| Definition | Arguments | Behavior and result |
| --- | --- | --- |
| [`csrf_token`](../../security.py#L17) | None | Returns the cookie-session form token or generates and stores a new random token for current session. |
| [`protect_csrf`](../../security.py#L23) | None | Exempts safe methods and unmatched endpoints. Constant-time compares known and supplied form tokens or aborts 400. |
| [`session_key`](../../security.py#L32) | `token` | Returns SHA-256 hex digest of token string for indexed storage. |
| [`revoke_session`](../../security.py#L36) | None | Deletes the current browser digest under an operation timeout when present. Driver failure propagates. |
| [`start_session`](../../security.py#L42) | `user_id` | Revokes previous session, clears old cookie state, inserts new hashed record with expiry and stores raw token in Flask session after the write. |
| [`current_account`](../../security.py#L55) | None | Resets request user, matches nonexpired digest and joins extant account in one aggregate. Returns projected user or None. Logs and aborts 503 on failure. |
| [`login_required`](../../security.py#L75) | `view` | Returns a functools-wrapped handler preserving endpoint name and applying authentication behavior. |
| [`login_required.authenticated`](../../security.py#L77) | `*args, **kwargs` | Checks account, clears rejected session and returns 401 JSON or redirect with flash. Applies read timeout for protected GET/HEAD and forwards handler arguments. |

### test_db.py

28 lines. Imports and dependencies include `config`, `pymongo`, `pymongo.errors`.

| Definition | Arguments | Behavior and result |
| --- | --- | --- |
| [`main`](../../test_db.py#L5) | None | Read-only CLI connectivity and transaction topology check using Config. Uses hello/ping, prints collection names and exits with sanitized status on failure or unsupported topology. |

### tests/test_transactions.py

1455 lines. Uses unittest, subprocesses, Flask test clients, mocks, threading barriers, PyMongo collections and real bcrypt. Test methods have a separate outcome and importance inventory. Helper entry points are [ConfigurationTests](../../tests/test_transactions.py#L24), [TransactionTests](../../tests/test_transactions.py#L62), [TransactionTests.setUpClass](../../tests/test_transactions.py#L64), [TransactionTests.setUp](../../tests/test_transactions.py#L101), [TransactionTests.register](../../tests/test_transactions.py#L115), [TransactionTests.user](../../tests/test_transactions.py#L122), [TransactionTests.post_task](../../tests/test_transactions.py#L125), [TransactionTests.live_task](../../tests/test_transactions.py#L137), [TransactionTests.make_overdue](../../tests/test_transactions.py#L141), [TransactionTests.form_token](../../tests/test_transactions.py#L146), [TransactionTests.protected_post](../../tests/test_transactions.py#L151), [TransactionTests.cancel](../../tests/test_transactions.py#L155), [TransactionTests.accept](../../tests/test_transactions.py#L158), [TransactionTests.incomplete](../../tests/test_transactions.py#L161), [TransactionTests.worker_environment](../../tests/test_transactions.py#L164), [TransactionTests.run_worker_once](../../tests/test_transactions.py#L169), [TransactionTests.accepted_task](../../tests/test_transactions.py#L176), [TransactionTests.complete](../../tests/test_transactions.py#L183), [TransactionTests.as_creator](../../tests/test_transactions.py#L186), [TransactionTests.keyword_counts](../../tests/test_transactions.py#L1314). Setup chooses a random transaction-capable test database. It prepares/disposes fixtures, obtains CSRF and invokes registration, posting, lifecycle actions and the worker. Nested helpers inside test cases coordinate fault injection, races and assertions. [Test inventory](SECURITY_PERFORMANCE_AND_TESTING.md)

## 4. Feature, owner and dependency map

| Functionality | Primary entry point and important definitions | Supporting files and collections |
| --- | --- | --- |
| Startup and environment | [Launcher main](../../run_timebank.py#L45) → [factory](../../app.py#L18), [worker main](../../expiry_worker.py#L9) | Config reads dotenv/env, database constructs client. Launcher does not initialize collections |
| Configuration and connectivity | [required_env](../../config.py#L7), [read-only probe](../../test_db.py#L5), [run_transaction](../../database.py#L24) | PyMongo client per process, environment defaults, driver sessions |
| Signup and bonus | [register route](../../routes/auth_routes.py#L20) → [create_user](../../models/user_model.py#L29) → [record_credit](../../models/credit_model.py#L6) | Registration template, bcrypt, users/ledger/auth_sessions |
| Login, logout, authorization | [Authentication routes](../../routes/auth_routes.py#L63) → [security.py](../../security.py#L32) | users/auth_sessions, base layout, session cookie, private-page script |
| CSRF and cache headers | [secure_request](../../app.py#L30) → [protect_csrf](../../security.py#L23) and [csrf_field](../../templates/_actions.html#L1) | Cookie state, POST form macros, Flask response hook |
| Dashboard and Guide | [Dashboard route](../../routes/task_routes.py#L72), [Guide route](../../app.py#L97) | Dashboard and Guide templates, request account projection |
| Posting and reservation | [post_task](../../routes/task_routes.py#L79) → [TaskModel.create_task](../../models/task_model.py#L49) → [record_keyword_use](../../models/task_discovery.py#L61) and ledger | Posting template, timezone script. Users/tasks/cache/keywords/ledger |
| Browse and filters | [browse_tasks](../../routes/task_routes.py#L159) → [live_query](../../models/task_model.py#L114) → [get_page](../../pagination.py#L46) | Browse/card markup, cache, batched user and keyword lookups |
| Description | [task_description](../../routes/task_routes.py#L48), [dialog macro](../../templates/_task_description.html#L9), [modal fetch](../../static/task_description.js#L7) | Source task and authorized account; shared Browse and My Tasks |
| Acceptance | [Accept handler](../../routes/task_routes.py#L229) → [TaskModel.accept_task](../../models/task_model.py#L132) → [remove live task](../../models/task_model.py#L261) | Tasks/cache/keywords. Balance and ledger unchanged |
| Cancel and refund | [Cancel handler](../../routes/task_routes.py#L266) → [cancel_task](../../models/task_model.py#L180) → [refund helper](../../models/task_model.py#L245) | Tasks/users/cache/keywords/ledger |
| Completion and payout | [Complete handler](../../routes/task_routes.py#L249) → [complete_task](../../models/task_model.py#L155) → [credit helper](../../models/task_model.py#L269) | Tasks/users/ledger and defensive cache cleanup |
| Incomplete | [Incomplete handler](../../routes/task_routes.py#L286) → [mark_incomplete](../../models/task_model.py#L200) | Overdue accepted query, creator ledger refund and cache cleanup |
| Expiry and repair | [Worker CLI](../../expiry_worker.py#L9) → [expire_old_tasks](../../models/task_model.py#L217) → [refund helper](../../models/task_model.py#L245) | Deadline index, tasks/users/cache/keywords/ledger. Offline repair via [initialize_discovery](../../models/task_discovery.py#L138) |
| Catalogue/ranking and custom terms | [keyword_options](../../routes/task_routes.py#L128), [normalize_keyword](../../models/task_discovery.py#L41), [counts](../../models/task_discovery.py#L61) | Catalogue DB, rank indexes, picker macro and script. Custom label persisted by posting only |
| My Tasks | [my_tasks](../../routes/task_routes.py#L303) → [page retrieval](../../pagination.py#L46) | Created/Accepted tabs and owner/date indexes, source tasks, historical keywords |
| Credit History | [credit_history](../../routes/task_routes.py#L352) → [page retrieval](../../pagination.py#L46) | User ledger index plus owner-scoped projection of related titles |
| Shared pagination | [page_options](../../pagination.py#L13), [Pagination.links](../../pagination.py#L36), [return_to_list](../../pagination.py#L63) | Shared Jinja controls. Task POST redirects carry list state; database counts and slices |
| Error/flash and visual system | [render_http_error](../../app.py#L106), [base layout](../../templates/base.html), [theme](../../static/app.css#L15) | Request timing/logging, flash/Bootstrap, clocks and local fonts |

## 5. Templates and data contracts

There are **15 templates**. All full views extend `base.html`. Its page-specific blocks separate heading, content, overlays and scripts. Global navigation distinguishes guest/account, and flashes serve as visible markup with enhanced dismiss behavior. POST forms render the generated CSRF input. Read-only filter forms submit GET and do not require it.

| Template | Renderer/callers and data | Interaction and dependencies |
| --- | --- | --- |
| [base.html](../../templates/base.html) | Base for full views. g.user, request endpoint, signed_out, error and flashes | Navigation, themed flash regions, Bootstrap CDN, local CSS/SVG. Logout POST via actions macro. Conditional notifications and privacy scripts |
| [login.html](../../templates/login.html) | auth.login, signed-out flag provided by route | Email/password and CSRF, registration link, shared errors/toasts |
| [register.html](../../templates/register.html) | auth.register | Name/email/password/confirmation and CSRF. Guest layout, sign-in link |
| [dashboard.html](../../templates/dashboard.html) | tasks.dashboard, user account projection | Balance, Post, Browse, My Tasks and Credit History links. No financial actions on this view |
| [post_task.html](../../templates/post_task.html) | tasks.post_task, user and max_duration | POST with title/description/credits/duration/deadline/hidden offset and keywords. Includes CSRF, custom picker, posting and picker JS |
| [browse_tasks.html](../../templates/browse_tasks.html) | tasks.browse_tasks, projected tasks, sorts, match, selected/labels, pagination or cursor links, filters, return_query, optional unavailable state | GET filter form, keyword overlay, Accept POST, deadline partial, description dialog, pagination, duration/creator summary. Picker, deadline and modal scripts when needed |
| [my_tasks.html](../../templates/my_tasks.html) | tasks.my_tasks, category/status/sort and definitions, matched rows, selected filters, pagination, return_query | Created/Accepted links, status and historical keyword filters, creator-only cancel/complete/incomplete forms, overdue badge, description dialog. Matching scripts and macros |
| [credit_history.html](../../templates/credit_history.html) | tasks.credit_history, user, entries, filters/selection, next_page, titles, pagination/page_filters | GET filter/links, signed transaction amount and balance after, responsive table and local deadline formatter when populated |
| [guide.html](../../templates/guide.html) | Public guide, g.user if session resolves | User-oriented walkthrough and FAQ, with anchors and normal navigation. No task writes |
| [error.html](../../templates/error.html) | HTTPException renderer, problem and g.user | Shows escaped problem name/description plus suitable return link |
| [_actions.html](../../templates/_actions.html) | csrf_field and post_action macros | POST action, hidden CSRF and optional return query. Confirmation prompt for destructive actions when provided |
| [_keyword_picker.html](../../templates/_keyword_picker.html) | keyword_options, keyword_selection, keyword_picker | Exposes options URL, live flag and cap via data attributes. Post uses details and Other, Browse uses live dropdown, My Tasks uses historical dropdown |
| [_pagination.html](../../templates/_pagination.html) | page_controls(page, filters, shown, label) | Range/total, capped notices, size links, number gaps and accessible prev/next states. Preserves context through URL generation |
| [_task_deadline.html](../../templates/_task_deadline.html) | List/date include with task and optional displayed_date | Writes ISO time and UTC fallback or Unavailable. JS localizes valid dates without changing stored times |
| [_task_description.html](../../templates/_task_description.html) | description_button(task), description_dialog() from Browse and My Tasks | Embeds escaped title and endpoint URL on trigger, modal has accessible title and loading status |

### Design system and journey

[CSS tokens and fonts](../../static/app.css#L1) establish dark ink, pale neutral surfaces and meaningful blue, green, red and amber semantic colors. Manrope headings and DM Sans body fonts use local Latin WOFF2 and system fallbacks. Spacing tokens and shared shell align identity, navbar, forms and density. Button styles and visible focus support keyboard navigation. Task cards and tags stay compact, and flexible class layouts wrap pagination and controls. Desktop navigation changes to a collapsed mobile menu below 62 rem. Under narrower breakpoints the dashboard stacks and the ledger becomes a labeled grid. Toasts and modals adapt to available width. Reduced-motion preferences remove selected transitions. [Responsive rules](../../static/app.css#L479)

The common user journey is signup or login → dashboard → post with duration/deadline → Browse/search or confirm the listing from another account → accept → Created/Accepted history → settle → review credit history → read Guide or sign out. Badge text and ARIA status regions complement color. Existing release screenshots used isolated task fixtures and remain in the earlier release test artifact directory under the user's temporary directory. No new browser run or screenshot artifact was added in this documentation phase. [Prior results](../../AGENT_CHANGELOG.md) · [Workflow detail](DATABASE_AND_WORKFLOWS.md)

## 6. JavaScript event and network reference

| File and consumers | Functions/events | DOM, network and failure behavior |
| --- | --- | --- |
| [task_keywords.js](../../static/task_keywords.js#L1) · Post, Browse, My Tasks | atLimit, button, select, render, requestOptions, loadOptions, preventEnter. Dropdown shown/hidden, details toggle, input, More, Other and add clicks | Map of key→label, generated hidden form inputs and textContent labels. Uses URLSearchParams and authenticated GET. Debounces input 150 ms, cancels obsolete requests, stops Enter submissions and reports errors. Browse adapts labels to live counts. |
| [post_task.js](../../static/post_task.js#L10) · Post | validateCredits, input and submit handlers | advisory balance error and aria-invalid. Converts local datetime to offset, checks invalid/DST-normalized times and sets hidden offset. Native form submits after successful checks. |
| [task_deadlines.js](../../static/task_deadlines.js) · Browse, My Tasks, Credit History | Date parsing and Intl.DateTimeFormat loop | Updates valid time elements with local timezone display. Leaves UTC fallback or invalid input unchanged. |
| [task_description.js](../../static/task_description.js#L7) · Browse and My Tasks with tasks | Bootstrap show/hide hooks | AbortController for stale requests, one same-origin JSON fetch from clicked task. Sets title/body/status with textContent and shows friendly unavailable or generic error. |
| [private_page.js](../../static/private_page.js#L1) · Private pages and signed-out login | obscurePrivatePage, pagehide/pageshow and BroadcastChannel message | Hides private DOM before/after persisted restore and reloads. Broadcasts logout from signed-out login markup. Unsupported channel degrades to server-side request validation and page restoration handling. |
| [notifications.js](../../static/notifications.js) · Pages with flash messages | Bootstrap toast setup, hide/hidden callbacks | Six-second auto-dismiss for success/info. Warning/error stay visible. Restores focus to main when closing a focused toast and removes hidden DOM. Markup remains if Bootstrap is absent. |

Pagination and filters are links or GET forms generated on the server, without a client paging store. Description and keyword requests use browser cookies, while mutation forms use the server-issued CSRF token. [Database and workflows](DATABASE_AND_WORKFLOWS.md)
