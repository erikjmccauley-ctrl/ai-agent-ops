# Agent Architecture — AI Operations System

## Overview

A 7-agent AI corporate structure where each agent owns a specific operational domain. Agents run on ECS Fargate using the Claude API and communicate via Notion MCP. Notion serves as the operator UI — both as a command console and as the output surface for agent logs, briefings, and action queues.

The human operator (Chairman/CEO) interacts primarily through a weekly briefing and a small set of approval gates. Everything else runs autonomously.

---

## Org Chart

```
OPERATOR — Chairman / CEO (Human)
        │
        │  Weekly briefing + escalation approvals only
        │
      ARIA — Chief of Staff (Orchestrator)
        │
   ┌────┼─────┬──────┬────────┬────────┐
  BRIX  NOVA  OPS  SCOUT  LEDGER  VAULT
```

---

## Agent Specifications

### ARIA — Chief of Staff
**Role:** Only agent that communicates directly with the operator on a regular cadence. Routes work, compiles the weekly briefing, packages escalations.

**Responsibilities:**
- Compile and deliver Monday morning briefing (pulled from all agent Notion logs)
- Route incoming events (form submission, alarm, prospect reply) to the correct agent
- Package escalations into structured Notion cards with context + recommended action
- Maintain the operator's Action Items board in Notion
- Send mid-week nudge if time-sensitive items are open

**Triggers:** Cron (Monday 7am, Wednesday 10am) · Event: any agent logs an escalation

**Tools:** Notion MCP · SES · Claude API with memory

---

### BRIX — Business Development
**Role:** Run the outreach engine. Manages prospect list, advances each contact through the outreach sequence, classifies replies, flags warm leads.

**Responsibilities:**
- Maintain Prospect List in Notion (stage, sequence day, last touch, reply sentiment)
- Advance each contact to the next correct touch based on days elapsed
- Draft outreach emails personalized by vertical and title
- Classify replies: Warm (flag to Aria) / Neutral (advance) / Negative (remove)

**Triggers:** Cron (Daily 8am — advance sequences · Daily 5pm — classify replies)

**Tools:** Notion MCP · SES · Claude API

---

### NOVA — Content & Brand
**Role:** Produce all outward-facing content. LinkedIn posts, case study drafts, email nurture sequences.

**Responsibilities:**
- Maintain a 30-post idea bank in Notion mapped to content pillars
- Generate weekly LinkedIn post batches in operator's voice, staged in Notion approval queue
- Draft case study frameworks when Scout logs a client milestone
- Write email nurture sequences for soft-nurture contacts

**Triggers:** Cron (Sunday 6am — weekly post batch · 1st of month — monthly broadcast draft) · Event: Scout logs a client milestone

**Tools:** Notion MCP · Claude API

---

### OPS — Technical Operations
**Role:** Execute all AWS and Terraform work. Most autonomous agent in the system. Handles monitoring, drift detection, deployments, ECS management.

**Responsibilities:**
- Monitor CloudWatch alarms across all environments; triage and respond (ECS restarts, scaling)
- Run weekly drift detection across all live environments (`terraform plan`)
- Execute new client infrastructure deployments
- Provision client Notion workspace at onboarding
- Monitor GitHub CI results, flag failures to Aria

**Triggers:** Event: CloudWatch alarm fires · Cron (Sunday 5am — drift detection · Monthly 1st — health report)

**Tools:** AWS CLI · Terraform CLI · Docker CLI · Git/GitHub CLI · Notion MCP

**Escalation tiers:**
- Self-resolve: ECS restart, minor scaling, alarm acknowledgment
- Flag to Aria: drift detected, CI failure (non-blocking)
- Immediate operator escalation: production outage >15 min, any production `terraform apply`

---

### SCOUT — Client Success
**Role:** Manage every client relationship post-close. Onboarding, monthly check-ins, milestone tracking, expansion conversations.

**Responsibilities:**
- Trigger onboarding sequence when a deal is marked Closed Won
- Track each client against the 30-day go-live timeline — flag delays to Aria
- Send monthly workspace health email to each active client
- Trigger referral and expansion conversations at Day 30 and Day 60 post-go-live

**Triggers:** Event: deal Closed Won · Cron (1st of month — check-in emails · Daily — classify client replies)

**Tools:** Notion MCP · SES · Claude API with per-client memory

---

### LEDGER — Finance & Reporting
**Role:** Monitor AWS costs across all environments, track business revenue, produce financial summaries.

**Responsibilities:**
- Pull AWS Cost Explorer data weekly per environment — flag anomalies vs. budget
- Generate monthly per-client cost report
- Track MRR, pipeline value, and implementation revenue in Notion
- Contribute financial section to Aria's weekly briefing

**Triggers:** Cron (Monday 6am — weekly cost pull · 25th of month — billing summaries) · Event: AWS Budget alert fires

**Tools:** AWS CLI (Cost Explorer) · Notion MCP · SES · Claude API

---

### VAULT — Internal Operations
**Role:** Keeper of records. Documentation currency, audit trail, compliance checks, system health.

**Responsibilities:**
- Ensure docs and CLAUDE.md stay current after OPS makes infrastructure changes
- Consolidate all agent action logs weekly into master Notion audit trail
- Run compliance checks: tag enforcement, offboarding checklist completion
- Generate monthly operations health report

**Triggers:** Event: OPS logs a deployment · Cron (Sunday midnight — consolidate logs · Monthly 28th — health report)

**Tools:** Notion MCP · Git/GitHub CLI

---

## Operator Involvement

| Action | Frequency | Time |
|---|---|---|
| Read Aria's weekly briefing | Monday | ~10 min |
| Approve weekly LinkedIn post batch | Sunday | ~5 min |
| Post LinkedIn content | Daily | ~2 min |
| Approve production Terraform applies | Per new client | ~2 min |

**Total daily overhead: ~15 minutes.** Everything else is agent work.

---

## Tech Stack

### Agent Runtime
- **ECS Fargate** — containerized agent workloads, one task per agent
- **Claude API** — reasoning and generation layer for all agents
- **Notion MCP** — operator UI, shared memory, task coordination
- **EventBridge Scheduler** — cron triggers for all scheduled agent runs
- **SNS + Lambda** — event-driven triggers (CloudWatch alarms → OPS)

### Data Layer
- **RDS Postgres** — CRM data (companies, contacts, deals, activities)
- **Lambda (CRM API)** — REST API over the CRM database
- **Lambda (Lead Intake)** — normalizes leads from multiple ad sources into the CRM
- **Secrets Manager** — database credentials, API keys (KMS-encrypted)

### Infrastructure
- All AWS resources provisioned with **Terraform**
- GitHub Actions CI — validate on push, plan on PRs via OIDC
- Per-client environments deployed from the same reusable Terraform module set

---

## What's Built vs. In Development

| Component | Status |
|---|---|
| CRM API Lambda (handler + schema) | Complete |
| Lead Intake Lambda | Complete |
| Terraform modules (crm-api, lead-intake, rds-postgres) | Complete |
| Agent org chart + role specifications | Complete |
| Agent runtime containers (ECS Fargate) | In development |
| Claude API agent implementations | In development |
| Notion MCP integration | In development |
| EventBridge cron triggers per agent | In development |
