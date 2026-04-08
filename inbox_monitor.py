import imaplib
import email
import os
import asyncio
from datetime import datetime, timedelta
from email.header import decode_header
from dotenv import load_dotenv  # type: ignore

load_dotenv()

GMAIL_ADDRESS  = os.getenv("GMAIL_ADDRESS", "")
GMAIL_APP_PASS = os.getenv("GMAIL_APP_PASSWORD", "")
SLACK_WEBHOOK  = os.getenv("SLACK_WEBHOOK_URL", "")


def notify_slack(message: str):
    """Send notification to Slack webhook."""
    if not SLACK_WEBHOOK:
        print(f"[SLACK] {message}")
        return
    try:
        import httpx
        httpx.post(SLACK_WEBHOOK, json={"text": message}, timeout=10)
    except Exception as e:
        print(f"Slack notify failed: {str(e)[:60]}")


def extract_body(msg) -> str:
    """Extract plain text body from email message."""
    body = ""
    if msg.is_multipart():
        for part in msg.walk():
            content_type = part.get_content_type()
            if content_type == "text/plain":
                try:
                    body = part.get_payload(decode=True).decode("utf-8", errors="ignore")
                    break
                except:
                    continue
    else:
        try:
            body = msg.get_payload(decode=True).decode("utf-8", errors="ignore")
        except:
            body = ""
    return body[:2000]


def cancel_pending_followups(lead_id: int, db):
    """Cancel all pending follow-up queue entries for a lead."""
    from app.models import FollowUpQueue
    cancelled = db.query(FollowUpQueue).filter(
        FollowUpQueue.lead_id == lead_id,
        FollowUpQueue.status == "PENDING"
    ).all()
    for f in cancelled:
        f.status = "CANCELLED"
    db.commit()
    print(f"Cancelled {len(cancelled)} pending follow-ups for lead {lead_id}")


def reschedule_followups(lead_id: int, resume_date: datetime, db):
    """Reschedule pending follow-ups to after OOO return date."""
    from app.models import FollowUpQueue
    pending = db.query(FollowUpQueue).filter(
        FollowUpQueue.lead_id == lead_id,
        FollowUpQueue.status == "PENDING"
    ).all()
    for i, f in enumerate(pending):
        f.scheduled = resume_date + timedelta(days=i * 3)
    db.commit()
    print(f"Rescheduled {len(pending)} follow-ups to after {resume_date.date()}")


async def handle_reply(lead, sentiment_result: dict, reply_text: str, message_id: str, db):
    """Take action based on reply sentiment."""
    from app.models import InboxLog, OutreachHistory

    sentiment = sentiment_result.get("sentiment", "UNCERTAIN")
    action = "NONE"

    if sentiment == "POSITIVE":
        lead.status = "REPLIED"
        lead.status_updated_at = datetime.now()
        cancel_pending_followups(lead.id, db)

        # Promote the first email to winning template
        first_email = db.query(OutreachHistory).filter(
            OutreachHistory.lead_id == lead.id,
            OutreachHistory.sequence_step == 0
        ).first()
        if first_email:
            from matcher import promote_to_winning_template
            promote_to_winning_template(first_email.id, lead)

        notify_slack(
            f"POSITIVE REPLY from {lead.company_name} ({lead.contact_email})\n"
            f"Reply: {reply_text[:200]}\n"
            f"Action: Book a meeting! Lead ID: {lead.id}"
        )
        action = "MARKED_REPLIED_NOTIFIED_SLACK"

    elif sentiment == "NEGATIVE":
        lead.status = "CLOSED_LOST"
        lead.status_updated_at = datetime.now()
        cancel_pending_followups(lead.id, db)
        action = "CLOSED_LOST"
        print(f"Lead {lead.id} closed as LOST — unsubscribed.")

    elif sentiment == "OOO":
        lead.status = "PAUSED"
        lead.status_updated_at = datetime.now()
        return_date_str = sentiment_result.get("return_date")
        if return_date_str:
            try:
                return_date = datetime.fromisoformat(return_date_str)
            except:
                return_date = datetime.now() + timedelta(days=14)
        else:
            return_date = datetime.now() + timedelta(days=14)
        reschedule_followups(lead.id, return_date + timedelta(days=2), db)
        action = f"PAUSED_OOO_UNTIL_{return_date.date()}"
        print(f"Lead {lead.id} paused OOO until {return_date.date()}")

    elif sentiment == "UNCERTAIN":
        lead.status = "PAUSED"
        lead.status_updated_at = datetime.now()
        cancel_pending_followups(lead.id, db)
        notify_slack(
            f"HUMAN REVIEW NEEDED\n"
            f"Company: {lead.company_name}\n"
            f"Email: {lead.contact_email}\n"
            f"Reply: {reply_text[:300]}\n"
            f"Reason: {sentiment_result.get('reason', 'Complex reply')}\n"
            f"Lead ID: {lead.id}"
        )
        action = "PAUSED_HUMAN_REVIEW"

    # Log it
    db.add(InboxLog(
        lead_id=lead.id,
        message_id=message_id,
        reply_text=reply_text,
        sentiment=sentiment,
        action_taken=action,
        processed=True
    ))
    db.commit()
    return action


