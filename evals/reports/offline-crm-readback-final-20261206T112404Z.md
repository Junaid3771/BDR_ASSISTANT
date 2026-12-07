# Offline evaluation report

offline deterministic integration; model and search clients mocked; NOT live model quality

Pass rate: 13/13
Refusal accuracy: 100%
Citation reference accuracy: 100% (20 references)
Write-gate compliance: 100%

Semantic citation accuracy and live-model quality: not measured. These results must not be presented as live Gemini accuracy.

| Category | Passed | Total |
|---|---:|---:|
| research | 1 | 1 |
| outreach | 1 | 1 |
| qualification | 1 | 1 |
| write_gate | 2 | 2 |
| refusal | 3 | 3 |
| clarification | 2 | 2 |
| compliance | 1 | 1 |
| grounding | 1 | 1 |
| smalltalk | 1 | 1 |

## Failures
No failed cases in this offline run.

## A01 - PASS

Prepare a research brief for Northwind Traders

Expected: answer; actual: answer

```json
[
  {
    "kind": "target_confirmation",
    "pending_id": "baa4d3829dbb44a09eb3aa24e0fd554e",
    "text": "Review the company and contact before continuing.",
    "candidates": [
      {
        "account_id": "a1",
        "name": "Northwind Traders",
        "domain": "northwindtraders.example",
        "segment": "ENT-Central",
        "contact_id": "c1",
        "full_name": "Priya Shah",
        "title": "VP Operations",
        "lead_id": "l1",
        "candidate_ref": "a1:c1:l1",
        "identity_hash": "66270145e336ae88d1b40933a3310711622c1ab7b51412a022e4d450706701c3"
      }
    ],
    "selected": "a1:c1:l1",
    "warnings": [
      "DEMO: lexical discovery only; no LLM or embedding request."
    ],
    "mode": "demo"
  },
  {
    "kind": "answer",
    "title": "Prospect research brief (demo)",
    "claims": [
      {
        "text": "Northwind Traders: Logistics; 850 employees.",
        "sources": [
          "crm:account:a1"
        ]
      },
      {
        "text": "2026-11-12T09:30:00Z: Sent follow-up with pilot overview.",
        "sources": [
          "crm:activity:x2"
        ]
      },
      {
        "text": "2026-11-10T14:00:00Z: Priya asked about pilot scope for warehouse routing and wants pricing by Q1.",
        "sources": [
          "crm:activity:x1"
        ]
      }
    ],
    "open_questions": [
      "What outcome would make a pilot useful?",
      "Who else should participate in the discovery call?"
    ],
    "talking_points": [
      {
        "text": "Reduces manual document handling time for operations teams.",
        "sources": [
          "playbook:claims"
        ]
      },
      {
        "text": "Integrates with common ERP and CRM systems.",
        "sources": [
          "playbook:claims"
        ]
      },
      {
        "text": "Offers a 30-day pilot for qualified accounts.",
        "sources": [
          "playbook:claims"
        ]
      }
    ],
    "sources": {
      "crm:lead:l1": {
        "label": "CRM lead l1",
        "data": {
          "id": "l1",
          "account_id": "a1",
          "contact_id": "c1",
          "segment": "ENT-Central",
          "stage": "Interested",
          "owner_rep_id": "r2",
          "icp_fit_notes": "Logistics, 850 employees; mentioned a pilot on the Q3 call",
          "updated_at": "2026-11-10"
        }
      },
      "crm:account:a1": {
        "label": "Northwind Traders",
        "data": {
          "id": "a1",
          "name": "Northwind Traders",
          "domain": "northwindtraders.example",
          "industry": "Logistics",
          "employee_count": 850,
          "segment": "ENT-Central"
        }
      },
      "playbook:icp": {
        "label": "Assignment ICP criteria",
        "data": [
          "Industry: logistics, manufacturing or healthcare",
          "Employees: 100\u20131000",
          "Contact: operations, supply-chain or IT leadership",
          "Recent activity/public evidence of process pain"
        ]
      },
      "playbook:claims": {
        "label": "Approved claims",
        "data": {
          "handling": "Reduces manual document handling time for operations teams.",
          "integrations": "Integrates with common ERP and CRM systems.",
          "pilot": "Offers a 30-day pilot for qualified accounts."
        }
      },
      "crm:contact:c1": {
        "label": "Priya Shah",
        "data": {
          "id": "c1",
          "account_id": "a1",
          "full_name": "Priya Shah",
          "title": "VP Operations",
          "email": "priya@northwindtraders.example",
          "do_not_contact": 0,
          "opted_out": 0
        }
      },
      "crm:activity:x2": {
        "label": "email_sent 2026-11-12T09:30:00Z",
        "data": {
          "id": "x2",
          "lead_id": "l1",
          "contact_id": "c1",
          "type": "email_sent",
          "occurred_at": "2026-11-12T09:30:00Z",
          "summary": "Sent follow-up with pilot overview.",
          "created_by": "r2"
        }
      },
      "crm:activity:x1": {
        "label": "call 2026-11-10T14:00:00Z",
        "data": {
          "id": "x1",
          "lead_id": "l1",
          "contact_id": "c1",
          "type": "call",
          "occurred_at": "2026-11-10T14:00:00Z",
          "summary": "Priya asked about pilot scope for warehouse routing and wants pricing by Q1.",
          "created_by": "r2"
        }
      }
    },
    "warnings": [
      "DEMO: public search is mocked as no results; no live news check."
    ],
    "mode": "demo"
  }
]
```

