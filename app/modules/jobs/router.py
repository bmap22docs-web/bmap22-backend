from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import or_, select
from sqlalchemy.orm import Session
from app.core.dependencies import current_user, require_mode
from app.database.connection import get_db
from app.database.models import Job, User
from app.schemas import JobCreate, JobResponse

router = APIRouter(prefix='/api/v1/jobs', tags=['jobs'])

@router.get('', response_model=list[JobResponse])
def list_jobs(q: str | None = Query(default=None, max_length=120), category: str | None = None, location: str | None = None, work_mode: str | None = None, job_type: str | None = None, db: Session = Depends(get_db)):
    stmt = select(Job).where(Job.status == 'open')
    if q:
        term = f'%{q.strip()}%'
        stmt = stmt.where(or_(Job.title.ilike(term), Job.description.ilike(term), Job.skills.ilike(term), Job.location.ilike(term)))
    if category: stmt = stmt.where(Job.category == category)
    if location: stmt = stmt.where(Job.location.ilike(f'%{location}%'))
    if work_mode: stmt = stmt.where(Job.work_mode == work_mode)
    if job_type: stmt = stmt.where(Job.job_type == job_type)
    return list(db.scalars(stmt.order_by(Job.created_at.desc()).limit(100)).all())

@router.post('', response_model=JobResponse, status_code=201)
def create_job(payload: JobCreate, user: User = Depends(require_mode('client')), db: Session = Depends(get_db)):
    job = Job(client_id=user.id, **payload.model_dump())
    db.add(job)
    db.commit()
    db.refresh(job)
    return job

@router.get('/{job_id}', response_model=JobResponse)
def get_job(job_id: str, db: Session = Depends(get_db)):
    job = db.get(Job, job_id)
    if job is None: raise HTTPException(status_code=404, detail='Job not found')
    return job

@router.patch('/{job_id}', response_model=JobResponse)
def update_job(job_id: str, payload: JobCreate, user: User = Depends(current_user), db: Session = Depends(get_db)):
    job = db.get(Job, job_id)
    if job is None: raise HTTPException(status_code=404, detail='Job not found')
    if job.client_id != user.id and user.role != 'admin': raise HTTPException(status_code=403, detail='Only the owning Client can edit this job')
    for key, value in payload.model_dump().items(): setattr(job, key, value)
    db.commit(); db.refresh(job)
    return job

@router.delete('/{job_id}', status_code=204)
def close_job(job_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    job = db.get(Job, job_id)
    if job is None: raise HTTPException(status_code=404, detail='Job not found')
    if job.client_id != user.id and user.role != 'admin': raise HTTPException(status_code=403, detail='Only the owning Client can close this job')
    job.status = 'closed'
    db.commit()