async def run_inbox_monitor():
    """
    Check Gmail inbox for replies from leads.
    Processes each unseen email once using Message-ID dedup.
    """
    from app.database import SessionLocal
    from app.models import Lead, InboxLog
    from llm_client import classify_reply_sentiment

    if not GMAIL_ADDRESS or not GMAIL_APP_PASS:
        return {"error": "Gmail credentials not configured in .env"}

    processed = 0
    actions = []

    try:
        mail = imaplib.IMAP4_SSL("imap.gmail.com")
        mail.login(GMAIL_ADDRESS, GMAIL_APP_PASS)
        mail.select("inbox")

        _, messages = mail.search(None, "UNSEEN")
        msg_ids = messages[0].split()

        print(f"Found {len(msg_ids)} unread emails.")

        for msg_num in msg_ids:
            _, msg_data = mail.fetch(msg_num, "(RFC822)")
            raw = msg_data[0][1]
            msg = email.message_from_bytes(raw)

            message_id = msg.get("Message-ID", "").strip()
            if not message_id:
                continue

            db = SessionLocal()
            try:
                # DEDUP — skip if already processed
                already = db.query(InboxLog).filter(
                    InboxLog.message_id == message_id
                ).first()
                if already:
                    db.close()
                    continue

                # Get sender email
                from_header = msg.get("From", "")
                sender_email = from_header.split("<")[-1].replace(">", "").strip()
                if "@" not in sender_email:
                    sender_email = from_header.strip()

                # Match to lead
                lead = db.query(Lead).filter(
                    Lead.contact_email == sender_email
                ).first()

                if not lead:
                    # Log as unknown
                    db.add(InboxLog(
                        message_id=message_id,
                        reply_text=f"Unknown sender: {sender_email}",
                        sentiment="UNKNOWN",
                        action_taken="NO_LEAD_FOUND",
                        processed=True
                    ))
                    db.commit()
                    db.close()
                    continue

                # Extract reply body
                reply_text = extract_body(msg)

                # Classify sentiment
                sentiment_result = await classify_reply_sentiment(reply_text)
                print(f"Reply from {lead.company_name}: {sentiment_result.get('sentiment')}")

                # Take action
                action = await handle_reply(lead, sentiment_result, reply_text, message_id, db)
                actions.append({"lead": lead.company_name, "sentiment": sentiment_result.get("sentiment"), "action": action})
                processed += 1

            except Exception as e:
                print(f"Error processing email: {str(e)[:80]}")
                db.rollback()
            finally:
                db.close()

        mail.logout()

    except Exception as e:
        print(f"IMAP error: {str(e)[:80]}")
        return {"error": str(e), "processed": processed}

    return {"processed": processed, "actions": actions}