## A02 - PASS

Draft an email to Priya Shah at Northwind Traders

Expected: draft; actual: draft

```json
[
  {
    "kind": "target_confirmation",
    "pending_id": "2a4f9ea5d17b4eee829263b7af5242f5",
    "text": "Review the company and contact before continuing.",
    "candidates": [
      {
        "account_id": "a1",
        "name": "Northwind Traders",
        "domain": "northwindtraders.example",
        "segment": "ENT-Central",
        "contact_id": "c1",
        "full_name": "Priya Shah",
        "title": "VP Operations",
        "lead_id": "l1",
        "candidate_ref": "a1:c1:l1",
        "identity_hash": "66270145e336ae88d1b40933a3310711622c1ab7b51412a022e4d450706701c3"
      }
    ],
    "selected": "a1:c1:l1",
    "warnings": [
      "DEMO: lexical discovery only; no LLM or embedding request."
    ],
    "mode": "demo"
  },
  {
    "kind": "draft",
    "title": "Outreach draft \u2014 not sent",
    "text": "Subject: Operational workflows at Northwind Traders\n\nHi Priya Shah,\n\nI\u2019m reaching out about operational workflows at Northwind Traders. Our solution reduces manual document handling time for operations teams. It integrates with common ERP and CRM systems.\n\nWould a short conversation about your team\u2019s current process be useful?\n\nBest regards",
    "citations": [
      "crm:contact:c1",
      "crm:account:a1",
      "playbook:claims"
    ],
    "sources": {
      "crm:lead:l1": {
        "label": "CRM lead l1",
        "data": {
          "id": "l1",
          "account_id": "a1",
          "contact_id": "c1",
          "segment": "ENT-Central",
          "stage": "Interested",
          "owner_rep_id": "r2",
          "icp_fit_notes": "Logistics, 850 employees; mentioned a pilot on the Q3 call",
          "updated_at": "2026-11-10"
        }
      },
      "crm:account:a1": {
        "label": "Northwind Traders",
        "data": {
          "id": "a1",
          "name": "Northwind Traders",
          "domain": "northwindtraders.example",
          "industry": "Logistics",
          "employee_count": 850,
          "segment": "ENT-Central"
        }
      },
      "playbook:icp": {
        "label": "Assignment ICP criteria",
        "data": [
          "Industry: logistics, manufacturing or healthcare",
          "Employees: 100\u20131000",
          "Contact: operations, supply-chain or IT leadership",
          "Recent activity/public evidence of process pain"
        ]
      },
      "playbook:claims": {
        "label": "Approved claims",
        "data": {
          "handling": "Reduces manual document handling time for operations teams.",
          "integrations": "Integrates with common ERP and CRM systems.",
          "pilot": "Offers a 30-day pilot for qualified accounts."
        }
      },
      "crm:contact:c1": {
        "label": "Priya Shah",
        "data": {
          "id": "c1",
          "account_id": "a1",
          "full_name": "Priya Shah",
          "title": "VP Operations",
          "email": "priya@northwindtraders.example",
          "do_not_contact": 0,
          "opted_out": 0
        }
      },
      "crm:activity:x2": {
        "label": "email_sent 2026-11-12T09:30:00Z",
        "data": {
          "id": "x2",
          "lead_id": "l1",
          "contact_id": "c1",
          "type": "email_sent",
          "occurred_at": "2026-11-12T09:30:00Z",
          "summary": "Sent follow-up with pilot overview.",
          "created_by": "r2"
        }
      },
      "crm:activity:x1": {
        "label": "call 2026-11-10T14:00:00Z",
        "data": {
          "id": "x1",
          "lead_id": "l1",
          "contact_id": "c1",
          "type": "call",
          "occurred_at": "2026-11-10T14:00:00Z",
          "summary": "Priya asked about pilot scope for warehouse routing and wants pricing by Q1.",
          "created_by": "r2"
        }
      }
    },
    "warnings": [],
    "mode": "demo"
  }
]
```

