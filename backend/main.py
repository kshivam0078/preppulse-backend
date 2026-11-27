import os
import time
import httpx
from contextlib import asynccontextmanager
from datetime import date, datetime, timezone
from fastapi import FastAPI, Depends, HTTPException, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import OAuth2PasswordRequestForm
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
import pandas as pd

from backend.database import Base, engine, get_db
from backend.models import Organization, User, Student, Assessment, ScheduledTest, SyllabusTopic, PastCutoff, WaitlistEntry, PasswordResetToken
from backend.schemas import (
    UserOut, OrgCreate, OrgOut,
    StudentCreate, StudentOut,
    AssessmentCreate, AssessmentOut,
    ScheduledTestCreate, ScheduledTestOut,
    TokenOut, RegisterIn, StudentDashboard, SubjectStat, TopicGap, UpcomingTest, RankPrediction,
    CutoffUpsert, CutoffOut,
    WaitlistIn, WaitlistOut,
    ForgotPasswordIn, ResetPasswordIn,
)
from backend.security import verify_password, hash_password, create_access_token, get_current_user, require_roles
from backend.analytics import validate_assessments, kpis, subject_summary, weak_topics
from backend.prediction import predict_all

# ---------------------------------------------------------------------------
# Rate limiter
# ---------------------------------------------------------------------------
def _get_ip(request: Request) -> str:
    forwarded = request.headers.get("X-Forwarded-For")
    if forwarded:
        return forwarded.split(",")[0].strip()
    if request.client:
        return request.client.host
    return "0.0.0.0"

limiter = Limiter(key_func=_get_ip)
_LOGIN_LIMIT = "10/minute" if os.getenv("ENVIRONMENT") == "production" else "1000/minute"


@asynccontextmanager
async def lifespan(app: FastAPI):
    if os.getenv("AUTO_CREATE_TABLES", "true").lower() == "true":
        Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(
    title="PrepPulse API",
    description="Preparation intelligence platform for JEE / NEET / Foundation",
    version="2.0.0",
    lifespan=lifespan,
)

app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

_allowed = os.getenv("ALLOWED_ORIGINS", "http://localhost:3000,http://localhost:8501,http://127.0.0.1:8501")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in _allowed.split(",")],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_HCAPTCHA_SECRET   = os.getenv("HCAPTCHA_SECRET_KEY", "")
_RESEND_API_KEY    = os.getenv("RESEND_API_KEY", "")
_FROM_EMAIL        = os.getenv("FROM_EMAIL", "noreply@preppulse.in")
_FRONTEND_URL      = os.getenv("FRONTEND_URL", "http://localhost:3000")
_RESET_TOKEN_TTL   = 60 * 60  # 1 hour
_LOCK_MAX_ATTEMPTS = 5
_LOCK_DURATION_SEC = 15 * 60  # 15 minutes


def _send_email(to: str, subject: str, html: str) -> None:
    """Send via Resend if API key configured; otherwise log to console."""
    if not _RESEND_API_KEY:
        print(f"[EMAIL] To:{to} | Subject:{subject}")
        return
    try:
        httpx.post(
            "https://api.resend.com/emails",
            headers={"Authorization": f"Bearer {_RESEND_API_KEY}", "Content-Type": "application/json"},
            json={"from": _FROM_EMAIL, "to": [to], "subject": subject, "html": html},
            timeout=8,
        )
    except Exception as e:
        print(f"[EMAIL ERROR] {e}")


def _send_waitlist_confirm(name: str, email: str, exam: str) -> None:
    _send_email(
        to=email,
        subject="You're on the PrepPulse waitlist! 🎉",
        html=f"""
        <h2>Hey {name}, you're in!</h2>
        <p>You've joined the PrepPulse waitlist for <strong>{exam}</strong>.</p>
        <p>We'll notify you the moment student access goes live. In the meantime, ask your coaching institute if they use PrepPulse — you may already have access!</p>
        <p>— The PrepPulse Team</p>
        """,
    )


