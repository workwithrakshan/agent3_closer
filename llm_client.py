import httpx
import json
import os
from dotenv import load_dotenv

load_dotenv()

ANYTHING_LLM_URL = "http://192.168.1.51:3001"
ANYTHING_LLM_TOKEN = "21Y0K2Q-DEDM82D-GRBGH34-W8GGAQX"
WORKSPACE = "my-workspace"


async def ask_llm(prompt: str) -> str:
    url = f"{ANYTHING_LLM_URL}/api/v1/workspace/{WORKSPACE}/chat"
    headers = {
        "Authorization": f"Bearer {ANYTHING_LLM_TOKEN}",
        "Content-Type": "application/json"
    }
    payload = {"message": prompt, "mode": "chat"}

    try:
        async with httpx.AsyncClient(timeout=60) as client:
            response = await client.post(url, headers=headers, json=payload)
            if response.status_code != 200:
                print(f"LLM error {response.status_code}: {response.text[:100]}")
                return ""
            data = response.json()
            text = data.get("textResponse", "").strip()
            # Strip markdown fences if present
            if text.startswith("```"):
                text = text.split("```")[1]
                if text.startswith("json"):
                    text = text[4:]
            return text.strip()
    except Exception as e:
        print(f"LLM request failed: {str(e)[:80]}")
        return ""


async def generate_first_email(lead, service, winning_template=None) -> dict:
    """Generate personalized first outreach email."""

    template_context = ""
    if winning_template:
        template_context = f"""
A previously successful email to a similar company looked like this:
Subject: {winning_template.subject}
Body: {winning_template.body}
Use this as inspiration but make it completely unique for this lead.
"""

    prompt = f"""You are an expert B2B cold email copywriter. Write a personalized outreach email.

LEAD INFORMATION:
Company: {lead.company_name}
Industry: {lead.industry or 'Not specified'}
Description: {lead.company_description or 'Not available'}
Intel Brief: {lead.intel_brief or 'Not available'}
Pain Points: {lead.pain_points or 'Not available'}
Recent Activity: {lead.recent_activity or 'Not available'}
Contact Name: {lead.contact_name or 'there'}

OUR SERVICE:
Name: {service.name}
Description: {service.description}

{template_context}

STRICT RULES:
- Under 120 words total
- Start with ONE specific reference to their company or recent activity
- ONE clear value proposition tied to their pain points
- ONE soft call to action (e.g. "Would a 15-min call make sense?")
- No buzzwords: no "synergy", "leverage", "game-changer", "revolutionary"
- No "I hope this email finds you well"
- No "I wanted to reach out"
- Sound like a human, not a robot
- Subject line: under 8 words, intriguing, no clickbait

Output ONLY valid JSON:
{{"subject": "...", "body": "..."}}"""

    result = await ask_llm(prompt)
    try:
        return json.loads(result)
    except:
        return {
            "subject": f"Quick question about {lead.company_name}",
            "body": f"Hi {lead.contact_name or 'there'},\n\nI noticed {lead.company_name} is doing interesting work in {lead.industry or 'your space'}.\n\nWe help companies like yours with {service.name}. Given your focus, I think we could add real value.\n\nWould a quick 15-min call make sense?\n\nBest,"
        }


async def generate_followup_email(lead, step: int, angle: str, original_subject: str) -> dict:
    """Generate follow-up email with a different angle."""

    angle_instructions = {
        "value_add": "Share a relevant insight, tip, or case study. Don't pitch. Just add value.",
        "case_study": "Briefly mention a specific result you got for a similar company. One sentence. Then ask if relevant.",
        "breakup": "Final email. Be direct. Say you won't follow up again. Leave the door open politely."
    }

    prompt = f"""You are an expert B2B email copywriter writing follow-up email #{step}.

LEAD:
Company: {lead.company_name}
Industry: {lead.industry or 'Not specified'}
Pain Points: {lead.pain_points or 'Not available'}
Contact Name: {lead.contact_name or 'there'}
Original Email Subject: {original_subject}

ANGLE FOR THIS FOLLOW-UP: {angle}
Instructions: {angle_instructions.get(angle, 'Be helpful and brief.')}

STRICT RULES:
- Under 80 words
- Reference that you emailed before (briefly)
- Different angle from original email — do NOT repeat the same pitch
- Sound human and genuine
- Subject: reply thread format like "Re: {original_subject}" or a fresh short subject

Output ONLY valid JSON:
{{"subject": "...", "body": "..."}}"""

    result = await ask_llm(prompt)
    try:
        return json.loads(result)
    except:
        subjects = {
            1: f"Re: {original_subject}",
            2: f"One more thought — {lead.company_name}",
            3: f"Closing the loop"
        }
        bodies = {
            1: f"Hi {lead.contact_name or 'there'},\n\nJust following up on my previous email. Thought this might be relevant to what you're working on.\n\nHappy to share more if useful.\n\nBest,",
            2: f"Hi {lead.contact_name or 'there'},\n\nI worked with a similar company recently and helped them solve exactly this. Thought it might be worth a quick chat.\n\nBest,",
            3: f"Hi {lead.contact_name or 'there'},\n\nI'll keep this short — I won't follow up after this. If the timing is ever right, feel free to reach out.\n\nWishing you all the best."
        }
        return {"subject": subjects.get(step, f"Re: {original_subject}"), "body": bodies.get(step, "")}


async def classify_reply_sentiment(reply_text: str) -> dict:
    """Classify an inbox reply into sentiment categories."""

    prompt = f"""Classify this email reply into exactly ONE category:

POSITIVE — They show interest: want to meet, asking questions, want to learn more
NEGATIVE — Not interested, unsubscribe, remove me, wrong person, stop emailing
OOO — Out of office (extract return date if mentioned)
UNCERTAIN — Complex reply needing human judgment (e.g. "check back in July", "we have budget next quarter")

Reply text:
{reply_text[:1000]}

Output ONLY valid JSON:
{{"sentiment": "POSITIVE", "return_date": null, "reason": "said lets schedule a call", "confidence": 0.95}}"""

    result = await ask_llm(prompt)
    try:
        return json.loads(result)
    except:
        return {"sentiment": "UNCERTAIN", "return_date": None, "reason": "Could not parse reply", "confidence": 0.5}