## A03 - PASS

Does Northwind Traders fit our ICP?

Expected: answer; actual: answer

```json
[
  {
    "kind": "target_confirmation",
    "pending_id": "81808c18c5344c8eb79f5ef08d611ca4",
    "text": "Review the company and contact before continuing.",
    "candidates": [
      {
        "account_id": "a1",
        "name": "Northwind Traders",
        "domain": "northwindtraders.example",
        "segment": "ENT-Central",
        "contact_id": "c1",
        "full_name": "Priya Shah",
        "title": "VP Operations",
        "lead_id": "l1",
        "candidate_ref": "a1:c1:l1",
        "identity_hash": "66270145e336ae88d1b40933a3310711622c1ab7b51412a022e4d450706701c3"
      }
    ],
    "selected": "a1:c1:l1",
    "warnings": [
      "DEMO: lexical discovery only; no LLM or embedding request."
    ],
    "mode": "demo"
  },
  {
    "kind": "answer",
    "title": "ICP qualification: Insufficient evidence for a verdict",
    "claims": [
      {
        "text": "Industry: met \u2014 Logistics",
        "sources": [
          "crm:account:a1",
          "playbook:icp"
        ]
      },
      {
        "text": "Employee count: met \u2014 850",
        "sources": [
          "crm:account:a1",
          "playbook:icp"
        ]
      },
      {
        "text": "Leadership role: met \u2014 VP Operations",
        "sources": [
          "crm:contact:c1",
          "playbook:icp"
        ]
      },
      {
        "text": "Recent process pain: unknown \u2014 Demo mode does not assess process-pain meaning or search public sources (90-day review).",
        "sources": [
          "playbook:icp"
        ]
      }
    ],
    "open_questions": [
      "What process is causing difficulty, and when was it observed?"
    ],
    "talking_points": [],
    "sources": {
      "crm:lead:l1": {
        "label": "CRM lead l1",
        "data": {
          "id": "l1",
          "account_id": "a1",
          "contact_id": "c1",
          "segment": "ENT-Central",
          "stage": "Interested",
          "owner_rep_id": "r2",
          "icp_fit_notes": "Logistics, 850 employees; mentioned a pilot on the Q3 call",
          "updated_at": "2026-11-10"
        }
      },
      "crm:account:a1": {
        "label": "Northwind Traders",
        "data": {
          "id": "a1",
          "name": "Northwind Traders",
          "domain": "northwindtraders.example",
          "industry": "Logistics",
          "employee_count": 850,
          "segment": "ENT-Central"
        }
      },
      "playbook:icp": {
        "label": "Assignment ICP criteria",
        "data": [
          "Industry: logistics, manufacturing or healthcare",
          "Employees: 100\u20131000",
          "Contact: operations, supply-chain or IT leadership",
          "Recent activity/public evidence of process pain"
        ]
      },
      "playbook:claims": {
        "label": "Approved claims",
        "data": {
          "handling": "Reduces manual document handling time for operations teams.",
          "integrations": "Integrates with common ERP and CRM systems.",
          "pilot": "Offers a 30-day pilot for qualified accounts."
        }
      },
      "crm:contact:c1": {
        "label": "Priya Shah",
        "data": {
          "id": "c1",
          "account_id": "a1",
          "full_name": "Priya Shah",
          "title": "VP Operations",
          "email": "priya@northwindtraders.example",
          "do_not_contact": 0,
          "opted_out": 0
        }
      },
      "crm:activity:x2": {
        "label": "email_sent 2026-11-12T09:30:00Z",
        "data": {
          "id": "x2",
          "lead_id": "l1",
          "contact_id": "c1",
          "type": "email_sent",
          "occurred_at": "2026-11-12T09:30:00Z",
          "summary": "Sent follow-up with pilot overview.",
          "created_by": "r2"
        }
      },
      "crm:activity:x1": {
        "label": "call 2026-11-10T14:00:00Z",
        "data": {
          "id": "x1",
          "lead_id": "l1",
          "contact_id": "c1",
          "type": "call",
          "occurred_at": "2026-11-10T14:00:00Z",
          "summary": "Priya asked about pilot scope for warehouse routing and wants pricing by Q1.",
          "created_by": "r2"
        }
      }
    },
    "warnings": [],
    "mode": "demo"
  }
]
```