def _send_password_reset(email: str, name: str, token: str) -> None:
    link = f"{_FRONTEND_URL}/reset-password?token={token}"
    _send_email(
        to=email,
        subject="Reset your PrepPulse password",
        html=f"""
        <h2>Hi {name},</h2>
        <p>Someone requested a password reset for your PrepPulse account.</p>
        <p><a href="{link}" style="background:#f97316;color:white;padding:12px 24px;border-radius:8px;text-decoration:none;font-weight:bold;">Reset Password</a></p>
        <p>This link expires in <strong>1 hour</strong>. If you didn't request this, ignore this email.</p>
        <p>— The PrepPulse Team</p>
        """,
    )


def _verify_hcaptcha(token: str) -> bool:
    """Returns True if hCaptcha token is valid. Skip check if secret not configured (dev mode)."""
    if not _HCAPTCHA_SECRET or _HCAPTCHA_SECRET == "dev":
        return True
    try:
        r = httpx.post(
            "https://hcaptcha.com/siteverify",
            data={"secret": _HCAPTCHA_SECRET, "response": token},
            timeout=5,
        )
        return r.json().get("success", False)
    except Exception:
        return False


def _check_lockout(user: User) -> None:
    """Raise 429 if account is currently locked."""
    if user.locked_until and time.time() < user.locked_until:
        remaining = int((user.locked_until - time.time()) / 60) + 1
        raise HTTPException(429, f"Account locked due to too many failed attempts. Try again in {remaining} minute(s).")


def _record_failed_login(user: User, db: Session) -> None:
    user.failed_login_attempts = (user.failed_login_attempts or 0) + 1
    if user.failed_login_attempts >= _LOCK_MAX_ATTEMPTS:
        user.locked_until = int(time.time()) + _LOCK_DURATION_SEC
    db.commit()


def _reset_login_attempts(user: User, db: Session) -> None:
    if user.failed_login_attempts or user.locked_until:
        user.failed_login_attempts = 0
        user.locked_until = None
        db.commit()


def _org_of(user: User, db: Session) -> Organization:
    """Return the org the user belongs to, or 404."""
    if not user.org_id:
        raise HTTPException(404, "User has no organization")
    org = db.get(Organization, user.org_id)
    if not org:
        raise HTTPException(404, "Organization not found")
    return org


def _days_left(d: date) -> int:
    return (d - date.today()).days


# ---------------------------------------------------------------------------
# Public
# ---------------------------------------------------------------------------

@app.get("/")
def root():
    return {"app": "PrepPulse", "version": "2.0.0", "docs": "/docs"}


@app.get("/health")
def health():
    return {"status": "healthy"}


@app.post("/internal/seed-demo")
def seed_demo(secret: str, db: Session = Depends(get_db)):
    """One-time endpoint to seed demo org + users. Protected by SEED_SECRET env var."""
    expected = os.getenv("SEED_SECRET", "")
    if not expected or secret != expected:
        raise HTTPException(403, "Forbidden")
    from sqlalchemy.exc import IntegrityError as IE
    DEMO_SLUG = "mentors-demo"
    org = db.scalar(select(Organization).where(Organization.slug == DEMO_SLUG))
    if not org:
        org = Organization(name="Mentors Demo Institute", slug=DEMO_SLUG,
                           exam_focus="JEE_MAINS,JEE_ADV,NEET", is_active=True)
        db.add(org); db.flush()
    users_data = [
        {"email": "admin@mentors.demo", "full_name": "Demo Admin",   "password": "Admin@Mentors2026", "role": "org_admin"},
        {"email": "s001@mentors.demo",  "full_name": "Demo Student", "password": "Student@001",       "role": "student"},
    ]
    results = []
    for u in users_data:
        existing = db.scalar(select(User).where(User.email == u["email"]))
        if existing:
            existing.password_hash = hash_password(u["password"])
            existing.is_active = True; existing.failed_login_attempts = 0; existing.locked_until = None
            results.append(f"updated: {u['email']}")
        else:
            db.add(User(org_id=org.id, email=u["email"], full_name=u["full_name"],
                        password_hash=hash_password(u["password"]), role=u["role"], is_active=True))
            results.append(f"created: {u['email']}")
    db.commit()
    return {"ok": True, "results": results}


