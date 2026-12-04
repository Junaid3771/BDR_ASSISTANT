# Infrastructure setup

This is the prerequisite phase, not a finished BDR application. User has authorized the full application afterwards. No CRM database, app API, React chat, or evaluation harness is implemented yet.

## Service addresses

| Service | Address |
|---|---|
| Attu (Milvus UI) | http://localhost:8000 |
| Milvus from Windows/Python | http://127.0.0.1:19530 |
| Milvus from Attu on the same Docker network | standalone:19530 |
| Milvus health/metrics | http://localhost:9091/healthz |
| Langfuse | http://localhost:3000 |
| Langfuse MinIO S3 endpoint | http://localhost:9090 |
| Langfuse MinIO console (changed) | http://localhost:9092 |
| Planned React / FastAPI | http://localhost:5173 / http://localhost:8080 |

`standalone` is a Docker service name, not normally a Windows hostname. Attu must share its Docker network to use that name. Milvus health and REST connectivity have succeeded from this workspace.

## Start Langfuse after the port fix

In the existing `Workspace/langfuse` folder:

```powershell
docker compose up -d
docker compose ps
```

No image rebuild, volume deletion or `down -v` is needed. Only the MinIO console host port changes from 9091 to 9092; its container port stays 9001. Milvus already occupies 9091. Agent Docker access is denied by the local execution environment, so the restart must be run in your normal terminal.

In Langfuse Project Settings -> API Keys, copy the project's public and secret keys into `sales_BDR_AI_ASSIGNMENT/.env` as `LANGFUSE_PUBLIC_KEY` and `LANGFUSE_SECRET_KEY`. These are not the account login/password and not the AI gateway keys. Keep `LANGFUSE_BASE_URL=http://localhost:3000` for the Windows-hosted backend.

## Milvus collection

Collection `bdr_entity_identity_v1` has been created through the running Milvus REST API and read back as loaded, with a COSINE vector index. It is intentionally empty until real embeddings are generated from CRM identity projections.

- `config/milvus-collection.attu.json`: import template in the user's Attu JSON shape (UI import itself not tested).
- `config/milvus-collection.rest.json`: REST create schema, successfully accepted by the live server.
- `scripts/setup_milvus.ps1`: create-if-absent helper; never drops an existing collection.

| Field | Milvus type | Meaning |
|---|---|---|
| id | VarChar(128), primary, autoID false | Stable entity key such as contact:c1 |
| vector | FloatVector(768) | Identity embedding, configured gemini-embedding-001 |
| entity_type | VarChar(32) | account, contact, lead |
| entity_id | VarChar(128) | Source CRM row ID |
| account_id | VarChar(128) | Related account |
| contact_id | VarChar(128) | Related contact, empty string when absent |
| lead_id | VarChar(128) | Related lead, empty string when absent |
| segment | VarChar(128) | Cached metadata; never authoritative authorization |
| display_name | VarChar(512) | Label used for search/debugging; UI rehydrates live |
| identity_text | VarChar(4096) | Names/domain/title; no full activity history |
| source_hash | VarChar(64) | SHA256 of canonical identity projection |
| embedding_model | VarChar(128) | Provenance: gemini-embedding-001 |
| indexed_at | VarChar(40) | UTC ISO8601 timestamp |

Identity rows are per source entity: an account document does not arbitrarily pick one of multiple contacts/leads. Unused relationship fields use empty strings. Candidate combinations are resolved from live CRM joins after retrieval. Rebuild/version the collection if changing embedding model, even if dimension stays 768. Strong consistency helps visibility of upserts, but cannot replace live permission/relationship checks. No fake zero/random vectors are seeded.

## Gemini

Existing `.env` `API_KEY` is preserved and supported as an alias for `GEMINI_API_KEY`. Settings target `gemini-4-hydrogen` using the OpenAI-compatible endpoint and `gemini-embedding-001` at 768 dimensions. No paid fallback.

Official pricing lists free-tier input/output for Hydrogen and free-tier embedding input, but that does not prove the supplied project's billing tier or available quota. Model listing checks model visibility only. Confirm the project's Free tier in AI Studio before setting `GEMINI_FREE_TIER_CONFIRMED=true`; the smoke command refuses inference otherwise. No automatic billing activation. Quota errors stop calls; no account rotation.

