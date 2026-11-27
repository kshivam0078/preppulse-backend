"""Initial PrepPulse users, students and assessments."""
from alembic import op
import sqlalchemy as sa

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None

def upgrade():
    op.create_table("users",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("email", sa.String(255), nullable=False),
        sa.Column("full_name", sa.String(160), nullable=False),
        sa.Column("password_hash", sa.String(255), nullable=False),
        sa.Column("role", sa.String(20), nullable=False),
        sa.Column("student_code", sa.String(80), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("email"), sa.UniqueConstraint("student_code"))
    op.create_index("ix_users_email", "users", ["email"], unique=True)
    op.create_table("students",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("student_code", sa.String(80), nullable=False),
        sa.Column("full_name", sa.String(160), nullable=False),
        sa.Column("exam", sa.String(40), nullable=False),
        sa.Column("class_level", sa.String(40), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("student_code"))
    op.create_index("ix_students_student_code", "students", ["student_code"], unique=True)
    op.create_table("assessments",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("student_code", sa.String(80), nullable=False),
        sa.Column("test_date", sa.Date(), nullable=False),
        sa.Column("exam", sa.String(40), nullable=False),
        sa.Column("subject", sa.String(80), nullable=False),
        sa.Column("topic", sa.String(160), nullable=False),
        sa.Column("score", sa.Float(), nullable=False),
        sa.Column("max_score", sa.Float(), nullable=False),
        sa.Column("test_name", sa.String(120), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["student_code"], ["students.student_code"], ondelete="CASCADE"),
        sa.UniqueConstraint("student_code", "test_date", "subject", "topic", "test_name", name="uq_assessment_attempt"))
    op.create_index("ix_assessments_student_code", "assessments", ["student_code"])

def downgrade():
    op.drop_index("ix_assessments_student_code", table_name="assessments")
    op.drop_table("assessments")
    op.drop_index("ix_students_student_code", table_name="students")
    op.drop_table("students")
    op.drop_index("ix_users_email", table_name="users")
    op.drop_table("users")
