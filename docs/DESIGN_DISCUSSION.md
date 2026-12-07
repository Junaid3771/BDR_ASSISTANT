# Design discussion

I use a Python workflow to coordinate each request. It calls Gemini to interpret the question, assess possible CRM matches, and generate a response from retrieved evidence. The backend controls access, target selection, tool execution, and CRM updates.

## Architecture and request flow

This example follows a new CRM research request from the chat screen through target selection to the final answer.

```text
┌─────────────────────────────────────────────────────────┐
│                    REACT CHAT SCREEN                    │
│                                                         │
│  Rep asks a question                                    │
│  “Prepare me for a call with Northwind's VP of Ops.”     │
└───────────────────────────┬─────────────────────────────┘
                            │
                            ▼
┌─────────────────────────────────────────────────────────┐
│                     FASTAPI BACKEND                     │
│                                                         │
│  Authenticate the rep and validate the request           │
│  Load permitted conversation context                    │
└───────────────────────────┬─────────────────────────────┘
                            │
                            ▼
┌─────────────────────────────────────────────────────────┐
│                    PYTHON WORKFLOW                      │
│                                                         │
│  ┌───────────────────────────────────────────────────┐  │
│  │ GEMINI CALL — INTERPRET THE QUESTION               │  │
│  │                                                   │  │
│  │ Input: question, context, permitted identity hints │  │
│  │ Output: research intent, company, role, rewrites   │  │
│  └─────────────────────────┬─────────────────────────┘  │
│                            │                            │
│                            ▼                            │
│  ┌───────────────────────────────────────────────────┐  │
│  │ FIND THE COMPANY AND CONTACT                      │  │
│  │                                                   │  │
│  │ CRM provides identities accessible to this rep    │  │
│  │ Name matching and Milvus rank possible matches    │  │
│  │ Backend revalidates candidates against the CRM    │  │
│  │ Gemini assesses the matching candidates           │  │
│  └─────────────────────────┬─────────────────────────┘  │
└────────────────────────────┼────────────────────────────┘
                             │
                             ▼
┌─────────────────────────────────────────────────────────┐
│                  TARGET SELECTION CARD                  │
│                                                         │
│              Northwind Traders / Priya Shah              │
│              Rep confirms the intended target           │
└───────────────────────────┬─────────────────────────────┘
                            │
                            ▼
┌─────────────────────────────────────────────────────────┐
│                    WORKFLOW RESUMES                     │
│                                                         │
│  Recheck target identity and current permissions         │
│  Read current facts through authenticated CRM APIs      │
└───────────────────────────┬─────────────────────────────┘
                            │
              ┌─────────────┴─────────────┐
              ▼                           ▼
┌──────────────────────────┐  ┌──────────────────────────┐
│ SQLITE / CRM             │  │ PUBLIC RESEARCH          │
│                          │  │ When relevant/requested  │
│ Company and contact      │  │                          │
│ Current lead stage       │  │ SerpApi search results   │
│ Activities and notes     │  │ Attribution checks       │
│ Tasks                    │  │ Sources and evidence gaps│
└─────────────┬────────────┘  └─────────────┬────────────┘
              │                           │
              └─────────────┬─────────────┘
                            ▼
┌─────────────────────────────────────────────────────────┐
│               GEMINI CALL — COMPOSE ANSWER              │
│                                                         │
│  Use the question, retrieved evidence and playbook       │
│  Produce a research brief with source references         │
└───────────────────────────┬─────────────────────────────┘
                            │
                            ▼
┌─────────────────────────────────────────────────────────┐
│                   BACKEND VALIDATION                    │
│                                                         │
│  Validate response structure and citation IDs            │
│  Return the answer, sources and evidence gaps            │
└───────────────────────────┬─────────────────────────────┘
                            │
                            ▼
┌─────────────────────────────────────────────────────────┐
│                    REACT CHAT SCREEN                    │
│                                                         │
│               Display the answer and sources            │
└─────────────────────────────────────────────────────────┘
```

I keep target selection explicit so the rep can resolve ambiguous company or contact matches. On a follow-up about the same confirmed target, the workflow rechecks access and reads current CRM evidence before continuing. Unclear requests produce a clarification, while unsupported requests receive a scope explanation. Public prospect research can use a separate public identity and search path.

The two evidence boxes show the available sources. Public lookup depends on the request and available identity evidence. CRM-only requests use CRM evidence. Research synthesis can request additional reads through an allowlisted loop limited to four steps and six tool calls.

## Component responsibilities

| Component | Responsibility |
|---|---|
| React | Presents chat, target selection, editable change proposals, and citations. |
| FastAPI | Authenticates the rep, validates requests, and exposes chat and CRM endpoints. |
| Python workflow | Coordinates routing, retrieval, model calls, confirmations, and response validation. |
| Gemini | Interprets requests, assesses candidate matches, generates embeddings, and composes evidence-based responses. |
| Milvus | Stores identity vectors and helps rank company/contact matches within the currently permitted candidate IDs. |
| SQLite and CRM service | Hold authoritative CRM records and enforce access. SQLite also stores conversation state, proposals, audit records, and retry receipts. |
| SerpApi | Supplies public search results for attribution and relevance checks. |
| Langfuse | Records turn traces and the associated model, retrieval, and tool operations. |

I use Milvus for identity retrieval and fetch current business facts through the CRM APIs. This keeps the answer tied to the current stage, activities, and tasks. Citation validation checks that referenced sources exist in the evidence supplied to the model. Whether a sentence accurately represents its source remains a semantic evaluation concern.

## CRM change approval

I require a separate approval for the exact CRM changes. Selecting a company or contact establishes the target. The change proposal then shows the operations the rep is approving.

```text
┌───────────────────────────────────────┐
│ Rep requests a CRM change             │
│ “Mark this lead as Meeting Booked.”   │
└───────────────────┬───────────────────┘
                    ▼
┌───────────────────────────────────────┐
│ Workflow prepares an exact proposal  │
│ UI displays the proposed changes     │
└───────────────────┬───────────────────┘
                    ▼
┌───────────────────────────────────────┐
│ Rep reviews, optionally edits,       │
│ and explicitly approves the proposal │
└───────────────────┬───────────────────┘
                    ▼
┌───────────────────────────────────────┐
│ CRM service checks current access    │
│ and equality with approved operation │
└───────────────────┬───────────────────┘
                    ▼
┌───────────────────────────────────────┐
│ SQLite commits the operation         │
│ together with its retry receipt      │
└───────────────────┬───────────────────┘
                    ▼
┌───────────────────────────────────────┐
│ UI displays the recorded outcome     │
└───────────────────────────────────────┘
```

Each approved operation has an idempotency key. A retry with the same payload returns the saved result after access checks, preventing duplicate notes or tasks. Stage changes, notes, and tasks commit independently, so the workflow reports partial completion if a later operation fails.

For outreach, code checks do-not-contact and opt-out flags before generating a draft and checks them again before returning it. Approved product claims are inserted by code. The response is presented as a draft for the rep to review.