From the assignment folder, infrastructure dependencies are installed into `.venv`. A workspace-local Python 3.12.13 runtime is in `.cache/python` because the existing Windows Store Python launcher was inaccessible. These folders are gitignored and not portable artifacts.

```powershell
.venv\Scripts\python.exe scripts\check_infrastructure.py
.venv\Scripts\python.exe scripts\check_infrastructure.py --gemini-smoke
.venv\Scripts\python.exe scripts\check_infrastructure.py --langfuse-smoke
```

The first command does no generation/embedding. The Gemini smoke sends one tiny chat and one embedding request only after the free-tier flag is true. The Langfuse smoke requires local project credentials, submits two harmless chat-turn traces grouped in `setup-smoke-conversation`, and must be verified in the UI. The scripts print statuses and dimensions, never keys or provider response bodies.

## Tracing contract

`src/bdr_assistant/observability.py` exports a decorated `trace_chat_turn` root. Each user message invokes it once; nested business functions use native `@observe()` and automatically nest beneath it. `propagate_attributes(user_id=rep_id, session_id=conversation_id)` groups traces by the actual conversation. A second message creates a new trace in the same session; a new conversation uses another session. Returning to confirm a card is another turn/trace. Persistent workflow records will link pending operations across requests.

No manual input/output mapping is added. Default decorator capture is enabled as requested. Credentials/settings/authentication headers must never be arguments or return values of observed business functions. Configuration loading and secret-handling helpers are deliberately outside tracing, preserving the user's requirement that keys remain only in .env. Flush on shutdown or smoke-test completion. Langfuse SDK v5 is selected for the user's v4 Docker images.

## Sources checked 2026-12-03

- https://aistudio.google.com/docs/models
- https://aistudio.google.com/docs/pricing
- https://aistudio.google.com/docs/openai
- https://aistudio.google.com/docs/embeddings
- https://langfuse.com/docs/observability/sdk/overview
- https://langfuse.com/docs/observability/sdk/instrumentation
- https://milvus.io/api-reference/restful/v2.6.x/v2/Collection%20(v2)/Create.md

## Latest verified status — 2026-12-03

- Milvus collection created and read back loaded/indexed. Empty pending embeddings.
- Local Python3.12.13 environment and dependencies installed; exact versions in requirements-infra.lock.txt. Python compilation and real Langfuse SDK imports pass.
- Gemini list request reached Google but returned HTTP400 INVALID_ARGUMENT / API_KEY_INVALID. Replace the existing .env API_KEY value with a valid copied AI Studio key. No generation or embedding call made.
- Langfuse health connection still fails after user-reported restart; project public/secret keys missing. Inspect startup in your normal terminal using `docker compose ps` then `docker compose logs --tail 40 minio langfuse-web langfuse-worker` from the langfuse folder. Do not post configuration dumps or secrets. No actual trace receipt verified yet.
- .env ignore rules are present. Workspace is not currently a Git repository, so git check-ignore cannot verify an active index. Do not force-add .env when initializing a repository.

## Updated target and connectivity
+Use database **Assignment_BDA** in Attu. Collection **bdr_entity_identity_v1** has now been created in that database. Both JSON files and .env/helpers target it. Select Assignment_BDA before an Attu import; UI import behavior is not verified. Earlier default-database empty collection is not used and was not deleted.
+ClickHouse's Windows host port9000 mapping has been removed to resolve the second conflict. Langfuse still connects internally to clickhouse:9000. Run docker compose up -d again; no image rebuild required.
+The updated Gemini key successfully lists gemini-4-hydrogen and gemini-embedding-001. The previous invalid-key result is superseded. Model listing is not a generation or billing-tier test.

## Application runtime update
Full local application now runs on5173/8080. Use .venv-run (the older .venv is not canonical). Three distinct rep passwords are BDR_PASSWORD_R1/R2/R3 in .env. See README for setup/login/test instructions. Langfuse keys and trace receipt are verified; each message has its own new trace, with a direct UI link. Current missing live settings: GEMINI_FREE_TIER_CONFIRMED=true after actual Free-tier verification, and SERPAPI_API_KEY. Earlier "no app implemented" and "Langfuse missing/unreachable" notes above are historical and superseded.
