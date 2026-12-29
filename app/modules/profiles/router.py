from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from app.core.dependencies import current_user
from app.database.connection import get_db
from app.database.models import User, UserProfile
from app.schemas import ProfileResponse, ProfileUpdate

router = APIRouter(prefix='/api/v1/profiles', tags=['profiles'])

@router.get('/me', response_model=ProfileResponse)
def get_my_profile(user: User = Depends(current_user)):
    return user.profile

@router.patch('/me', response_model=ProfileResponse)
def update_my_profile(payload: ProfileUpdate, user: User = Depends(current_user), db: Session = Depends(get_db)):
    profile = user.profile or UserProfile(user_id=user.id, full_name=payload.full_name or '')
    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(profile, key, value)
    user.profile = profile
    db.add(user)
    db.commit()
    db.refresh(profile)
    return profile
