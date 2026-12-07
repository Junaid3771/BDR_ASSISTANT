# Northwind Traders: from first call to a prepared follow-up

Miguel Ortiz is preparing an opportunity with Priya Shah, VP Operations at Northwind Traders. Across four conversations, he uses the assistant to research the account, record what he learns, organize his next actions and return prepared without repeating the background.

Open [Sales assistant](http://localhost:5173) and sign in as **miguel**. Start a new chat for each conversation below. Select **Northwind Traders ? Priya Shah** when asked. Send each prompt separately and wait for its response.

## Conversation 1 ? Understand the opportunity

Miguel has an upcoming conversation with Priya. He wants the account history and qualification gaps before deciding what to ask.

**1. Prepare for the call**

> What should I know about Northwind Traders before my first call with their VP of Operations?

Open the sources. The original November 10 call note says: ?Priya asked about pilot scope for warehouse routing and wants pricing by Q1.? This establishes interest and timing, but does not describe a specific operational problem. The original November 12 email is also available as history.

**2. Check the fit**

> Does Northwind Traders fit our ICP?

At the restored starting point, industry, employee count and leadership role meet the criteria. Recent process pain is unknown. The assistant should distinguish missing evidence from a failed criterion.

**3. Record the agreed sales stage**

> Mark lead l1 as Meeting Booked

Review the company, contact and **Interested ? Meeting Booked** on the card, then choose **Confirm**. This updates the sales stage; it does not send an invitation or create a calendar event.

**4. Prepare the outreach**

> Draft a short follow-up email to Priya Shah at Northwind Traders about the warehouse-routing pilot. Ask which dispatch handoff she would like us to understand first.

The draft stays in chat. Nothing is sent. Use approved product claims, without adding price, savings or commitments that are not in the records.

## Conversation 2 ? Capture the first discussion

Start a **new chat**. Miguel has now spoken with Priya and wants to preserve the details while they are fresh. The discussion dated December 4 reveals why the pilot matters.

**5. Save the discussion**

> Log this exact note on Northwind Traders lead l1: Discussion on 4 December 2026: Priya reports that dispatchers still re-enter routing instructions into two systems, which causes missed route updates and daily manual reconciliation. Ask how the team handles route changes after dispatch.

Read the complete text on the card and confirm it. This adds a new activity and preserves the original November history.

**6. Set the next action**

> Create a follow-up call task for Northwind Traders lead l1 at 2026-12-08T15:30:00+05:30. Use this exact task description: Speak with Priya about how route changes are handed from dispatch to the warehouse team.

Choose **Edit** on the card and refine the description to:

> Ask Priya to walk through one route change from dispatch to warehouse handoff, including who updates each system.

Choose **Review edited changes**. Check the revised description and the due time, then **Confirm**. Editing alone must not create the reminder; confirmation saves the reviewed version.

**7. Check the saved record**

> What sales stage, latest discussion note and open follow-up task are now recorded for Northwind Traders? Include the reminder's full date, time and time zone, and cite the saved records.

Expected: Meeting Booked, the December 4 discussion text, and one open reminder with the edited description and a due time of December 8, 2026 at 15:30 UTC+05:30.

## Conversation 3 ? Add what changed in the next discussion

Start another **new chat**. In the December 6 follow-up, Miguel learns which handoff breaks down and what Priya wants to examine next. He adds this information without replacing the earlier note.

**8. Add the later update**

> Log this exact note on Northwind Traders lead l1: Follow-up discussion on 6 December 2026: Priya clarified that route changes arriving after dispatch are first shared by phone, then copied into the routing system and a separate warehouse handover sheet. When the warehouse coordinator is not included in the call, the handover sheet can remain out of date until end-of-day reconciliation. Priya wants the next conversation to trace one changed route from the initial call through both updates, with the dispatch supervisor and warehouse coordinator involved. She has not yet confirmed pilot scope, budget or a purchase decision.

Review and **Confirm**. This is a second new activity, not an edit to the December 4 discussion. It adds the communication channel, the handoff failure, the people involved and a concrete next step. It also records what is still unconfirmed.

**9. Compare the discussions**

> Compare the original November 10 call note, the discussion dated December 4 and the follow-up dated December 6 for Northwind Traders. What did we know before, what new information did each discussion add, and what remains unconfirmed? Cite each note separately. Use the discussion dates written in the notes.

The answer should separate:

| Point in the relationship | What the record establishes |
| --- | --- |
| November 10 | Interest in pilot scope and Q1 pricing; no explicit process pain. |
| December 4 discussion | Duplicate entry into two systems, missed route updates and daily reconciliation. |
| December 6 follow-up | Phone-led route changes, routing-system and handover-sheet updates, a missing warehouse handoff, and the people needed for the next walkthrough. |
| Still open | Pilot scope, budget and purchase decision. No quantified savings or signed commitment. |

**10. Reassess qualification separately**

> Does Northwind Traders fit our ICP now? Explain which saved activity supports the process-pain criterion and cite it.

The supplied recent notes explicitly describe process pain. With the other three criteria unchanged, expect all four criteria to be met. The answer should cite activity evidence rather than infer pain from pilot interest alone. This is the result to verify in the next run.

## Conversation 4 ? Return prepared for the next call

Start another **new chat**. Miguel is returning to the opportunity and needs the latest context, not just a summary of the first call.

**11. Prepare an actionable brief**

> What should I know before my next call with Priya Shah at Northwind Traders? Include the current sales stage, what changed between the two recent discussions, the people Priya wants involved, and my open reminder with its full date, time and time zone. Suggest three questions grounded in the saved notes and cite the relevant records.

Check that the brief mentions the dispatch supervisor and warehouse coordinator, the phone-to-system handoff, and the existing reminder. It should still distinguish the scheduled internal task from an invitation accepted by the customer.

**12. Turn the record into a follow-up draft**

> Draft a concise follow-up email to Priya Shah at Northwind Traders. Recap the route-change handoff issue and ask whether the dispatch supervisor and warehouse coordinator can join a walkthrough of one changed route. Do not imply that pilot scope, budget or a purchase has been agreed.

Look for an **Email draft** with a short recap of the phone-to-warehouse handoff, a request for both people to join one route walkthrough, and a professional sign-off. The draft stays in chat for review.

## Optional correction before saving

> Create a follow-up call task for Northwind Traders lead l1 at 2026-12-09T10:00:00+05:30. Use this exact task description: Ask Priya who will join the route-change walkthrough.

Review the card, then choose **Cancel** if the existing reminder already covers this action. The task list should still contain one open reminder. Cancelling a proposal does not delete an existing task.

## What to check in the stored records

| Step | Expected business-data effect |
| --- | --- |
| Research, comparison and qualification | Read records; no business-row change. |
| Confirm Meeting Booked | Change `leads.stage` and `leads.updated_at` for l1. |
| Confirm December 4 discussion | Add one `activities` row; preserve the two original activities. |
| Edit the reminder | Replace the pending proposal; no task is saved yet. |
| Confirm the revised reminder | Add one open `tasks` row with the reviewed text and due time. |
| Confirm December 6 follow-up | Add another `activities` row; preserve the earlier discussion. |
| Draft email | Persist the conversation/reply in `conversations` and `messages`; no email sent. |
| Cancel optional reminder | Cancel its `pending` proposal; no additional task. |

After the complete sequence, expect four activities in total and one open task for l1, provided no other changes were made. Confirmed writes also retain proposal, audit and idempotency records.

**Dates:** the December 4 and December 6 dates above describe the discussions inside the note text. The application stamps each activity with the actual time it is saved. Running both steps today can therefore show today's date on both source labels; the separate activity IDs, full saved timestamps and note text distinguish the updates. This workflow does not backdate activity timestamps. Replace reminder due dates with future dates if running later, keeping the explicit time zone.

Share which conversations and actions you confirmed after completing the workflow. The assistant will verify the resulting rows against the starting baseline. Restoration happens only when you explicitly request it and preserves chat/audit history and unrelated records.

## API error contract

The CRM API returns errors in this shape:

```json
{"error": {"code": "...", "message": "..."}}
```

| Condition | HTTP status | Error code |
| --- | --- | --- |
| Missing `X-Rep-Id` | 401 | `MISSING_REP` |
| Record outside the authenticated rep's segment | 403 | `FORBIDDEN_SEGMENT` |
| Missing record | 404 | `NOT_FOUND` |
| Unknown sales stage | 409 | `INVALID_STAGE` |
| Invalid request data | 422 | `VALIDATION_ERROR` |

These API checks are separate from the conversational walkthrough. Authentication and explicit confirmation still apply to write requests. The UI should explain a rejected action without claiming it saved anything.
