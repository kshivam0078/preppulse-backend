"""
Seed realistic demo data for PrepPulse:
  - 1 demo organization (Mentors Coaching Institute)
  - 2 users: org_admin + 1 student login
  - 6 students (JEE + NEET mix)
  - 60+ assessment records across 3 months
  - 6 upcoming scheduled tests
  - JEE Mains + NEET syllabus topics with weightages
  - Past cutoff data (2020-2024)
"""
from datetime import date, datetime
from pathlib import Path
import pandas as pd
from sqlalchemy import select
from backend.database import Base, engine, SessionLocal
from backend.models import Organization, User, Student, Assessment, ScheduledTest, SyllabusTopic, PastCutoff
from backend.security import hash_password

ROOT = Path(__file__).resolve().parents[1]


# ---------------------------------------------------------------------------
# Syllabus data — JEE Mains topic weightages (based on 2019-2024 papers)
# ---------------------------------------------------------------------------
JEE_SYLLABUS = [
    # (subject, chapter, topic, weightage_percent, avg_questions, difficulty)
    ("Physics", "Mechanics", "Kinematics", 5.0, 2, "medium"),
    ("Physics", "Mechanics", "Laws of Motion", 4.5, 2, "medium"),
    ("Physics", "Mechanics", "Work Energy Power", 4.0, 2, "medium"),
    ("Physics", "Mechanics", "Rotational Motion", 5.5, 2, "hard"),
    ("Physics", "Electrostatics", "Electrostatics", 7.2, 3, "hard"),
    ("Physics", "Electrostatics", "Current Electricity", 6.5, 3, "hard"),
    ("Physics", "Magnetism", "Magnetic Effects of Current", 5.0, 2, "medium"),
    ("Physics", "Optics", "Ray Optics", 4.5, 2, "easy"),
    ("Physics", "Optics", "Wave Optics", 4.0, 2, "medium"),
    ("Physics", "Modern Physics", "Dual Nature of Matter", 4.0, 2, "medium"),
    ("Physics", "Modern Physics", "Atoms and Nuclei", 3.5, 1, "medium"),
    ("Physics", "Waves", "Waves and Sound", 3.0, 1, "easy"),
    ("Chemistry", "Physical Chemistry", "Mole Concept", 5.0, 2, "medium"),
    ("Chemistry", "Physical Chemistry", "Atomic Structure", 4.5, 2, "medium"),
    ("Chemistry", "Physical Chemistry", "Chemical Bonding", 5.5, 2, "hard"),
    ("Chemistry", "Physical Chemistry", "Chemical Equilibrium", 4.0, 2, "medium"),
    ("Chemistry", "Physical Chemistry", "Thermodynamics", 4.5, 2, "hard"),
    ("Chemistry", "Physical Chemistry", "Electrochemistry", 4.0, 2, "hard"),
    ("Chemistry", "Organic Chemistry", "General Organic Chemistry", 4.0, 2, "medium"),
    ("Chemistry", "Organic Chemistry", "Reaction Mechanisms", 9.1, 4, "hard"),
    ("Chemistry", "Organic Chemistry", "Coordination Compounds", 4.2, 2, "medium"),
    ("Chemistry", "Inorganic Chemistry", "p-Block Elements", 5.0, 2, "medium"),
    ("Chemistry", "Inorganic Chemistry", "d and f Block Elements", 3.5, 1, "medium"),
    ("Mathematics", "Algebra", "Quadratic Equations", 4.0, 2, "easy"),
    ("Mathematics", "Algebra", "Sequences and Series", 3.5, 1, "medium"),
    ("Mathematics", "Algebra", "Matrices and Determinants", 5.0, 2, "medium"),
    ("Mathematics", "Algebra", "Complex Numbers", 4.5, 2, "medium"),
    ("Mathematics", "Calculus", "Limits and Continuity", 4.0, 2, "medium"),
    ("Mathematics", "Calculus", "Differentiation", 5.0, 2, "medium"),
    ("Mathematics", "Calculus", "Integration", 6.8, 3, "hard"),
    ("Mathematics", "Calculus", "Differential Equations", 3.5, 1, "hard"),
    ("Mathematics", "Coordinate Geometry", "Straight Lines", 3.0, 1, "easy"),
    ("Mathematics", "Coordinate Geometry", "Circles", 3.5, 1, "medium"),
    ("Mathematics", "Coordinate Geometry", "Conic Sections", 4.0, 2, "medium"),
    ("Mathematics", "Trigonometry", "Trigonometry", 4.0, 2, "medium"),
    ("Mathematics", "Vectors", "Vector Algebra", 3.0, 1, "easy"),
    ("Mathematics", "Vectors", "3D Geometry", 4.0, 2, "medium"),
    ("Mathematics", "Probability", "Probability", 4.0, 2, "medium"),
]

