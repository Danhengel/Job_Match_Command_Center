from datetime import datetime
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from app.core.security import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.models.screening import ScreeningAnswer
from app.models.application import Application
from app.models.job import Job
from app.services.ats_application import public_questions

router=APIRouter(prefix="/api/screening",tags=["Screening preparation"])
QUESTIONS={
 "relocation":{"label":"Willing to relocate?","options":["Yes","No","Depends on location"]},
 "travel":{"label":"Willing to travel for work?","options":["Yes","No","Depends on frequency"]},
 "notice":{"label":"Typical notice period","options":["Immediately","Two weeks","Four weeks","Negotiable"]},
 "arrangement":{"label":"Preferred work arrangement","options":["Remote","Hybrid","On-site","Flexible"]},
}

class Answer(BaseModel):
    answer:str=Field(min_length=1,max_length=100)
    approved:Literal[True]

@router.get("/answers")
def list_answers(user:User=Depends(get_current_user),db:Session=Depends(get_db)):
    rows={r.question_key:r for r in db.query(ScreeningAnswer).filter(ScreeningAnswer.user_id==user.id).all()}
    return [{"key":k,**q,"answer":rows[k].answer if k in rows else None} for k,q in QUESTIONS.items()]

@router.put("/answers/{key}")
def save(key:str,body:Answer,user:User=Depends(get_current_user),db:Session=Depends(get_db)):
    if key not in QUESTIONS or body.answer not in QUESTIONS[key]["options"]:
        raise HTTPException(422,"Select an approved answer option")
    db.query(User).filter(User.id==user.id).with_for_update().first()
    row=db.query(ScreeningAnswer).filter(ScreeningAnswer.user_id==user.id,ScreeningAnswer.question_key==key).first()
    if not row:
        row=ScreeningAnswer(user_id=user.id,question_key=key)
        db.add(row)
    row.answer=body.answer
    row.approved_at=datetime.utcnow()
    db.commit()
    return {"key":key,"answer":body.answer}

@router.delete("/answers/{key}")
def remove(key:str,user:User=Depends(get_current_user),db:Session=Depends(get_db)):
    db.query(ScreeningAnswer).filter(ScreeningAnswer.user_id==user.id,ScreeningAnswer.question_key==key).delete()
    db.commit()
    return {"removed":True}

@router.get("/questions/{application_id}")
def preview(application_id:int,user:User=Depends(get_current_user),db:Session=Depends(get_db)):
    app=db.query(Application).filter(Application.id==application_id,Application.user_id==user.id).first()
    if not app: raise HTTPException(404,"Application not found")
    job=db.query(Job).filter(Job.id==app.job_id).first()
    if not job: raise HTTPException(404,"Job not found")
    return public_questions(job.url)
