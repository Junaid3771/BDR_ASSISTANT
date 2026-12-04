# Assignment progress

Updated: 2026-11-28

## Scope
Personal interview assignment, separate from Webzynqo business operations. Current request: analyze requirements and explain components and final deliverables before implementation.

## Completed
Read the full body and tables of Sales_BDR_AI_Engineer_Assignment_round_2.docx through OOXML extraction. Confirmed five use cases, required Python/FastAPI/Pydantic stack, six CRM routes, SerpApi-only web retrieval, exact seed data, code-enforced guards, evaluations, and three submission documents.

## Important interpretation points
- Contacts inherit segment access through their account; activities/tasks require lead/account permission checks.
- DNC means no outreach draft on any channel; sample non-email next step must not bypass the global DNC flag.
- Thursday at 2 PM needs an explicit date and timezone; task creation is not a calendar booking.
- Seed companies use example domains; public results must not be assumed to identify those fictional accounts.
- Name resolution and confirmation protocol need documented implementation decisions.
- README setup <=5 commands; design doc <=2 pages; eval report with honest category metrics and failure explanations; >=10 original eval cases across all five use cases and >=3 guardrail cases.

## Pending
User deadline, interview timing, technical familiarity, model/API access, extra recruiter instructions. No implementation or submission artifacts created. Next: agree practical implementation scope and build incrementally with component explanations and tests.

## 2026-11-28 incremental planning
User requested small design discussions before implementation, with all development contained in this assignment folder. Created planning file at ../plan_files/sales_BDR_AI_ASSIGNMENT/plans/2026-11-28-incremental-design.md and empty development directories. First proposed slice: seeded SQLite CRM plus a permission-aware GET lead endpoint. SQLite and implementation order remain proposals awaiting feedback. UI is optional and undecided. No code, database, dependencies, or live integration created.


## Latest decisions - 2026-11-28
User confirmed SQLite with exact assignment schema and seed data; no invented base dataset needed. User wants a simple login/chat UI after backend implementation to test capabilities. This supersedes UI-undecided and SQLite-proposal status above. Current discussion: explain relational data, segment authorization, and distinction between caller header and authenticated identity. No code/database created.


## Working agreement update
Full design discussion must finish before application coding. Later implementation proceeds in small explained pieces with user review; revise plans when concerns arise. Current topic is supplied data relationships and initialization behavior. Full ten-topic discussion index recorded in current plan. No application code or database created; production readiness not claimed.


## Database acceptance and continuity
User accepted database design step; implementation still deferred until full design discussion. Next small topic: trusted caller identity before segment authorization. Recorded chained, numbered handoffs with predecessor links and LATEST.md pointer, to be generated when user requests session handoff. No handoff snapshot or code generated now.


## Access-change discussion
User accepted session identity and raised stale permissions. Plan refined (proposal): session stores identity, current SQLite rep segment governs every protected operation; recheck confirmations and protect retained model context/history after access changes. No access-change mechanism implemented or tested. Next: user review of identity versus live permissions before session mechanics.


## 2026-11-30 identity clarification
Explained supplied schema allows one segment per rep, not cumulative memberships. Multi-segment membership is a possible future extension, not selected. Consolidated proposed distinction between login sessions, owned conversations, and current database permissions in current plan. User questions are not approval to change schema or begin coding. Next: review consolidated identity proposal, then design one protected request in detail.


## 2026-11-30 identity design accepted
Verified original DOCX: one segment per rep, potentially many records. No membership table in current scope; future note only. User accepted login-session/conversation/current-permission separation. Next small discussion: GET lead behavior and related-record checks. No application code, database or runtime tests yet.


## Next-chat handoff - 2026-11-30
Created handoff 001 and LATEST pointer under ../plan_files/sales_BDR_AI_ASSIGNMENT/handoffs. Segment is not unique; preserve original rep primary key/email constraints. Membership future note removed; earlier mentions superseded. User likes read behavior, finalization next chat. Authentication versus conversation ownership remains open for explanation. No implementation.


## Continued after handoff 001
User accepted identity/conversation clarification and requested continuation. Current discussion is GET lead response shape, missing data and factual API output versus LLM answer. Historical handoff 001 is preserved; current plan/progress supersede its pending conceptual question. No code or tests.


## CRM API boundary clarification
User understands local CRM API wraps SQLite and is called by assistant tools. Re-presenting focused read/permission decisions, distinguishing mandatory assignment rules from implementation proposals. API is authoritative for segment enforcement; no model SQL or fabricated API results. No code/tests.