NEET_SYLLABUS = [
    ("Biology", "Cell Biology", "Cell Biology", 8.0, 5, "medium"),
    ("Biology", "Genetics", "Genetics and Evolution", 9.0, 6, "hard"),
    ("Biology", "Plant Physiology", "Plant Physiology", 5.0, 3, "medium"),
    ("Biology", "Human Physiology", "Human Physiology", 10.0, 6, "hard"),
    ("Biology", "Ecology", "Ecology and Environment", 6.0, 4, "medium"),
    ("Biology", "Reproduction", "Reproduction", 7.0, 4, "medium"),
    ("Physics", "Mechanics", "Kinematics", 6.0, 2, "medium"),
    ("Physics", "Mechanics", "Laws of Motion", 5.0, 2, "medium"),
    ("Physics", "Electrostatics", "Electrostatics", 6.0, 2, "medium"),
    ("Physics", "Optics", "Ray Optics", 7.0, 2, "easy"),
    ("Physics", "Modern Physics", "Atoms and Nuclei", 6.0, 2, "medium"),
    ("Chemistry", "Physical Chemistry", "Mole Concept", 5.0, 2, "medium"),
    ("Chemistry", "Physical Chemistry", "Chemical Equilibrium", 5.0, 2, "medium"),
    ("Chemistry", "Organic Chemistry", "Reaction Mechanisms", 8.0, 3, "hard"),
    ("Chemistry", "Inorganic Chemistry", "p-Block Elements", 6.0, 2, "medium"),
]

# ---------------------------------------------------------------------------
# Past cutoff data (NTA public data, JEE Mains + NEET General category)
# ---------------------------------------------------------------------------
CUTOFFS = [
    # (exam, year, category, cutoff_percentile, cutoff_score, cutoff_rank, total_candidates)
    ("JEE_MAINS", 2024, "General", 93.2, None, 11000, 1100000),
    ("JEE_MAINS", 2023, "General", 90.1, None, 14000, 1050000),
    ("JEE_MAINS", 2022, "General", 88.4, None, 16000, 980000),
    ("JEE_MAINS", 2021, "General", 87.9, None, 17500, 950000),
    ("JEE_MAINS", 2020, "General", 90.4, None, 13500, 920000),
    ("JEE_MAINS", 2024, "OBC", 79.7, None, 35000, 1100000),
    ("JEE_MAINS", 2024, "SC", 60.1, None, 80000, 1100000),
    ("JEE_MAINS", 2024, "ST", 46.7, None, 110000, 1100000),
    ("NEET", 2024, "General", None, 720, 50, 2400000),
    ("NEET", 2023, "General", None, 715, 60, 2100000),
    ("NEET", 2022, "General", None, 715, 55, 1870000),
    ("NEET", 2021, "General", None, 720, 50, 1620000),
    ("NEET", 2024, "OBC", None, 540, 200000, 2400000),
    ("NEET", 2024, "SC", None, 425, 450000, 2400000),
]


