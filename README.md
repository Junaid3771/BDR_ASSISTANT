# Fieldnote — BDR Sales Assistant

Fieldnote helps sales reps research prospects, prepare outreach, assess account fit, and update CRM records through a conversational interface. Responses include supporting sources, and CRM changes require explicit approval.

## Features

- **Prospect research** combines current CRM records with relevant public information and displays supporting sources.
- **Outreach drafts** use approved product claims and respect do-not-contact and opt-out preferences.
- **ICP qualification** evaluates account criteria and identifies missing or conflicting evidence.
- **Reviewed CRM updates** support stage changes, notes, and reminders through editable approval cards. Retry protection prevents duplicate writes.
- **Segment-based access** limits CRM retrieval and actions to records available to the signed-in rep.
- **Persistent conversations** support follow-up questions, target selection, and source inspection.

## Architecture

```text
┌─────────────────────────────────────────────────────┐
│ React                                               │
│ Chat, target selection, approvals, and sources       │
└──────────────────────────┬──────────────────────────┘
                           ▼
┌─────────────────────────────────────────────────────┐
│ FastAPI + Python workflow                           │
│ Authentication, routing, retrieval, and validation   │
│ Model calls for interpretation and response drafting│
└──────────────────────────┬──────────────────────────┘
                           │
          ┌────────────────┼────────────────┐
          ▼                ▼                ▼
┌────────────────┐ ┌────────────────┐ ┌────────────────┐
│ CRM service    │ │ Milvus         │ │ Public search  │
│ Access checks  │ │ Company/contact│ │ Attribution    │
│ Approved writes│ │ identity search│ │ and caching    │
└────────┬───────┘ └────────────────┘ └────────────────┘
         ▼
┌────────────────┐
│ SQLite         │
│ CRM records,   │
│ chats, receipts│
└────────────────┘
```

The workflow identifies the request, resolves the intended company or contact, and retrieves permitted evidence before preparing a response. SQLite holds current CRM data and application state. Milvus supports identity matching. CRM changes pass through a separate review and approval step before the CRM service commits them. Langfuse records execution traces for inspection.

See the [design discussion](docs/DESIGN_DISCUSSION.md) for the detailed request and approval flows.

## Run locally

### First-time setup

Install Python 3.12, uv, and Node.js 22.12 or later. Configure the application using `.env.example` as a reference for `.env`, including provider credentials, service connections, and rep login passwords. Start the configured Milvus and Langfuse services. Service setup is covered in the [infrastructure guide](docs/INFRASTRUCTURE_SETUP.md).

Run these commands from `sales_BDR_AI_ASSIGNMENT` to install dependencies and initialize the database.

```powershell
.\setup.cmd
.\.venv-run\Scripts\python.exe scripts\seed.py
```

Seed initialization preserves an existing database and conversation history.

### Start the backend

In a terminal opened in `sales_BDR_AI_ASSIGNMENT`, run

```powershell
.\start-backend.cmd
```

The backend runs at http://localhost:8080. Interactive API documentation is available at http://localhost:8080/docs.

### Start the frontend

In a second terminal opened in `sales_BDR_AI_ASSIGNMENT`, run

```powershell
.\start-frontend.cmd
```

Open http://localhost:5173 and sign in with a configured rep account.

| Username | Password setting in `.env` | CRM segment |
|---|---|---|
| `dana` | `BDR_PASSWORD_R1` | SMB-West |
| `miguel` | `BDR_PASSWORD_R2` | ENT-Central |
| `lena` | `BDR_PASSWORD_R3` | MM-East |

For a guided walkthrough, see the [CRM demo](docs/CRM_DEMO.md).
