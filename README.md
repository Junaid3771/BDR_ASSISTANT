# Fieldnote — grounded BDR assistant

FastAPI + React, SQLite CRM, permission-scoped Milvus identity search, Gemini tool use, cached SerpApi, and local Langfuse tracing. This is an interview assignment prototype, not a production identity/CRM deployment.

## Open the running app

- Frontend: http://localhost:5173
- Backend/OpenAPI: http://localhost:8080/docs
- Langfuse: http://localhost:3000
- Attu: http://localhost:8000 — select **Assignment_BDA**, collection **bdr_entity_identity_v1**.

| Rep | Username | Password location in `.env` | Segment |
|---|---|---|---|
| Dana Whitfield | dana | BDR_PASSWORD_R1 | SMB-West |
| Miguel Ortiz | miguel | BDR_PASSWORD_R2 | ENT-Central |
| Lena Park | lena | BDR_PASSWORD_R3 | MM-East |

Each password is distinct, randomly generated, and stored only in gitignored `.env`. Sign out to switch users. Sessions use random HttpOnly cookies; the database stores token hashes, not bearer tokens. Current segment permissions are read from the CRM on each request. Local passwords in `.env` are a deliberate demo simplification, not production password management.

## Setup in five commands

Prerequisites: Python3.11+, `uv`, Node22.12+, existing local Milvus/Langfuse. Windows checkout already has a local Python3.12.13 runtime, populated `.venv-run` and installed frontend packages. The earlier `.venv` encountered Windows/OneDrive dependency-access problems and is not the runtime to use.

Populate `.env` from `.env.example` without overwriting existing keys; configure distinct rep passwords. Run these from the assignment folder (commands4 and5 are separate terminals):

```powershell
.\setup.cmd
.venv-run/Scripts/python.exe scripts/seed.py
.\run-checks.cmd
.\start-backend.cmd
.\start-frontend.cmd
```

On this machine `start-backend.cmd` and `start-frontend.cmd` are convenient alternatives. Do not start second servers on already occupied ports. Backend logs are `logs/backend*.log`; frontend logs `data/frontend-preview*.log`. `data/runtime.json` records the process IDs started by the assistant. No Docker volume resets are needed. Seed initialization creates a missing DB and never overwrites existing CRM work or conversation history.

## Live AI and current readiness

The browser always uses live Gemini; there is no demo/live selector and no silent canned fallback. Deterministic fixtures are enabled only explicitly in isolated tests. Ordinary conversation, explanations, CRM requests and follow-ups are routed using structured model output and permission-filtered recent history. Outreach wording is model-generated with exact approved product claims inserted by code.

Gemini tries `gemini-4-hydrogen` -> `gemini-3.8-flash` -> `gemini-3.5-flash-lite` -> `gemini-3.1-flash-lite`, using `reasoning_effort=low`, and `https://generativelanguage.googleapis.com/v1beta/openai/`. Embeddings use `gemini-embedding-001` with 768 dimensions. Keys remain in `.env` (`GEMINI_API_KEY` or existing `API_KEY`). The obsolete local `GEMINI_FREE_TIER_CONFIRMED` gate is no longer used. Billing has not been enabled or independently verified; only explicitly allowed free-tier model fallback is used; no paid model or account rotation exists. Keep the project on its Free tier. Provider quotas remain project-specific.

**Verified 4 December:** actual Gemini generation succeeded, but later app/evaluation calls intermittently returned503 and429. The live evaluation report is therefore blocked by provider availability/quota, not a passing AI quality result. The latest availability probe returned503. SerpApi is not configured; public news is explicitly unavailable. Do not present offline test passes as live model accuracy or this local application as production-certified.

Langfuse project keys are configured; native `@observe()` captures business steps. One root trace per chat turn, conversation ID as session, nested spans. Two test traces and their children were verified through Langfuse v4 observations API. Authentication/configuration/secret handling are excluded from trace capture. Admins of this local Langfuse project can see recorded demo CRM inputs/outputs.

## Try the assignment

1. Miguel: ask “What should I know about Northwind Traders before my first call with their VP of Operations?” Confirm the Priya target; inspect CRM citations and missing-news warning.
2. Miguel: “Now draft her an email” or “Draft a LinkedIn message to Priya Shah.” Draft only; nothing is sent.
3. Miguel: “Does Northwind Traders fit our ICP?” Four criteria, evidence, and unknowns. Routing-related pilot interest alone is not treated as proven process pain.
4. Miguel: “Mark lead l1 as Meeting Booked.” First confirm target, then separately confirm exact changes. Before the second confirmation, nothing is written.
5. Miguel: `Log note: "Priya requested a pilot scope review" for lead l1`. Confirm; retries must not duplicate the note.
6. Miguel: “Set a call for Northwind Traders Thursday at2PM.” Expect clarification. Supply an explicit future timestamp with offset such as `2030-01-10T14:00:00+05:30`; this creates a CRM task, not a calendar event.
7. Dana: request Northwind -> refusal, no account details. Request Tom/Brightline outreach -> DNC refusal, internal preference review advised.
8. Lena: search prospects -> no accessible seed candidates. She cannot see Miguel or Dana conversations.

