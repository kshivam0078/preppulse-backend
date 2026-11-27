"""
Run once to create demo org + users in production Neon DB.
Usage:  python -m backend.seed_demo
Requires DATABASE_URL in .env
"""
import os, sys
from pathlib import Path
from dotenv import load_dotenv

load_dotenv(Path(__file__).parent.parent / ".env")

from sqlalchemy import select
from backend.database import Base, engine, SessionLocal
from backend.models import Organization, User
from backend.security import hash_password

Base.metadata.create_all(bind=engine)

DEMO_ORG_SLUG = "mentors-demo"
USERS = [
    {"email": "admin@mentors.demo", "full_name": "Demo Admin",    "password": "Admin@Mentors2026", "role": "org_admin"},
    {"email": "s001@mentors.demo",  "full_name": "Demo Student",  "password": "Student@001",       "role": "student"},
]

with SessionLocal() as db:
    # Create org if not exists
    org = db.scalar(select(Organization).where(Organization.slug == DEMO_ORG_SLUG))
    if not org:
        org = Organization(
            name="Mentors Demo Institute",
            slug=DEMO_ORG_SLUG,
            exam_focus="JEE_MAINS,JEE_ADV,NEET",
            is_active=True,
        )
        db.add(org)
        db.flush()
        print(f"Created org: {org.name} (id={org.id})")
    else:
        print(f"Org already exists: {org.name} (id={org.id})")

    for u in USERS:
        existing = db.scalar(select(User).where(User.email == u["email"]))
        if existing:
            # update password in case it changed
            existing.password_hash = hash_password(u["password"])
            existing.is_active = True
            existing.failed_login_attempts = 0
            existing.locked_until = None
            print(f"Updated existing user: {u['email']}")
        else:
            new_user = User(
                org_id=org.id,
                email=u["email"],
                full_name=u["full_name"],
                password_hash=hash_password(u["password"]),
                role=u["role"],
                is_active=True,
            )
            db.add(new_user)
            print(f"Created user: {u['email']} ({u['role']})")

    db.commit()
    print("\nDone! Demo credentials:")
    print("  Admin:   admin@mentors.demo / Admin@Mentors2026")
    print("  Student: s001@mentors.demo  / Student@001")
