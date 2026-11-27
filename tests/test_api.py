"""API integration tests using FastAPI's TestClient (no real HTTP server needed)."""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.main import app
from backend.database import Base, get_db
from backend.security import hash_password
from backend.models import User, Student

# ---------------------------------------------------------------------------
# In-memory SQLite — StaticPool so all sessions share the same DB instance.
# ---------------------------------------------------------------------------
test_engine = create_engine(
    "sqlite:///:memory:",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestSession = sessionmaker(bind=test_engine, autoflush=False, autocommit=False)


def override_get_db():
    db = TestSession()
    try:
        yield db
    finally:
        db.close()


app.dependency_overrides[get_db] = override_get_db

ADMIN_EMAIL = "admin@example.com"
ADMIN_PASSWORD = "TestPass@123"


@pytest.fixture(scope="session", autouse=True)
def create_tables():
    """Create schema once per test session."""
    Base.metadata.create_all(bind=test_engine)
    yield
    Base.metadata.drop_all(bind=test_engine)


@pytest.fixture(autouse=True)
def clean_and_seed():
    """
    Before each test: wipe all rows, seed a fresh admin user.
    After each test: wipe rows so nothing leaks between tests.

    Using DELETE (not drop/recreate) with StaticPool keeps the same connection
    alive, which is required for in-memory SQLite to retain its data.
    """
    db = TestSession()
    db.execute(text("DELETE FROM assessments"))
    db.execute(text("DELETE FROM students"))
    db.execute(text("DELETE FROM users"))
    db.add(User(
        email=ADMIN_EMAIL,
        full_name="Test Admin",
        role="admin",
        password_hash=hash_password(ADMIN_PASSWORD),
        is_active=True,
    ))
    db.commit()
    db.close()
    yield
    db2 = TestSession()
    db2.execute(text("DELETE FROM assessments"))
    db2.execute(text("DELETE FROM students"))
    db2.execute(text("DELETE FROM users"))
    db2.commit()
    db2.close()


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture
def auth_client(client):
    """TestClient with a valid admin JWT pre-attached."""
    r = client.post("/auth/token", data={"username": ADMIN_EMAIL, "password": ADMIN_PASSWORD})
    assert r.status_code == 200, f"Login failed in fixture: {r.text}"
    client.headers.update({"Authorization": f"Bearer {r.json()['access_token']}"})
    return client


# ---------------------------------------------------------------------------
# Health
# ---------------------------------------------------------------------------

def test_health(client):
    assert client.get("/health").json() == {"status": "healthy"}


# ---------------------------------------------------------------------------
# Authentication
# ---------------------------------------------------------------------------

def test_login_returns_token(client):
    r = client.post("/auth/token", data={"username": ADMIN_EMAIL, "password": ADMIN_PASSWORD})
    assert r.status_code == 200
    body = r.json()
    assert "access_token" in body
    assert body["token_type"] == "bearer"


def test_login_wrong_password_returns_401(client):
    r = client.post("/auth/token", data={"username": ADMIN_EMAIL, "password": "WrongPass"})
    assert r.status_code == 401


def test_protected_endpoint_rejects_anonymous_user(client):
    assert client.get("/students").status_code == 401


def test_me_returns_current_user(auth_client):
    r = auth_client.get("/auth/me")
    assert r.status_code == 200
    assert r.json()["email"] == ADMIN_EMAIL


# ---------------------------------------------------------------------------
# Students
# ---------------------------------------------------------------------------

def test_create_student(auth_client):
    r = auth_client.post("/students", json={
        "student_code": "TS001", "full_name": "Test Student", "exam": "JEE"
    })
    assert r.status_code == 201
    assert r.json()["student_code"] == "TS001"


def test_duplicate_student_returns_409(auth_client):
    payload = {"student_code": "TS002", "full_name": "Dup Student", "exam": "NEET"}
    auth_client.post("/students", json=payload)
    r = auth_client.post("/students", json=payload)
    assert r.status_code == 409


def test_list_students(auth_client):
    auth_client.post("/students", json={"student_code": "TS003", "full_name": "A Student", "exam": "JEE"})
    r = auth_client.get("/students")
    assert r.status_code == 200
    assert len(r.json()) >= 1


# ---------------------------------------------------------------------------
# Assessments
# ---------------------------------------------------------------------------

def test_create_assessment(auth_client):
    auth_client.post("/students", json={"student_code": "TS010", "full_name": "Assess Student", "exam": "JEE"})
    r = auth_client.post("/assessments", json={
        "student_code": "TS010", "test_date": "2026-08-01",
        "exam": "JEE", "subject": "Physics", "topic": "Kinematics",
        "score": 15, "max_score": 20, "test_name": "UT1",
    })
    assert r.status_code == 201


def test_assessment_for_nonexistent_student_returns_404(auth_client):
    r = auth_client.post("/assessments", json={
        "student_code": "GHOST", "test_date": "2026-08-01",
        "exam": "JEE", "subject": "Physics", "topic": "Kinematics",
        "score": 15, "max_score": 20, "test_name": "UT1",
    })
    assert r.status_code == 404


def test_score_over_max_rejected_by_schema(auth_client):
    """Pydantic model_validator must reject score > max_score (HTTP 422)."""
    r = auth_client.post("/assessments", json={
        "student_code": "TS010", "test_date": "2026-08-01",
        "exam": "JEE", "subject": "Physics", "topic": "Kinematics",
        "score": 25, "max_score": 20, "test_name": "UT1",
    })
    assert r.status_code == 422


# ---------------------------------------------------------------------------
# Analytics
# ---------------------------------------------------------------------------

def test_analytics_summary_empty(auth_client):
    r = auth_client.get("/analytics/summary")
    assert r.status_code == 200
    assert r.json()["kpis"]["records"] == 0


def test_analytics_predict_empty(auth_client):
    r = auth_client.get("/analytics/predict")
    assert r.status_code == 200
    assert r.json() == []


def test_analytics_predict_returns_data(auth_client):
    auth_client.post("/students", json={"student_code": "TS020", "full_name": "Pred Student", "exam": "JEE"})
    for i, (d, score) in enumerate([("2026-08-01", 12), ("2026-08-15", 15), ("2026-09-01", 17)]):
        auth_client.post("/assessments", json={
            "student_code": "TS020", "test_date": d,
            "exam": "JEE", "subject": "Physics", "topic": "Kinematics",
            "score": score, "max_score": 20, "test_name": f"UT{i+1}",
        })
    r = auth_client.get("/analytics/predict")
    assert r.status_code == 200
    results = r.json()
    assert len(results) == 1
    assert results[0]["student_code"] == "TS020"
    assert results[0]["trend"] == "improving"
