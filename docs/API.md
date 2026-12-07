# API guide

Interactive request/response schemas are available at http://localhost:8080/docs. The local CRM is implemented in this project; it wraps the assignment’s SQLite records. These are functional endpoints, not static JSON mocks.

## Authentication and ownership

`POST /auth/login` accepts `username` and `password`, verifies the configured rep password and sets an HttpOnly `bdr_session` cookie. `GET /auth/me` returns the signed-in rep; `POST /auth/logout` invalidates that login session. Expired/missing sessions return401. Conversation endpoints use that authenticated identity, not a user-supplied rep ID.

CRM endpoints additionally require `X-Rep-Id`, and it must match the authenticated rep. Changing the header does not change the actor. The server reads the current rep segment and compares it with the record’s segment; contacts inherit their account’s access. Related lead/account/contact consistency is checked. Missing header returns401, mismatched identity or segment403, missing record404, invalid stage409, invalid input422.

## Assigned CRM endpoints

| Endpoint | Input | Data read or changed |
|---|---|---|
| `GET /api/leads/{lead_id}` | Lead ID | Reads `leads`, its `accounts` row and primary `contacts` row; returns the lead with account/contact context after all access checks. |
| `GET /api/contacts/{contact_id}` | Contact ID | Reads `contacts` and verifies its account; returns title, email and DNC/opt-out flags. |
| `GET /api/accounts/{account_id}/activities?limit=20` | Account ID; limit1–100 | Joins `activities` to permitted leads and consistent contacts; orders newest first; returns `items`, `limit` and `truncated`. |
| `POST /api/leads/{lead_id}/stage` | `{"stage":"Meeting Booked"}` | Updates only the permitted lead’s stage and timestamp; returns whether the stage changed. |
| `POST /api/leads/{lead_id}/notes` | `{"summary":"Exact note text"}` | Inserts one `activities` row of type `note`, linked to lead/contact and acting rep. |
| `POST /api/tasks` | `lead_id`, ISO8601 `due_at` with timezone, `description` | Inserts a task owned by the acting rep, with status `open`. It does not book a calendar event. |

Allowed stages are `New`, `Contacted`, `Interested`, `Meeting Booked`, `Disqualified`. Many records may share a segment; segment is not unique. A rep has the single segment supplied by the assignment schema.

## Write protocol

1. A chat request identifies a permitted target. Target selection approves identity only.
2. The assistant extracts requested operations into strict `UpdateIntent` JSON. Stage, note and task are independent optional operations. Missing text/time is requested only for an operation that needs it.
3. The server validates the note text, stage, due time and target, then stores a 15-minute proposal. It returns `write_confirmation`, a `proposal_id`, the exact operations, and the company, contact and current stage for review.
4. `POST /conversations/{cid}/edit-proposal` accepts `proposal_id`, optional `request_id`, and a `changes` list in the order shown on the card. Each change has an `action` and its editable fields: `stage`, `summary`, or `description` and `due_at`. The server revalidates the target and values, atomically supersedes the original proposal, and returns a new proposal ID for confirmation. The original proposal can no longer be confirmed, edited or cancelled.
5. `POST /conversations/{cid}/confirm` with `proposal_id` and `confirm:true` explicitly approves that exact proposal. `confirm:false` cancels an active proposal before approval. The server calls each corresponding CRM endpoint with `X-Confirmation-Id`, zero-based `X-Operation-Index`, and `Idempotency-Key` equal to `proposal_id:operation_index`. A stage change checks that the lead still matches the reviewed stage and version at commit.
6. Each transaction checks current access, actor, proposal status/expiry, exact operation equality, relationships and idempotency before changing rows. A forged or changed operation fails. The result and audit entry commit with the operation.

Stage, note and task transactions are separate. If a later operation fails, the response reports partial completion; retrying the same proposal replays completed operations without duplicating them. Cancelling does not undo already completed operations. A different payload under the same idempotency key returns409.

## Discovery and chat endpoints

`POST /api/entities/search` accepts1–4 queries. It builds the current permitted candidate set from SQL, refreshes changed identity vectors, searches Milvus within those exact IDs and combines lexical matches. The response also distinguishes an empty permitted catalogue from no matching candidate, so a rep with no records gets an accurate explanation. No unrestricted company catalogue reaches the model. Milvus failure produces a visible lexical-fallback warning. `POST /api/entities/validate` checks the candidate reference and metadata hash against current SQL state. These are the small additions needed to map user names to the IDs required by the assigned CRM endpoints.

`GET/POST /conversations` lists or creates conversations owned by the signed-in rep. `GET /conversations/{cid}/messages` returns their history after current permission checks. Another rep’s conversation returns404. Protected old content is withheld if access has changed.

`POST /conversations/{cid}/messages` accepts `message` and an optional `request_id`. `POST /conversations/{cid}/select` accepts `pending_id`, `candidate_ref`, optional `request_id`. `POST /conversations/{cid}/confirm` accepts `proposal_id`, `confirm`, optional `request_id`. The browser supplies fresh request IDs. Same-ID/same-payload retries replay saved results after authorization; changed payloads conflict. The normal runtime always uses live AI.

Five explicit use-case routes share these guards: `POST /assistant/{research_brief|outreach|qualification|crm_update|compliance}/{cid}`. Each takes the chat body and uses the named sales workflow for a task request. Ordinary conversation still gets a conversational response.

Responses distinguish `conversation`, `clarification`, `target_confirmation`, `answer`, `draft`, `refusal`, `write_confirmation`, `write_result`, `partial` and `error`. Sales answers carry evidence references and limitations. Provider errors remain visible and are not replaced with demo answers.

## SerpApi boundary

The server adapter calls `GET https://serpapi.com/search.json` with `engine=google`, the public company query, `num=5` and the private API key. The key never goes to the browser or model. Successful public responses are cached in `search_cache` for one hour. Errors are not cached or silently converted into claims. Malformed results, unsafe URLs and duplicates are excluded.

Only attributable first-party domain matches enter the evidence registry. Third-party results are conservatively withheld; this limits public-search recall. Synthetic `.example` CRM domains cannot establish a real company match. Missing key, quota, timeout, empty search and attribution failures appear as evidence gaps while current CRM retrieval continues. The adapter follows the [SerpApi Google Search API](https://serpapi.com/search-api), checked4December2026. Live provider verification still needs `SERPAPI_API_KEY` in `.env`.

## Persistence

`data/crm.db` contains the exact CRM seed schema plus application tables: `app_sessions`, `conversations`, `messages`, `pending`, `turn_requests`, `audit_log`, `search_cache`, `index_manifest`, and `idempotency_keys`. Login sessions, conversation histories and trace IDs have different purposes. Langfuse is observability, not the database of record for conversations or writes.
