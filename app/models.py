from sqlalchemy import Column, Integer, String, Text, Boolean, DateTime, Float
from sqlalchemy.sql import func
from pgvector.sqlalchemy import Vector
from app.database import Base


class Lead(Base):
    __tablename__ = "leads"

    id                      = Column(Integer, primary_key=True, index=True)
    linkedin_url            = Column(String, unique=True, nullable=False)
    contact_email           = Column(String, unique=True, nullable=True)
    company_website         = Column(String, nullable=True)
    company_name            = Column(String, nullable=True)
    industry                = Column(String, nullable=True)
    company_size            = Column(String, nullable=True)
    location                = Column(String, nullable=True)
    established_year        = Column(String, nullable=True)
    headquarters            = Column(String, nullable=True)
    branches                = Column(String, nullable=True)
    company_description     = Column(Text, nullable=True)
    description_vector      = Column(Vector(384), nullable=True)
    contact_name            = Column(String, nullable=True)
    contact_title           = Column(String, nullable=True)
    contact_linkedin        = Column(String, nullable=True)

    # Agent 2 filled
    intel_brief             = Column(Text, nullable=True)
    pain_points             = Column(Text, nullable=True)
    recent_activity         = Column(Text, nullable=True)
    hook_used               = Column(Text, nullable=True)
    linkedin_connected      = Column(Boolean, default=False)
    linkedin_requested_at   = Column(DateTime, nullable=True)

    # Agent 3 fills these
    follow_up_count         = Column(Integer, default=0)
    last_contacted_at       = Column(DateTime, nullable=True)
    next_followup_at        = Column(DateTime, nullable=True)

    status                  = Column(String, default='NEW')
    status_updated_at       = Column(DateTime, default=func.now())
    scraped_at              = Column(DateTime, default=func.now())
    updated_at              = Column(DateTime, default=func.now(), onupdate=func.now())


class OutreachHistory(Base):
    __tablename__ = "outreach_history"

    id              = Column(Integer, primary_key=True, index=True)
    lead_id         = Column(Integer, nullable=False)
    sequence_step   = Column(Integer, nullable=False)   # 0=first, 1=day3, 2=day7, 3=day14
    subject         = Column(Text, nullable=True)
    body            = Column(Text, nullable=True)
    sent_at         = Column(DateTime, default=func.now())
    opened          = Column(Boolean, default=False)
    replied         = Column(Boolean, default=False)
    reply_text      = Column(Text, nullable=True)
    reply_sentiment = Column(String, nullable=True)
    body_embedding  = Column(Vector(384), nullable=True)


class FollowUpQueue(Base):
    __tablename__ = "follow_up_queue"

    id          = Column(Integer, primary_key=True, index=True)
    lead_id     = Column(Integer, nullable=False)
    step        = Column(Integer, nullable=False)
    angle       = Column(String, nullable=True)
    scheduled   = Column(DateTime, nullable=False)
    status      = Column(String, default='PENDING')


class WinningTemplate(Base):
    __tablename__ = "winning_templates"

    id              = Column(Integer, primary_key=True, index=True)
    industry        = Column(String, nullable=True)
    contact_title   = Column(String, nullable=True)
    hook_type       = Column(String, nullable=True)
    subject         = Column(Text, nullable=True)
    body            = Column(Text, nullable=True)
    reply_rate      = Column(Float, default=0.0)
    use_count       = Column(Integer, default=0)
    embedding       = Column(Vector(384), nullable=True)
    created_at      = Column(DateTime, default=func.now())


class Service(Base):
    __tablename__ = "services"

    id          = Column(Integer, primary_key=True, index=True)
    name        = Column(String)
    description = Column(Text)
    keywords    = Column(String, nullable=True)
    embedding   = Column(Vector(384))


class InboxLog(Base):
    __tablename__ = "inbox_log"

    id              = Column(Integer, primary_key=True, index=True)
    lead_id         = Column(Integer, nullable=True)
    message_id      = Column(String, unique=True, nullable=False)
    received_at     = Column(DateTime, default=func.now())
    reply_text      = Column(Text, nullable=True)
    sentiment       = Column(String, nullable=True)
    action_taken    = Column(String, nullable=True)
    processed       = Column(Boolean, default=False)
