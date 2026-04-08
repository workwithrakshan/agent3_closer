from app.database import SessionLocal
from app.models import Service, WinningTemplate
from app.embedding import generate_embedding


def get_best_service(lead) -> Service:
    """
    Find the best matching service for a lead using vector similarity.
    Embeds the lead's pain points and finds closest service.
    """
    db = SessionLocal()
    try:
        # Build search text from lead's pain points + description
        search_text = ""
        if lead.pain_points:
            search_text += lead.pain_points + " "
        if lead.intel_brief:
            search_text += lead.intel_brief + " "
        if lead.industry:
            search_text += lead.industry

        search_text = search_text.strip()

        if not search_text:
            # Fallback: return first service
            return db.query(Service).first()

        # Generate embedding for the lead's profile
        query_vector = generate_embedding(search_text)

        # Find closest service via cosine distance
        best = db.query(Service).order_by(
            Service.embedding.cosine_distance(query_vector)
        ).first()

        return best

    except Exception as e:
        print(f"Service matching failed: {str(e)[:80]}")
        return db.query(Service).first()
    finally:
        db.close()


def get_winning_template(lead) -> WinningTemplate:
    """
    Find best matching winning template for similar past leads.
    Returns None if no winning templates exist yet.
    """
    db = SessionLocal()
    try:
        # Check if any winning templates exist
        count = db.query(WinningTemplate).count()
        if count == 0:
            return None

        # Build search text
        search_text = f"{lead.industry or ''} {lead.contact_title or ''} {lead.pain_points or ''}"
        query_vector = generate_embedding(search_text.strip())

        # Find best matching template with good reply rate
        best = db.query(WinningTemplate).filter(
            WinningTemplate.reply_rate > 0.1
        ).order_by(
            WinningTemplate.embedding.cosine_distance(query_vector)
        ).first()

        return best

    except Exception as e:
        print(f"Template matching failed: {str(e)[:80]}")
        return None
    finally:
        db.close()


def promote_to_winning_template(outreach_history_id: int, lead):
    """
    When a lead replies positively, promote the sent email
    to winning_templates so future leads benefit from it.
    """
    db = SessionLocal()
    try:
        from app.models import OutreachHistory
        email = db.query(OutreachHistory).filter(
            OutreachHistory.id == outreach_history_id
        ).first()

        if not email:
            return

        # Check if identical template already exists
        existing = db.query(WinningTemplate).filter(
            WinningTemplate.subject == email.subject,
            WinningTemplate.body == email.body
        ).first()

        if existing:
            existing.use_count += 1
            existing.reply_rate = min(1.0, existing.reply_rate + 0.1)
            db.commit()
            print(f"Updated existing winning template ID: {existing.id}")
            return

        # Create new winning template
        embed_text = f"{email.subject} {email.body}"
        embedding = generate_embedding(embed_text)

        template = WinningTemplate(
            industry=lead.industry,
            contact_title=lead.contact_title,
            hook_type="personalized",
            subject=email.subject,
            body=email.body,
            reply_rate=1.0,
            use_count=1,
            embedding=embedding
        )
        db.add(template)
        db.commit()
        print(f"New winning template saved for industry: {lead.industry}")

    except Exception as e:
        print(f"Failed to promote winning template: {str(e)[:80]}")
        db.rollback()
    finally:
        db.close()
