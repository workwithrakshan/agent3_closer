"""
Run this ONCE to seed Kriyatec's services into the DB.
cd D:\agent3_closer
venv\Scripts\activate
python insert_service.py
"""
import sys
import os
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from app.database import SessionLocal, engine
from app.models import Service, Base
from app.embedding import generate_embedding
from sqlalchemy import text

# Create extension + tables if not exists
with engine.connect() as conn:
    conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
    conn.commit()
Base.metadata.create_all(bind=engine)

SERVICES = [
    {
        "name": "Artificial Intelligence Services",
        "description": "We build AI-powered solutions including machine learning models, intelligent chatbots, predictive analytics, computer vision, and natural language processing systems. We help businesses automate decisions, gain insights from data, and build smart products.",
        "keywords": "AI, machine learning, chatbot, automation, NLP, predictive analytics, deep learning, computer vision"
    },
    {
        "name": "Blockchain Development Services",
        "description": "We design and develop blockchain solutions including smart contracts, decentralized applications (DApps), cryptocurrency platforms, NFT marketplaces, and enterprise blockchain integrations for supply chain, finance, and healthcare.",
        "keywords": "blockchain, smart contracts, DApps, Web3, cryptocurrency, NFT, decentralized, Ethereum, Solidity"
    },
    {
        "name": "Robotics Process Automation",
        "description": "We implement RPA solutions that automate repetitive business processes such as data entry, invoice processing, HR workflows, and report generation using tools like UiPath, Automation Anywhere, and Blue Prism to reduce costs and errors.",
        "keywords": "RPA, automation, UiPath, Blue Prism, process automation, workflow, bots, digital transformation"
    },
    {
        "name": "IoT Services",
        "description": "We develop end-to-end IoT solutions including device integration, sensor data collection, real-time monitoring dashboards, IoT cloud platforms, and smart systems for manufacturing, healthcare, logistics, and smart cities.",
        "keywords": "IoT, Internet of Things, sensors, smart devices, connected systems, real-time monitoring, edge computing"
    },
    {
        "name": "Application Development Services",
        "description": "We build custom web, mobile, and enterprise applications from scratch. Our team delivers scalable, secure, and user-friendly applications using modern frameworks including React, Node.js, Flutter, Python, and cloud-native architectures.",
        "keywords": "app development, web application, mobile app, custom software, React, Node.js, Flutter, enterprise app"
    },
    {
        "name": "Software Testing Services",
        "description": "We provide comprehensive software quality assurance including manual testing, automated testing, performance testing, security testing, and regression testing to ensure your software is bug-free, reliable, and production-ready.",
        "keywords": "software testing, QA, quality assurance, automation testing, performance testing, bug fixing, Selenium"
    },
    {
        "name": "Support and Maintenance Services",
        "description": "We offer 24/7 technical support and maintenance for existing software systems including bug fixes, performance optimization, security patches, system upgrades, and dedicated helpdesk support to keep your applications running smoothly.",
        "keywords": "support, maintenance, bug fix, helpdesk, system upgrade, technical support, optimization, monitoring"
    },
    {
        "name": "Technology Consulting Services",
        "description": "We provide strategic IT consulting to help businesses plan and execute their technology roadmap. Services include digital transformation strategy, cloud migration planning, technology stack selection, IT architecture design, and CTO-as-a-service.",
        "keywords": "IT consulting, digital transformation, cloud migration, technology strategy, architecture, CTO, advisory"
    },
    {
        "name": "HR Outsourcing Services",
        "description": "We offer end-to-end HR outsourcing including IT staff augmentation, talent acquisition, payroll management, employee onboarding, and dedicated remote teams to help companies scale their workforce quickly and cost-effectively.",
        "keywords": "HR outsourcing, staff augmentation, talent acquisition, recruitment, payroll, remote team, workforce"
    },
]


def insert_services():
    db = SessionLocal()
    inserted = 0
    skipped = 0

    try:
        for svc in SERVICES:
            # Check if already exists
            existing = db.query(Service).filter(Service.name == svc["name"]).first()
            if existing:
                print(f"Skipping (already exists): {svc['name']}")
                skipped += 1
                continue

            # Generate embedding
            embed_text = f"{svc['name']}: {svc['description']} Keywords: {svc['keywords']}"
            embedding = generate_embedding(embed_text)

            service = Service(
                name=svc["name"],
                description=svc["description"],
                keywords=svc["keywords"],
                embedding=embedding
            )
            db.add(service)
            db.commit()
            inserted += 1
            print(f"Inserted: {svc['name']}")

    except Exception as e:
        print(f"Error: {str(e)}")
        db.rollback()
    finally:
        db.close()

    print(f"\nDone. Inserted: {inserted} | Skipped: {skipped}")


if __name__ == "__main__":
    insert_services()