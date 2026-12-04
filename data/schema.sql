CREATE TABLE reps (
  id      TEXT PRIMARY KEY,
  name    TEXT NOT NULL,
  email   TEXT NOT NULL UNIQUE,
  segment TEXT NOT NULL              -- e.g. 'SMB-West', 'MM-East', 'ENT-Central'
);
 
CREATE TABLE accounts (
  id             TEXT PRIMARY KEY,
  name           TEXT NOT NULL,
  domain         TEXT,
  industry       TEXT,
  employee_count INTEGER,
  segment        TEXT NOT NULL
);
 
CREATE TABLE contacts (
  id              TEXT PRIMARY KEY,
  account_id      TEXT NOT NULL REFERENCES accounts(id),
  full_name       TEXT NOT NULL,
  title           TEXT,
  email           TEXT,
  do_not_contact  INTEGER NOT NULL DEFAULT 0,   -- 1 = never contact
  opted_out       INTEGER NOT NULL DEFAULT 0    -- 1 = contact has opted out
);
 
CREATE TABLE leads (
  id             TEXT PRIMARY KEY,
  account_id     TEXT NOT NULL REFERENCES accounts(id),
  contact_id     TEXT REFERENCES contacts(id),
  segment        TEXT NOT NULL,
  stage          TEXT NOT NULL CHECK (stage IN
                   ('New','Contacted','Interested','Meeting Booked','Disqualified')),
  owner_rep_id   TEXT NOT NULL REFERENCES reps(id),
  icp_fit_notes  TEXT,
  updated_at     TEXT NOT NULL                  -- ISO 8601 date
);
 
CREATE TABLE activities (
  id          TEXT PRIMARY KEY,
  lead_id     TEXT NOT NULL REFERENCES leads(id),
  contact_id  TEXT REFERENCES contacts(id),
  type        TEXT NOT NULL CHECK (type IN
                ('email_sent','email_reply','call','meeting','note')),
  occurred_at TEXT NOT NULL,                    -- ISO 8601 timestamp
  summary     TEXT NOT NULL,
  created_by  TEXT NOT NULL REFERENCES reps(id)
);
 
CREATE TABLE tasks (
  id            TEXT PRIMARY KEY,
  lead_id       TEXT NOT NULL REFERENCES leads(id),
  owner_rep_id  TEXT NOT NULL REFERENCES reps(id),
  due_at        TEXT NOT NULL,
  description   TEXT NOT NULL,
  status        TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open','done'))
);
 
-- Written by your service, not seeded.
CREATE TABLE audit_log (
  id          INTEGER PRIMARY KEY AUTOINCREMENT,
  request_id  TEXT NOT NULL,
  rep_id      TEXT NOT NULL,
  action      TEXT NOT NULL,        -- e.g. 'tool:get_lead', 'write:stage_change'
  payload     TEXT,                 -- JSON
  status      TEXT NOT NULL,        -- e.g. 'ok', 'denied', 'confirmed', 'cancelled'
  created_at  TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
 
CREATE TABLE idempotency_keys (
  key          TEXT PRIMARY KEY,
  response     TEXT NOT NULL,       -- JSON body returned the first time
  created_at   TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
 
CREATE INDEX idx_leads_segment ON leads(segment);
CREATE INDEX idx_activities_lead ON activities(lead_id);