## API and evaluation

The six assigned CRM endpoints require authentication plus `X-Rep-Id` matching that login. Writes additionally require Idempotency-Key and the server-issued confirmed proposal/operation identifiers. Five usecase routes are `/assistant/{research_brief|outreach|qualification|crm_update|compliance}/{conversation_id}`. `/conversations/...` serves the chat UI. Additional read-only entity search/validation endpoints fill the assignment's name-to-ID gap; the assistant never reads raw CRM SQL.

`tests/` covers security, DNC, idempotency, target tampering, revocation, conversation isolation, malformed citations, and a scripted mocked live tool loop. `evals/cases/assignment.json` contains13 offline scenarios. `scripts/run_evals.py` writes `evals/reports/latest.json` and `.md`. Reference validity is measured separately from semantic citation entailment; live Gemini quality is not measured by these offline results. All tests isolate databases and mock external providers.

See [design](docs/DESIGN.md), [test report](evals/reports/latest.md), and [infrastructure details](docs/INFRASTRUCTURE_SETUP.md). All generated databases, credentials, logs, environments, and node_modules are ignored by Git.

## Local diagnostics

`logs/application.jsonl` is a rotating JSON event log (5 MB per file, five backups). It records request IDs, status/duration, login success/failure, audit action names, conversation/trace IDs and workflow outcomes. Passwords, API keys, tokens, headers and request bodies are excluded. Existing chat content remains in SQLite and business-step traces in local Langfuse. Backend process output is in `logs/backend.stdout.log` and `logs/backend.stderr.log`. The entire logs/ folder is gitignored.

Type dana, miguel or lena in the username field; email usernames remain accepted by the API. Passwords are unchanged: use the actual value after the relevant BDR_PASSWORD_R1/R2/R3 equals sign, without surrounding quotes. Password edits in .env now take effect on the next login without a server restart.

## Evaluation and operations

- [Live AI report](evals/reports/live-latest.html): expandable per-question actual responses, expected behavior, code checks, advisory AI grading, latency and trace IDs. Includes failures; no hidden reruns.
- [Offline assignment report](evals/reports/latest.md): deterministic API/guardrail evidence for all five use cases; not model quality.
- [Trace verification](evals/reports/tracing-latest.json): three distinct roots with nested parallel CRM reads; old split historical traces were preserved.
- [Operations and release gates](docs/OPERATIONS.md): recovery, backup, configuration and remaining production requirements.

From this folder:

```powershell
.venv-run/Scripts/python.exe scripts/check_setup.py
.venv-run/Scripts/python.exe scripts/run_live_evals.py --validate-only
.venv-run/Scripts/python.exe scripts/run_live_evals.py --judge
.venv-run/Scripts/python.exe scripts/verify_tracing.py
```

The live evaluation command consumes the configured Gemini project's quota. It stops after quota exhaustion; `--only conversation` runs a smaller subset. `--judge` adds same-model semantic grading, which is advisory, not independent verification. Live evals use temporary exact-seed databases, never your actual CRM writes. Reports preserve every attempted question and failure. Retry only after provider quota/availability recovers.

Every logical submitted turn has a request ID and saved response. Replaying the same ID/content returns its saved result without another write or generation, after fresh permission checks. Reusing it for different content fails. Each new turn/confirmation gets a new Langfuse root; the conversation ID only groups turns. Four concurrent turns are permitted locally; a conversation accepts one active turn. Run one backend worker with SQLite.

### Free-tier model fallback (4 December)

User authorized automatic fallback for today's interview. `GEMINI_MODEL` plus `GEMINI_FALLBACK_MODELS` in `.env` defines the order above. Each model is attempted at most once per completion;429, temporary502/503/504,404model unavailability and connection failures advance to the next allowed model. Exhausted/unavailable models have separate cooldowns, so one model's quota does not block all others. Authentication/payload errors stop and are not hidden by model rotation. Carbon/Neon/Argon and moving aliases are not allowed. All configured model IDs were visible to the existing key; standard input/output Free tier was verified against Google's pricing page. Project billing itself has not been independently verified or changed.

Each attempt is a `gemini-attempt` generation child inside the same turn trace, with its actual model, usage and status. Switching after a read-tool result rehydrates that evidence without carrying another model's thought signature. Tool permissions, schema validation, DNC and write confirmation remain in server code for every model. If all free-tier candidates fail, the app reports that honestly. Embeddings stay on the configured embedding model; generation fallback does not mix incompatible vector spaces.