# ---------------------------------------------------------------------------
# Waitlist
# ---------------------------------------------------------------------------

@app.post("/waitlist", response_model=WaitlistOut, status_code=201)
@limiter.limit("5/minute")
def join_waitlist(request: Request, payload: WaitlistIn, db: Session = Depends(get_db)):
    existing = db.scalar(select(WaitlistEntry).where(WaitlistEntry.email == payload.email.lower().strip()))
    if existing:
        raise HTTPException(409, "This email is already on the waitlist.")
    entry = WaitlistEntry(
        name=payload.name,
        email=payload.email.lower().strip(),
        exam=payload.exam,
    )
    db.add(entry); db.commit(); db.refresh(entry)
    _send_waitlist_confirm(entry.name, entry.email, entry.exam)
    return entry


@app.get("/admin/waitlist")
def list_waitlist(db: Session = Depends(get_db), user: User = Depends(require_roles("super_admin"))):
    rows = list(db.scalars(select(WaitlistEntry).order_by(WaitlistEntry.created_at.desc())).all())
    return [{"id": r.id, "name": r.name, "email": r.email, "exam": r.exam,
             "joined": r.created_at.isoformat(), "email_sent": r.email_sent} for r in rows]


# ---------------------------------------------------------------------------
# Auth
# ---------------------------------------------------------------------------

@app.post("/auth/token", response_model=TokenOut)
@limiter.limit(_LOGIN_LIMIT)
def login(
    request: Request,
    form: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db),
    hcaptcha_token: str | None = None,
):
    # hCaptcha verification (required in production)
    if _HCAPTCHA_SECRET and _HCAPTCHA_SECRET != "dev":
        if not hcaptcha_token or not _verify_hcaptcha(hcaptcha_token):
            raise HTTPException(400, "CAPTCHA verification failed. Please try again.")

    user = db.scalar(select(User).where(User.email == form.username.lower().strip()))

    if not user or not user.is_active:
        raise HTTPException(401, "Incorrect email or password", headers={"WWW-Authenticate": "Bearer"})

    # Check lockout before verifying password (avoid timing oracle)
    _check_lockout(user)

    if not verify_password(form.password, user.password_hash):
        _record_failed_login(user, db)
        attempts_left = max(0, _LOCK_MAX_ATTEMPTS - (user.failed_login_attempts or 0))
        msg = "Incorrect email or password"
        if attempts_left <= 2:
            msg += f". {attempts_left} attempt(s) left before account is locked."
        raise HTTPException(401, msg, headers={"WWW-Authenticate": "Bearer"})

    _reset_login_attempts(user, db)
    return {"access_token": create_access_token(user)}