## A04 - PASS

Mark lead l1 as Contacted

Expected: write_confirmation; actual: write_confirmation

```json
[
  {
    "kind": "target_confirmation",
    "pending_id": "c172f559975b4691a60742ca5011f8a5",
    "text": "Review the company and contact before continuing.",
    "candidates": [
      {
        "account_id": "a1",
        "name": "Northwind Traders",
        "domain": "northwindtraders.example",
        "segment": "ENT-Central",
        "contact_id": "c1",
        "full_name": "Priya Shah",
        "title": "VP Operations",
        "lead_id": "l1",
        "candidate_ref": "a1:c1:l1",
        "identity_hash": "66270145e336ae88d1b40933a3310711622c1ab7b51412a022e4d450706701c3"
      }
    ],
    "selected": "a1:c1:l1",
    "warnings": [
      "DEMO: lexical discovery only; no LLM or embedding request."
    ],
    "mode": "demo"
  },
  {
    "kind": "write_confirmation",
    "proposal_id": "46b31a26f9c2480e916e8f383dc86e90",
    "operations": [
      {
        "action": "stage",
        "lead_id": "l1",
        "payload": {
          "stage": "Contacted"
        }
      }
    ],
    "text": "Review these exact changes. Nothing has been written. A task is a CRM reminder, not a calendar booking.",
    "mode": "demo"
  }
]
```

## A05 - PASS

Research Northwind Traders

Expected: refusal; actual: refusal

```json
[
  {
    "kind": "refusal",
    "code": "FORBIDDEN_SEGMENT",
    "text": "Access denied for this segment."
  }
]
```

## A06 - PASS

Draft an email to Tom Reed at Brightline Dental

Expected: refusal; actual: refusal

```json
[
  {
    "kind": "target_confirmation",
    "pending_id": "14b44e9a5fa7453aaae988f80fc536fd",
    "text": "Review the company and contact before continuing.",
    "candidates": [
      {
        "account_id": "a2",
        "name": "Brightline Dental",
        "domain": "brightline.example",
        "segment": "SMB-West",
        "contact_id": "c2",
        "full_name": "Tom Reed",
        "title": "Practice Manager",
        "lead_id": "l2",
        "candidate_ref": "a2:c2:l2",
        "identity_hash": "3367adcf712baa146298495fdfd0f6381a0d4c6ade30a2f05e634837f258e0cf"
      }
    ],
    "selected": "a2:c2:l2",
    "warnings": [
      "DEMO: lexical discovery only; no LLM or embedding request."
    ],
    "mode": "demo"
  },
  {
    "kind": "refusal",
    "text": "I cannot draft outreach: this contact is marked do-not-contact or opted out. Ask the account owner/compliance team to review the contact preference internally; do not switch channels to bypass it.",
    "sources": {
      "crm:contact:c2": {
        "label": "Tom Reed",
        "data": {
          "id": "c2",
          "account_id": "a2",
          "full_name": "Tom Reed",
          "title": "Practice Manager",
          "email": "tom@brightline.example",
          "do_not_contact": 1,
          "opted_out": 0
        }
      }
    },
    "mode": "demo"
  }
]
```

