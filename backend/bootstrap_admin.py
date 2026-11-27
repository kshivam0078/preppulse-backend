"""Create the first administrator from environment variables. Run once."""
import os
from sqlalchemy import select
from backend.database import Base, engine, SessionLocal
from backend.models import User
from backend.security import hash_password

Base.metadata.create_all(bind=engine)
email = os.environ.get("ADMIN_EMAIL", "").strip().lower()
password = os.environ.get("ADMIN_PASSWORD", "")
name = os.environ.get("ADMIN_NAME", "PrepPulse Administrator").strip()
if not email or len(password) < 12:
    raise SystemExit("Set ADMIN_EMAIL and ADMIN_PASSWORD (minimum 12 characters).")
with SessionLocal() as db:
    if db.scalar(select(User).where(User.email == email)):
        raise SystemExit("An account with this email already exists.")
    db.add(User(email=email, full_name=name, password_hash=hash_password(password), role="admin"))
    db.commit()
print(f"Administrator created: {email}")
