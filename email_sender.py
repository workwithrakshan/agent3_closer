import smtplib
import os
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from datetime import datetime
from dotenv import load_dotenv  # type: ignore

load_dotenv()

GMAIL_ADDRESS   = os.getenv("GMAIL_ADDRESS", "")
GMAIL_APP_PASS  = os.getenv("GMAIL_APP_PASSWORD", "")
DAILY_LIMIT     = int(os.getenv("DAILY_EMAIL_LIMIT", "50"))
MIN_GAP_SEC     = int(os.getenv("MIN_EMAIL_GAP_SECONDS", "180"))
SEND_HOUR_START = 8
SEND_HOUR_END   = 18

# ── SET TO False WHEN GMAIL IS CONFIGURED ──
DEMO_MODE = True


def is_safe_to_send(db) -> tuple:
    """
    Check if it's safe to send an email right now.
    Returns (True/False, reason string)
    """
    from app.models import OutreachHistory

    now = datetime.now()

    # In demo mode skip all safety checks
    if DEMO_MODE:
        return True, "OK (DEMO MODE)"

    # Check weekday (Mon=0, Fri=4)
    if now.weekday() > 4:
        return False, "Weekend — not sending"

    # Check business hours
    if not (SEND_HOUR_START <= now.hour < SEND_HOUR_END):
        return False, f"Outside business hours ({now.hour}:00)"

    # Check daily limit
    today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    sent_today = db.query(OutreachHistory).filter(
        OutreachHistory.sent_at >= today_start
    ).count()
    if sent_today >= DAILY_LIMIT:
        return False, f"Daily limit reached ({sent_today}/{DAILY_LIMIT})"

    # Check minimum gap between emails
    last_sent = db.query(OutreachHistory).order_by(
        OutreachHistory.sent_at.desc()
    ).first()
    if last_sent:
        gap = (now - last_sent.sent_at).total_seconds()
        if gap < MIN_GAP_SEC:
            return False, f"Too soon — wait {int(MIN_GAP_SEC - gap)}s"

    return True, "OK"


def send_email(to_email: str, subject: str, body: str, from_name: str = "Sales Team") -> bool:
    """
    Send email via Gmail SMTP.
    In DEMO_MODE prints to terminal instead of sending.
    Returns True if sent/printed successfully.
    """
    if not to_email or "@" not in to_email:
        print(f"Invalid email address: {to_email}")
        return False

    # Skip placeholder emails
    skip_domains = ["not_found", "pending.com", "example.com", "discovery@"]
    if any(skip in to_email.lower() for skip in skip_domains):
        print(f"Skipping placeholder email: {to_email}")
        return False

    # ── DEMO MODE — print instead of sending ──
    if DEMO_MODE:
        print(f"\n{'='*60}")
        print(f"[DEMO MODE] EMAIL GENERATED")
        print(f"TO:      {to_email}")
        print(f"SUBJECT: {subject}")
        print(f"BODY:\n{body}")
        print(f"{'='*60}\n")
        return True

    # ── REAL MODE — send via Gmail SMTP ──
    if not GMAIL_ADDRESS or not GMAIL_APP_PASS:
        print("Gmail credentials not set in .env")
        return False

    try:
        msg = MIMEMultipart("alternative")
        msg["Subject"] = subject
        msg["From"]    = f"{from_name} <{GMAIL_ADDRESS}>"
        msg["To"]      = to_email

        text_part = MIMEText(body, "plain")
        msg.attach(text_part)

        with smtplib.SMTP_SSL("smtp.gmail.com", 465) as server:
            server.login(GMAIL_ADDRESS, GMAIL_APP_PASS)
            server.sendmail(GMAIL_ADDRESS, to_email, msg.as_string())

        print(f"Email sent to: {to_email} | Subject: {subject}")
        return True

    except Exception as e:
        print(f"Email send failed to {to_email}: {str(e)[:80]}")
        return False