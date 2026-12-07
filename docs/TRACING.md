# Reading a chat trace

Each submitted message, target selection, or write confirmation starts a new **Chat turn** root. The trace title reads `Chat | Miguel | <message>` (or Dana/Lena). The same conversation appears as a Langfuse session containing several distinct traces; it is never one reused trace.

## Typical research sequence

```text
Chat | Miguel | Research Northwind Traders
└─ Chat turn
   └─ Understand request and choose workflow
      ├─ Load permitted conversation context
      ├─ Classify request and rewrite search queries
      │  └─ Choose an available free-tier model
      │     ├─ Generate with gemini-4-hydrogen
      │     └─ Generate with <fallback model, if needed>
      ├─ CRM API: POST /api/entities/search
      │  ├─ Read accessible identity metadata (candidates)
      │  └─ Find accessible CRM identities (hybrid search)
      │     └─ Embed CRM identity or search query
      └─ Match requested CRM entity

Chat | Miguel | Confirm target
└─ Chat turn
   └─ Confirm selected account and contact
      └─ Sales workflow: research brief
         ├─ Recheck target identity and current access
         ├─ Gather current CRM and public evidence
         │  ├─ CRM API: GET /api/leads/l1
         │  │  └─ Read permitted lead and account (get_lead)
         │  ├─ CRM API: GET /api/accounts/a1/activities?limit=20
         │  │  └─ Read recent account activities (get_activities)
         │  └─ Search public company information (SerpApi)
         └─ Compose answer with verified source references
```

The exact tree varies by request. Independent CRM reads run concurrently; W3C context propagation keeps their server spans under the current turn. Tool reads can add further API spans while the answer is assembled. Generation observations record the actual model and token usage, including individual fallback attempts. A repair attempt remains under the same structured-output step.

For writes, look for **Extract requested CRM operations**, **Prepare exact CRM changes for approval**, and, in a separate confirmation trace, **Apply explicitly confirmed CRM changes** → **Commit confirmed CRM operation (write)**. No write span should appear before explicit approval. Four-criterion qualification appears as **Evaluate four ICP criteria**; outreach as **Draft outreach using approved claims**.

## Verification and outages

`scripts/verify_tracing.py` submits three isolated fixture turns to the real local tracing system, then checks stored observation IDs: one root per turn, every parent present in that trace, distinct traces across turns, and expected CRM children. It does not measure AI quality. `scripts/run_live_evals.py --judge` separately checks trace trees for actual model runs and attaches the advisory judge to its evaluated turn.

Old traces keep their old names and structure; new instrumentation does not rewrite history. If Langfuse is unavailable, model/CRM work still completes and chat history remains in SQLite. A failed trace-link lookup is suppressed with a cooldown. The response can retain a trace ID without a clickable URL; this does not prove that the trace reached Langfuse. The SDK exporter can drop spans during a sustained outage, so inspect the verification report after service recovery.

Authentication, settings and credential handling are excluded from tracing. Observed business functions capture synthetic CRM content and user messages. API headers/passwords/keys are not trace arguments. Local file logs contain sanitized event metadata and correlation IDs, not full prompts or credentials.
