-- CRM schema — run once after terraform apply provisions RDS.
-- Connect using credentials from Secrets Manager (rds_secret_arn output).

CREATE EXTENSION IF NOT EXISTS "pgcrypto";

CREATE TABLE IF NOT EXISTS companies (
  id             UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  name           TEXT NOT NULL,
  domain         TEXT,
  vertical       TEXT CHECK (vertical IN ('Agency','Law','Accounting','Property Mgmt','Other')),
  geo_city       TEXT,
  geo_state      TEXT,
  employee_band  TEXT CHECK (employee_band IN ('1-4','5-10','11-25','26-50')),
  tech_stack_notes TEXT,
  icp_fit        TEXT CHECK (icp_fit IN ('High','Med','Low')),
  lead_source    TEXT CHECK (lead_source IN ('Cold email','LI','Referral','Inbound','Data Axle','Meta Ads','Google Ads','Website')),
  owner          TEXT NOT NULL DEFAULT 'erik',
  created_at     TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS contacts (
  id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  company_id          UUID REFERENCES companies(id),
  first_name          TEXT NOT NULL,
  last_name           TEXT,
  title               TEXT,
  email               TEXT UNIQUE NOT NULL,
  phone               TEXT,
  linkedin_url        TEXT,
  relationship_status TEXT CHECK (relationship_status IN ('New','Warm','Champion','Blocker')) NOT NULL DEFAULT 'New',
  created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS deals (
  id                   UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  company_id           UUID REFERENCES companies(id),
  primary_contact_id   UUID REFERENCES contacts(id),
  deal_name            TEXT NOT NULL,
  stage                TEXT NOT NULL DEFAULT 'Not Contacted' CHECK (stage IN (
                         'Not Contacted','Active Outreach','Engaged','Meeting Scheduled',
                         'Meeting Completed – Qualified','Proposal Sent',
                         'Closed Won','Closed Lost','Nurture / Not Now'
                       )),
  implementation_fee   NUMERIC(10,2),
  monthly_fee          NUMERIC(10,2),
  probability          NUMERIC(3,2),
  lead_score           INT CHECK (lead_score BETWEEN 1 AND 5),
  primary_pain         TEXT CHECK (primary_pain IN ('Laptop-dependent','Security','Tool Sprawl','Automation','AI')),
  urgency              TEXT CHECK (urgency IN ('High','Med','Low')),
  attempt_count        INT NOT NULL DEFAULT 0,
  last_activity_at     TIMESTAMPTZ,
  next_action          TEXT CHECK (next_action IN ('Call','Email','LI DM','Send proposal','Check-in')),
  next_action_date     DATE,
  expected_close_date  DATE,
  closed_date          DATE,
  closed_reason        TEXT,
  source               TEXT,
  created_at           TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS activities (
  id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  company_id  UUID REFERENCES companies(id),
  contact_id  UUID REFERENCES contacts(id),
  deal_id     UUID REFERENCES deals(id),
  type        TEXT CHECK (type IN ('Email','Call','VM','Text','LI DM','Note','Meeting')),
  direction   TEXT CHECK (direction IN ('Inbound','Outbound')),
  timestamp   TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  summary     TEXT,
  outcome     TEXT CHECK (outcome IN ('No response','Positive','Negative','Booked meeting'))
);

CREATE INDEX IF NOT EXISTS idx_deals_stage            ON deals(stage);
CREATE INDEX IF NOT EXISTS idx_deals_next_action_date ON deals(next_action_date);
CREATE INDEX IF NOT EXISTS idx_deals_lead_score       ON deals(lead_score);
CREATE INDEX IF NOT EXISTS idx_contacts_email         ON contacts(email);
CREATE INDEX IF NOT EXISTS idx_activities_deal_id     ON activities(deal_id);
CREATE INDEX IF NOT EXISTS idx_activities_company_id  ON activities(company_id);
