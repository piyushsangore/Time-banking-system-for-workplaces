# Timebank viva and interview guide

**Source baseline** · 2026-12-06 · `development` · `7b028f7efac243346172c2deeb6cfaec5871db1f`

Explain each design from a specific action and refer to the relevant source when asked. The sample answers describe the actual system or clearly flag future design work. [Complete report](COMPLETE_PROJECT_REPORT.md) · [Codebase map](CODEBASE_REFERENCE.md)

## 1. Concepts demonstrated

| Concept | What it means and where it appears | Useful interview framing |
| --- | --- | --- |
| Client/server and HTTP | Browser requests routes and Flask returns HTML, redirects or JSON. GET reads, POST mutates. [Routes](CODEBASE_REFERENCE.md#2-http-and-command-surface) | Describe posting as a POST followed by redirect to prevent ordinary refresh from resubmitting the form |
| Layered design | Routes adapt inputs, TaskModel owns credit/state rules, PyMongo persists and Jinja renders. [Task model](../../models/task_model.py#L43) | Call it a modular monolith with a separate worker |
| Document references | Tasks carry ObjectId owners, ledger entries reference users/tasks and keywords use normalized strings. [Schema](DATABASE_AND_WORKFLOWS.md#1-data-dictionary) | Relations are enforced in app logic and scoped DB queries |
| Indexes | Compound indexes define multiple ordered keys and multikey handles tag arrays. [Index inventory](DATABASE_AND_WORKFLOWS.md#2-index-inventory) | Explain why deadline/ID supports ordered scans and why additional indexes add write cost |
| ACID transactions | Interdependent writes commit or abort as one unit, using shared session and majority write concern. [Wrapper](../../database.py#L24) | Tie it to reservation or refund rather than giving a generic ACID definition alone |
| Concurrency and atomic predicates | Match current status/owner or sufficient balance in the write operation. [Acceptance](../../models/task_model.py#L132) | Explain two helpers racing and how one claim can commit |
| Idempotent event identity | Terminal actions use the same settlement ID per task. [Ledger](../../models/credit_model.py#L6) | Driver retry vs separate user POST is an important distinction |
| Materialized projection | Derived live MongoDB documents maintained alongside authoritative tasks. [Projection](../../models/task_discovery.py#L93) | Compare read working-set gain with synchronization overhead and offline repair |
| Authentication, authorization and CSRF | Sign-in establishes account, query scopes resources, CSRF validates form intent. [Security](../../security.py#L17) | Walk through an owner-only cancellation and show the three independent checks |
| Password hashing and revocation | bcrypt salts/verifies password. Random session token digests are stored with expiry. [Password methods](../../models/user_model.py#L23) · [Session code](../../security.py#L32) | Explain the difference between a signed cookie and a session lookup |
| State machine | Live, accepted and terminal states have constrained transitions. [State diagram](DATABASE_AND_WORKFLOWS.md#5-acceptance-and-credit-settlement) | Overdue is derived, so accepted cases retain explicit creator settlement |
| Data structures | Python dicts map keys/labels, sets deduplicate terms/IDs, JS Map tracks selected chips, Mongo arrays store tags. [Picker](../../static/task_keywords.js) | Explain how persistent composite index ranking serves multiple app/worker processes |
| Pagination | Offset plus bounded limit and exact count, with supported historical keyset links. [Page logic](../../pagination.py#L13) | Explain exact counts and deep skip cost, plus stable IDs and live data shifts |
| Background work | Independent periodic bounded worker scans due IDs and settles each transaction separately. [Expiry](../../expiry_worker.py#L9) | First pass immediate; read path enforces eligibility even if refunds are delayed |
| Responsive server-rendered frontend | Shared layout, macros, CSS breakpoints, targeted JS fetches and Bootstrap components. [Base](../../templates/base.html) · [Theme](../../static/app.css) | UI offers fast feedback and server still validates writes |
| Regression and version control | Flask clients, real DB, injected failures/barriers and Git source snapshots. [Tests](../../tests/test_transactions.py) | Mention what was newly tested versus previously observed in Chrome |

## 2. Beginner questions

### 1. What does Timebank do?

It lets coworkers post help requests for a credit reward, lets another account accept them and records the eventual settlement in a private ledger.

### 2. Why are duration and credits separate?

Duration is a whole-minute estimate used for discovery. credits are the creator's offered reward. The application does not calculate an exchange rate from minutes.

### 3. How many credits does signup grant?

Ten. The user and a positive registration_bonus event commit together.

### 4. What information is required to post?

A nonempty title and description, positive integer reward and duration, future local deadline and valid offset. Up to five normalized keywords are optional.

### 5. Who can accept a live task?

A signed-in account other than its creator, while the source is live, unassigned and before its valid BSON deadline.

### 6. What is the difference between the dashboard and Browse?

Dashboard presents the request account and links. Browse queries eligible live projection rows for other creators with user-selected filters and sorts.

### 7. What lists are in My Tasks?

Created uses creator_id and Accepted uses acceptor_id. Each is a scoped task history, including relevant terminal statuses.

### 8. When does the helper get paid?

When the creator confirms completion of an accepted task. Acceptance and moving past the deadline do not pay a reward.

### 9. When does the creator get a refund?

On a valid cancellation or expired unclaimed task, or when the creator marks an eligible overdue accepted task incomplete.

### 10. How does Cancel differ from expiry?

Eligible future live cancel results in cancelled. Creator cancellation once due applies expired policy. a worker can also settle due live work.

### 11. What are the stored statuses?

Live, accepted, completed, cancelled, expired and incomplete. Overdue on accepted work is computed from time.

### 12. What appears in Credit History?

The authenticated account's recorded credit events, type, signed amount, balance after, timestamp and related title where accessible.

### 13. Which technologies actually render the UI?

Flask renders Jinja HTML on the server. Bootstrap and local CSS style it. Small JavaScript modules manage focused interactions.

### 14. What are the current page sizes?

10 is default, 20 is optional and All includes at most 50. Numbered pages cover at most the first 5,000 matches.

### 15. Are system users verified employees?

No employee verification or organizational isolation is implemented. The current signup is open for a single shared board.

### 16. Which server starts with the launcher?

The Flask development server and the existing expiry worker start with the same interpreter and environment, pinned to the development DB name.

### 17. Where are errors from the server shown?

Routes usually flash validation or operation results after a redirect. Handled browse query failure renders a distinct 503 state, and JSON APIs return error objects for handled problems.

### 18. What does the public Guide contain?

A user walkthrough of signup, posting, acceptance, resolution, history and FAQ. It does not mutate tasks.

## 3. Intermediate questions

### 19. Why did the project use MongoDB instead of SQL?

MongoDB stores task documents and derived views and supports ACID transactions in the configured replica-set topology. SQL would also suit credits and could enforce relations/unique fields directly. Source and history support the MongoDB approach, not a claim about a formal technology comparison.

### 20. Why use transactions?

Reservation, source/cache insertion, keyword counts and ledger writes are one obligation. A partial result would leave credits detached from work. The same concern applies to payout and refund.

### 21. Where are reserved credits stored?

Available credits are reduced at posting and the task holds the contractual reward. The pending obligation is implicit. There is no escrow collection.

### 22. How are duplicate payouts prevented?

The task update requires current accepted state and an eligible creator. Competing terminal actions use the same deterministic settlement ledger ID within the transaction, adding a uniqueness barrier.

### 23. What if two helpers accept at the same time?

Both target the same conditional source update. Once one transaction claims the task, the other cannot legitimately satisfy live and unassigned. Cache/count effects also commit with the winning claim.

### 24. What if the same creator posts two tasks at once with insufficient combined credits?

The debit query matches available credits at least equal to the offered reward and decrements atomically. The losing transaction cannot reserve from a balance below its offer.

### 25. How is cache consistency maintained?

Posting inserts the source and derived live row together. live departures delete projection and update live counts in the same transaction. Offline reconciliation handles missing or stale projections.

### 26. Why keep the authoritative tasks collection?

The projection omits full state/acceptor and can be stale. Source predicates determine who can change a task or see its description.

### 27. What happens if the expiry worker stops?

Browse and acceptance still use deadline checks, so due work is hidden or rejected. The automatic refund waits until the worker resumes or an eligible creator action applies expiry.

### 28. Why does expiry use a cursor?

A deadline/ID keyset keeps worker progress stable and bounded within a sweep. It advances beyond failures to let later work proceed, and wraps after a short or empty batch.

### 29. What if the worker's projected candidate is stale?

It checks the source first. If still eligible for projection, it refreshes it. otherwise the stale row is removed. This path does not rebuild counts.

### 30. How does keyword normalization work?

Unicode NFKC, collapsed whitespace, casefold key and character/length validation yield stable keys. Distinct original choices that normalize to the same key are rejected.

### 31. How does keyword popularity work?

Each committed post adds one usage per distinct selected term. Catalogue rank sorts this history descending and normalized IDs ascending. Live counts are separate and decrement when tasks leave live.

### 32. Why avoid a per-process max heap?

The database index already returns ordered shared counters across the Flask app and worker. A process-local heap would require synchronization, persistence and invalidation. This is architectural reasoning, and no heap is in the code.

### 33. How do Match All and Match Any work?

Browse builds MongoDB $all or $in for selected terms. My Tasks uses Match All with the historical catalogue.

### 34. How do you secure the description dialog?

The list never attaches description text. The endpoint checks current account plus owner, acceptor or currently eligible live source. the browser displays returned text through textContent.

### 35. How are historical task queries optimized?

Only one category is queried, using owner plus posted time/ID indexes for the default view. The page projection contains only list fields. Alternate sorts and filters can still cost more.

### 36. Offset versus cursor pagination?

Numbered controls need position and count, simplified by skip/limit. Deep skip costs scanned keys. A keyset uses last field value and ID for efficient continuation without arbitrary page jumps.

### 37. How do login and authorization differ?

Login establishes authenticated identity. Each protected route validates session and current account, and operations also scope their target to the right owner, role in a task, and state.

### 38. How is CSRF enforced?

Mutation forms include a random token bound to signed Flask session state. A global hook compares submitted and stored bytes before handlers. State-changing routes require POST.

### 39. Why use bcrypt?

It has salted, deliberately costly password verification. Registration and login guard its byte limit. MongoDB stores only the hash.

### 40. Why was server-side revocation introduced?

A cookie copied before logout can remain cryptographically valid. Authorization now requires its hashed token to have a live DB row, so deleting that row revokes it.

### 41. How does Back after logout work?

Private routes return no-store, and browser restoration obscures/reloads private UI. Other same-origin tabs reload on broadcast. The revoked record prevents access even if a browser reuses old state.

### 42. Why use two task-date clocks?

The route converts browser-offset time into UTC for storage. The source action queries often use MongoDB’s current time. worker scans use a supplied UTC cut-off and My Tasks derives display time from Flask. Clock alignment still matters.

## 4. Advanced questions

### 43. Can the app reconstruct every old credit movement?

No. Credit History starts as users/tasks began generating events. Earlier balances can exist without earlier events, and initialization adds indexes without manufacturing history.

### 44. What can a transaction callback retry do?

PyMongo may rerun the callback or retry commit on suitable error labels. The model builds one stable task ID per posting operation, and external side effects should not be inside retryable logic.

### 45. Can pressing Post twice create two tasks?

Yes, independent valid requests can have independent IDs and reserve twice if affordable. Per-event uniqueness prevents relaying a settlement for one task, rather than identifying cross-request duplicate intent.

### 46. How would you enforce unique email safely?

First inventory and resolve existing duplicate identities with approval, create a unique normalized-email index, and handle duplicate-key errors during signup. Current precheck can race.

### 47. How can task cache and keyword counters diverge?

External edits, interrupted offline repair or malformed legacy records bypass ordinary transactions. Worker repair refreshes candidate rows without global recount. Offline repair rebuilds from sources with writers stopped.

### 48. Is the exact Browse total a stable snapshot?

Count and page fetch are separate reads with a limited retry. Records can change between calls, so a deterministic tie-break gives order but no long-lived snapshot.

### 49. What did the old performance benchmark demonstrate?

At 5,000 synthetic tasks, bounded indexed My Tasks greatly reduced HTML and wall time. Browse browser load improved even though server median increased with exact counts. It did not measure real Atlas latency.

### 50. How would you scale the worker?

Measure arrival, backlog age, candidate costs and conflicts first. Keep transition predicates and event uniqueness. Consider supervised workers, queue jobs, controlled parallelism and telemetry only after measuring.

### 51. How would you support multiple institutions?

Add membership and tenant identity, scope all access including discovery/keywords/ledger, design institution credit accounts and migrate identities/records with safeguards. No such boundary is currently present.

### 52. Is the app ready for a workplace on the public internet?

It remains a development deployment profile. Plan TLS, supervised web/worker processes, stronger enrollment and rate controls, alerting, recovery and secret rotation before exposing it.

### 53. What are the limits of the source access audit?

It establishes what code and isolated tests demonstrate. It cannot establish Atlas grants, historical credential rotation, live production latency, or all browser cache behaviors.

### 54. What areas lack regression evidence?

Replica failover and deployment TLS, duplicate-email concurrency with a uniqueness constraint, multi-engine browser behavior, malformed administrative states, and abnormal process-tree termination are examples.

[Source and endpoints](CODEBASE_REFERENCE.md) · [Tests and performance evidence](SECURITY_PERFORMANCE_AND_TESTING.md) · [Proposed roadmap](PROJECT_AUDIT_AND_ROADMAP.md)