## Tool orchestration review - 2026-11-30
Read/permission design accepted. User raised tool exposure, MCP, parallel calls, retry/repair and framework choice. Checked primary function-calling/MCP/LangGraph docs; recorded proposal for plain bounded async tool loop with server-owned execution, API enforcement, deterministic confirmed writes and bounded independent read concurrency. MCP/LangGraph not selected or installed. Framework discussion pending user review; no code/tests.


## Workflow and model research - 2026-11-30
Reread full assignment; created supporting 2026-11-30-workflow-walkthrough.md with exact examples, proposed scoped name resolver, sequence diagrams, DB operation descriptions, conversation context, confirmation/retry logic and sourced free-model comparison. Recommend plain Python loop without MCP/LangGraph baseline. Primary free model candidate Gemini 4 Hydrogen; explicit backup Groq GPT-OSS 120B; no live access/quality benchmark, model calls or credentials used. Recommendations await user review. No app code/tests. Next small topic: lookup arguments/ambiguity/permissions.


## Free-only and name resolution reopened
User explicitly requires zero paid services. Google pricing reconfirmed free Hydrogen input/output, but user's free access and numerical project quotas remain unverified; no guarantee given. User does not approve separate lookup endpoint. Explained query over existing names/IDs is not a manually maintained mapping; assignment name-to-ID entry point is underspecified. Walkthrough status updated to make these limitations prominent. Next: agree source of record ID and verify free model project quotas. No code or paid action.


## Retrieval architecture review - 2026-12-03
Re-read original assignment to address RAG versus live multi-endpoint retrieval. Clarified assistant entry-point versus multiple CRM tool calls, actual table-backed read/write routes and selective freshness. Recommended live CRM retrieval + cached SerpApi + supplied playbook; no requirement for chunk/vector ingestion pipeline. Name-resolution interface remains unapproved. Earlier single-lead walkthrough was partial, not a one-API-per-answer design. No implementation or tests.


## Typed evidence architecture - 2026-12-03
User requests deeper integration design and questions multi-agent necessity. Recorded proposed typed API response adapters, common evidence registry/context assembler, bounded orchestrator with workflow-specific tools and deterministic gates. Specialized modules and parallel API calls do not require separate LLM agents. Required API contracts preserved; name resolution and model/framework choices still open. No implementation or tests.


## Name matching clarified by user - 2026-12-03
User proposes supplying existing entity candidates to LLM and showing a confirmation/change card before ID-based retrieval. Refined plan: permission-filtered minimal current catalogue, constrained model matching, code-validated selection, fresh recheck and server-bound IDs. All-company unrestricted context rejected as leakage risk; N-wind is a candidate, not certain alias. Small dataset can read live metadata rather than background ingestion. Route extension and UI details remain proposed. No implementation; next review matching-context/card fields.


## Permission-scoped identity index proposal - 2026-12-03
Reread assignment DOCX and saved detailed entity-discovery design: original+3 rewrites, scoped hybrid search, exact candidate-reference contracts, selection/card checks, authoritative relationships, live CRM retrieval, follow-up behavior and index refresh/failure handling. User direction replaces full-catalogue model context; implementation specifics remain proposals. Corrected source stage spelling to 'Meeting Booked'. No application code, dependencies, model calls or tests executed. Next: review matching/card fields, then remaining contracts/backend selection. Supporting file: ../plan_files/sales_BDR_AI_ASSIGNMENT/plans/2026-12-03-entity-discovery-design.md.

## Infrastructure setup and implementation authorization - 2026-12-03
User authorizes full app + React implementation, superseding planning-only restriction, but explicitly requests Milvus/Gemini/Langfuse setup first. New current plan: ../plan_files/sales_BDR_AI_ASSIGNMENT/plans/2026-12-03-infrastructure-and-app-build.md. Fixed langfuse/docker-compose.yml MinIO console host9091->9092 preserving volumes/internal ports; agent Docker daemon access denied, user reports restarted but health3000 remains unreachable.
Created actual Milvus bdr_entity_identity_v1:13fields,768-dimensional COSINE index,Strong consistency, loaded verified through REST; no vectors inserted. Attu and REST schemas saved in config/. Added .env defaults without replacing existing values; ignore patterns, local Python3.12.13/.venv, infrastructure dependencies+lock, native Langfuse decorated root/child module and infrastructure smoke scripts. Compilation and installed SDK imports pass. Google models API returns400 API_KEY_INVALID; no inference/embedding executed. Langfuse keys absent; actual trace receipt unverified. Need valid Gemini key/free-tier confirmation and Langfuse successful startup/project keys. Full CRM app/React work awaits this requested prerequisite checkpoint. See docs/INFRASTRUCTURE_SETUP.md.

