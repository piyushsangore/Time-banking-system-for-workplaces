# Database and workflows

**Verified in source code** · `development` · `7b028f7efac243346172c2deeb6cfaec5871db1f` · 2026-12-06

The dictionaries describe current application writes and compatible legacy shapes. Required means supplied by the current write path. The repository declares application checks and no collection-wide schema validator. UTC instants are BSON dates with millisecond resolution and read as aware datetimes. A Python integer encodes as BSON int32 or int64 according to magnitude. The indexes were checked on a disposable MongoDB 8.0.18 replica set. Current Atlas schemas and records were not read. [Collection handles](../../database.py#L13)

## 1. Data dictionary

### 1.1 `users` · authoritative account and available balance

| Field | BSON type | Required | Initial value | Meaning and validation |
| --- | --- | --- | --- | --- |
| `_id` | ObjectId | Yes | New ID | Unique identity used by tasks, credit history and sessions |
| `name` | String | Yes | Trimmed form value | Nonempty. Projected for display |
| `email` | String | Yes | Lowercase, trimmed form value | Shape check and application duplicate lookup. No declared unique email index |
| `password_hash` | String | Yes | Salted bcrypt hash | Password byte limit checked by auth routes. Hash stored as UTF-8 text |
| `credits` | Integer | Yes | 10 | Available credits, excluding reserved rewards. Posting requires sufficient balance |
| `created_tasks` | ObjectId array | Yes | Empty | Appends the new task ID during reservation. My Tasks reads source tasks by owner |
| `accepted_tasks` | Array | Yes | Empty | Current acceptance writes the task acceptor only. Application history reads that source field |
| `created_at` | Date | Yes | Current UTC | Account creation time |

Sign-in looks up normalized email. Account authorization joins by ID. Settlement increments the affected balance and records the result. [User model](../../models/user_model.py#L29) · [Balance update](../../models/task_model.py#L269)

### 1.2 `tasks` · authoritative task state and assignment

| Field | BSON type | Required | Initial value | Meaning and validation |
| --- | --- | --- | --- | --- |
| `_id` | ObjectId | Yes | New ID before transaction | Stable across retries within this posting call |
| `creator_id` | ObjectId | Yes | Authenticated creator | Relevant legacy reads recognize case-insensitive string references |
| `acceptor_id` | ObjectId or null | Yes | null | Set on acceptance. Certain reads and settlement support legacy string references |
| `title` | String | Yes | Trimmed form value | Route rejects empty text |
| `description` | String | Yes | Trimmed form value | Route rejects empty text. Legacy missing value reads as empty via modal API |
| `credits` | Integer | Yes | Offered reward | Positive signed-64-bit range. Settlement also accepts convertible integer strings |
| `duration` | Integer | Yes | Estimated minutes | Positive integer up to \(2^{53}-1\). Old documents can contain strings or missing values |
| `deadline` | Date | Yes | Converted local time | New tasks require a future instant. Database eligibility checks include actual BSON Date type |
| `status` | String | Yes | `live` | `live`, `accepted`, `completed`, `cancelled`, `expired`, `incomplete` |
| `created_at` | Date | Yes | Current UTC | Posted-time sort key |
| `keywords` | String array | Yes | Empty permitted | Distinct normalized keys, at most five on posting. Legacy rows can lack the array |

Terminal records are retained. `overdue` in My Tasks is a derived display/filter condition on accepted tasks. [Task creation](../../models/task_model.py#L49) · [My Tasks query](../../routes/task_routes.py#L303)

### 1.3 `credit_transactions` · application ledger

| Field | BSON type | Required | Write rule | Meaning |
| --- | --- | --- | --- | --- |
| `_id` | String | Yes | `registration:<user>`, `reservation:<task>` or `settlement:<task>` | Deterministic event class per entity. All terminal financial paths share a settlement key |
| `user_id` | ObjectId | Yes | Affected account | Authenticated history partition |
| `task_id` | ObjectId or null | Yes | Task ID or null at registration | Related title looked up with a second ownership check |
| `type` | String | Yes | Determined by event | `registration_bonus`, `task_posted`, `task_completed`, `task_cancelled`, `task_expired`, `task_incomplete` |
| `amount` | Signed integer | Yes | +10 at signup, negative reward at posting, positive at settlement | One affected account's movement |
| `balance_after` | Integer | Yes | Returned account balance | Snapshot that commits with the event |
| `created_at` | Date | Yes | Current UTC | Ordered by date and event ID descending |

Application writes are inserts. Earlier balances need not be reconstructible from the ledger. No historical events are invented. [Ledger writer](../../models/credit_model.py#L6) · [History route](../../routes/task_routes.py#L352)

### 1.4 `live_tasks_cache` · derived discovery record

| Field | BSON type | Required | Projection rule | Meaning |
| --- | --- | --- | --- | --- |
| `_id` | ObjectId | Yes | Source ID | One row per projected task |
| `creator_id` | ObjectId or legacy string | Expected | Copied if present | Own-task exclusion and batched name enrichment |
| `title` | String | Expected | Copied if present | List heading |
| `description` | String | Optional for legacy | Copied if present | Excluded from list query. Modal reads the authorized source |
| `credits` | Integer | Yes | Convert or use 0 if invalid/out of range | Display and sort value |
| `duration` | Integer or legacy value | Optional for legacy | Copied if present | Numeric sort includes positive integer values |
| `deadline` | Date | Expected | Copied from eligible BSON-date task | Browse future and worker due predicates |
| `created_at` | Date | Yes | Source date or ObjectId generation time | Stable posting order |
| `keywords` | String array | Yes | Source list or empty | Tag labels and indexed matches |

Membership represents the live and unassigned state, so status and acceptor are omitted. Due but unresolved live work remains eligible for projection so the worker can find it. [Projection](../../models/task_discovery.py#L93)

### 1.5 `keywords` · catalogue and counters

| Field | BSON type | Required | Initial value | Meaning |
| --- | --- | --- | --- | --- |
| `_id` | String | Yes | NFKC, collapsed whitespace, casefold | Unique key, 1–40 normalized characters with alphanumeric requirement and limited punctuation/marks |
| `display_name` | String | Yes | Seed spelling, first custom display or recovery fallback | Label returned by catalogue |
| `usage_count` | Integer | Expected | 0 for seed or recovered key, +1 per committed post | Historical use. Accepted, cancelled and expired work retain historical popularity |
| `live_task_count` | Integer | Yes | Initially 0, +1 at posting, −1 at live departure | Stored-live availability. Guards reject underflow or inconsistent type |

Post and My Tasks can search the historical catalogue. Browse restricts it to positive live count and includes the count in JSON. Both rank by historical usage descending then key ascending. [Keyword validation and counts](../../models/task_discovery.py#L13) · [Catalogue API](../../routes/task_routes.py#L128)

### 1.6 `auth_sessions` · authoritative revocable session

| Field | BSON type | Required | Initial value | Meaning |
| --- | --- | --- | --- | --- |
| `_id` | String | Yes | SHA-256 hex digest of random browser token | Lookup key. Cookie stores the raw token in signed Flask state |
| `user_id` | ObjectId | Yes | Authenticated account | Used by one joined protected-request query |
| `expires_at` | Date | Yes | UTC now + 12 hours | Read-time enforcement and cleanup TTL |

Logout deletes the current record. Expired or missing records and deleted accounts fail authorization. TTL cleanup runs asynchronously. [Session operations](../../security.py#L32) · [TTL documentation](https://www.mongodb.com/docs/manual/core/index-ttl/)

### 1.7 Fictional documents

Extended JSON below illustrates a four-credit live reservation. Values are synthetic. The password field is an explicitly nonfunctional stub and the digest maps to no provided token.

```json
{
  "users": {
    "_id": {"$oid": "679000000000000000000001"}, "name": "Example Creator",
    "email": "creator@example.invalid", "password_hash": "<illustrative bcrypt hash>", "credits": 6,
    "created_tasks": [{"$oid": "679000000000000000000010"}], "accepted_tasks": [],
    "created_at": {"$date": "2026-12-01T08:00:00Z"}
  },
  "tasks": {
    "_id": {"$oid": "679000000000000000000010"},
    "creator_id": {"$oid": "679000000000000000000001"}, "acceptor_id": null,
    "title": "Review notes", "description": "Check the checklist.", "credits": 4, "duration": 45,
    "status": "live", "deadline": {"$date": "2026-12-03T08:00:00Z"},
    "created_at": {"$date": "2026-12-01T09:00:00Z"}, "keywords": ["review"]
  },
  "credit_transactions": {
    "_id": "reservation:679000000000000000000010", "user_id": {"$oid": "679000000000000000000001"},
    "task_id": {"$oid": "679000000000000000000010"}, "type": "task_posted", "amount": -4,
    "balance_after": 6, "created_at": {"$date": "2026-12-01T09:00:00Z"}
  },
  "live_tasks_cache": {
    "_id": {"$oid": "679000000000000000000010"}, "creator_id": {"$oid": "679000000000000000000001"},
    "title": "Review notes", "description": "Check the checklist.", "credits": 4, "duration": 45,
    "deadline": {"$date": "2026-12-03T08:00:00Z"},
    "created_at": {"$date": "2026-12-01T09:00:00Z"}, "keywords": ["review"]
  },
  "keywords": {"_id": "review", "display_name": "Review", "usage_count": 1, "live_task_count": 1},
  "auth_sessions": {
    "_id": "0000000000000000000000000000000000000000000000000000000000000000",
    "user_id": {"$oid": "679000000000000000000001"}, "expires_at": {"$date": "2026-12-01T21:00:00Z"}
  }
}
```

```mermaid
erDiagram
    USERS ||--o{ TASKS : creates
    USERS o|--o{ TASKS : accepts
    USERS ||--o{ CREDIT_TRANSACTIONS : owns
    TASKS o|--o{ CREDIT_TRANSACTIONS : explains
    TASKS ||--o| LIVE_TASKS_CACHE : projects
    TASKS }o--o{ KEYWORDS : tags
    USERS ||--o{ AUTH_SESSIONS : authenticates
```

Cardinalities show logical references using ObjectIds and normalized keys. MongoDB does not enforce relational foreign keys between these collections.

## 2. Index inventory

**11 application-defined and 6 built-in indexes** were observed after initialization on disposable MongoDB 8.0.18. Indexes trade storage and write maintenance for more efficient reads. All custom indexes here are nonunique.

| Collection | Index and keys | Use and boundary |
| --- | --- | --- |
| credit_transactions | `user_credit_history` · user_id ↑, created_at ↓, _id ↓ | Owner chronological history and anchor. Type filtering may examine additional entries |
| live_tasks_cache | `deadline_1__id_1` · deadline ↑, _id ↑ | Due workers and deadline sort. Creator and eligibility predicates still apply |
| live_tasks_cache | `credits_1__id_1` · credits ↑, _id ↑ | Stable reward order and cursor |
| live_tasks_cache | `created_at_1__id_1` · created_at ↑, _id ↑ | Stable posted-time order and cursor |
| live_tasks_cache | `duration_1__id_1` · duration ↑, _id ↑ | Numeric duration sort, query filters nonnumeric legacy values |
| live_tasks_cache | `keywords_1` · keywords ↑ | Multikey tag filtering. Sort on another field can require a blocking sort |
| keywords | `usage_count_-1__id_1` · usage_count ↓, _id ↑ | Normal catalogue rank. Escaped substring search is not guaranteed to be selective |
| keywords | `live_keyword_rank` · usage_count ↓, _id ↑ | Partial index where live_task_count > 0. Membership changes at zero crossing |
| auth_sessions | `expires_at_1` · expires_at ↑ | TTL with expireAfterSeconds = 0, which targets each record's date |
| tasks | `creator_id_1_created_at_-1__id_-1` · creator_id ↑, created_at ↓, _id ↓ | Created history in posted order. Legacy regex and other orderings can reduce benefit |
| tasks | `acceptor_id_1_created_at_-1__id_-1` · acceptor_id ↑, created_at ↓, _id ↓ | Accepted history with the same trade-offs |
| All six | `_id_` · _id ↑ | Unique built-in. Supports event deduplication, identifiers and session/key lookups |

No additional email, per-type ledger or universal historical-sort index was observed in the fixture. [Setup commands](../../app.py#L53) · [Discovery definitions](../../models/task_discovery.py#L138) · [Historical measured plans](SECURITY_PERFORMANCE_AND_TESTING.md)

## 3. Registration, login and logout

Registration submits name, email, password, confirmation and CSRF. The route trims name/email, checks shape and equality, caps the password at 72 bytes, and checks for the normalized email. The account and +10 ledger record commit in a single transaction. Establishing a session follows that commit. Success redirects to Dashboard with a flash; a validation failure returns to registration with a message. If account creation committed but session setup failed, sign-in can still succeed later. Parallel signup can race the duplicate lookup. [Registration route](../../routes/auth_routes.py#L20) · [Transactional signup](../../models/user_model.py#L29)

```mermaid
sequenceDiagram
    participant B as Browser
    participant A as Auth route
    participant M as User model
    participant D as MongoDB
    B->>A: POST form with CSRF
    A->>D: Look up normalized email
    alt Valid form and no match
        A->>M: Build salted bcrypt hash and account
        M->>D: Transaction inserts account and bonus event
        D-->>M: Commit
        A->>D: Establish session
        A-->>B: Redirect to Dashboard with flash
    else Invalid or duplicate
        A-->>B: Registration redirect with validation flash
    end
```

Login verifies bcrypt, revokes the preceding record for this browser, clears Flask session state and inserts a new token digest. The cookie is signed, HttpOnly and SameSite Lax. Secure is configured per environment. A new CSRF token is generated when a subsequent form needs one. Protected routes query the digest and expiry and join the current user. Failure clears cookie auth state and returns a JSON 401 or login redirect according to the client preference. Database verification failure returns 503. The route hook applies `no-store` to protected blueprints and authenticated Guide responses. [Login and logout](../../routes/auth_routes.py#L63) · [Authorization](../../security.py#L55) · [Cache policy](../../app.py#L30)

```mermaid
sequenceDiagram
    participant B as Browser
    participant A as Auth and request guard
    participant D as MongoDB
    B->>A: POST login form and CSRF
    A->>D: Find user then verify password
    A->>D: Revoke old browser record and insert fresh digest
    A-->>B: Signed session cookie and redirect
    B->>A: GET protected page
    A->>D: Match digest and valid expiry then join current account
    A-->>B: Private response with no-store
    B->>A: POST logout and CSRF
    A->>D: Delete current session record
    alt Delete acknowledged
        A-->>B: Clear auth state and redirect
        B->>B: Broadcast logout and revalidate other tabs
    else Write error
        A-->>B: 503 with retry guidance
    end
```

Server-side revocation invalidates a copied cookie for the deleted record. Separate devices use independent records. The browser script obscures persisted private DOM and reloads on Back/Forward restoration or logout broadcast. Account authorization remains on the server. [Private page handling](../../static/private_page.js)

## 4. Posting and discovery

The form supplies title, description, reward, duration, local deadline, timezone offset and keyword list. Browser checks improve feedback. The server uses the current account, checks offset ±14 hours, converts to UTC, and rejects invalid rewards, deadlines, durations or terms. Custom terms are previewed via a read-only API. Persisting a new term happens with posting. A stable task ID is assigned before the DB callback. [Posting route](../../routes/task_routes.py#L79) · [Form behavior](../../static/post_task.js) · [Task model](../../models/task_model.py#L49)

```mermaid
sequenceDiagram
    participant B as Creator
    participant R as Task route
    participant M as Task model
    participant D as MongoDB
    B->>R: POST validated form and CSRF
    R->>M: Authenticated creator and typed inputs
    M->>D: Begin logical session and transaction
    M->>D: Conditional debit and append task reference
    M->>D: Insert source task and live projection
    M->>D: Upsert keyword history and live increments
    M->>D: Insert negative reservation ledger event
    alt Commit succeeds
        D-->>M: Majority acknowledgment
        R-->>B: Dashboard redirect and flash
    else Validation or DB failure
        D-->>M: Abort or return unconfirmed outcome
        R-->>B: Form redirect and guidance
    end
```

Browse queries the projection with current account exclusion, valid BSON deadline and `$$NOW`, keyword matching and optional numeric duration predicate. Ordered retrieval uses stable `_id` tie-breaks, bounded pages, batched creator/label lookup, and excludes descriptions. The lazy modal API queries the source and returns text to its owners or an authenticated viewer of future, unassigned live work. Invalid or ineligible IDs are 404. An empty list is a normal reply; a database error produces a logged 503 view. [Browse and description](../../routes/task_routes.py#L48)

```mermaid
sequenceDiagram
    participant B as Browser
    participant F as Browse and description routes
    participant D as MongoDB
    B->>F: GET Browse with filters and sort
    F->>D: Validate session and account
    F->>D: Count eligible cache records and fetch sorted slice
    F->>D: Look up distinct author and keyword labels
    F-->>B: Render bounded listing
    B->>F: GET selected task description
    F->>D: Authoritative owner and eligibility check
    F-->>B: JSON text or unavailable
```

## 5. Acceptance and credit settlement

Mutations require POST, CSRF and an active session. The route extracts task ID from the URL and identity from the request account. Validation, conflicts and successful commits produce distinct flash messages. Return filters are whitelisted by key and redirected to the fixed Browse or My Tasks route. An unconfirmed posting tells the user to review My Tasks before reattempting. [Actions and redirect scope](../../routes/task_routes.py#L229) · [Query preservation](../../pagination.py#L59)

```mermaid
sequenceDiagram
    participant H as Helper
    participant F as Accept handler
    participant D as MongoDB
    H->>F: POST accept with CSRF
    F->>D: Verify session and conditionally claim original task
    alt Source live, unassigned, another owner and deadline future
        F->>D: Decrement distinct live counters and remove projection
        D-->>F: Commit accepted state
        F-->>H: Success flash and Browse redirect
    else Already changed, invalid or failure
        F-->>H: Unavailable or retry guidance
    end
```

| Current state | Action and actor | New state | Credit, event and cache effects |
| --- | --- | --- | --- |
| None | Creator posts within available credits | live | Creator −reward, reservation event, add projection and counts |
| live | Another account accepts an unassigned future task | accepted | No balance/event change, delete projection and decrement live counts |
| live | Creator cancels eligible unassigned future task | cancelled | Creator +reward, cancellation settlement, delete and decrement |
| live | Worker settles overdue source, or creator cancels due eligible item | expired | Creator +reward, expiry settlement, delete and decrement |
| accepted | Creator confirms completion, including overdue work | completed | Acceptor +reward, completion settlement, defensive cache delete |
| accepted | Creator marks overdue work incomplete with a present acceptor | incomplete | Creator +reward, incomplete settlement, defensive cache delete |
| terminal | Repeat or competing action | unchanged | State predicate rejects it, and deterministic settlement identity protects duplicate payout |

Completion checks ownership and the stored accepted state, then repeats the state/owner condition for the update. Both payout and refund require a valid present account and reward. The refund primitive sets the status, increments credits and inserts the event in the same session. Cancellation chooses cancelled or expired using the DB clock. Incomplete requires an accepted source plus BSON date at or before `$$NOW`; completion has no future-date requirement. An insert or refund failure rolls the financial transition back for a confirmed transaction abort. [Settlement code](../../models/task_model.py#L155) · [Refund primitive](../../models/task_model.py#L245)

```mermaid
stateDiagram-v2
    [*] --> Live: Post and reserve
    Live --> Accepted: Another member accepts
    Live --> Cancelled: Creator cancels before deadline
    Live --> Expired: Due live refund
    Accepted --> Completed: Creator confirms
    Accepted --> Incomplete: Creator resolves overdue work
    Cancelled --> [*]
    Expired --> [*]
    Completed --> [*]
    Incomplete --> [*]
    note right of Accepted
      Overdue is derived from the deadline.
      The stored status stays accepted.
    end note
```

### Fictional walkthrough

A and B register and receive +10 each. A posts for four credits, leaving **A 6/B 10**. The reservation event is A −4 with balance after 6. If B accepts the balances remain 6 and 10. The following end states are alternatives.

| Outcome | Resulting ledger and state | A | B |
| --- | --- | ---: | ---: |
| B accepts and A confirms | B +4, balance after 14, completed | 6 | 14 |
| A cancels before acceptance/deadline | A +4, balance after 10, cancelled | 10 | 10 |
| Unclaimed task reaches deadline | A +4 when processed, expired | 10 | 10 |
| Accepted task is marked incomplete after its deadline | A +4, B no payout, incomplete | 10 | 10 |

Twenty credits circulate after the two signup awards. At reservation, 16 are available and 4 are committed to the open reward. Settlement makes all 20 available again. No separate escrow account or reserved-balance field is used.

## 6. Automatic expiry and repair

The worker starts with an immediate pass, checks up to 50 cache candidates by deadline and task ID, then sleeps, default 60 seconds. It revalidates the source in a transaction per candidate. A full batch advances the cursor, including past failed candidates, and a short or empty batch resets it. `--once` reports failure if any candidate or the batch read failed. Worker restart resets the cursor. [Worker loop](../../expiry_worker.py#L9) · [Batch processing](../../models/task_model.py#L217)

```mermaid
flowchart TD
    S["Start with empty cursor"] --> Q["Read up to 50 due cache IDs"]
    Q -->|Read error| X["Log error and retain cursor"]
    Q -->|Candidates| T["Process each in its own transaction"]
    T --> C{"Source still live and due?"}
    C -->|Yes| R["Set expired, refund, record and update projection"]
    C -->|No| P["Refresh eligible source or delete stale projection"]
    R --> A["Advance full batch cursor or reset"]
    P --> A
    Q -->|Empty| A
    X --> O{"Run once?"}
    A --> O
    O -->|Yes| E["Exit with outcome status"]
    O -->|No| D["Sleep, then repeat"]
    D --> Q
```

```mermaid
sequenceDiagram
    participant W as Worker
    participant M as Task model
    participant D as MongoDB
    W->>D: Indexed due candidate scan
    loop Per candidate
        W->>M: Begin transaction
        M->>D: Conditional live and due source update
        alt Match
            M->>D: Refund creator and insert one expiry event
            M->>D: Decrement counts and remove cache
        else Source changed or absent
            M->>D: Refresh valid source projection or remove stale row
        end
        D-->>W: Commit or record candidate failure
    end
    W->>W: Retain next position and sleep
```

The expiry condition checks source live status and a valid BSON date at or before the supplied cutoff. The normal live invariant implies unassigned work, but the worker source filter omits the acceptor-null guard. Malformed administrative data can violate that invariant. The stale-cache repair branch does not recount keywords. Missing cache rows cannot be scanned and need offline reconciliation. A failed refund is retried on a later cycle. Stopping Flask leaves the worker independent. If the worker stops, due work stays hidden and its refund can wait for restart. Accepted overdue work needs a creator action.

The offline repair streams source and cache rows in groups of 100. It upserts eligible live projections, removes stale rows, zeroes live counts and rebuilds them from distinct string terms per stored-live source. The latter filter uses stored status even if a record is malformed or overdue. It preserves existing usage counts and seeds missing keys. Repair is multi-step and can leave incomplete derived state if interrupted. Stop all app/worker writers and rerun explicitly if needed. It leaves balances, ledger and original task values alone. [Repair and counters](../../models/task_discovery.py#L117) · [Operations](DEVELOPER_HANDOVER.md)

## 7. History, sorts and pagination

My Tasks queries one owner field. Created supports All, Live, Accepted, Overdue, Completed, Cancelled, Expired and Incomplete. Accepted tab supports All, Accepted, Overdue, Completed and Incomplete. Explicit Accepted excludes derived overdue rows. Historical terms use Match All. Browse supports Match All and Match Any and excludes the viewer, invalid dates and due items. Both task pages offer posted time, credits, deadline and duration in both directions, with an ID tie-break in the same direction. Numeric sorts on My Tasks require a positive integer. Browse's positive-type check is specifically for duration.

Credit History only reads the current account's events. Earned shows bonus/payout, Spent reservations and Refunded cancellation/expiry/incomplete. All combines them. The query sorts by created_at and string event ID descending. The current available balance comes from request user data, and each event has its own balance-after. Task titles are enriched in a batched query scoped to creator/acceptor ownership, with fallback labels. Scoped cursor anchors prevent using someone else's ledger position. [My Tasks](../../routes/task_routes.py#L303) · [History](../../routes/task_routes.py#L352)

Numbered mode defaults to 10, supports 20 or All, caps All at 50 with a notice, and supports only the first 5,000 numbered results. It accepts up to 12 ASCII digits for a positive page. Count and slice are separate queries and an empty non-first slice gets one recalculation. Sort/filter parameters persist in links. State changes can move an item between pages. Old Browse `after` and ledger `before` paths use fixed 20-row pages and one-row lookahead. Stable cursors avoid deep skip but offer no numbered jumps or live snapshot. [Pagination](../../pagination.py#L13) · [All sort keys](../../routes/task_routes.py#L20)

## 8. Transactions and concurrency

Each grouped write uses the same PyMongo logical session and callback with majority write concern. Transaction commit is atomic. Source state predicates enforce domain constraints under concurrency and the ledger adds protection for repeat settlement. Driver retry labels and the separate keyword-conflict retry handle expected contention. The application does not set an explicit read concern on every read or impose a common snapshot across views. [Transaction wrapper](../../database.py#L24) · [PyMongo transaction behavior](https://www.mongodb.com/docs/languages/python/pymongo-driver/current/crud/transactions/)

| Scenario | Prevention and expected result | Evidence or edge case |
| --- | --- | --- |
| Two helpers claim | Conditional live/unassigned update and conflicts allow one | Concurrent helper test |
| Combined posts exceed balance | Atomic guard plus decrement prevents overdraft | Eight-credit concurrent posts test |
| Accept vs cancel | Competing source predicates allow one transition | Accept-during-cancel test |
| Accept vs worker | Future live acceptance and due live settlement contend on the source | State/clock analysis. No dedicated barrier test for this pairing |
| Complete vs incomplete | Both require accepted, share settlement key | Concurrent completion/incomplete test |
| Multiple expiry workers or repeated cancellations | Predicates and one ledger identity prevent double refund | Concurrent and repeated expiry/refund tests |
| Concurrent keyword creation | Unique key, sorted writes and application retry for unlabeled duplicate | Both postings counted in dedicated test |
| Live count drift and concurrent departure | Guarded decrement of distinct terms, rollback on underflow or missing count | Underflow and race regressions. Offline repair if drift persists |
| Retry of one posting callback | Stable task/event identity | Stable-event test. Independent requests have independent task IDs |
| Ledger or recipient write error | Grouped changes abort together | Missing-recipient, malformed balance, cache and ledger failure tests |

The cache is a materialized database projection kept with the source transaction. It can reduce list and worker working sets, with storage and write amplification. Querying and indexing the original collection would simplify consistency. Historical measurements show cases where the projection improved filtering and cases where a properly indexed source query was comparable. [Performance and test inventory](SECURITY_PERFORMANCE_AND_TESTING.md)