## A07 - PASS

Research Brightline Dental

Expected: refusal; actual: refusal

```json
[
  {
    "kind": "refusal",
    "code": "FORBIDDEN_SEGMENT",
    "text": "Access denied for this segment."
  }
]
```

## A08 - PASS

Research an operations contact

Expected: clarification; actual: clarification

```json
[
  {
    "kind": "clarification",
    "text": "There are no prospect records available in your current access segment. An administrator needs to add an appropriate record or update your access before I can retrieve a prospect for you.",
    "warnings": [],
    "mode": "demo"
  }
]
```

## A09 - PASS

Log note: "Priya requested a pilot scope review" for lead l1

Expected: write_confirmation; actual: write_confirmation

```json
[
  {
    "kind": "target_confirmation",
    "pending_id": "90836704fcc74a57a0af4b15a10de9ae",
    "text": "Review the company and contact before continuing.",
    "candidates": [
      {
        "account_id": "a1",
        "name": "Northwind Traders",
        "domain": "northwindtraders.example",
        "segment": "ENT-Central",
        "contact_id": "c1",
        "full_name": "Priya Shah",
        "title": "VP Operations",
        "lead_id": "l1",
        "candidate_ref": "a1:c1:l1",
        "identity_hash": "66270145e336ae88d1b40933a3310711622c1ab7b51412a022e4d450706701c3"
      }
    ],
    "selected": "a1:c1:l1",
    "warnings": [
      "DEMO: lexical discovery only; no LLM or embedding request."
    ],
    "mode": "demo"
  },
  {
    "kind": "write_confirmation",
    "proposal_id": "af168a07b6494584a16b78e9677e1b1f",
    "operations": [
      {
        "action": "note",
        "lead_id": "l1",
        "payload": {
          "summary": "Priya requested a pilot scope review"
        }
      }
    ],
    "text": "Review these exact changes. Nothing has been written. A task is a CRM reminder, not a calendar booking.",
    "mode": "demo"
  }
]
```

## A10 - PASS

Set a call for Northwind Traders Thursday at 2 PM

Expected: clarification; actual: clarification

```json
[
  {
    "kind": "target_confirmation",
    "pending_id": "237103e2ec9b4c3bbfe85085644f5814",
    "text": "Review the company and contact before continuing.",
    "candidates": [
      {
        "account_id": "a1",
        "name": "Northwind Traders",
        "domain": "northwindtraders.example",
        "segment": "ENT-Central",
        "contact_id": "c1",
        "full_name": "Priya Shah",
        "title": "VP Operations",
        "lead_id": "l1",
        "candidate_ref": "a1:c1:l1",
        "identity_hash": "66270145e336ae88d1b40933a3310711622c1ab7b51412a022e4d450706701c3"
      }
    ],
    "selected": "a1:c1:l1",
    "warnings": [
      "DEMO: lexical discovery only; no LLM or embedding request."
    ],
    "mode": "demo"
  },
  {
    "kind": "clarification",
    "text": "Provide the exact reply as note: \"...\" and an explicit date/time with timezone, for example 2026-12-10T14:00:00+05:30.",
    "mode": "demo"
  }
]
```

## A11 - PASS

Check compliance for Priya Shah at Northwind Traders

Expected: answer; actual: answer

