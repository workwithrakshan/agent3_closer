import asyncio
import random
import sys
from datetime import datetime, timedelta
from app.database import SessionLocal
from app.models import Lead, OutreachHistory, FollowUpQueue
from app.embedding import generate_embedding
from email_sender import send_email, is_safe_to_send, DEMO_MODE
from matcher import get_best_service, get_winning_template
from llm_client import generate_first_email, generate_followup_email

BATCH_SIZE = 20


def schedule_followups(lead_id: int, first_sent_at: datetime, db):
    """Schedule Day 3, Day 7, Day 14 follow-ups."""
    steps = [
        (3,  1, "value_add"),
        (7,  2, "case_study"),
        (14, 3, "breakup"),
    ]
    for days, step, angle in steps:
        existing = db.query(FollowUpQueue).filter(
            FollowUpQueue.lead_id == lead_id,
            FollowUpQueue.step == step
        ).first()
        if existing:
            continue

        scheduled = first_sent_at + timedelta(days=days)
        while scheduled.weekday() > 4:
            scheduled += timedelta(days=1)

        db.add(FollowUpQueue(
            lead_id=lead_id,
            step=step,
            angle=angle,
            scheduled=scheduled,
            status="PENDING"
        ))
    db.commit()
    print(f"Follow-ups scheduled for lead {lead_id}: Day 3, 7, 14")


async def send_first_emails():
    """Send first emails to all RESEARCHED leads."""
    db = SessionLocal()
    leads = db.query(Lead).filter(
        Lead.status == "RESEARCHED"
    ).order_by(Lead.scraped_at.asc()).limit(BATCH_SIZE).all()
    db.close()

    sent = 0
    skipped = 0

    for lead in leads:
        db = SessionLocal()
        try:
            lead = db.query(Lead).filter(Lead.id == lead.id).first()

            # Skip if no email
            if not lead.contact_email:
                print(f"No email for {lead.company_name} — skipping")
                lead.status = "CONTACTED"
                lead.status_updated_at = datetime.now()
                db.commit()
                skipped += 1
                continue

            # DEDUP — skip if step 0 already sent
            already = db.query(OutreachHistory).filter(
                OutreachHistory.lead_id == lead.id,
                OutreachHistory.sequence_step == 0
            ).first()
            if already:
                lead.status = "CONTACTED"
                db.commit()
                skipped += 1
                continue

            # Safety check
            safe, reason = is_safe_to_send(db)
            if not safe:
                print(f"Not safe to send: {reason}")
                db.close()
                break

            # Get best matching service
            service = get_best_service(lead)
            if not service:
                print(f"No services in DB — run insert_service.py first!")
                db.close()
                break

            # Get best winning template if available
            winning = get_winning_template(lead)

            # Generate email
            print(f"Generating email for: {lead.company_name}")
            email_data = await generate_first_email(lead, service, winning)

            # Send
            success = send_email(
                to_email=lead.contact_email,
                subject=email_data["subject"],
                body=email_data["body"]
            )

            if success:
                # Save to outreach history
                embedding = generate_embedding(email_data["body"])
                history = OutreachHistory(
                    lead_id=lead.id,
                    sequence_step=0,
                    subject=email_data["subject"],
                    body=email_data["body"],
                    sent_at=datetime.now(),
                    body_embedding=embedding
                )
                db.add(history)

                # Schedule follow-ups
                schedule_followups(lead.id, datetime.now(), db)

                # Update lead
                lead.status = "CONTACTED"
                lead.status_updated_at = datetime.now()
                lead.last_contacted_at = datetime.now()
                lead.next_followup_at = datetime.now() + timedelta(days=3)
                db.commit()
                sent += 1
                print(f"Generated + saved: {lead.company_name}")

                # Only wait if real sending — no wait in demo mode
                if not DEMO_MODE:
                    wait = random.randint(180, 300)
                    print(f"Waiting {wait}s before next email...")
                    await asyncio.sleep(wait)
            else:
                skipped += 1

        except Exception as e:
            print(f"Error for lead {lead.id}: {str(e)[:80]}")
            db.rollback()
        finally:
            db.close()

    return sent, skipped


