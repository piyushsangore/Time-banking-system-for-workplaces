# Security, performance and testing

**Baseline** · `development` · `7b028f7efac243346172c2deeb6cfaec5871db1f` · 2026-12-06

This review covers the repository and user-visible application behavior evidenced by source, the current isolated run, and historical artifacts. Atlas operational settings, live traffic, TLS termination, penetration testing, and fleet monitoring are outside the verified boundary. [Overview](COMPLETE_PROJECT_REPORT.md) · [Audit priorities](PROJECT_AUDIT_AND_ROADMAP.md)

## 1. Security architecture

Authentication answers who may act. Authorization scope is enforced again for each relevant resource and state transition. The trust boundary is the authenticated request identity, Flask credentials and CSRF checks, and the owner/state restrictions in the MongoDB query. Browser controls assist the user and cannot grant authority.

| Mechanism | Source and behavior | Boundary and evidence |
| --- | --- | --- |
| Credential validation | [Auth route](../../routes/auth_routes.py#L20) requires name/email/password for signup, shape check, confirmation and 72 UTF-8 byte cap. [User model](../../models/user_model.py#L23) uses bcrypt with random salt and lowercases email | Real hashing and normalized login tested. Shape is not proof of ownership. Lookup plus insert has no unique email constraint |
| Session lifecycle | [security.py](../../security.py#L32) creates random URL-safe tokens, stores digest/user/expiry, rotates the browser session and revokes it on logout. Protected routes join an unexpired session with current user | Expiry and deleted-account tests, revocation failure test, previously valid cookie rejected after logout and separate device stays signed in |
| Cookie configuration | [App settings](../../app.py#L23) set HttpOnly, SameSite Lax and 12-hour signature lifetime. Session refresh disabled. [Config](../../config.py#L14) controls Secure | Signing provides integrity. Cookie state is not a confidential store. HTTPS and Secure cookie policy depend on deployment |
| CSRF and HTTP verbs | [Global form CSRF](../../security.py#L23) compares known and submitted bytes with compare_digest, rejecting 400. GET/HEAD/OPTIONS exempt. [Shared form macro](../../templates/_actions.html#L1) generates inputs | Mutation verb and CSRF tests, including replay checks. Separate XSS defenses still matter. Verbs/role checks are enforced individually |
| Source ownership and state | [Task model](../../models/task_model.py#L132) enforces owner, status and time. [Read routes](../../routes/task_routes.py#L48) enforce current state/privacy for lazy text and scope both histories by current account | Role, deadline, private history and ownership tests. No organization-level access boundary or employee eligibility layer |
| Output handling | Jinja autoescaping on HTML templates. [Modal](../../static/task_description.js#L7) and [keywords](../../static/task_keywords.js#L25) assign textContent. IDs/query values are parsed and fields whitelisted. Regex text is escaped or derived from parsed ObjectId | Tests exercise literal modal text and malformed inputs. Baseline does not claim a content-security policy, SRI on Bootstrap or broad XSS assurance |
| Financial integrity | [Reservation and task state](../../models/task_model.py#L49), [ledger keys](../../models/credit_model.py#L6), [with_transaction](../../database.py#L24) | Concurrent, retry and fault-injection tests. DB operator privilege and transaction topology remain part of trust. Independent POST retries are not globally deduplicated |
| Cache and Back handling | [App hook](../../app.py#L30) sets no-store for auth/task blueprints and authenticated Guide. [Private-page script](../../static/private_page.js#L11) obscures persisted pages and reloads after restoration or cross-tab logout | Server headers and revoked sessions tested now. Prior Chrome passed Back/reload. Behavior with browser variations/extensions not independently checked. Static assets retain revalidation |
| Settings and errors | [Config](../../config.py#L7) requires env/ignored dotenv. [Diagnostics](../../diagnostics.py#L6) logs endpoint, exception class, error code, timeout and safe request ID. [HTTP handler](../../app.py#L106) renders styled sanitized errors | Tests cover distinct Browse 503 and safe logging. Current secret values and Atlas role grants were not read in this audit. Development server output policy needs review before broad deployment |

A server-side digest record gives the server a revocation boundary beyond clearing browser state. A still-valid stolen token can grant access until expiry or revocation, so HTTPS, control of signing secrets and limited logging remain important. The Chrome Back/Forward cache is separate from ordinary HTTP caching; evidence for one browser does not cover all engines. [Flask sessions](https://flask.palletsprojects.com/en/stable/quickstart/#sessions) · [Chrome Back/Forward documentation](https://developer.chrome.com/docs/web-platform/bfcache-ccns)

## 2. Threat model and remaining controls

| Threat | Potential impact | Implemented protection and evidence | Remaining risk |
| --- | --- | --- | --- |
| Guessing or stolen passwords | Account access | bcrypt, normal sign-in and failure messages | No explicit login rate limit, MFA, reset flow or compromise recovery in routes |
| Concurrent or abusive enrollment | Duplicate identities, bonus abuse | Normalized lookup and atomic signup + ledger | Email check can race and open enrollment makes organizational identity unproven |
| Session replay after logout | Continued account access | Server delete and per-request digest match, verified by tests | A captured active session can be reused before expiry/revocation. Confirm cookie transport settings |
| CSRF | Unwanted task, balance or session operation | Signed-session token and protected POST forms | Future JSON mutations need an explicit anti-CSRF contract |
| Stored text injection | Browser script or altered UI | Jinja autoescape, literal JS insertion and tests | Audit new sinks and dependency delivery. No baseline CSP found |
| NoSQL injection | Query or scope manipulation | Typed ObjectIds, fixed dicts and fields, validated parameters and escaped regex | Authenticate and cap filters for load as well as syntax. Code review applies to future raw query composition |
| Credit manipulation and replayed settlement | Lost balance or double payout | Conditional state transitions, guarded increments and deterministic transaction event IDs | Privileged or corrupted external DB changes remain outside application protections |
| Unauthorized cancellation or description access | Task interference or cross-user data exposure | Ownership/state guard, scoped history and description checks | Board exposes eligible task content to every signed-in user. There is no tenant boundary |
| Secret persistence | Loss of DB access control | Environment-based credentials, ignore rules, safe diagnostic formatting | Prior review identified credential-bearing historical Git data. Rotation and current grants are unverified |
| Denial of service | High load or transaction saturation | Timeouts for protected reads, bounded pages/batches and short frontend debounce | No demonstrated rate limits, work quotas or production supervisor. Count scans, hashing, writes and exact filtering cost resources |
| DB compromise or operational loss | Disclosure/mutation of financial and user state | Per-user web scope and majority transaction writes | Atlas network/roles, encryption controls, backups, monitoring and recovery have not been audited. App ledger is not immutable against privileged writes |

The repository shows no employee verification, institution admin, RBAC, password reset, central security audit log, monitoring backend or restore automation. Session TTL maintenance is implemented. Auth/login dots and record-deletion timing are exercised through source and tests, with no cross-browser production assurance. See the [audit and roadmap](PROJECT_AUDIT_AND_ROADMAP.md) for priorities.

## 3. Performance and scalability

| Mechanism | Problem addressed | Costs and scale behavior |
| --- | --- | --- |
| Reused PyMongo client and projected session join | Avoid per-request connections and multiple auth round trips | One aggregate per guarded request. DB availability remains on the critical path |
| Indexed live projection | Keep Browse/expiry working sets focused on live tasks | Extra source/cache writes and storage. Offline repair on drift. Ownership exclusion and count still scan |
| Numbered paging and legacy keysets | Cap transferred rows and maintain navigation context | Counts scan matching data. Deep skip advances through preceding keys; cursor jumps remain efficient under aligned indexes but do not offer random page numbers |
| One-owner narrow My Tasks query | Historical list previously loaded both complete categories | Two indexes support default owner/date order. Arbitrary alternate sorts can require in-memory sort or scanning |
| Batched creator/tag/title enrichment | Avoid per-item lookup for display text | Lookup size bounded by returned page and selected keywords. Extra query overhead remains |
| Lazy detail and static caching | Reduce HTML and revalidate shared asset files | Description click adds request and authorization. Fonts served locally. Bootstrap assets still depend on CDN under normal deployment |
| Keyword ranking with stable ties | Persistent shared popularity and availability across processes | Hot terms receive updates on each live transition. Unanchored substring queries may examine many entries. New/expired terms change partial-index membership |
| Bounded worker batch | Predictable background work and no settlement on GET paths | One transaction per candidate and delay per interval constrain backlog throughput. Fatal consistency failures are retried on later cycles |
| Timeouts and diagnostics | Avoid silent slow failures | Connection/server selection configured at 5 s. Protected reads use an 8 s PyMongo scope, with separate auth and view contexts. Driver retries and write paths do not share a single HTTP-wide deadline |

These are source-supported mechanisms. Expected growth costs are inferred. More sessions increase session storage and indexed joins until TTL reaps them. More ledger entries increase count cost, with owner-specific search bounded by the chosen account. More tenants would require query and index redesign with tenant scope. More writers to shared keywords or balances raise conflicts and retry rates. Real network latency, instance size and I/O dominate production deployment differences. There is insufficient evidence to assign a reliable user, task or throughput maximum. [Indexes and cap details](DATABASE_AND_WORKFLOWS.md) · [Operational recommendations](PROJECT_AUDIT_AND_ROADMAP.md)

### Historical benchmark evidence

The previous fixture used MongoDB 8.0.18 on loopback, 5,000 synthetic tasks, 25 warmed requests per read, and 12 warm Chrome navigations with pinned Bootstrap served locally. There was also a 50-task fixture. These are historical median / p95 Flask milliseconds and median Chrome load milliseconds. The benchmark preceded the final 10/20/All release adjustment; the default remained 10.

| Route | Flask before | Flask after | Median DB commands before → after | Chrome median load before → after |
| --- | ---: | ---: | --- | --- |
| Dashboard | 1.37 / 2.11 | 3.96 / 4.39 | 1 → 1 | 39.05 → 47.85 |
| Post Task GET | 1.13 / 1.69 | 3.97 / 4.78 | 1 → 1 | Unmeasured |
| Browse | 5.09 / 6.47 | 29.92 / 33.03 | 4 → 5 | 103.35 → 73.85 |
| My Tasks | 195.55 / 241.31 | 17.77 / 21.54 | 5 → 3 | 1036.25 → 71.60 |
| Credit History | 7.25 / 8.88 | 9.75 / 11.70 | 3 → 4 | 77.35 → 50.65 |
| Keyword lookup | 1.52 / 2.47 | 4.66 / 5.37 | 2 → 2 | Unmeasured |

On that fixture, My Tasks HTML fell from 1,192,670 to 17,765 bytes; Browse fell from 64,776 to 24,083. The default My Tasks plan went from 5,000 examined docs with blocking sort to 10 with index ordering. Exact Browse count median was 15.45 ms across 2,000 examined cache docs. Its page 31 fetch median was 4.03 ms in the separate count probe. Ledger count median was 2.09 ms, with page-31 fetch at 1.70 ms. Chrome TTFB for My Tasks fell from 206.90 to 14.00 ms. Browse server time and browser load moved in opposite directions; server benchmarks and end-to-end load measure different work.

Under expiry plus concurrent posting and acceptance, My Tasks median fell from about 212 to 8 ms. Both runs settled 150 fixtures. An overdue batch scanned 50 index keys and fetched zero full cache documents for that candidate query. With the worker sleeping, no measurable extra CPU was reported for the worker in that sample, and its working set was about 32 MiB. This data explains development behavior, without proving current Atlas behavior, CDN response times, or root cause of the past intermittent 503.

An earlier 6,600-source/600-cache experiment found indexed newest / credits / deadline / due scans comparable to paired source queries. A selective Match All scan examined 13 projection documents and 141 source documents, with a blocking sort in both plans. The numeric duration index took 900 examined documents to 21 for a fixture sort. The partial live-keyword rank index took 1,221 examined entries to 21 for the fixture lookup. Historical raw JSON was checked in the temporary `timebank-perf-65e403b5` directory and the prior changelog. [Performance history](../../AGENT_CHANGELOG.md)

## 4. Automated verification and test inventory

**Verified through automated testing** · 77 discovered, 77 passed, 0 failed, 0 skipped · 62.274 seconds. Windows Python 3.12.10 with existing dependency packages and a disposable MongoDB 8.0.18 loopback replica set. The moved wrapper referenced the old path, so the existing base interpreter ran unittest with the existing package directory. The test guard independently requires a loopback address and disposable database. Test setup and cleanup manipulate its own fixture records. No Atlas database, real user records or local dotenv values were read or changed.

The two configuration tests launch isolated subprocesses only. The other 75 tests use real MongoDB with Flask's test client and in several cases mocks, barriers and worker subprocesses. HTTP markup checks are not JavaScript execution. Separately, the runtime route map returned 20 rules and isolated initialization yielded all six collections and 17 indexes. Browser behavior and Windows launcher shutdown are previously documented results; they were not rerun in this audit. [Test setup](../../tests/test_transactions.py#L24) · [Current code reference](CODEBASE_REFERENCE.md) · [Previous browser and launcher runs](../../AGENT_CHANGELOG.md)

Test names below link to their definitions in the single tracked unittest module. Importance grades summarize which invariants the test defends.

### Configuration

| Test and source line | Expected result | Importance |
| --- | --- | --- |
| [`test_required_configuration_errors`](../../tests/test_transactions.py#L25) | Missing secret or URI fails config import and identifies the missing setting. | High |
| [`test_debug_requires_explicit_configuration`](../../tests/test_transactions.py#L42) | Debug defaults off and honors an explicit enable setting. | High |

### Credit posting

| Test and source line | Expected result | Importance |
| --- | --- | --- |
| [`test_valid_post_debits_credits_and_adds_task_reference`](../../tests/test_transactions.py#L194) | Successful task is live, creator loses its reward and gains the task reference. | High |
| [`test_insufficient_credits`](../../tests/test_transactions.py#L201) | An unaffordable offer redirects with warning, creates no task and keeps the balance. | High |

### Input validation

| Test and source line | Expected result | Importance |
| --- | --- | --- |
| [`test_invalid_credits`](../../tests/test_transactions.py#L208) | Rejects malformed or nonpositive credit inputs without debit. | High |
| [`test_duration_validation_persists_minutes_and_escapes_modal_text`](../../tests/test_transactions.py#L1432) | Whole minutes persist and sort as numeric; modal JSON is literal and owner/eligible scope enforced. | High |

### Concurrency

| Test and source line | Expected result | Importance |
| --- | --- | --- |
| [`test_two_concurrent_eight_credit_posts`](../../tests/test_transactions.py#L217) | Two simultaneous offers of eight credits from a ten-credit account make one task and leave two credits. | High |
| [`test_concurrent_completion_pays_once`](../../tests/test_transactions.py#L260) | Barrier-controlled duplicate completion yields only one success and payout. | High |
| [`test_concurrent_expiry_refunds_once`](../../tests/test_transactions.py#L332) | Two concurrent expiry processors yield one credit return and one terminal change. | High |
| [`test_cancel_does_not_remove_task_accepted_by_another_request`](../../tests/test_transactions.py#L352) | Concurrent claim defeats cancellation without removing/refunding the accepted task. | High |
| [`test_concurrent_cancellation_refunds_once`](../../tests/test_transactions.py#L447) | Two cancellations yield one successful terminal transition and one refund. | High |
| [`test_cancellation_races_overdue_expiry`](../../tests/test_transactions.py#L468) | Overdue cancellation and worker expiry contend safely for a single settlement. | High |
| [`test_two_helpers_cannot_both_accept`](../../tests/test_transactions.py#L725) | Only one of two helpers claims a task and acceptance adds no settlement ledger event. | High |
| [`test_incomplete_concurrent_repeat_or_complete_has_one_settlement`](../../tests/test_transactions.py#L783) | Racing incomplete, repeats and completion yield one winner and one authorized reward/refund. | High |
| [`test_concurrent_keyword_creation_counts_both_postings`](../../tests/test_transactions.py#L1224) | Concurrent first use of a term commits both valid postings and correct counters. | High |
| [`test_concurrent_lifecycle_requests_decrement_live_count_once`](../../tests/test_transactions.py#L1372) | Competing lifecycle transitions decrement shared live counter only once. | High |

### Atomic rollback

| Test and source line | Expected result | Importance |
| --- | --- | --- |
| [`test_task_insert_failure_rolls_back_debit_and_reference`](../../tests/test_transactions.py#L231) | Task insert failure rolls back both debit and task reference. | High |
| [`test_missing_recipient_rolls_back_completion`](../../tests/test_transactions.py#L284) | Missing recipient leaves the state accepted and aborts disbursement. | High |
| [`test_database_transfer_error_rolls_back_completion`](../../tests/test_transactions.py#L298) | Database transfer failure preserves accepted status despite attempted completion. | High |
| [`test_expiry_rolls_back_when_refund_cannot_be_applied`](../../tests/test_transactions.py#L321) | Failed expiry credit refunds return failure and roll back source/cache changes. | High |
| [`test_refund_database_error_rolls_back_cancellation`](../../tests/test_transactions.py#L497) | Invalid refund-write state leaves the live task intact. | High |
| [`test_missing_creator_rolls_back_cancellation`](../../tests/test_transactions.py#L505) | Missing creator blocks refund and task status change. | High |
| [`test_failed_incomplete_refund_or_ledger_insert_rolls_back`](../../tests/test_transactions.py#L811) | Failed incomplete refund or ledger write rolls back state and credit changes. | High |
| [`test_registration_and_posting_abort_if_ledger_write_fails`](../../tests/test_transactions.py#L852) | Failed ledger write aborts registration bonus or task reservation as a group. | High |
| [`test_post_cache_keyword_and_ledger_failures_roll_back_every_write`](../../tests/test_transactions.py#L1106) | Cache, keyword or ledger write failure aborts every posting side effect. | High |
| [`test_cache_removal_failure_rolls_back_acceptance_cancellation_and_expiry`](../../tests/test_transactions.py#L1120) | Cache deletion failure rolls back accept/cancel/expiry and associated credit state. | High |
| [`test_live_counts_are_rolled_back_and_underflow_is_rejected`](../../tests/test_transactions.py#L1344) | Cache failure rolls back live decrement and malformed/underflow counter blocks mutations. | High |

### Completion

| Test and source line | Expected result | Importance |
| --- | --- | --- |
| [`test_successful_completion_accepts_legacy_string_references`](../../tests/test_transactions.py#L243) | Legacy string references still yield a completed task and the helper receives three credits. | High |
| [`test_repeated_completion_pays_once`](../../tests/test_transactions.py#L253) | Repeating completion reports wrong state and leaves the first payout intact. | High |
| [`test_overdue_accepted_task_is_labelled_and_can_still_complete`](../../tests/test_transactions.py#L574) | Accepted past-due work displays Overdue yet remains completable by creator. | High |

### Authorization

| Test and source line | Expected result | Importance |
| --- | --- | --- |
| [`test_unauthorized_completion_is_rejected`](../../tests/test_transactions.py#L291) | A noncreator cannot complete or change either user's balance. | High |
| [`test_other_user_cannot_cancel`](../../tests/test_transactions.py#L417) | Another user cannot cancel or obtain a refund for the creator's task. | High |
| [`test_acceptance_rejects_self_assigned_and_invalid_ids`](../../tests/test_transactions.py#L713) | Accept rejects self-owned work, assigned work, and invalid or nonexistent task IDs. | High |

### Expiry

| Test and source line | Expected result | Importance |
| --- | --- | --- |
| [`test_repeated_expiry_refunds_once_and_leaves_accepted_tasks`](../../tests/test_transactions.py#L306) | Repeated passes only refund the unclaimed live task once. Accepted work stays untouched. | High |
| [`test_worker_restarts_and_handles_newly_overdue_tasks`](../../tests/test_transactions.py#L591) | Worker can be restarted to settle a newly due backlog safely. | High |
| [`test_worker_repeats_at_requested_interval_without_browse`](../../tests/test_transactions.py#L604) | Periodic worker expires due work independently of Browse traffic. | High |
| [`test_worker_continues_past_failed_refunds_in_bounded_batches`](../../tests/test_transactions.py#L627) | Bounded worker cursor advances past failures so later eligible IDs can settle. | High |
| [`test_cache_worker_expires_backlog_immediately_on_startup`](../../tests/test_transactions.py#L1295) | First pass settles overdue work immediately after worker startup. | High |

### Authentication

| Test and source line | Expected result | Importance |
| --- | --- | --- |
| [`test_existing_registration_and_login_with_real_bcrypt`](../../tests/test_transactions.py#L368) | Actual bcrypt hash and case-insensitive normalized login authenticate the registered user. | High |
| [`test_invalid_stale_and_anonymous_sessions_cannot_mutate`](../../tests/test_transactions.py#L699) | Anonymous, stale and malformed sessions cannot mutate protected data. | High |

### Frontend and routing

| Test and source line | Expected result | Importance |
| --- | --- | --- |
| [`test_guide_and_shared_navigation`](../../tests/test_transactions.py#L378) | Public Guide and authenticated navigation render expected text and safe error status. | Medium |
| [`test_private_cache_headers_toasts_and_favicon`](../../tests/test_transactions.py#L966) | Private no-store, static/favicon caching and notification markup match contract. | Medium |

### Cancellation

| Test and source line | Expected result | Importance |
| --- | --- | --- |
| [`test_creator_can_cancel_once_and_keep_task_history`](../../tests/test_transactions.py#L394) | Creator can cancel once, with history preserved and only one refund. | High |
| [`test_ineligible_states_cannot_cancel`](../../tests/test_transactions.py#L424) | Non-live and assigned states reject cancellation with balances intact. | High |
| [`test_cancelling_overdue_live_task_applies_expiry_policy`](../../tests/test_transactions.py#L489) | Cancelling an overdue live task records expiry policy and refund. | High |

### CSRF and verbs

| Test and source line | Expected result | Importance |
| --- | --- | --- |
| [`test_cancellation_requires_post_and_session_csrf_token`](../../tests/test_transactions.py#L434) | GET mutation is 405, retired delete URL is 404 and bad/missing token rejects POST. | High |
| [`test_post_only_and_csrf_for_all_mutations`](../../tests/test_transactions.py#L682) | Protected mutating routes enforce POST and CSRF without changing unauthorized state. | High |
| [`test_head_on_form_routes_is_read_only`](../../tests/test_transactions.py#L1068) | HEAD on public/authorized form routes produces no writes. | High |

### Deadline validation

| Test and source line | Expected result | Importance |
| --- | --- | --- |
| [`test_posting_converts_browser_local_deadlines_to_aware_utc`](../../tests/test_transactions.py#L514) | Browser-local appointment and offset round-trip as aware UTC. | High |
| [`test_posting_rejects_past_equal_missing_and_malformed_deadlines`](../../tests/test_transactions.py#L527) | Rejects past, equal, malformed and missing dates/offsets. | High |
| [`test_overdue_task_cannot_be_browsed_or_accepted_with_worker_off`](../../tests/test_transactions.py#L543) | Due work is hidden and unclaimable with worker off, still stored live until settlement. | High |
| [`test_legacy_bson_date_keeps_its_instant_and_invalid_date_is_ineligible`](../../tests/test_transactions.py#L552) | Legacy BSON date retains instant, non-date is unsuitable for Browse and actions. | High |

### Browse

| Test and source line | Expected result | Importance |
| --- | --- | --- |
| [`test_browse_legacy_visibility_and_no_eligible_tasks`](../../tests/test_transactions.py#L645) | Eligibility and legacy data affect Browse correctly, including empty result handling. | Medium |
| [`test_browse_database_failure_has_distinct_response`](../../tests/test_transactions.py#L671) | Injected DB failure returns 503 with safe correlation and exception details. | High |

### Incomplete work

| Test and source line | Expected result | Importance |
| --- | --- | --- |
| [`test_incomplete_requires_owner_accepted_status_and_deadline`](../../tests/test_transactions.py#L740) | Only creator can mark overdue accepted work incomplete; helper and wrong states denied. | High |
| [`test_incomplete_refunds_exact_offer_and_preserves_both_histories`](../../tests/test_transactions.py#L766) | Exact reserved reward goes back to creator, and both owner views retain history. | High |

### Ledger

| Test and source line | Expected result | Importance |
| --- | --- | --- |
| [`test_ledger_records_bonus_debit_payout_cancellation_and_expiry`](../../tests/test_transactions.py#L825) | Registration, debit, payout, cancel and expiry entries have correct scopes, signs and snapshots. | High |
| [`test_retried_post_has_one_debit_and_a_stable_event_id`](../../tests/test_transactions.py#L869) | Driver-style callback retry keeps stable reservation event identity and creates one committed debit. | High |
| [`test_history_scopes_filters_task_titles_and_paginates`](../../tests/test_transactions.py#L889) | Owner filtering, title scoping and page/cursor order are enforced for credit history. | High |
| [`test_existing_user_balance_has_no_fabricated_history`](../../tests/test_transactions.py#L1079) | Existing available balance can be displayed without inventing legacy transaction rows. | High |

### Session security

| Test and source line | Expected result | Importance |
| --- | --- | --- |
| [`test_login_and_logout_rotate_form_token`](../../tests/test_transactions.py#L918) | CSRF token changes across login and logout, invalidating the previous form state. | High |
| [`test_session_revocation_rejects_previous_cookie_and_keeps_other_devices`](../../tests/test_transactions.py#L929) | Revoked cookie cannot authorize, a separate device session remains usable. | High |
| [`test_failed_revocation_does_not_report_success`](../../tests/test_transactions.py#L946) | Revocation backend error returns 503 and avoids reporting successful logout. | High |
| [`test_expired_and_deleted_account_sessions_are_rejected`](../../tests/test_transactions.py#L956) | Expired sessions and sessions whose account was deleted are rejected. | High |

### Pagination

| Test and source line | Expected result | Importance |
| --- | --- | --- |
| [`test_shared_page_sizes_caps_and_last_page`](../../tests/test_transactions.py#L984) | All three views default to 10, accept 20/All, cap All at 50, clamp ranges and reject invalid/obsolete parameters. | High |
| [`test_acceptance_preserves_filters_and_clamps_empty_last_page`](../../tests/test_transactions.py#L1051) | Accept removes the only row on the last filtered page and restores a valid filtered page. | Medium |
| [`test_browse_all_sorts_match_modes_clearing_and_cursor_pagination`](../../tests/test_transactions.py#L1246) | All Browse sorts, match modes, clear filters, numbered paging, and old cursor order work together. | High |

### My Tasks

| Test and source line | Expected result | Importance |
| --- | --- | --- |
| [`test_my_tasks_tab_status_historical_keywords_and_ownership`](../../tests/test_transactions.py#L1026) | Correct category/status and historic keyword filtering with owner-only scope. | High |

### Cache

| Test and source line | Expected result | Importance |
| --- | --- | --- |
| [`test_cache_contains_only_projected_live_tasks`](../../tests/test_transactions.py#L1095) | Live projection includes expected task fields without source status/acceptor fields. | High |
| [`test_cancel_and_incomplete_leave_no_cache_entry`](../../tests/test_transactions.py#L1139) | Cancel and incomplete settle appropriately and leave no cache projection. | High |
| [`test_reconciliation_backfills_legacy_and_overdue_tasks_without_financial_writes`](../../tests/test_transactions.py#L1151) | Offline reconciliation backfills old live/overdue tasks and removes stale rows without financial changes, with stable repeat behavior. | High |
| [`test_expiry_repairs_stale_cache_without_refunding_non_overdue_sources`](../../tests/test_transactions.py#L1170) | Worker repairs stale projection for a source that is non-overdue without refunding it. | High |

### Keywords

| Test and source line | Expected result | Importance |
| --- | --- | --- |
| [`test_keyword_limits_validation_and_normalization`](../../tests/test_transactions.py#L1186) | Validates maximum selection, character/normalization rules, and duplicate terms. | High |
| [`test_keyword_options_search_popularity_and_read_only_other`](../../tests/test_transactions.py#L1203) | Exact/search API provides popular terms and Other preview without insertion. | Medium |
| [`test_live_counts_follow_authoritative_transitions_once`](../../tests/test_transactions.py#L1318) | Lifecycle transitions decrement stored-live counter once and preserve cumulative use. | High |
| [`test_reconciliation_uses_distinct_keywords_in_stored_live_tasks`](../../tests/test_transactions.py#L1392) | Reconciliation counts each normalized term once per stored-live document and preserves usage. | High |
| [`test_browse_keyword_catalogue_omits_zero_but_preserves_existing_filter`](../../tests/test_transactions.py#L1412) | Browse catalogue skips zero-live terms while retaining selected filter labels. | Medium |

## 5. Requirements traceability

A result marked Automated refers to the fresh 77-test run. Browser or operational checks marked Historical are earlier isolated observations, with their source in the changelog.

| ID | Requirement | Implementation and functions | Representative evidence | Status |
| --- | --- | --- | --- | --- |
| AUTH-01 | Signup, login, bcrypt, initial credits | [Auth routes](../../routes/auth_routes.py#L20), [create_user](../../models/user_model.py#L29) | test_existing_registration_and_login_with_real_bcrypt, test_ledger_records_bonus_debit_payout_cancellation_and_expiry | Automated |
| AUTH-02 | Revocation, expiry, separate sessions | [current_account](../../security.py#L55), [logout](../../routes/auth_routes.py#L94) | test_session_revocation_rejects_previous_cookie_and_keeps_other_devices, test_expired_and_deleted_account_sessions_are_rejected | Automated |
| AUTH-03 | CSRF and safe HTTP methods | [protect_csrf](../../security.py#L23), [forms](../../templates/_actions.html) | test_post_only_and_csrf_for_all_mutations, test_head_on_form_routes_is_read_only | Automated |
| TASK-01 | Numeric validated offer, duration, deadline and terms | [post_task](../../routes/task_routes.py#L79), [create_task](../../models/task_model.py#L49) | test_invalid_credits, test_duration_validation_persists_minutes_and_escapes_modal_text, test_posting_converts_browser_local_deadlines_to_aware_utc | Automated |
| TASK-02 | Concurrent claim, own-task exclusion and deadline | [accept_task](../../models/task_model.py#L132) | test_two_helpers_cannot_both_accept, test_overdue_task_cannot_be_browsed_or_accepted_with_worker_off | Automated |
| TASK-03 | Creator cancellation and reversal | [cancel_task](../../models/task_model.py#L180) | test_creator_can_cancel_once_and_keep_task_history, test_other_user_cannot_cancel | Automated |
| TASK-04 | Completion or incomplete resolution | [complete and incomplete](../../models/task_model.py#L155) | test_concurrent_completion_pays_once, test_incomplete_concurrent_repeat_or_complete_has_one_settlement | Automated |
| CREDIT-01 | Atomic debit/ledger/rollback | [run_transaction](../../database.py#L24), [record_credit](../../models/credit_model.py#L6) | test_task_insert_failure_rolls_back_debit_and_reference, test_retried_post_has_one_debit_and_a_stable_event_id | Automated |
| CREDIT-02 | Private history and deterministic pagination | [credit_history](../../routes/task_routes.py#L352) | test_history_scopes_filters_task_titles_and_paginates, test_existing_user_balance_has_no_fabricated_history | Automated |
| CACHE-01 | Projection consistency and repair | [initialize_discovery](../../models/task_discovery.py#L138), [expiry repair](../../models/task_model.py#L217) | test_cache_removal_failure_rolls_back_acceptance_cancellation_and_expiry, test_reconciliation_backfills_legacy_and_overdue_tasks_without_financial_writes | Automated |
| KEY-01 | Keyword validation, ranking and live counters | [normalization and counts](../../models/task_discovery.py#L37), [options](../../routes/task_routes.py#L128) | test_keyword_options_search_popularity_and_read_only_other, test_live_counts_are_rolled_back_and_underflow_is_rejected | Automated |
| QUERY-01 | Sorts, bounded pages and owner scopes | [Browse](../../routes/task_routes.py#L159), [My Tasks](../../routes/task_routes.py#L303), [get_page](../../pagination.py#L46) | test_shared_page_sizes_caps_and_last_page, test_browse_all_sorts_match_modes_clearing_and_cursor_pagination, test_my_tasks_tab_status_historical_keywords_and_ownership | Automated |
| WORKER-01 | Immediate and periodic expiry with backlog control | [worker main](../../expiry_worker.py#L9), [expire_old_tasks](../../models/task_model.py#L217) | test_cache_worker_expires_backlog_immediately_on_startup, test_worker_continues_past_failed_refunds_in_bounded_batches | Automated |
| UI-01 | Responsive, interactive picker/modal and toast feedback | [templates and scripts](CODEBASE_REFERENCE.md#5-templates-and-data-contracts) | test_private_cache_headers_toasts_and_favicon plus historical desktop/mobile Chrome | HTML automated; JS historical |
| UI-02 | Back-button and shared-tab behavior | [private_page.js](../../static/private_page.js) | Older Chrome verification, Flask route/cache and replay tests | Historical browser and automated backend |
| OPS-01 | Development launcher cleanup | [launcher main](../../run_timebank.py#L45) | Historical Windows Ctrl+C and occupied-port checks | Historical. Suite has no dedicated launcher integration test |
| OPS-02 | Read-only diagnostics and index setup | [database probe](../../test_db.py#L5), [init commands](../../app.py#L53), [log_database_failure](../../diagnostics.py#L6) | Current isolated index inventory and logged Browse failure test; probe checked in prior release | Verified locally |
| PERF-01 | Bounded reads and interaction costs | [pagination](../../pagination.py#L46), [description handler](../../routes/task_routes.py#L48) | Prior 5,000-task run and plan/count measurements | Historical fixture; live latency unverified |

Missing coverage includes concurrent duplicate signup under a uniqueness invariant, TLS at a deployment edge, MongoDB replica failover, same-fingerprint independent post retries, abnormal launcher termination with grandchildren, multi-engine browsers and physical device/assistive technology testing. The history and cost figures are not a production SLA. [Operational risk register](PROJECT_AUDIT_AND_ROADMAP.md)