def seed():
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        # ---- Organization ----
        org = db.scalar(select(Organization).where(Organization.slug == "mentors-demo"))
        if not org:
            org = Organization(
                name="Mentors Coaching Institute (Demo)",
                slug="mentors-demo",
                exam_focus="JEE_MAINS,JEE_ADV,NEET",
            )
            db.add(org)
            db.flush()

        # ---- Users ----
        _upsert_user(db, org.id, "admin@mentors.demo", "Demo Admin", "org_admin", "Admin@Mentors2026", None)
        _upsert_user(db, org.id, "s001@mentors.demo", "Aarav Sharma", "student", "Student@001", "S001")
        _upsert_user(db, org.id, "s002@mentors.demo", "Ananya Verma", "student", "Student@002", "S002")
        _upsert_user(db, org.id, "s003@mentors.demo", "Rohan Kumar", "student", "Student@003", "S003")

        # ---- Students ----
        students_data = [
            ("S001", "Aarav Sharma",   "JEE_MAINS", 2027, "Class 12"),
            ("S002", "Ananya Verma",   "JEE_MAINS", 2027, "Class 12"),
            ("S003", "Rohan Kumar",    "NEET",       2027, "Class 12"),
            ("S004", "Ishita Singh",   "JEE_MAINS", 2027, "Class 12"),
            ("S005", "Aditya Gupta",   "NEET",       2027, "Class 12"),
            ("S006", "Priya Das",      "JEE_MAINS", 2028, "Class 11"),
        ]
        for code, name, exam, yr, cls in students_data:
            if not db.scalar(select(Student).where(Student.student_code == code, Student.org_id == org.id)):
                db.add(Student(org_id=org.id, student_code=code, full_name=name,
                               exam=exam, target_year=yr, class_level=cls))

        db.flush()

        # ---- Assessments from CSV ----
        csv_path = ROOT / "data" / "sample_assessments.csv"
        if csv_path.exists():
            frame = pd.read_csv(csv_path)
            for row in frame.to_dict("records"):
                exists = db.scalar(select(Assessment).where(
                    Assessment.org_id == org.id,
                    Assessment.student_code == row["student_id"],
                    Assessment.test_date == date.fromisoformat(row["test_date"]),
                    Assessment.subject == row["subject"],
                    Assessment.topic == row["topic"],
                    Assessment.test_name == row["test_name"],
                ))
                if not exists:
                    db.add(Assessment(
                        org_id=org.id,
                        student_code=row["student_id"],
                        test_date=date.fromisoformat(row["test_date"]),
                        exam=row["exam"], subject=row["subject"], topic=row["topic"],
                        score=float(row["score"]), max_score=float(row["max_score"]),
                        test_name=row["test_name"],
                    ))

        # ---- Scheduled Tests (upcoming) ----
        upcoming = [
            ("JEE_MAINS", "Physics",    "Electrostatics",      "Unit Test 4",   "2026-11-08"),
            ("JEE_MAINS", "Chemistry",  "Reaction Mechanisms", "Unit Test 4",   "2026-11-08"),
            ("JEE_MAINS", "Mathematics","Integration",          "Unit Test 4",   "2026-11-08"),
            ("NEET",       "Biology",   "Genetics and Evolution","Unit Test 4",  "2026-11-10"),
            ("JEE_MAINS", "Physics",    "Optics",              "Mock Test 2",   "2026-11-22"),
            ("NEET",       "Chemistry", "Chemical Equilibrium", "Mock Test 2",   "2026-11-24"),
        ]
        for exam, subj, topic, name, dt in upcoming:
            if not db.scalar(select(ScheduledTest).where(
                ScheduledTest.org_id == org.id, ScheduledTest.test_name == name,
                ScheduledTest.subject == subj,
            )):
                db.add(ScheduledTest(
                    org_id=org.id, exam=exam, subject=subj, topic=topic,
                    test_name=name, test_date=date.fromisoformat(dt),
                    instructions=f"Prepare {topic} thoroughly. Refer NCERT + module notes.",
                ))

        # ---- Syllabus ----
        for subj, chap, topic, wt, aq, diff in JEE_SYLLABUS:
            if not db.scalar(select(SyllabusTopic).where(
                SyllabusTopic.exam == "JEE_MAINS", SyllabusTopic.topic == topic
            )):
                db.add(SyllabusTopic(exam="JEE_MAINS", subject=subj, chapter=chap,
                                     topic=topic, weightage_percent=wt,
                                     avg_questions=aq, difficulty=diff))

        for subj, chap, topic, wt, aq, diff in NEET_SYLLABUS:
            if not db.scalar(select(SyllabusTopic).where(
                SyllabusTopic.exam == "NEET", SyllabusTopic.topic == topic
            )):
                db.add(SyllabusTopic(exam="NEET", subject=subj, chapter=chap,
                                     topic=topic, weightage_percent=wt,
                                     avg_questions=aq, difficulty=diff))

        # ---- Past Cutoffs ----
        for exam, yr, cat, pct, sc, rank, total in CUTOFFS:
            if not db.scalar(select(PastCutoff).where(
                PastCutoff.exam == exam, PastCutoff.year == yr, PastCutoff.category == cat
            )):
                db.add(PastCutoff(exam=exam, year=yr, category=cat,
                                  cutoff_percentile=pct, cutoff_score=sc,
                                  cutoff_rank=rank, total_candidates=total))

        db.commit()

    print("\n✓ PrepPulse demo data ready.")
    print("─" * 50)
    print("Admin:   admin@mentors.demo  /  Admin@Mentors2026")
    print("Student: s001@mentors.demo   /  Student@001  (Aarav Sharma)")
    print("Student: s002@mentors.demo   /  Student@002  (Ananya Verma)")
    print("Student: s003@mentors.demo   /  Student@003  (Rohan Kumar / NEET)")
    print("─" * 50)
    print("API docs: http://127.0.0.1:8000/docs")
    print("Dashboard: http://localhost:3000  (after Next.js is running)")


def _upsert_user(db, org_id, email, name, role, password, student_code):
    if not db.scalar(select(User).where(User.email == email)):
        db.add(User(org_id=org_id, email=email, full_name=name, role=role,
                    password_hash=hash_password(password), student_code=student_code))


if __name__ == "__main__":
    seed()
