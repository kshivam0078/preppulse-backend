"""Multi-tenant schema: organizations, scheduled_tests, syllabus_topics, past_cutoffs."""
from alembic import op
import sqlalchemy as sa

revision = "0002_multi_tenant"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def upgrade():
    # Organizations
    op.create_table("organizations",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("slug", sa.String(80), nullable=False),
        sa.Column("exam_focus", sa.String(120), nullable=False, server_default="JEE,NEET"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default="1"),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("slug"),
    )
    op.create_index("ix_organizations_slug", "organizations", ["slug"], unique=True)

    # Add org_id to users
    op.add_column("users", sa.Column("org_id", sa.Integer(),
                  sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=True))
    op.create_index("ix_users_org_id", "users", ["org_id"])

    # Add org_id + new fields to students
    op.add_column("students", sa.Column("org_id", sa.Integer(),
                  sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=True))
    op.add_column("students", sa.Column("target_year", sa.Integer(), nullable=True))
    op.add_column("students", sa.Column("phone", sa.String(20), nullable=True))
    op.create_index("ix_students_org_id", "students", ["org_id"])
    op.create_unique_constraint("uq_student_per_org", "students", ["org_id", "student_code"])

    # Add org_id to assessments
    op.add_column("assessments", sa.Column("org_id", sa.Integer(),
                  sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=True))
    op.create_index("ix_assessments_org_id", "assessments", ["org_id"])

    # Scheduled tests
    op.create_table("scheduled_tests",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("org_id", sa.Integer(), sa.ForeignKey("organizations.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("exam", sa.String(40), nullable=False),
        sa.Column("subject", sa.String(80), nullable=False),
        sa.Column("topic", sa.String(160), nullable=False),
        sa.Column("test_name", sa.String(120), nullable=False),
        sa.Column("test_date", sa.Date(), nullable=False),
        sa.Column("target_students", sa.Text(), nullable=True),
        sa.Column("instructions", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_scheduled_tests_org_id", "scheduled_tests", ["org_id"])

    # Syllabus topics
    op.create_table("syllabus_topics",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("exam", sa.String(40), nullable=False),
        sa.Column("subject", sa.String(80), nullable=False),
        sa.Column("chapter", sa.String(160), nullable=False),
        sa.Column("topic", sa.String(160), nullable=False),
        sa.Column("weightage_percent", sa.Float(), nullable=False, server_default="0"),
        sa.Column("avg_questions", sa.Float(), nullable=False, server_default="1"),
        sa.Column("difficulty", sa.String(20), nullable=False, server_default="medium"),
        sa.UniqueConstraint("exam", "subject", "topic", name="uq_syllabus_topic"),
    )
    op.create_index("ix_syllabus_exam", "syllabus_topics", ["exam"])

    # Past cutoffs
    op.create_table("past_cutoffs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("exam", sa.String(40), nullable=False),
        sa.Column("year", sa.Integer(), nullable=False),
        sa.Column("category", sa.String(20), nullable=False),
        sa.Column("cutoff_percentile", sa.Float(), nullable=True),
        sa.Column("cutoff_score", sa.Float(), nullable=True),
        sa.Column("cutoff_rank", sa.Integer(), nullable=True),
        sa.Column("total_candidates", sa.Integer(), nullable=True),
        sa.UniqueConstraint("exam", "year", "category", name="uq_cutoff"),
    )
    op.create_index("ix_cutoffs_exam", "past_cutoffs", ["exam"])


def downgrade():
    op.drop_table("past_cutoffs")
    op.drop_table("syllabus_topics")
    op.drop_table("scheduled_tests")
    op.drop_index("ix_assessments_org_id", "assessments")
    op.drop_column("assessments", "org_id")
    op.drop_constraint("uq_student_per_org", "students", type_="unique")
    op.drop_index("ix_students_org_id", "students")
    op.drop_column("students", "phone")
    op.drop_column("students", "target_year")
    op.drop_column("students", "org_id")
    op.drop_index("ix_users_org_id", "users")
    op.drop_column("users", "org_id")
    op.drop_index("ix_organizations_slug", "organizations")
    op.drop_table("organizations")
