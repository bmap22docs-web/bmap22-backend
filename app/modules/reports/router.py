from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from app.core.dependencies import current_user
from app.database.connection import get_db
from app.database.models import User, UserReport
from app.schemas import ReportCreate

router = APIRouter(prefix='/api/v1/reports', tags=['reports'])

@router.post('', status_code=201)
def create_report(payload: ReportCreate, user: User = Depends(current_user), db: Session = Depends(get_db)):
    report = UserReport(reporter_id=user.id, **payload.model_dump())
    db.add(report); db.commit(); db.refresh(report)
    return {'id': report.id, 'status': report.status, 'message': 'Report received for review'}
