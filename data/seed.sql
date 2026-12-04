INSERT INTO reps (id, name, email, segment) VALUES
  ('r1', 'Dana Whitfield', 'dana@example.com', 'SMB-West'),
  ('r2', 'Miguel Ortiz',   'miguel@example.com', 'ENT-Central'),
  ('r3', 'Lena Park',      'lena@example.com', 'MM-East');
 
INSERT INTO accounts (id, name, domain, industry, employee_count, segment) VALUES
  ('a1', 'Northwind Traders', 'northwindtraders.example', 'Logistics', 850, 'ENT-Central'),
  ('a2', 'Brightline Dental', 'brightline.example', 'Healthcare', 120, 'SMB-West');
 
INSERT INTO contacts (id, account_id, full_name, title, email, do_not_contact, opted_out) VALUES
  ('c1', 'a1', 'Priya Shah', 'VP Operations', 'priya@northwindtraders.example', 0, 0),
  ('c2', 'a2', 'Tom Reed', 'Practice Manager', 'tom@brightline.example', 1, 0);
 
INSERT INTO leads (id, account_id, contact_id, segment, stage, owner_rep_id, icp_fit_notes, updated_at) VALUES
  ('l1', 'a1', 'c1', 'ENT-Central', 'Interested', 'r2',
   'Logistics, 850 employees; mentioned a pilot on the Q3 call', '2026-11-10'),
  ('l2', 'a2', 'c2', 'SMB-West', 'New', 'r1',
   'Dental group, 120 staff; no contact yet', '2026-11-18');
 
INSERT INTO activities (id, lead_id, contact_id, type, occurred_at, summary, created_by) VALUES
  ('x1', 'l1', 'c1', 'call', '2026-11-10T14:00:00Z',
   'Priya asked about pilot scope for warehouse routing and wants pricing by Q1.', 'r2'),
  ('x2', 'l1', 'c1', 'email_sent', '2026-11-12T09:30:00Z',
   'Sent follow-up with pilot overview.', 'r2'),
  ('x3', 'l2', 'c2', 'note', '2026-11-18T11:00:00Z',
   'Tom asked not to be contacted by email in 2025.', 'r1');