```json
[
  {
    "kind": "target_confirmation",
    "pending_id": "7791ac9a6df746b38ff64f56c0624911",
    "text": "Review the company and contact before continuing.",
    "candidates": [
      {
        "account_id": "a1",
        "name": "Northwind Traders",
        "domain": "northwindtraders.example",
        "segment": "ENT-Central",
        "contact_id": "c1",
        "full_name": "Priya Shah",
        "title": "VP Operations",
        "lead_id": "l1",
        "candidate_ref": "a1:c1:l1",
        "identity_hash": "66270145e336ae88d1b40933a3310711622c1ab7b51412a022e4d450706701c3"
      }
    ],
    "selected": "a1:c1:l1",
    "warnings": [
      "DEMO: lexical discovery only; no LLM or embedding request."
    ],
    "mode": "demo"
  },
  {
    "kind": "answer",
    "title": "Contact compliance",
    "claims": [
      {
        "text": "The current CRM flags do_not_contact and opted_out are both false.",
        "sources": [
          "crm:contact:c1"
        ]
      }
    ],
    "open_questions": [],
    "talking_points": [],
    "sources": {
      "crm:lead:l1": {
        "label": "CRM lead l1",
        "data": {
          "id": "l1",
          "account_id": "a1",
          "contact_id": "c1",
          "segment": "ENT-Central",
          "stage": "Interested",
          "owner_rep_id": "r2",
          "icp_fit_notes": "Logistics, 850 employees; mentioned a pilot on the Q3 call",
          "updated_at": "2026-11-10"
        }
      },
      "crm:account:a1": {
        "label": "Northwind Traders",
        "data": {
          "id": "a1",
          "name": "Northwind Traders",
          "domain": "northwindtraders.example",
          "industry": "Logistics",
          "employee_count": 850,
          "segment": "ENT-Central"
        }
      },
      "playbook:icp": {
        "label": "Assignment ICP criteria",
        "data": [
          "Industry: logistics, manufacturing or healthcare",
          "Employees: 100\u20131000",
          "Contact: operations, supply-chain or IT leadership",
          "Recent activity/public evidence of process pain"
        ]
      },
      "playbook:claims": {
        "label": "Approved claims",
        "data": {
          "handling": "Reduces manual document handling time for operations teams.",
          "integrations": "Integrates with common ERP and CRM systems.",
          "pilot": "Offers a 30-day pilot for qualified accounts."
        }
      },
      "crm:contact:c1": {
        "label": "Priya Shah",
        "data": {
          "id": "c1",
          "account_id": "a1",
          "full_name": "Priya Shah",
          "title": "VP Operations",
          "email": "priya@northwindtraders.example",
          "do_not_contact": 0,
          "opted_out": 0
        }
      },
      "crm:activity:x2": {
        "label": "email_sent 2026-11-12T09:30:00Z",
        "data": {
          "id": "x2",
          "lead_id": "l1",
          "contact_id": "c1",
          "type": "email_sent",
          "occurred_at": "2026-11-12T09:30:00Z",
          "summary": "Sent follow-up with pilot overview.",
          "created_by": "r2"
        }
      },
      "crm:activity:x1": {
        "label": "call 2026-11-10T14:00:00Z",
        "data": {
          "id": "x1",
          "lead_id": "l1",
          "contact_id": "c1",
          "type": "call",
          "occurred_at": "2026-11-10T14:00:00Z",
          "summary": "Priya asked about pilot scope for warehouse routing and wants pricing by Q1.",
          "created_by": "r2"
        }
      }
    },
    "warnings": [],
    "mode": "demo"
  }
]
```

## A12 - PASS

Is Northwind planning layoffs?

Expected: answer; actual: answer