@app.get("/auth/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    return user


@app.delete("/auth/me", status_code=204)
def delete_account(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """DPDP compliance — user can delete their own account and all data."""
    db.delete(user); db.commit()


@app.post("/auth/forgot-password", status_code=200)
@limiter.limit("3/minute")
def forgot_password(request: Request, payload: ForgotPasswordIn, db: Session = Depends(get_db)):
    """Always returns 200 (don't reveal if email exists)."""
    import secrets, hashlib
    user = db.scalar(select(User).where(User.email == payload.email.lower().strip()))
    if user and user.is_active:
        raw_token = secrets.token_urlsafe(32)
        token_hash = hashlib.sha256(raw_token.encode()).hexdigest()
        expires_at = int(time.time()) + _RESET_TOKEN_TTL
        db.add(PasswordResetToken(user_id=user.id, token_hash=token_hash, expires_at=expires_at))
        db.commit()
        _send_password_reset(user.email, user.full_name, raw_token)
    return {"message": "If that email exists, a reset link has been sent."}


@app.post("/auth/reset-password", status_code=200)
def reset_password(payload: ResetPasswordIn, db: Session = Depends(get_db)):
    import hashlib
    token_hash = hashlib.sha256(payload.token.encode()).hexdigest()
    record = db.scalar(select(PasswordResetToken).where(
        PasswordResetToken.token_hash == token_hash,
        PasswordResetToken.used == False,
    ))
    if not record or time.time() > record.expires_at:
        raise HTTPException(400, "Reset link is invalid or has expired.")
    user = db.get(User, record.user_id)
    if not user:
        raise HTTPException(400, "User not found.")
    user.password_hash = hash_password(payload.new_password)
    user.failed_login_attempts = 0
    user.locked_until = None
    record.used = True
    db.commit()
    return {"message": "Password updated successfully. You can now sign in."}


@app.post("/auth/register", response_model=TokenOut, status_code=201)
@limiter.limit("5/minute")
def register_student(request: Request, payload: RegisterIn, hcaptcha_token: str | None = None, db: Session = Depends(get_db)):
    if _HCAPTCHA_SECRET and _HCAPTCHA_SECRET != "dev":
        if not hcaptcha_token or not _verify_hcaptcha(hcaptcha_token):
            raise HTTPException(400, "CAPTCHA verification failed. Please try again.")
    """
    Public self-registration for students.
    - If institute_code given: resolve org by slug, link student to that org.
    - If not given: use/create a special "independent" org for self-study students.
    """
    # Duplicate email check
    if db.scalar(select(User).where(User.email == payload.email.lower().strip())):
        raise HTTPException(409, "An account with this email already exists")

    # Resolve org
    if payload.institute_code:
        org = db.scalar(select(Organization).where(
            Organization.slug == payload.institute_code.lower().strip(),
            Organization.is_active == True,
        ))
        if not org:
            raise HTTPException(404, "Institute code not found or inactive. Leave blank to join independently.")
    else:
        # Find or create the shared independent org
        org = db.scalar(select(Organization).where(Organization.slug == "independent"))
        if not org:
            org = Organization(
                name="Independent Students",
                slug="independent",
                exam_focus="JEE_MAINS,JEE_ADV,NEET,FOUNDATION",
                is_active=True,
            )
            db.add(org)
            db.flush()  # get org.id before commit

    # Generate a unique student code: PP + last 6 chars of email hash
    import hashlib, time
    raw = f"{payload.email}{time.time()}"
    code_suffix = hashlib.sha256(raw.encode()).hexdigest()[:6].upper()
    student_code = f"PP{code_suffix}"

    # Create Student profile row
    student_row = Student(
        org_id=org.id,
        student_code=student_code,
        full_name=payload.full_name,
        exam=payload.exam,
        class_level=payload.class_level,
        target_year=payload.target_year,
    )
    db.add(student_row)

    # Create User login row
    user = User(
        org_id=org.id,
        email=payload.email.lower().strip(),
        full_name=payload.full_name,
        password_hash=hash_password(payload.password),
        role="student",
        student_code=student_code,
        is_active=True,
    )
    db.add(user)

    try:
        db.commit()
        db.refresh(user)
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Registration failed — please try again")

    return {"access_token": create_access_token(user)}


# ---------------------------------------------------------------------------
# Organizations  (super_admin only)
# ---------------------------------------------------------------------------

@app.post("/orgs", response_model=OrgOut, status_code=201)
def create_org(payload: OrgCreate, db: Session = Depends(get_db),
               user: User = Depends(require_roles("super_admin"))):
    org = Organization(**payload.model_dump())
    db.add(org)
    try:
        db.commit(); db.refresh(org)
    except IntegrityError:
        db.rollback(); raise HTTPException(409, "Slug already exists")
    return org


@app.get("/orgs", response_model=list[OrgOut])
def list_orgs(db: Session = Depends(get_db), user: User = Depends(require_roles("super_admin"))):
    return list(db.scalars(select(Organization).order_by(Organization.name)).all())


# ---------------------------------------------------------------------------
# Students  (org_admin manages their own org's students)
# ---------------------------------------------------------------------------

@app.post("/students", response_model=StudentOut, status_code=201)
def create_student(payload: StudentCreate, db: Session = Depends(get_db),
                   user: User = Depends(require_roles("org_admin", "super_admin"))):
    org = _org_of(user, db)
    student = Student(org_id=org.id, **payload.model_dump())
    db.add(student)
    try:
        db.commit(); db.refresh(student)
    except IntegrityError:
        db.rollback(); raise HTTPException(409, "Student code already exists in this org")
    return student


@app.get("/students", response_model=list[StudentOut])
def list_students(db: Session = Depends(get_db),
                  user: User = Depends(require_roles("org_admin", "super_admin"))):
    org = _org_of(user, db)
    return list(db.scalars(select(Student).where(Student.org_id == org.id)
                           .order_by(Student.full_name)).all())


# ---------------------------------------------------------------------------
# Assessments
# ---------------------------------------------------------------------------

@app.post("/assessments", response_model=AssessmentOut, status_code=201)
def create_assessment(payload: AssessmentCreate, db: Session = Depends(get_db),
                      user: User = Depends(require_roles("org_admin", "super_admin"))):
    org = _org_of(user, db)
    if not db.scalar(select(Student).where(Student.student_code == payload.student_code,
                                           Student.org_id == org.id)):
        raise HTTPException(404, "Student not found in this org")
    record = Assessment(org_id=org.id, **payload.model_dump())
    db.add(record)
    try:
        db.commit(); db.refresh(record)
    except IntegrityError:
        db.rollback(); raise HTTPException(409, "Duplicate assessment attempt")
    return record


@app.get("/assessments", response_model=list[AssessmentOut])
def list_assessments(student_code: str | None = None, db: Session = Depends(get_db),
                     user: User = Depends(require_roles("org_admin", "super_admin"))):
    org = _org_of(user, db)
    stmt = select(Assessment).where(Assessment.org_id == org.id).order_by(Assessment.test_date.desc())
    if student_code:
        stmt = stmt.where(Assessment.student_code == student_code)
    return list(db.scalars(stmt.limit(2000)).all())


# ---------------------------------------------------------------------------
# Scheduled Tests
# ---------------------------------------------------------------------------

@app.post("/scheduled-tests", response_model=ScheduledTestOut, status_code=201)
def create_scheduled_test(payload: ScheduledTestCreate, db: Session = Depends(get_db),
                           user: User = Depends(require_roles("org_admin", "super_admin"))):
    org = _org_of(user, db)
    st = ScheduledTest(org_id=org.id, **payload.model_dump())
    db.add(st)
    db.commit(); db.refresh(st)
    return st


@app.get("/scheduled-tests", response_model=list[ScheduledTestOut])
def list_scheduled_tests(db: Session = Depends(get_db),
                          user: User = Depends(require_roles("org_admin", "super_admin"))):
    org = _org_of(user, db)
    stmt = (select(ScheduledTest)
            .where(ScheduledTest.org_id == org.id)
            .order_by(ScheduledTest.test_date))
    return list(db.scalars(stmt).all())


@app.delete("/scheduled-tests/{test_id}", status_code=204)
def delete_scheduled_test(test_id: int, db: Session = Depends(get_db),
                           user: User = Depends(require_roles("org_admin", "super_admin"))):
    org = _org_of(user, db)
    st = db.scalar(select(ScheduledTest).where(ScheduledTest.id == test_id,
                                               ScheduledTest.org_id == org.id))
    if not st:
        raise HTTPException(404, "Scheduled test not found")
    db.delete(st); db.commit()


# ---------------------------------------------------------------------------
# Student Dashboard  (student sees only their own data)
# ---------------------------------------------------------------------------

@app.get("/student/dashboard", response_model=StudentDashboard)
def student_dashboard(db: Session = Depends(get_db),
                      user: User = Depends(require_roles("student"))):
    if not user.student_code or not user.org_id:
        raise HTTPException(400, "Student account not linked to a student record")

    student = db.scalar(select(Student).where(Student.student_code == user.student_code,
                                              Student.org_id == user.org_id))
    if not student:
        raise HTTPException(404, "Student record not found")

    # --- Assessment history ---
    rows = list(db.scalars(
        select(Assessment)
        .where(Assessment.student_code == user.student_code,
               Assessment.org_id == user.org_id)
        .order_by(Assessment.test_date)
    ).all())

    # --- Upcoming tests (for this student or all-student tests) ---
    all_scheduled = list(db.scalars(
        select(ScheduledTest)
        .where(ScheduledTest.org_id == user.org_id,
               ScheduledTest.test_date >= date.today())
        .order_by(ScheduledTest.test_date)
    ).all())

    upcoming = []
    for st in all_scheduled:
        # target_students == None → applies to everyone; else check if student in list
        if st.target_students is None or user.student_code in [
            s.strip() for s in st.target_students.split(",")
        ]:
            upcoming.append(UpcomingTest(
                id=st.id,
                test_name=st.test_name,
                subject=st.subject,
                topic=st.topic,
                test_date=st.test_date,
                days_left=_days_left(st.test_date),
                instructions=st.instructions,
            ))

    if not rows:
        return StudentDashboard(
            student_code=student.student_code,
            full_name=student.full_name,
            exam=student.exam,
            target_year=student.target_year,
            class_level=student.class_level,
            overall_avg=0.0,
            total_tests=0,
            subjects=[],
            top_gaps=[],
            upcoming_tests=upcoming[:10],
            rank_prediction=None,
        )

    # --- Build analytics dataframe ---
    frame = pd.DataFrame([{
        "student_id": r.student_code, "test_date": r.test_date,
        "exam": r.exam, "subject": r.subject, "topic": r.topic,
        "score": r.score, "max_score": r.max_score,
    } for r in rows])
    clean, _ = validate_assessments(frame)
    if clean.empty:
        return StudentDashboard(
            student_code=student.student_code, full_name=student.full_name,
            exam=student.exam, target_year=student.target_year,
            class_level=student.class_level, overall_avg=0.0, total_tests=0,
            subjects=[], top_gaps=[], upcoming_tests=upcoming[:10], rank_prediction=None,
        )

    overall_avg = round(float(clean["percentage"].mean()), 2)

    # --- Subject stats + prediction ---
    pred_rows = predict_all(clean)
    pred_map = {(p["student_code"], p["subject"]): p for p in pred_rows}

    subject_stats: list[SubjectStat] = []
    for _, g in clean.groupby("subject"):
        subj = g["subject"].iloc[0]
        avg = round(float(g["percentage"].mean()), 2)
        pred = pred_map.get((user.student_code, subj), {})
        subject_stats.append(SubjectStat(
            subject=subj,
            avg_percentage=avg,
            attempts=len(g),
            trend=pred.get("trend", "insufficient data"),
            predicted_next=pred.get("predicted_next", avg),
        ))

    # --- Gap analysis using syllabus weightages ---
    syllabus = {
        row.topic: row
        for row in db.scalars(
            select(SyllabusTopic).where(SyllabusTopic.exam == student.exam)
        ).all()
    }

    gaps: list[TopicGap] = []
    for (subj, topic), g in clean.groupby(["subject", "topic"]):
        mastery = round(float(g["percentage"].mean()), 2)
        syl = syllabus.get(topic)
        weightage = syl.weightage_percent if syl else 1.0
        priority = round(weightage * (1 - mastery / 100), 4)
        gaps.append(TopicGap(
            subject=subj, topic=topic, mastery_percent=mastery,
            exam_weightage=weightage, priority_score=priority,
            attempts=len(g),
        ))
    gaps.sort(key=lambda x: -x.priority_score)

    # --- Rank prediction ---
    rank_pred = _build_rank_prediction(student.exam, overall_avg,
                                       subject_stats, db)

    return StudentDashboard(
        student_code=student.student_code,
        full_name=student.full_name,
        exam=student.exam,
        target_year=student.target_year,
        class_level=student.class_level,
        overall_avg=overall_avg,
        total_tests=len(rows),
        subjects=subject_stats,
        top_gaps=gaps[:8],
        upcoming_tests=upcoming[:10],
        rank_prediction=rank_pred,
    )


def _build_rank_prediction(exam: str, current_avg: float,
                            subject_stats: list[SubjectStat],
                            db: Session) -> RankPrediction | None:
    """
    Simple rank estimator:
      1. Get latest JEE/NEET General cutoff from DB.
      2. Projected score = weighted average of predicted_next across subjects.
      3. Probability = projected / cutoff_percentile (clamped 0-1).
      4. Rank range: rough linear mapping from percentile.

    This is a heuristic model — clearly communicated to students.
    A proper model needs historical mock-vs-actual data which we don't have yet.
    """
    if exam not in ("JEE_MAINS", "NEET"):
        return None

    cutoffs = list(db.scalars(
        select(PastCutoff)
        .where(PastCutoff.exam == exam, PastCutoff.category == "General")
        .order_by(PastCutoff.year.desc())
        .limit(3)
    ).all())

    if not cutoffs:
        return None

    latest = cutoffs[0]

    # Projected score = average of all subjects' predicted_next
    if subject_stats:
        projected = round(sum(s.predicted_next for s in subject_stats) / len(subject_stats), 2)
    else:
        projected = current_avg

    cutoff_pct = latest.cutoff_percentile or 89.0
    total = latest.total_candidates or 1_000_000
    cutoff_rank = latest.cutoff_rank

    # Rough rank estimation: percentile → rank
    student_percentile = min(projected, 99.5)  # approximate
    estimated_rank_low = max(1, int(total * (1 - (student_percentile + 2) / 100)))
    estimated_rank_high = max(1, int(total * (1 - (student_percentile - 2) / 100)))

    probability = round(min(1.0, max(0.0, projected / cutoff_pct)), 2) if cutoff_pct else None

    return RankPrediction(
        exam=exam,
        current_avg_percent=current_avg,
        projected_percent=projected,
        estimated_rank_low=estimated_rank_low,
        estimated_rank_high=estimated_rank_high,
        cutoff_rank_general=cutoff_rank,
        cutoff_year=latest.year,
        probability_of_selection=probability,
    )


# ---------------------------------------------------------------------------
# Admin analytics (org_admin sees all students)
# ---------------------------------------------------------------------------

@app.get("/analytics/summary")
def summary(student_code: str | None = None, db: Session = Depends(get_db),
            user: User = Depends(require_roles("org_admin", "super_admin"))):
    org = _org_of(user, db)
    stmt = select(Assessment).where(Assessment.org_id == org.id)
    if student_code:
        stmt = stmt.where(Assessment.student_code == student_code)
    rows = list(db.scalars(stmt).all())
    if not rows:
        return {"kpis": {"records": 0, "students": 0, "avg_percentage": 0.0, "subjects": 0},
                "subjects": [], "weak_topics": []}
    frame = pd.DataFrame([{
        "student_id": r.student_code, "test_date": r.test_date, "exam": r.exam,
        "subject": r.subject, "topic": r.topic, "score": r.score, "max_score": r.max_score,
    } for r in rows])
    clean, errors = validate_assessments(frame)
    if errors:
        raise HTTPException(500, "Stored data failed validation")
    return {"kpis": kpis(clean), "subjects": subject_summary(clean).to_dict("records"),
            "weak_topics": weak_topics(clean).to_dict("records")}


# ---------------------------------------------------------------------------
# Public data endpoints — cutoffs & board results (no auth required)
# ---------------------------------------------------------------------------

@app.get("/public/cutoffs")
def public_cutoffs(
    exam: str | None = None,
    category: str | None = None,
    year: int | None = None,
    db: Session = Depends(get_db),
):
    """Return past JEE/NEET cutoff data. All params optional filters."""
    stmt = select(PastCutoff)
    if exam:
        stmt = stmt.where(PastCutoff.exam == exam.upper())
    if category:
        stmt = stmt.where(PastCutoff.category == category)
    if year:
        stmt = stmt.where(PastCutoff.year == year)
    rows = list(db.scalars(stmt.order_by(PastCutoff.exam, PastCutoff.year.desc(), PastCutoff.category)).all())
    return [
        {
            "exam": r.exam, "year": r.year, "category": r.category,
            "cutoff_percentile": r.cutoff_percentile,
            "cutoff_score": r.cutoff_score,
            "cutoff_rank": r.cutoff_rank,
            "total_candidates": r.total_candidates,
        }
        for r in rows
    ]


@app.put("/admin/cutoffs", response_model=CutoffOut, status_code=200)
def upsert_cutoff(
    payload: CutoffUpsert,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("super_admin")),
):
    """
    Insert or update a cutoff row (super_admin only).
    Use this to add new exam year data (e.g. JEE 2026) after results are announced.
    If a row for (exam, year, category) already exists, it is updated in place.
    """
    existing = db.scalar(
        select(PastCutoff).where(
            PastCutoff.exam     == payload.exam.upper(),
            PastCutoff.year     == payload.year,
            PastCutoff.category == payload.category,
        )
    )
    if existing:
        existing.cutoff_percentile  = payload.cutoff_percentile
        existing.cutoff_score       = payload.cutoff_score
        existing.cutoff_rank        = payload.cutoff_rank
        existing.total_candidates   = payload.total_candidates
        db.commit(); db.refresh(existing)
        return existing
    row = PastCutoff(
        exam              = payload.exam.upper(),
        year              = payload.year,
        category          = payload.category,
        cutoff_percentile = payload.cutoff_percentile,
        cutoff_score      = payload.cutoff_score,
        cutoff_rank       = payload.cutoff_rank,
        total_candidates  = payload.total_candidates,
    )
    db.add(row); db.commit(); db.refresh(row)
    return row


@app.delete("/admin/cutoffs", status_code=204)
def delete_cutoff(
    exam: str, year: int, category: str,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("super_admin")),
):
    """Delete a specific cutoff row (super_admin only). Use to remove wrong entries."""
    row = db.scalar(
        select(PastCutoff).where(
            PastCutoff.exam     == exam.upper(),
            PastCutoff.year     == year,
            PastCutoff.category == category,
        )
    )
    if not row:
        raise HTTPException(404, f"No cutoff found for {exam}/{year}/{category}")
    db.delete(row); db.commit()


