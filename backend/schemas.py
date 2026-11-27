from datetime import date, datetime
from pydantic import BaseModel, ConfigDict, EmailStr, Field, model_validator
from typing import Optional


# ---------------------------------------------------------------------------
# Auth
# ---------------------------------------------------------------------------

class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"


class RegisterIn(BaseModel):
    full_name: str = Field(min_length=2, max_length=160)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    exam: str = Field(min_length=2, max_length=40)
    class_level: str = Field(min_length=1, max_length=40)
    target_year: int = Field(ge=2025, le=2035)
    institute_code: Optional[str] = Field(default=None, max_length=80)


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    email: EmailStr
    full_name: str
    role: str
    org_id: int | None
    student_code: str | None


# ---------------------------------------------------------------------------
# Organization
# ---------------------------------------------------------------------------

# ---------------------------------------------------------------------------
# Waitlist
# ---------------------------------------------------------------------------

class WaitlistIn(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    email: EmailStr
    exam: str = Field(min_length=2, max_length=40)
    consent: bool

    @model_validator(mode="after")
    def consent_required(self):
        if not self.consent:
            raise ValueError("You must agree to the privacy policy.")
        return self


class WaitlistOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    email: str
    exam: str


# ---------------------------------------------------------------------------
# Password reset
# ---------------------------------------------------------------------------

class ForgotPasswordIn(BaseModel):
    email: EmailStr

class ResetPasswordIn(BaseModel):
    token: str = Field(min_length=8)
    new_password: str = Field(min_length=8, max_length=128)


# ---------------------------------------------------------------------------
# Cutoffs
# ---------------------------------------------------------------------------

VALID_EXAMS = {"JEE_MAINS", "JEE_ADV", "NEET", "FOUNDATION"}
VALID_CATEGORIES = {"General", "EWS", "OBC-NCL", "OBC", "SC", "ST", "PwD"}

class CutoffUpsert(BaseModel):
    exam: str = Field(min_length=2, max_length=40)
    year: int = Field(ge=2020, le=2035)
    category: str = Field(min_length=2, max_length=40)
    cutoff_percentile: Optional[float] = Field(default=None, ge=0, le=100)
    cutoff_score: Optional[float] = Field(default=None, ge=0)
    cutoff_rank: Optional[int] = Field(default=None, ge=1)
    total_candidates: Optional[int] = Field(default=None, ge=1)

    @model_validator(mode="after")
    def at_least_one_cutoff(self):
        if self.cutoff_percentile is None and self.cutoff_score is None and self.cutoff_rank is None:
            raise ValueError("Provide at least one of: cutoff_percentile, cutoff_score, cutoff_rank")
        return self


class CutoffOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    exam: str
    year: int
    category: str
    cutoff_percentile: Optional[float]
    cutoff_score: Optional[float]
    cutoff_rank: Optional[int]
    total_candidates: Optional[int]


# ---------------------------------------------------------------------------
# Organization
# ---------------------------------------------------------------------------

class OrgCreate(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    slug: str = Field(min_length=2, max_length=80, pattern=r"^[a-z0-9-]+$")
    exam_focus: str = Field(default="JEE,NEET", max_length=120)


class OrgOut(OrgCreate):
    model_config = ConfigDict(from_attributes=True)
    id: int
    is_active: bool
    created_at: datetime


# ---------------------------------------------------------------------------
# Students
# ---------------------------------------------------------------------------

class StudentCreate(BaseModel):
    student_code: str = Field(min_length=2, max_length=80, pattern=r"^[A-Za-z0-9_-]+$")
    full_name: str = Field(min_length=2, max_length=160)
    exam: str = Field(min_length=2, max_length=40)
    target_year: int | None = Field(default=None, ge=2025, le=2035)
    class_level: str | None = Field(default=None, max_length=40)
    phone: str | None = Field(default=None, max_length=20)


class StudentOut(StudentCreate):
    model_config = ConfigDict(from_attributes=True)
    id: int
    org_id: int


# ---------------------------------------------------------------------------
# Assessments
# ---------------------------------------------------------------------------

class AssessmentCreate(BaseModel):
    student_code: str
    test_date: date
    exam: str
    subject: str = Field(min_length=1, max_length=80)
    topic: str = Field(min_length=1, max_length=160)
    score: float = Field(ge=0)
    max_score: float = Field(gt=0)
    test_name: str = Field(default="", max_length=120)

    @model_validator(mode="after")
    def score_not_over_max(self):
        if self.score > self.max_score:
            raise ValueError("score cannot exceed max_score")
        return self


class AssessmentOut(AssessmentCreate):
    model_config = ConfigDict(from_attributes=True)
    id: int
    org_id: int


# ---------------------------------------------------------------------------
# Scheduled Tests
# ---------------------------------------------------------------------------

class ScheduledTestCreate(BaseModel):
    exam: str = Field(min_length=2, max_length=40)
    subject: str = Field(min_length=1, max_length=80)
    topic: str = Field(min_length=1, max_length=160)
    test_name: str = Field(min_length=1, max_length=120)
    test_date: date
    target_students: str | None = Field(default=None)   # comma-sep codes or null=all
    instructions: str | None = Field(default=None)


class ScheduledTestOut(ScheduledTestCreate):
    model_config = ConfigDict(from_attributes=True)
    id: int
    org_id: int
    created_at: datetime


# ---------------------------------------------------------------------------
# Student Dashboard — computed response shapes (not DB models)
# ---------------------------------------------------------------------------

class SubjectStat(BaseModel):
    subject: str
    avg_percentage: float
    attempts: int
    trend: str          # improving / stable / declining
    predicted_next: float


class TopicGap(BaseModel):
    subject: str
    topic: str
    mastery_percent: float
    exam_weightage: float
    priority_score: float   # weightage × (1 - mastery) — higher = more urgent
    attempts: int


class UpcomingTest(BaseModel):
    id: int
    test_name: str
    subject: str
    topic: str
    test_date: date
    days_left: int
    instructions: str | None


class RankPrediction(BaseModel):
    exam: str
    current_avg_percent: float
    projected_percent: float        # from ML model
    estimated_rank_low: int | None
    estimated_rank_high: int | None
    cutoff_rank_general: int | None
    cutoff_year: int | None
    probability_of_selection: float | None   # 0-1


class StudentDashboard(BaseModel):
    student_code: str
    full_name: str
    exam: str
    target_year: int | None
    class_level: str | None
    overall_avg: float
    total_tests: int
    subjects: list[SubjectStat]
    top_gaps: list[TopicGap]          # top 5 priority topics to study
    upcoming_tests: list[UpcomingTest]
    rank_prediction: RankPrediction | None
