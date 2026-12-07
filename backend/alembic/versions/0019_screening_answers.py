from alembic import op
import sqlalchemy as sa
revision="0019"
down_revision="0018"
branch_labels=None
depends_on=None
def upgrade():
    op.create_table("screening_answers",
        sa.Column("id",sa.Integer(),primary_key=True),
        sa.Column("user_id",sa.Integer(),sa.ForeignKey("users.id",ondelete="CASCADE"),nullable=False),
        sa.Column("question_key",sa.String(50),nullable=False),
        sa.Column("answer",sa.String(100),nullable=False),
        sa.Column("approved_at",sa.DateTime(),nullable=False),
        sa.UniqueConstraint("user_id","question_key",name="uq_screening_user_question"))
    op.create_index("ix_screening_answers_user_id","screening_answers",["user_id"])
def downgrade():
    op.drop_index("ix_screening_answers_user_id",table_name="screening_answers")
    op.drop_table("screening_answers")
