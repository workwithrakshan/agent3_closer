# Agent 3: The Closer

Picks up RESEARCHED leads, matches them to services using vector similarity,
generates personalized emails using LLM, sends via Gmail, schedules follow-ups,
and monitors inbox for replies.

## Setup

```bash
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
```

## Configure .env
- GMAIL_ADDRESS = your Gmail
- GMAIL_APP_PASSWORD = 16-char App Password from:
  myaccount.google.com → Security → 2-Step Verification → App Passwords
- ANYTHINGLLM_TOKEN = your token
- SLACK_WEBHOOK_URL = optional, for reply notifications

## Start
```
uvicorn main:app --host 0.0.0.0 --port 8003 --reload
```

## Endpoints
- POST /agent3/run       → send emails to RESEARCHED leads + process follow-ups
- GET  /agent3/status    → check if running
- GET  /agent3/stats     → full pipeline stats
- GET  /agent3/outreach  → all sent emails
- GET  /agent3/followups → pending follow-up queue
- POST /inbox/check      → check Gmail for replies
- GET  /inbox/status     → inbox monitor status

## Email Flow
Day 0:  First email (personalized pitch based on Intel Brief + matched service)
Day 3:  Follow-up 1 — value_add angle
Day 7:  Follow-up 2 — case_study angle
Day 14: Follow-up 3 — breakup email

## Reply Handling
POSITIVE   → status=REPLIED, cancel follow-ups, notify Slack, promote email to winning_templates
NEGATIVE   → status=CLOSED_LOST, cancel follow-ups
OOO        → status=PAUSED, reschedule follow-ups after return date
UNCERTAIN  → status=PAUSED, cancel follow-ups, notify Slack for human review

## n8n Triggers
Agent 3:      Every hour (8am-6pm weekdays) → POST /agent3/run
Inbox Monitor: Every 15 minutes             → POST /inbox/check
