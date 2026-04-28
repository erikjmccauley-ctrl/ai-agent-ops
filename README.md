# AI Agent Ops

AWS-native AI operations system built on Claude API and ECS Fargate. Seven specialized agents handle business development, content, infrastructure ops, client success, finance, and internal records — each running autonomously on its own cadence with Notion as the operator UI.

**Status:** Infrastructure layer complete · Agent implementation in active development

---

## System Overview

```
OPERATOR — Chairman / CEO (Human)
        │
      ARIA — Chief of Staff (Orchestrator)
        │
   ┌────┼─────┬──────┬────────┬────────┐
  BRIX  NOVA  OPS  SCOUT  LEDGER  VAULT
```

| Agent | Domain | Primary trigger |
|---|---|---|
| ARIA | Chief of Staff — routes work, compiles weekly briefing | Cron + escalation events |
| BRIX | Business Development — outreach sequences, reply classification | Cron daily |
| NOVA | Content & Brand — weekly LinkedIn posts, case studies, email sequences | Cron weekly |
| OPS | Technical Operations — CloudWatch monitoring, Terraform drift, ECS management | Event + cron |
| SCOUT | Client Success — onboarding, monthly check-ins, milestone tracking | Event + cron |
| LEDGER | Finance — AWS cost tracking, MRR, per-client billing summaries | Cron weekly |
| VAULT | Internal Ops — audit trail, documentation currency, compliance checks | Event + cron |

Full agent specifications: [`docs/agent-architecture.md`](docs/agent-architecture.md)

---

## Architecture

```
EventBridge Scheduler / CloudWatch Events
        │
        ▼
  ECS Fargate (one task per agent)
        │
        ├── Claude API  →  reasoning + generation
        ├── Notion MCP  →  operator UI, shared task boards, audit logs
        ├── SES         →  outbound email (outreach, client check-ins, briefings)
        └── AWS CLI     →  infrastructure ops (OPS agent only)

Data Layer:
  RDS Postgres  ←→  Lambda CRM API  ←→  Lambda Lead Intake
```

---

## What's in This Repo

### Lambda Functions

**`lambda/crm-api/`** — REST API over the CRM database (RDS Postgres). Auto-initializes schema on first run. Agents use this to read and write companies, contacts, deals, and activities.

| Endpoint | Methods |
|---|---|
| `/deals` | GET (with stage/date filters), POST |
| `/deals/{id}` | GET, PATCH |
| `/companies` | POST |
| `/companies/{id}` | GET, PATCH |
| `/contacts` | POST |
| `/contacts/{id}` | GET, PATCH |
| `/activities` | GET, POST |

**`lambda/lead-intake/`** — Normalizes inbound leads from multiple sources and upserts into the CRM. Auto-creates company → contact → deal on first contact.

Supported sources:
- Generic JSON `{ first_name, last_name, email, company, source }`
- Meta Lead Ads (webhook format)
- Google Ads (lead form format)
- Batch import `{ leads: [...] }`

### Terraform Modules

**`terraform/modules/crm-api/`** — Lambda function + API Gateway HTTP API + IAM role (least privilege: Secrets Manager + KMS + VPC + CloudWatch) + CloudWatch log group (KMS-encrypted, 30-day retention).

**`terraform/modules/lead-intake/`** — Same pattern as crm-api, configured for the intake function.

**`terraform/modules/rds-postgres/`** — RDS Postgres instance inside the VPC. SSL enforced. Master credentials managed by Secrets Manager. KMS-encrypted storage. Multi-AZ optional.

---

## AWS Services Used

| Service | Purpose |
|---|---|
| ECS Fargate | Agent runtime containers |
| Lambda | CRM API + lead intake |
| RDS Postgres | CRM data store |
| API Gateway (HTTP) | HTTPS endpoint over Lambda |
| Secrets Manager | DB credentials + API keys (KMS-encrypted) |
| CloudWatch Logs | Lambda + agent execution logs |
| EventBridge Scheduler | Cron triggers for all agents |
| SNS | Alarm routing to OPS agent |
| SES | Outbound email (briefings, outreach, client comms) |
| KMS | Encryption at rest for secrets, logs, and database |
| IAM | Least-privilege execution roles per Lambda/agent |

---

## Data Model

```
companies
  └── contacts (FK: company_id)
  └── deals    (FK: company_id, primary_contact_id)
       └── activities (FK: company_id, contact_id, deal_id)
```

Deal stages: `Not Contacted → Active Outreach → Engaged → Meeting Scheduled → Meeting Completed – Qualified → Proposal Sent → Closed Won / Closed Lost / Nurture`

---

## Part of the AWS Small Business Secure Stack

The base infrastructure (VPC, ECS, ECR, KMS, CloudTrail, Backup) is deployed at [erikjmccauley-ctrl/AWS-Small-Business-Secure-Stack](https://github.com/erikjmccauley-ctrl/AWS-Small-Business-Secure-Stack). This repo is the application and agent layer built on top of it.
