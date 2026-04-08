from fastapi import FastAPI, BackgroundTasks
from sqlalchemy import text
from app.database import Base, engine, SessionLocal
from app.models import Lead, OutreachHistory, FollowUpQueue
import asyncio

# ── DB INIT ──
with engine.connect() as conn:
    conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
    conn.commit()
Base.metadata.create_all(bind=engine)

app = FastAPI(title="Agent 3: Closer", version="1.0")

# ── STATUS TRACKER ──
agent_status = {
    "running": False,
    "message": "idle",
    "first_emails_sent": 0,
    "followups_sent": 0,
    "total_sent": 0
}
inbox_status = {
    "running": False,
    "message": "idle",
    "processed": 0
}


# ── BACKGROUND RUNNERS ──
def run_agent():
    global agent_status
    agent_status = {"running": True, "message": "Sending emails...", "first_emails_sent": 0, "followups_sent": 0, "total_sent": 0}
    try:
        from closer import run_closer
        result = asyncio.run(run_closer())
        agent_status = {"running": False, "message": "Complete", **result}
    except Exception as e:
        agent_status = {"running": False, "message": f"Error: {str(e)}", "first_emails_sent": 0, "followups_sent": 0, "total_sent": 0}


def run_inbox():
    global inbox_status
    inbox_status = {"running": True, "message": "Checking inbox...", "processed": 0}
    try:
        from inbox_monitor import run_inbox_monitor
        result = asyncio.run(run_inbox_monitor())
        inbox_status = {"running": False, "message": "Complete", "processed": result.get("processed", 0), "actions": result.get("actions", [])}
    except Exception as e:
        inbox_status = {"running": False, "message": f"Error: {str(e)}", "processed": 0}


# ── ENDPOINTS ──

@app.post("/agent3/run")
def start_agent(background_tasks: BackgroundTasks):
    """n8n calls this every hour to send emails and process follow-ups."""
    if agent_status["running"]:
        return {"status": "already_running"}
    background_tasks.add_task(run_agent)
    return {"status": "started"}


@app.get("/agent3/status")
def get_status():
    return agent_status


@app.post("/inbox/check")
def check_inbox(background_tasks: BackgroundTasks):
    """n8n calls this every 15 minutes to check for replies."""
    if inbox_status["running"]:
        return {"status": "already_running"}
    background_tasks.add_task(run_inbox)
    return {"status": "started"}


@app.get("/inbox/status")
def get_inbox_status():
    return inbox_status


@app.get("/agent3/stats")
def get_stats():
    """Full pipeline stats."""
    db = SessionLocal()
    statuses = [
        "NEW", "INVESTIGATING", "RESEARCHED", "CONTACTED",
        "FOLLOW_UP_1", "FOLLOW_UP_2", "FOLLOW_UP_3",
        "REPLIED", "PAUSED", "CLOSED_WON", "CLOSED_LOST"
    ]
    stats = {s: db.query(Lead).filter(Lead.status == s).count() for s in statuses}
    stats["TOTAL_LEADS"] = db.query(Lead).count()
    stats["TOTAL_EMAILS_SENT"] = db.query(OutreachHistory).count()
    stats["FOLLOWUPS_PENDING"] = db.query(FollowUpQueue).filter(FollowUpQueue.status == "PENDING").count()
    db.close()
    return stats


@app.get("/agent3/outreach")
def get_outreach():
    """View all sent emails."""
    db = SessionLocal()
    emails = db.query(OutreachHistory).order_by(OutreachHistory.sent_at.desc()).limit(50).all()
    db.close()
    return {
        "count": len(emails),
        "emails": [
            {
                "id": e.id,
                "lead_id": e.lead_id,
                "step": e.sequence_step,
                "subject": e.subject,
                "body": e.body,
                "sent_at": str(e.sent_at),
                "replied": e.replied,
                "reply_sentiment": e.reply_sentiment
            }
            for e in emails
        ]
    }


@app.get("/agent3/followups")
def get_followups():
    """View pending follow-up queue."""
    db = SessionLocal()
    pending = db.query(FollowUpQueue).filter(
        FollowUpQueue.status == "PENDING"
    ).order_by(FollowUpQueue.scheduled.asc()).all()
    db.close()
    return {
        "count": len(pending),
        "followups": [
            {
                "id": f.id,
                "lead_id": f.lead_id,
                "step": f.step,
                "angle": f.angle,
                "scheduled": str(f.scheduled),
                "status": f.status
            }
            for f in pending
        ]
    }
