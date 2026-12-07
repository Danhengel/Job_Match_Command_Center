from datetime import datetime
from sqlalchemy import DateTime, ForeignKey, String, Integer, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column
from app.db.base import Base

class ScreeningAnswer(Base):
    __tablename__="screening_answers"
    __table_args__=(UniqueConstraint("user_id","question_key",name="uq_screening_user_question"),)
    id:Mapped[int]=mapped_column(Integer,primary_key=True)
    user_id:Mapped[int]=mapped_column(ForeignKey("users.id",ondelete="CASCADE"),index=True)
    question_key:Mapped[str]=mapped_column(String(50))
    answer:Mapped[str]=mapped_column(String(100))
    approved_at:Mapped[datetime]=mapped_column(DateTime,default=datetime.utcnow)