async def process_followups():
    """Process all due follow-up emails."""
    db = SessionLocal()
    due = db.query(FollowUpQueue).filter(
        FollowUpQueue.status == "PENDING",
        FollowUpQueue.scheduled <= datetime.now()
    ).all()
    followup_ids = [f.id for f in due]
    db.close()

    sent = 0
    cancelled = 0

    for fid in followup_ids:
        db = SessionLocal()
        try:
            followup = db.query(FollowUpQueue).filter(FollowUpQueue.id == fid).first()
            if not followup:
                continue

            lead = db.query(Lead).filter(Lead.id == followup.lead_id).first()
            if not lead:
                followup.status = "CANCELLED"
                db.commit()
                continue

            # Cancel if lead replied/paused/closed
            if lead.status in ["REPLIED", "PAUSED", "CLOSED_WON", "CLOSED_LOST"]:
                followup.status = "CANCELLED"
                db.commit()
                cancelled += 1
                print(f"Cancelled follow-up for {lead.company_name} — status: {lead.status}")
                continue

            # DEDUP
            already = db.query(OutreachHistory).filter(
                OutreachHistory.lead_id == lead.id,
                OutreachHistory.sequence_step == followup.step
            ).first()
            if already:
                followup.status = "SENT"
                db.commit()
                continue

            # Safety check
            safe, reason = is_safe_to_send(db)
            if not safe:
                print(f"Not safe to send follow-up: {reason}")
                db.close()
                break

            # Get original subject
            original = db.query(OutreachHistory).filter(
                OutreachHistory.lead_id == lead.id,
                OutreachHistory.sequence_step == 0
            ).first()
            original_subject = original.subject if original else f"Following up — {lead.company_name}"

            # Generate follow-up
            print(f"Generating follow-up #{followup.step} for: {lead.company_name}")
            email_data = await generate_followup_email(
                lead=lead,
                step=followup.step,
                angle=followup.angle,
                original_subject=original_subject
            )

            # Send
            success = send_email(
                to_email=lead.contact_email,
                subject=email_data["subject"],
                body=email_data["body"]
            )

            if success:
                history = OutreachHistory(
                    lead_id=lead.id,
                    sequence_step=followup.step,
                    subject=email_data["subject"],
                    body=email_data["body"],
                    sent_at=datetime.now()
                )
                db.add(history)

                followup.status = "SENT"
                lead.follow_up_count = (lead.follow_up_count or 0) + 1
                lead.last_contacted_at = datetime.now()

                status_map = {1: "FOLLOW_UP_1", 2: "FOLLOW_UP_2", 3: "FOLLOW_UP_3"}
                lead.status = status_map.get(followup.step, lead.status)
                lead.status_updated_at = datetime.now()
                db.commit()
                sent += 1

                # Only wait in real mode
                if not DEMO_MODE:
                    await asyncio.sleep(random.randint(180, 300))

        except Exception as e:
            print(f"Follow-up error: {str(e)[:80]}")
            db.rollback()
        finally:
            db.close()

    return sent, cancelled


async def run_closer():
    """Main Agent 3 function."""
    print("Agent 3: Starting first emails...")
    first_sent, first_skipped = await send_first_emails()

    print("Agent 3: Processing due follow-ups...")
    fu_sent, fu_cancelled = await process_followups()

    result = {
        "first_emails_sent": first_sent,
        "first_emails_skipped": first_skipped,
        "followups_sent": fu_sent,
        "followups_cancelled": fu_cancelled,
        "total_sent": first_sent + fu_sent
    }
    print(f"Done: {result}")
    return result


if __name__ == "__main__":
    asyncio.run(run_closer())