from datetime import datetime
from sqlalchemy import DateTime, ForeignKey, String, Text, Integer, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column
from app.db.base import Base

class SubmissionReview(Base):
    __tablename__ = "submission_reviews"
    __table_args__ = (UniqueConstraint("application_id", name="uq_submission_review_application"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    application_id: Mapped[int] = mapped_column(ForeignKey("applications.id", ondelete="CASCADE"), index=True)
    tailoring_id: Mapped[int | None] = mapped_column(ForeignKey("tailored_resumes.id", ondelete="SET NULL"), nullable=True)
    resume_digest: Mapped[str] = mapped_column(String(64))
    job_digest: Mapped[str] = mapped_column(String(64))
    salary_floor: Mapped[int] = mapped_column(Integer)
    confirmed_base_salary: Mapped[int] = mapped_column(Integer)
    state: Mapped[str] = mapped_column(String(30), default="ready")
    receipt_reference: Mapped[str] = mapped_column(Text, default="")
    approved_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
