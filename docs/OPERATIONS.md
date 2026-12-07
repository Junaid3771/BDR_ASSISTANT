# Operations and release gates

This is a hardened local assignment application. Passing local tests is not proof of production readiness. Gemini availability, independent semantic evaluation, public research and a deployment identity/hosting design remain release gates.

## Local services

Frontend http://localhost:5173, backend http://localhost:8080/docs, Langfuse http://localhost:3000, Attu http://localhost:8000. Milvus uses database `Assignment_BDA`, collection `bdr_entity_identity_v1`. Canonical Python environment: `.venv-run`.

Use `start-backend.cmd` and `start-frontend.cmd` in separate terminals when stopped. Do not launch duplicates over occupied ports. Build UI changes with `node node_modules/vite/bin/vite.js build --configLoader native` from `frontend`. Preview serves the built files. This local preview is not an internet production web server. Start backend with one worker; current concurrency coordination is process-local and SQLite-based.

`scripts/check_setup.py` checks local health, database integrity, distinct passwords, configured endpoint, Milvus collection and authenticated Langfuse access without generation calls. A configured key does not prove model availability or billing tier. `.env` is the sole credential store here and is ignored by Git. Do not copy secrets into plans, logs or reports.

## Request and failure handling

- Normal chat uses a schema-validated conversational/task router. Ordinary conversation does not retrieve candidates. Follow-ups receive permission-filtered recent history; CRM facts still come from current API reads.
- New targets require user selection. Write proposals require separate explicit confirmation. A vague yes following an unrelated exchange cannot approve an older proposal.
- Inputs are bounded; blank messages fail validation. Every UI submission includes a random request ID. Completed request replay returns the saved result after current authorization; a changed payload conflicts. Interrupted running receipts require history/proposal inspection before submitting a new request, so uncertain writes are not blindly repeated.
- Four turns may run concurrently, one per conversation. The complete workflow has a150-second deadline, provider attempts have20-second timeouts, and the model read-tool loop has four steps/six calls. Quota429 triggers a per-key, per-model cooldown (at least60seconds, honoring bounded Retry-After). It advances through the verified free-tier chain; it does not rotate keys or enable paid models. A minute cooldown is not a promise that a daily quota has reset.
- Providers can be unavailable. Model errors are shown honestly and saved with trace IDs; no fabricated demo response replaces them. Invalid JSON, unknown citations, forged target IDs and unexpected server exceptions fail safely. The reference validator does not prove semantic truth.
- Contact DNC/opt-out is enforced before and after drafting. Approved claim IDs expand to exact playbook text. Numeric ROI/pricing/guarantees cannot be smuggled into the draft's subject or other free fields. Broader semantic grounding still requires evaluation/human review.
- Milvus failure falls back to fresh permission-scoped lexical matching with a limitation notice. A missing SerpApi key means no public-news evidence; synthetic `.example` domains cannot be attributed to real companies by name alone.

## Tracing and diagnostics

Each submitted message or confirmation starts one `Chat turn` root. Internal functions use `@observe`; W3C context bridges the in-process HTTP CRM boundary, so parallel lead/contact/activity calls remain children. Conversation ID is a grouping/session value, never a reused trace ID. Errors/timeouts retain their turn link. `scripts/verify_tracing.py` verifies real stored parent IDs and distinct roots against the local Langfuse Observations API; it uses deterministic isolated model fixtures and no Gemini quota.

A Langfuse URL-resolution failure is suppressed with a60-second cooldown and cannot discard a successful answer or write result. Trace delivery during a sustained exporter outage is not guaranteed. Old split traces remain historical evidence; fixes apply to new turns. Eval judge observations attach to their evaluated turn. Authentication/configuration functions are not captured. API keys, passwords and authorization headers never enter observed arguments. Local Langfuse contains synthetic CRM/message content and should remain restricted to the local operator.

`logs/application.jsonl` rotates5MB with five backups and contains sanitized metadata. Backend stdout/stderr are in `logs/`. No bodies or credentials are logged. Unexpected errors record an error type and trace/request IDs. Raw conversations and proposals are stored in `data/crm.db`; protect this directory. Request receipts and audit rows currently need a retention policy for a longer-lived deployment.

## Backup and recovery

Run `.venv-run/Scripts/python.exe scripts/backup_database.py`. It uses SQLite's online backup API, validates integrity and writes a timestamped file under ignored `data/backups/`, without overwriting an existing backup. It does not back up `.env`. Keep credential recovery separately secured.

Before restoring, stop the backend, preserve the current database, choose a verified backup and restore using SQLite-aware tooling. Never copy a live database without its WAL state or delete Docker volumes as a recovery shortcut. Seed initialization only creates a missing database; it does not reset user conversations or writes. Schema additions are additive application tables/indexes; future destructive migrations need explicit backups and a versioned migration plan.

## Evaluation and production gates

`run-checks.cmd` runs offline tests/evals and builds the UI. `scripts/run_live_evals.py --judge` exercises real Gemini against temporary exact-seed databases. Its report distinguishes functional checks, provider failures and advisory same-model judgments. `--validate-only` checks fixture integrity without model calls; `--only` selects scenarios. Exhaustion of the configured free-model chain stops further scenarios; partial evidence is saved. Run the full suite after availability/quota recovers; do not count blocked questions as passes. Independent human review is still required for groundedness and draft quality.

Before internet deployment: replace local `.env` passwords with an identity provider or properly managed password hashes/recovery; terminate HTTPS and set `COOKIE_SECURE=true`; configure exact `ALLOWED_ORIGINS`; use an appropriate static web server; provide managed secrets, retention, tested restores, monitoring/alerts and a documented capacity target. Multi-worker scaling requires shared coordination/rate limits and a database/index maintenance plan. Add dependency/security scanning, realistic entity ambiguity/recall benchmarks, load and failure-recovery tests, calibrated semantic evaluation and provider quotas/SLA appropriate to the workload. No paid service or deployment is enabled by this setup.

References verified4December2026: [Gemini compatible endpoint and reasoning configuration](https://aistudio.google.com/docs/openai), [Langfuse trace context](https://langfuse.com/docs/observability/features/trace-ids-and-distributed-tracing). These describe integration behavior, not this project's billing tier or production certification.


Development-mode update (6 December): start-backend.cmd now runs scripts/dev_backend.py, watching source Python and.env and restarting the worker; start-frontend.cmd runs Vite dev with HMR instead of built preview. No manual build/restart is required for ordinary Python, React or CSS edits. Dependency installation and launcher changes remain manual. These are local development processes, not production serving settings.
