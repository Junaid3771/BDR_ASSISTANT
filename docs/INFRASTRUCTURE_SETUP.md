# Infrastructure setup

## Local service addresses

| Service | Host address |
|---|---|
| React application | http://localhost:5173 |
| FastAPI | http://localhost:8080/docs |
| Langfuse | http://localhost:3000 |
| Attu | http://localhost:8000 |
| Milvus REST / gRPC | http://127.0.0.1:19530 |
| Milvus health | http://localhost:9091/healthz |
| Langfuse MinIO S3 / console | http://localhost:9090 / http://localhost:9092 |

Attu uses `standalone:19530` when it shares Milvus?s Docker network. That service hostname is not the Windows backend address.

## Docker services

Start Docker Desktop and the existing Milvus stack. From `Workspace/langfuse`, run `docker compose up -d`, followed by `docker compose ps`. No image rebuild or volume deletion is required for port mappings.

Langfuse?s MinIO console maps host9092 to container9001 because Milvus uses host9091. ClickHouse does not publish host9000; Langfuse reaches `clickhouse:9000` internally. Existing volumes retain project and trace data.

Place project `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY` and `LANGFUSE_BASE_URL=http://localhost:3000` in the assignment `.env`. These are project API credentials, not account login credentials. SDK flushing occurs at CLI completion and backend shutdown.

## Milvus

Database: **Assignment_BDA**. Collection: **bdr_entity_identity_v1**. Select that database in Attu; do not use `default`.

- [Attu schema](../config/milvus-collection.attu.json): import template; the UI import itself is not part of the automated verification.
- [REST schema](../config/milvus-collection.rest.json): accepted by the live Milvus server in the recorded setup.
- `scripts/setup_milvus.ps1`: create-if-absent helper; does not drop existing data.

The collection has 13 fields: primary VarChar `id`, FloatVector `vector` (768), and `entity_type`, `entity_id`, `account_id`, `contact_id`, `lead_id`, `segment`, `display_name`, `identity_text`, `source_hash`, `embedding_model`, `indexed_at`. It uses COSINE similarity and Strong consistency.

Each indexed identity is a live candidate combination, for example `a1:c1:l1`; multiple leads or contacts remain distinguishable. Only names/domain/title are embedded. The current permission-filtered SQL candidate set constrains vector search by ID, and retrieved candidates are revalidated against live SQL metadata. Cached segment values never authorize access. Changed metadata refreshes on discovery requests. Changing embedding model requires a new/rebuilt index, even if its dimension is unchanged. No fake vectors are used.

Live evaluations use **bdr_entity_identity_v1_eval** in the same named database, with temporary SQLite fixtures. They do not write application CRM data.

## Gemini and SerpApi

`GEMINI_API_KEY` (or `API_KEY`) authenticates to the Google endpoint. Generation uses `https://generativelanguage.googleapis.com/v1beta/openai/`; `GEMINI_MODEL` and `GEMINI_FALLBACK_MODELS` configure the explicit free-tier allowlist described in the README. Embedding uses the native Google embedContent endpoint with 768 dimensions. No local free-tier confirmation flag is required. Check billing/quota in AI Studio; no script enables billing.

Set `SERPAPI_API_KEY` in `.env` and restart the backend to enable public search. The adapter uses [SerpApi?s Google Search API](https://serpapi.com/search-api), requests up to five organic results, caches successful responses for one hour, validates result types/URLs and returns an evidence gap on failures. Queries contain public company metadata, not private notes. A configured key still needs a successful live test. `.example` seed domains intentionally prevent attribution of unrelated real-company news.

## Verify

Use `.venv-run/Scripts/python.exe scripts/check_setup.py` for health, configuration, database integrity, collection and Langfuse project checks without AI calls. Use `scripts/verify_tracing.py` to verify actual stored trace trees without consuming Gemini quota. Use `scripts/run_live_evals.py --judge` for actual model evaluations and read the generated report.

The canonical environment is `.venv-run`; local runtime and packages are not portable submission artifacts. Follow the README?s setup commands on a fresh machine. Keep `.env`, logs, database files and backups out of version control.