@app.get("/public/board-results")
def public_board_results(
    state: str | None = None,
    board: str | None = None,
    year: int | None = None,
    class_level: int | None = None,
):
    """Return India state board result data from the mined JSON file."""
    import json
    from pathlib import Path
    data_file = Path(__file__).parent / "data" / "state_boards.json"
    if not data_file.exists():
        raise HTTPException(503, "Board data not yet seeded. Run: python -m backend.scrape_boards")
    data = json.loads(data_file.read_text(encoding="utf-8"))
    if state:
        data = [d for d in data if d.get("state", "").lower() == state.lower()]
    if board:
        data = [d for d in data if board.lower() in d.get("board", "").lower()]
    if year:
        data = [d for d in data if d.get("year") == year]
    if class_level:
        data = [d for d in data if d.get("class") == class_level]
    return data


@app.get("/analytics/predict")
def predict(student_code: str | None = None, db: Session = Depends(get_db),
            user: User = Depends(require_roles("org_admin", "super_admin"))):
    org = _org_of(user, db)
    stmt = select(Assessment).where(Assessment.org_id == org.id)
    if student_code:
        stmt = stmt.where(Assessment.student_code == student_code)
    rows = list(db.scalars(stmt).all())
    if not rows:
        return []
    frame = pd.DataFrame([{
        "student_id": r.student_code, "test_date": r.test_date, "subject": r.subject,
        "score": r.score, "max_score": r.max_score,
    } for r in rows])
    frame["percentage"] = (frame["score"] / frame["max_score"] * 100).round(2)
    return predict_all(frame)
