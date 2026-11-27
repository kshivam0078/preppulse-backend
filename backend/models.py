from datetime import datetime, date
from sqlalchemy import String, Float, Date, DateTime, ForeignKey, UniqueConstraint, Text, Integer, Boolean, BigInteger
from sqlalchemy.orm import Mapped, mapped_column, relationship
from backend.database import Base


class Organization(Base):
    """A coaching institute / client that purchases PrepPulse."""
    __tablename__ = "organizations"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    slug: Mapped[str] = mapped_column(String(80), unique=True, index=True)  # url-safe id
    exam_focus: Mapped[str] = mapped_column(String(120), default="JEE,NEET")  # comma-separated
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    users: Mapped[list["User"]] = relationship(back_populates="org")
    students: Mapped[list["Student"]] = relationship(back_populates="org")


class User(Base):
    """
    Roles:
      super_admin  — PrepPulse team (no org)
      org_admin    — Institute staff (has org_id)
      student      — Student (has org_id + student_code)
    """
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int | None] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), nullable=True, index=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    full_name: Mapped[str] = mapped_column(String(160))
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(20), default="student")
    student_code: Mapped[str | None] = mapped_column(String(80), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    # Bot / brute-force protection
    failed_login_attempts: Mapped[int] = mapped_column(Integer, default=0)
    locked_until: Mapped[int | None] = mapped_column(BigInteger, nullable=True)  # unix timestamp

    org: Mapped["Organization | None"] = relationship(back_populates="users")


class Student(Base):
    """A student enrolled in a coaching institute."""
    __tablename__ = "students"
    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    student_code: Mapped[str] = mapped_column(String(80), index=True)
    full_name: Mapped[str] = mapped_column(String(160))
    exam: Mapped[str] = mapped_column(String(40))           # JEE_MAINS / JEE_ADV / NEET / FOUNDATION
    target_year: Mapped[int | None] = mapped_column(Integer, nullable=True)
    class_level: Mapped[str | None] = mapped_column(String(40), nullable=True)
    phone: Mapped[str | None] = mapped_column(String(20), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    org: Mapped["Organization"] = relationship(back_populates="students")

    __table_args__ = (
        UniqueConstraint("org_id", "student_code", name="uq_student_per_org"),
    )


class Assessment(Base):
    """A single test result for a student on a topic."""
    __tablename__ = "assessments"
    __table_args__ = (
        UniqueConstraint("org_id", "student_code", "test_date", "subject", "topic", "test_name",
                         name="uq_assessment_attempt"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    student_code: Mapped[str] = mapped_column(String(80), index=True)
    test_date: Mapped[date] = mapped_column(Date)
    exam: Mapped[str] = mapped_column(String(40))
    subject: Mapped[str] = mapped_column(String(80))
    topic: Mapped[str] = mapped_column(String(160))
    score: Mapped[float] = mapped_column(Float)
    max_score: Mapped[float] = mapped_column(Float)
    test_name: Mapped[str] = mapped_column(String(120), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class ScheduledTest(Base):
    """An upcoming test scheduled by the org admin for a batch or student."""
    __tablename__ = "scheduled_tests"
    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    exam: Mapped[str] = mapped_column(String(40))
    subject: Mapped[str] = mapped_column(String(80))
    topic: Mapped[str] = mapped_column(String(160))
    test_name: Mapped[str] = mapped_column(String(120))
    test_date: Mapped[date] = mapped_column(Date)
    # NULL = all students in org; else comma-separated student codes
    target_students: Mapped[str | None] = mapped_column(Text, nullable=True)
    instructions: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class SyllabusTopic(Base):
    """
    Static syllabus data — JEE/NEET topic weightages from past papers.
    Seeded once; never updated by users.
    """
    __tablename__ = "syllabus_topics"
    id: Mapped[int] = mapped_column(primary_key=True)
    exam: Mapped[str] = mapped_column(String(40), index=True)
    subject: Mapped[str] = mapped_column(String(80))
    chapter: Mapped[str] = mapped_column(String(160))
    topic: Mapped[str] = mapped_column(String(160))
    weightage_percent: Mapped[float] = mapped_column(Float, default=0.0)   # % of paper historically
    avg_questions: Mapped[float] = mapped_column(Float, default=1.0)
    difficulty: Mapped[str] = mapped_column(String(20), default="medium")  # easy/medium/hard

    __table_args__ = (
        UniqueConstraint("exam", "subject", "topic", name="uq_syllabus_topic"),
    )


class WaitlistEntry(Base):
    """Student waitlist — collected before B2C launch."""
    __tablename__ = "waitlist"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(160))
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    exam: Mapped[str] = mapped_column(String(40))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    email_sent: Mapped[bool] = mapped_column(Boolean, default=False)


class PasswordResetToken(Base):
    """One-time password reset tokens."""
    __tablename__ = "password_reset_tokens"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    token_hash: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    expires_at: Mapped[int] = mapped_column(BigInteger)  # unix timestamp
    used: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class PastCutoff(Base):
    """
    Historical JEE/NEET cutoff data — seeded from NTA/JoSAA public data.
    Used for rank prediction.
    """
    __tablename__ = "past_cutoffs"
    id: Mapped[int] = mapped_column(primary_key=True)
    exam: Mapped[str] = mapped_column(String(40), index=True)   # JEE_MAINS / NEET
    year: Mapped[int] = mapped_column(Integer)
    category: Mapped[str] = mapped_column(String(20))           # General / OBC / SC / ST / EWS
    cutoff_percentile: Mapped[float | None] = mapped_column(Float, nullable=True)
    cutoff_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    cutoff_rank: Mapped[int | None] = mapped_column(Integer, nullable=True)
    total_candidates: Mapped[int | None] = mapped_column(Integer, nullable=True)

    __table_args__ = (
        UniqueConstraint("exam", "year", "category", name="uq_cutoff"),
    )
