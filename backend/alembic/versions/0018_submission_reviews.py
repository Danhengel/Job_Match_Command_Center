"""Persist approved application review and user-reported submission evidence."""
from alembic import op
import sqlalchemy as sa

revision = "0018"
down_revision = "0017"
branch_labels = None
depends_on = None

def upgrade():
    op.create_table("submission_reviews",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("application_id", sa.Integer(), sa.ForeignKey("applications.id", ondelete="CASCADE"), nullable=False),
        sa.Column("tailoring_id", sa.Integer(), sa.ForeignKey("tailored_resumes.id", ondelete="SET NULL"), nullable=True),
        sa.Column("resume_digest", sa.String(64), nullable=False),
        sa.Column("job_digest", sa.String(64), nullable=False),
        sa.Column("salary_floor", sa.Integer(), nullable=False),
        sa.Column("confirmed_base_salary", sa.Integer(), nullable=False),
        sa.Column("state", sa.String(30), nullable=False),
        sa.Column("receipt_reference", sa.Text(), nullable=False),
        sa.Column("approved_at", sa.DateTime(), nullable=False),
        sa.Column("confirmed_at", sa.DateTime(), nullable=True),
        sa.UniqueConstraint("application_id", name="uq_submission_review_application"))
    op.create_index("ix_submission_reviews_application_id", "submission_reviews", ["application_id"])

def downgrade():
    op.drop_index("ix_submission_reviews_application_id", table_name="submission_reviews")
    op.drop_table("submission_reviews")
