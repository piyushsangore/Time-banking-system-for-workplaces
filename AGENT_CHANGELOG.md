# Agent Development Change Log

## Earlier phases recorded retrospectively

- **Configuration and transactional credits.** The earlier implementation and report show environment-based configuration, atomic balance deductions, transactional posting, completion and refunds, and 18 passing scenarios on an isolated replica set. Historical credentials were reported for manual review. The original implementation date was not recorded here.
- **Cancellation and deadlines.** The next implementation and report show soft cancellation, UTC deadlines, database-authoritative acceptance, an expiry worker, an accepted-overdue indicator, and 35 passing automated scenarios. The original implementation date was not recorded here.

## 2026-12-04 — Credit history, task authorization, and incomplete work

- **Branch and objective.** Worked on development to diagnose Browse, settle overdue accepted work safely, audit credit movements, and protect mutation routes.
- **Browse diagnosis.** The read-only Atlas check found two live tasks, both overdue, and zero eligible tasks. The deadline query ran successfully. Browse now explains its eligibility rules when empty, returns a distinct 503 on query failure, and fetches creator names in one lookup.
- **Task lifecycle and credits.** mark_incomplete() conditionally settles overdue accepted tasks. Completion, cancellation, expiry, and incomplete settlement use a single unique settlement event per task. Posting and registration record separate events. User balances and history entries commit together. Credit History reads only the signed-in user's entries and pages by timestamp and event ID.
- **Authorization and HTTP.** Existing-account checks are shared, ownership handles ObjectId and legacy string references, and mutation forms use POST with a shared session token. Login and logout rotate session state. Removed the old delete alias, the unused direct balance updater, the cancellation-only token, and repeated balance and creator lookup paths.
- **Files.** Added security.py, models/credit_model.py, templates/_actions.html, templates/credit_history.html, and this log. Updated configuration, database setup, Flask entry points, affected routes and templates, transaction tests, README.md, and AGENTS.md. No files or dependencies were removed. No dependency was added.
- **Verification.** All 51 automated tests passed on Windows Python 3.12, including the 35 earlier scenarios. The integration suite used an isolated MongoDB 8.0.18 replica set. A two-account Chrome workflow used actual Flask routes and templates for registration, payout, cancellation, expiry, incomplete refunds, filtered history, and logout. Fixture deadlines were aged only in the isolated browser database. pip check and git diff --check passed.
- **Manual actions and limits.** Run python -m flask --app app init-credit-history once per intended database for the history index. Atlas writes, index creation, and HTTPS cookie behavior were not tested against production. Historical movements and balances were not backfilled. Check the old Git credential separately and rotate or revoke it if still active.
- **Suggested commit message.** Add credit history and secure task settlement workflows

## 2026-12-04 — Follow-up verification of form methods

- **Branch and objective.** Reviewed the completed phase on development against the resubmitted requirements and checked the remaining method-handling paths.
- **Finding and fix.** Flask implicitly supports HEAD on GET routes. Registration, login, and task posting now enter their submission branches only on POST. Added a regression test for HEAD on all three forms and the posting alias. Updated the agent approval rules and corrected the README's password hashing and credit timing descriptions.
- **Verification.** All 52 automated tests passed on the isolated MongoDB 8.0.18 replica set. The two-account Chrome run above preceded this HEAD-only follow-up. No new dependencies, indexes, database changes, or setup steps were introduced by the follow-up.
- **Suggested commit message.** Restrict account and task form submissions to POST

## 2026-12-04 - Separate Atlas development database

- **Branch and configuration.** On development, set the ignored local .env and the example to timebank_db. No process, user, or machine database override was found. Updated the README launch commands to select timebank_db explicitly in both PowerShell windows.
- **Isolation and setup.** The initial CLI binding check stopped before any writes because Flask wraps the command callback. After checking the underlying callback, verified Flask, the existing index command, and the expiry worker all use timebank_db. Atlas initially listed no collections in that database. Created users, tasks, and credit_transactions, ran init-credit-history, and verified all three were empty. Each has its built-in _id_ index, and credit_transactions also has user_credit_history. The original timebank database was untouched.
- **Ledger and dashboard.** Verified the existing Credit History link in rendered dashboard HTML. The user history index supported the first page and a deep cursor page without a blocking sort, examining 21 records for 21 candidates on each. A filtered page examined 61 for 21 on the isolated fixture. The application has no task-level ledger query requiring a task_id index.
- **Expiry verification.** All 11 focused tests passed on an isolated MongoDB 8.0.18 replica set. With a 60-second interval, a previously overdue live task was refunded in about 0.33 seconds of startup. The accepted task stayed assigned and showed both creator actions. Existing tests covered restart, recurring checks, bounded backlog, atomic rollback, duplicate-refund protection, and worker-offline Browse filtering. No application code or dependencies changed.
- **Remaining manual action.** The current configured Atlas credential has broader access. Create a dedicated user with readWrite on timebank_db only and update the local URI privately. The Atlas development database held zero documents at verification. Application and worker tests ran only against the isolated replica set.
