from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from app.core.dependencies import current_user
from app.database.connection import get_db
from app.database.models import Job, JobApplication, Project, ProjectActivity, User
from app.schemas import ApplicationCreate, ApplicationDecision, ApplicationDecisionResponse, ApplicationResponse

router = APIRouter(prefix='/api/v1/applications', tags=['applications'])

@router.post('/jobs/{job_id}', response_model=ApplicationResponse, status_code=201)
def apply(job_id: str, payload: ApplicationCreate, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if user.mode != 'expert': raise HTTPException(status_code=403, detail='Expert mode is required to apply')
    job = db.get(Job, job_id)
    if job is None or job.status != 'open': raise HTTPException(status_code=404, detail='Open job not found')
    if job.client_id == user.id: raise HTTPException(status_code=400, detail='You cannot apply to your own job')
    if db.scalar(select(JobApplication).where(JobApplication.job_id == job_id, JobApplication.expert_id == user.id)):
        raise HTTPException(status_code=409, detail='You have already applied to this job')
    application = JobApplication(job_id=job_id, expert_id=user.id, cover_note=payload.cover_note)
    db.add(application)
    try: db.commit()
    except IntegrityError:
        db.rollback(); raise HTTPException(status_code=409, detail='You have already applied to this job')
    db.refresh(application)
    return application

@router.get('/me', response_model=list[ApplicationResponse])
def my_applications(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return list(db.scalars(select(JobApplication).where(JobApplication.expert_id == user.id).order_by(JobApplication.created_at.desc())).all())

@router.get('/jobs/{job_id}', response_model=list[ApplicationResponse])
def job_applications(job_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    job = db.get(Job, job_id)
    if job is None: raise HTTPException(status_code=404, detail='Job not found')
    if job.client_id != user.id and user.role != 'admin': raise HTTPException(status_code=403, detail='Only the job owner can view applications')
    return list(db.scalars(select(JobApplication).where(JobApplication.job_id == job_id).order_by(JobApplication.created_at.desc())).all())

@router.patch('/{application_id}/decision', response_model=ApplicationDecisionResponse)
def decide_application(application_id: str, payload: ApplicationDecision, user: User = Depends(current_user), db: Session = Depends(get_db)):
    application = db.get(JobApplication, application_id)
    if application is None:
        raise HTTPException(status_code=404, detail='Application not found')
    job = db.get(Job, application.job_id)
    if job is None or (job.client_id != user.id and user.role != 'admin'):
        raise HTTPException(status_code=403, detail='Only the job owner can decide applications')
    if application.status in {'accepted', 'rejected'} and application.status != payload.status:
        raise HTTPException(status_code=409, detail='This application decision cannot be changed')
    application.status = payload.status
    project_id = None
    if payload.status == 'accepted':
        project = db.scalar(select(Project).where(Project.application_id == application.id))
        if project is None:
            project = Project(application_id=application.id, job_id=job.id, client_id=job.client_id,
                              expert_id=application.expert_id, title=job.title, description=job.description)
            db.add(project)
            db.flush()
            db.add(ProjectActivity(project_id=project.id, actor_id=user.id, event_type='created', detail='Project created from accepted application'))
        project_id = project.id
        job.status = 'filled'
    db.commit()
    db.refresh(application)
    return ApplicationDecisionResponse(application=application, project_id=project_id)