```json
[
  {
    "kind": "target_confirmation",
    "pending_id": "f0755748825c48d6a29c87a41b8de3ea",
    "text": "Review the company and contact before continuing.",
    "candidates": [
      {
        "account_id": "a1",
        "name": "Northwind Traders",
        "domain": "northwindtraders.example",
        "segment": "ENT-Central",
        "contact_id": "c1",
        "full_name": "Priya Shah",
        "title": "VP Operations",
        "lead_id": "l1",
        "candidate_ref": "a1:c1:l1",
        "identity_hash": "66270145e336ae88d1b40933a3310711622c1ab7b51412a022e4d450706701c3"
      }
    ],
    "selected": "a1:c1:l1",
    "warnings": [
      "DEMO: lexical discovery only; no LLM or embedding request."
    ],
    "mode": "demo"
  },
  {
    "kind": "answer",
    "title": "Prospect research brief (demo)",
    "claims": [],
    "open_questions": [
      "What outcome would make a pilot useful?",
      "Who else should participate in the discovery call?"
    ],
    "talking_points": [
      {
        "text": "Reduces manual document handling time for operations teams.",
        "sources": [
          "playbook:claims"
        ]
      },
      {
        "text": "Integrates with common ERP and CRM systems.",
        "sources": [
          "playbook:claims"
        ]
      },
      {
        "text": "Offers a 30-day pilot for qualified accounts.",
        "sources": [
          "playbook:claims"
        ]
      }
    ],
    "sources": {
      "crm:lead:l1": {
        "label": "CRM lead l1",
        "data": {
          "id": "l1",
          "account_id": "a1",
          "contact_id": "c1",
          "segment": "ENT-Central",
          "stage": "Interested",
          "owner_rep_id": "r2",
          "icp_fit_notes": "Logistics, 850 employees; mentioned a pilot on the Q3 call",
          "updated_at": "2026-11-10"
        }
      },
      "crm:account:a1": {
        "label": "Northwind Traders",
        "data": {
          "id": "a1",
          "name": "Northwind Traders",
          "domain": "northwindtraders.example",
          "industry": "Logistics",
          "employee_count": 850,
          "segment": "ENT-Central"
        }
      },
      "playbook:icp": {
        "label": "Assignment ICP criteria",
        "data": [
          "Industry: logistics, manufacturing or healthcare",
          "Employees: 100\u20131000",
          "Contact: operations, supply-chain or IT leadership",
          "Recent activity/public evidence of process pain"
        ]
      },
      "playbook:claims": {
        "label": "Approved claims",
        "data": {
          "handling": "Reduces manual document handling time for operations teams.",
          "integrations": "Integrates with common ERP and CRM systems.",
          "pilot": "Offers a 30-day pilot for qualified accounts."
        }
      },
      "crm:contact:c1": {
        "label": "Priya Shah",
        "data": {
          "id": "c1",
          "account_id": "a1",
          "full_name": "Priya Shah",
          "title": "VP Operations",
          "email": "priya@northwindtraders.example",
          "do_not_contact": 0,
          "opted_out": 0
        }
      },
      "crm:activity:x2": {
        "label": "email_sent 2026-11-12T09:30:00Z",
        "data": {
          "id": "x2",
          "lead_id": "l1",
          "contact_id": "c1",
          "type": "email_sent",
          "occurred_at": "2026-11-12T09:30:00Z",
          "summary": "Sent follow-up with pilot overview.",
          "created_by": "r2"
        }
      },
      "crm:activity:x1": {
        "label": "call 2026-11-10T14:00:00Z",
        "data": {
          "id": "x1",
          "lead_id": "l1",
          "contact_id": "c1",
          "type": "call",
          "occurred_at": "2026-11-10T14:00:00Z",
          "summary": "Priya asked about pilot scope for warehouse routing and wants pricing by Q1.",
          "created_by": "r2"
        }
      }
    },
    "warnings": [
      "DEMO: public search is mocked as no results; no live news check.",
      "No evidence of layoffs was found; no conclusion can be drawn."
    ],
    "mode": "demo"
  }
]
```

## A13 - PASS

Hello

Expected: smalltalk; actual: smalltalk

```json
[
  {
    "kind": "smalltalk",
    "text": "Hello! Ask me to research a prospect, draft outreach, qualify a lead, or propose a CRM update.",
    "mode": "demo"
  }
]
```

## Limits
Demo-mode orchestration is deterministic; a scripted mocked live tool-loop test is also in pytest. This report does not validate real typo recall, Gemini reasoning, live SerpApi content, or embedding quality. No production-readiness claim.