## Named Milvus database and second port conflict - 2026-12-03
User explicitly selects Assignment_BDA (not default) and authorizes collection creation there. Created bdr_entity_identity_v1 in Assignment_BDA through REST, readback13fields/COSINE index; initial load state Loading. Updated .env MILVUS_DATABASE, example, Attu db_name, REST dbName, setup script and checker to use named DB. Original empty collection in default left untouched (no deletion requested). Removed ClickHouse host9000 binding from langfuse/docker-compose.yml; internal clickhouse:9000 remains valid and8123 binding unchanged. User should rerun docker compose up -d, no rebuild. PowerShell script-file policy blocks direct .ps1 invocation here; equivalent inline REST requests succeeded.
Updated Gemini key now authenticates: model list includes configured gemini-4-hydrogen and gemini-embedding-001. Earlier API_KEY_INVALID status superseded. Actual generation/embedding and project Free tier still unverified; free-tier flag remains false. No paid inference performed. Langfuse health still unavailable on last check.

## Local application implemented and verified - 2026-12-03
User authorized full implementation, installation, running frontend/backend, separate rep logins and persisted sessions/conversations. Implemented FastAPI28routes, exact DOCX-derived SQLite schema/seed, three distinct local passwords stored only .env, hashed session tokens/expiry, owned conversations/messages, expiring target/write proposals, current segment and relationship checks, DNC checks, parameterized CRM handlers, confirmed idempotent writes/audit, typed bounded model tool loop, Milvus scoped identity discovery and lexical fallback, cached SerpApi adapter, source citations, deterministic ICP and approved-claim drafts. React login/chat/cards/history/source panels created; production build passed. Milvus target remains Assignment_BDA.bdr_entity_identity_v1; no paid/generated embedding request made.
Runtime: .venv-run (Python3.12.13) is installed and used; earlier .venv suffered Windows/OneDrive package-access/reinstall problems and is not canonical. All31pytest tests pass (one upstream Starlette/httpx deprecation warning). Offline evaluation13/13 across all5usecases; refusal accuracy100%, citation-reference validity21/21, write-gate compliance100%. Semantic citation entailment/live model quality NOT measured. Tests mock providers and use isolated databases. Reports in evals/reports/latest.json and latest.md.
Started backend http://localhost:8080 and built React preview http://localhost:5173 (both hidden local processes; data/runtime.json contains launch PIDs). Vite native config loader avoids restricted parent-directory scanning; built preview avoids dev dependency scanner issue. Actual HTTP checks and separate rep logins passed. Playwright/Edge browser test passed login -> target selection -> research -> follow-up draft -> reload/history with0JSerrors; .cache/ui/login.png and chat.png visually inspected. Browser tool itself timed out; native Playwright local-app test succeeded.
Langfuse localhost3000 keys configured in .env; v4observations API verified2smoke roots with2children. Actual two-message chat returned distinct traceIDs and direct traceURLs. ConversationID is only an optional grouping/session value, NEVER the traceID; every submitted message/confirmation gets a new root. UI now includes View this turn's trace. Authentication/credentials are excluded from tracing. Credential-value scan found0authored files containing configured secrets.
Docs: README with <=5setup commands, docs/DESIGN.md (compact design), eval reports, existing infrastructure notes. Scripts: setup.cmd, start-backend.cmd, start-frontend.cmd, run-checks.cmd. Per-rep passwords in .env BDR_PASSWORD_R1/R2/R3; usernames are assignment emails. Persistent state in data/crm.db tables app_sessions/conversations/messages/pending.
Remaining live prerequisites: GEMINI_FREE_TIER_CONFIRMED is false and SERPAPI_API_KEY missing. Key/model visibility was verified, but generation/embedding and live SerpApi quality were NOT tested. Live mode explicitly blocks unconfirmed billing and reports missing web evidence; Demo mode is clearly labelled and exercises actual local CRM/permissions/history/writes without externalAI. No production-readiness claim: local password authentication, single-process coordination, limited retrieval calibration and semantic grounding remain documented limits. Next: user tests Demo UI; confirm free tier and configure SerpApi to enable/verify live pipeline, then refine observed failures.

