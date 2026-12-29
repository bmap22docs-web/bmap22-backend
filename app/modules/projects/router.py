from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.dependencies import current_user
from app.database.connection import get_db
from app.database.models import Project, ProjectActivity, ProjectMilestone, User
from app.schemas import (
    MilestoneCreate, MilestoneResponse, MilestoneUpdate, ProjectActivityResponse,
    ProjectResponse, ProjectUpdate,
)

router = APIRouter(prefix='/api/v1/projects', tags=['projects'])


def _project_or_404(project_id: str, user: User, db: Session) -> Project:
    project = db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail='Project not found')
    if user.role != 'admin' and user.id not in {project.client_id, project.expert_id}:
        raise HTTPException(status_code=403, detail='Project access is restricted to its participants')
    return project


def _activity(db: Session, project: Project, user: User, event: str, detail: str | None = None):
    db.add(ProjectActivity(project_id=project.id, actor_id=user.id, event_type=event, detail=detail))


@router.get('', response_model=list[ProjectResponse])
def list_projects(user: User = Depends(current_user), db: Session = Depends(get_db)):
    query = select(Project).order_by(Project.updated_at.desc())
    if user.role != 'admin':
        query = query.where((Project.client_id == user.id) | (Project.expert_id == user.id))
    return list(db.scalars(query).all())


@router.get('/{project_id}', response_model=ProjectResponse)
def get_project(project_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return _project_or_404(project_id, user, db)


@router.patch('/{project_id}', response_model=ProjectResponse)
def update_project(project_id: str, payload: ProjectUpdate, user: User = Depends(current_user), db: Session = Depends(get_db)):
    project = _project_or_404(project_id, user, db)
    if user.role != 'admin' and user.id != project.client_id and payload.status in {'completed', 'cancelled'}:
        raise HTTPException(status_code=403, detail='Only the client can close or cancel a project')
    if payload.status is not None:
        if project.status in {'completed', 'cancelled'} and payload.status != project.status:
            raise HTTPException(status_code=409, detail='This project is already closed')
        project.status = payload.status
        _activity(db, project, user, 'status_changed', payload.status)
    if payload.progress_percent is not None:
        project.progress_percent = payload.progress_percent
        _activity(db, project, user, 'progress_updated', str(payload.progress_percent))
    if payload.due_at is not None:
        project.due_at = payload.due_at
        _activity(db, project, user, 'deadline_updated', payload.due_at.isoformat())
    db.commit()
    db.refresh(project)
    return project


@router.get('/{project_id}/milestones', response_model=list[MilestoneResponse])
def list_milestones(project_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    project = _project_or_404(project_id, user, db)
    return list(db.scalars(select(ProjectMilestone).where(ProjectMilestone.project_id == project.id).order_by(ProjectMilestone.created_at)).all())


@router.post('/{project_id}/milestones', response_model=MilestoneResponse, status_code=201)
def create_milestone(project_id: str, payload: MilestoneCreate, user: User = Depends(current_user), db: Session = Depends(get_db)):
    project = _project_or_404(project_id, user, db)
    if project.status in {'completed', 'cancelled'}:
        raise HTTPException(status_code=409, detail='Cannot add milestones to a closed project')
    milestone = ProjectMilestone(project_id=project.id, title=payload.title, description=payload.description, due_at=payload.due_at)
    db.add(milestone)
    db.flush()
    _activity(db, project, user, 'milestone_created', milestone.title)
    db.commit()
    db.refresh(milestone)
    return milestone


@router.patch('/{project_id}/milestones/{milestone_id}', response_model=MilestoneResponse)
def update_milestone(project_id: str, milestone_id: str, payload: MilestoneUpdate, user: User = Depends(current_user), db: Session = Depends(get_db)):
    project = _project_or_404(project_id, user, db)
    milestone = db.scalar(select(ProjectMilestone).where(ProjectMilestone.id == milestone_id, ProjectMilestone.project_id == project.id))
    if milestone is None:
        raise HTTPException(status_code=404, detail='Milestone not found')
    if payload.title is not None:
        milestone.title = payload.title
    if payload.description is not None:
        milestone.description = payload.description
    if payload.due_at is not None:
        milestone.due_at = payload.due_at
    if payload.status is not None:
        milestone.status = payload.status
        milestone.completed_at = datetime.now(timezone.utc) if payload.status == 'completed' else None
        _activity(db, project, user, 'milestone_status_changed', f'{milestone.id}:{payload.status}')
    db.commit()
    db.refresh(milestone)
    return milestone


@router.get('/{project_id}/activity', response_model=list[ProjectActivityResponse])
def project_activity(project_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    project = _project_or_404(project_id, user, db)
    return list(db.scalars(select(ProjectActivity).where(ProjectActivity.project_id == project.id).order_by(ProjectActivity.created_at.desc())).all())