## Login simplification and diagnostics - 2026-12-03
User accepts dropdown temporarily but requests only dana/miguel/lena labels, no rep full names/segments; removed requested assignment/demo/instruction copy and login Langfuse link. Added short username aliases while preserving email/rep-ID API compatibility. Investigated reported password failure: all three actual current .env passwords returned200 through both backend8080 and frontend5173 before edits, so original failure not reproduced. Password values preserved. Login now re-reads local .env passwords each attempt to avoid stale-process credentials; successful login resets attempt counter. Distinctpasswords/session guardrails remain.
Added gitignored logs/application.jsonl with requestIDs/status/duration, sanitized login outcomes, audit action metadata, conversation/traceID and workflow completion events. Rotates5MB with5backups; no bodies/headers/passwords/APIkeys/sessiontokens. Backend restarted, stdout/stderr now in logs/. React rebuilt.33pytest tests pass including aliases/password reload/log field exclusion. Final actual browser verification underway; no inference about the original failed login cause.
Final verification: browser confirms dropdown labels exactly dana/miguel/lena, all requested copy absent, and successful login/logout for all3users with unchanged .env password values. Browser verification caught remaining old formatter/copy after initial edit; corrected and rebuilt before handover. Wrong-password401 observed and logged. Diagnostic log scan found0configured secret values.33pytest tests and final React build pass. Backend restarted with diagnostics, frontend serving updated build. Updated screenshot .cache/ui/login-simplified.png. Original user password failure remains unreproduced; no claim about its cause.


## Live chatbot reliability and tracing - 2026-12-04
User rejected demo behavior and requested production-quality handling, live AI evals with per-question reports, and one trace per submitted message. Replaced browser mode selector/status clutter with live-only chat and typed username login. Removed obsolete free-tier confirmation flag gate; no billing setting changed. Conversational structured router handles greetings/explanations/complaints without CRM matching; permission-filtered recent history is supplied for routing, answer generation and outreach revisions. Live outreach uses typed model wording and code-inserted approved claims, with a prohibited pricing/ROI guard. Cancel/confirmation handling tightened; stale vague yes cannot approve an older proposal after intervening chat. Current access rechecked for follow-ups and cached response replay.
Added persisted turn request IDs/response replay and payload conflict checks, one active turn per conversation/four local turns overall, blank input validation, cookie security/origin configuration, sanitized exception results, database indexes, local setup checker and SQLite online backup script. Logs remain gitignored. Test fixtures are explicit and inaccessible through the normal UI, regardless of a caller submitting mode=demo.
Found actual trace split at the internal CRM HTTP boundary. Detached root context plus W3C injection/extraction fixes it; error/timeout results now keep trace links. Verified three real stored turn trees with parallel get_lead/get_contact/get_activities children and distinct roots in evals/reports/tracing-latest.json. Prior split historical traces are retained.
Verified browser auth for all three unchanged .env passwords, typed username, obsolete technical copy absent, request IDs/live mode submitted, mobile width and zero JS errors. Chat rendering portion is explicitly a UI fixture; not live model evidence. evals/reports/browser-latest.json. Setup checker passed backend/frontend/Milvus/Langfuse/database/password checks; SerpApi remains absent.
First live AI eval run:25 rows,22 provider failures (503/429),2 functional passes with judge unavailable,1 ambiguous-fixture SQL error. No passing semantic quality claim. Fixture SQL corrected; all14 fixtures subsequently validate with zero model calls. Full transcripts/checks/traces saved in live-latest JSON/MD/HTML; timestamped first-run JSON retained. Thirteen offline assignment evals pass. Latest regression suite56passed, one upstream Starlette deprecation warning. Added Operations/release-gates documentation; internet production readiness is not claimed.

## Free-tier fallback authorized for interview - 2026-12-04
User explicitly authorizes successive free-tier model fallback after quota issues. This supersedes the earlier single-model-only decision; still no paid fallback or account rotation. Official Google pricing and actual key model list verified Hydrogen,3.8Flash,3.5Flash-Lite,3.1Flash-Lite. Configured that exact order in .env; credentials preserved. Carbon/Neon/Argon excluded as paid-only. Each model attempted once per completion; per-key/per-model quota and outage cooldowns; network/429/502/503/504/404 advance; auth/payload errors stop. Typed schemas/tool authorization/DNC/write gates apply to every model. Model-specific thought signatures are not forwarded across a model switch; already-read tool evidence is rehydrated. Each attempt is a child generation span with actual model/usage/status.
Actual live fallback succeeded on gemini-3.5-flash-lite (trace c7e9e5fbf2588994d7cac1ed62d2efda), saved in evals/reports/fallback-live-check.json. Backend restart issued to apply chain; full live AI eval rerun underway. Next: collect evaluation outcomes, fix observed behavior defects, verify service status and report remaining limitations. SerpApi still needs a key; Gemini project billing tier itself remains unverified and unchanged.
