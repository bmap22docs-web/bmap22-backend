from datetime import datetime, timedelta, timezone
import hashlib
import secrets

import httpx
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.dependencies import current_user
from app.core.security import create_access_token, hash_password, verify_password
from app.database.connection import get_db
from app.database.models import AuthToken, RefreshToken, User, UserProfile
from app.schemas import (
    EmailRequest, EmailTokenRequest, LoginRequest, MagicLinkConsumeRequest,
    MeResponse, MessageResponse, RegistrationResponse, RegisterRequest,
    ResetPasswordRequest, TokenResponse,
)
from app.services.email import EmailDeliveryError, email_service

router = APIRouter(prefix='/api/v1/auth', tags=['authentication'])


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _hash_token(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()


def _new_auth_token(db: Session, user: User, purpose: str, ttl: timedelta) -> str:
    raw = secrets.token_urlsafe(48)
    db.add(AuthToken(user_id=user.id, token_hash=_hash_token(raw), purpose=purpose, expires_at=_now() + ttl))
    return raw


def _consume_auth_token(db: Session, raw: str, purpose: str) -> tuple[AuthToken, User]:
    record = db.scalar(select(AuthToken).where(AuthToken.token_hash == _hash_token(raw), AuthToken.purpose == purpose))
    now = _now()
    if record is None or record.used_at is not None or record.expires_at <= now:
        raise HTTPException(status_code=400, detail='Invalid or expired token')
    user = db.get(User, record.user_id)
    if user is None or not user.is_active:
        raise HTTPException(status_code=400, detail='Account is unavailable')
    record.used_at = now
    return record, user


def issue_tokens(db: Session, user: User) -> TokenResponse:
    settings = get_settings()
    raw_refresh = secrets.token_urlsafe(48)
    token = RefreshToken(user_id=user.id, token_hash=_hash_token(raw_refresh), expires_at=_now() + timedelta(days=settings.refresh_token_days))
    db.add(token)
    db.commit()
    return TokenResponse(access_token=create_access_token(user.id, user.role), refresh_token=raw_refresh)


def _send_verification(user: User, raw: str) -> bool:
    settings = get_settings()
    link = f"{settings.public_base_url.rstrip('/')}/api/v1/auth/verify-email?token={raw}"
    try:
        return email_service.send(to=user.email, subject='Verify your BMAP22 account', text=f'Open this link to verify your BMAP22 account:\n\n{link}')
    except EmailDeliveryError:
        return False


@router.post('/register', response_model=RegistrationResponse, status_code=201)
def register(payload: RegisterRequest, db: Session = Depends(get_db)):
    email = payload.email.lower()
    if db.scalar(select(User).where(User.email == email)):
        raise HTTPException(status_code=409, detail='An account with these credentials already exists')
    user = User(email=email, password_hash=hash_password(payload.password), mode=payload.mode, is_email_verified=False)
    user.profile = UserProfile(full_name=payload.full_name)
    db.add(user)
    try:
        db.flush()
        raw = _new_auth_token(db, user, 'email_verification', timedelta(hours=24))
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail='An account with these credentials already exists')
    delivered = _send_verification(user, raw)
    return RegistrationResponse(user_id=user.id, email=user.email, verification_email_sent=delivered)


@router.get('/verify-email', response_model=MessageResponse)
def verify_email(token: str, db: Session = Depends(get_db)):
    record, user = _consume_auth_token(db, token, 'email_verification')
    user.is_email_verified = True
    db.commit()
    return MessageResponse(message='Email verified successfully')


@router.post('/resend-verification', response_model=MessageResponse)
def resend_verification(payload: EmailRequest, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == payload.email.lower()))
    if user is None or user.is_email_verified:
        return MessageResponse(message='If the account exists and needs verification, an email will be sent.')
    raw = _new_auth_token(db, user, 'email_verification', timedelta(hours=24))
    db.commit()
    delivered = _send_verification(user, raw)
    return MessageResponse(message='Verification email processed', delivered=delivered)


@router.post('/login', response_model=TokenResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == payload.email.lower()))
    if user is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail='Invalid credentials')
    if not user.is_email_verified:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail='Email verification is required')
    return issue_tokens(db, user)


@router.post('/refresh', response_model=TokenResponse)
def refresh(refresh_token: str, db: Session = Depends(get_db)):
    record = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == _hash_token(refresh_token)))
    now = _now()
    if record is None or record.revoked_at is not None or record.expires_at <= now:
        raise HTTPException(status_code=401, detail='Invalid refresh token')
    record.revoked_at = now
    user = db.get(User, record.user_id)
    if user is None or not user.is_active or not user.is_email_verified:
        db.commit()
        raise HTTPException(status_code=401, detail='Account is unavailable')
    return issue_tokens(db, user)


@router.post('/logout', response_model=MessageResponse)
def logout(refresh_token: str, db: Session = Depends(get_db)):
    record = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == _hash_token(refresh_token)))
    if record and record.revoked_at is None:
        record.revoked_at = _now()
        db.commit()
    return MessageResponse(message='Session revoked')


@router.post('/logout-all', response_model=MessageResponse)
def logout_all(user: User = Depends(current_user), db: Session = Depends(get_db)):
    db.execute(update(RefreshToken).where(RefreshToken.user_id == user.id, RefreshToken.revoked_at.is_(None)).values(revoked_at=_now()))
    db.commit()
    return MessageResponse(message='All sessions revoked')


@router.post('/password-reset/request', response_model=MessageResponse)
def password_reset_request(payload: EmailRequest, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == payload.email.lower()))
    delivered = None
    if user and user.is_active:
        raw = _new_auth_token(db, user, 'password_reset', timedelta(minutes=30))
        db.commit()
        settings = get_settings()
        link = f"{settings.public_base_url.rstrip('/')}/reset-password?token={raw}"
        try:
            delivered = email_service.send(to=user.email, subject='Reset your BMAP22 password', text=f'Use this link within 30 minutes:\n\n{link}')
        except EmailDeliveryError:
            delivered = False
    return MessageResponse(message='If the account exists, password-reset instructions will be sent.', delivered=delivered)


@router.post('/password-reset/confirm', response_model=MessageResponse)
def password_reset_confirm(payload: ResetPasswordRequest, db: Session = Depends(get_db)):
    _, user = _consume_auth_token(db, payload.token, 'password_reset')
    user.password_hash = hash_password(payload.new_password)
    db.execute(update(RefreshToken).where(RefreshToken.user_id == user.id, RefreshToken.revoked_at.is_(None)).values(revoked_at=_now()))
    db.commit()
    return MessageResponse(message='Password reset successfully')


@router.post('/magic-link/request', response_model=MessageResponse)
def magic_link_request(payload: EmailRequest, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == payload.email.lower()))
    delivered = None
    if user and user.is_active and user.is_email_verified:
        raw = _new_auth_token(db, user, 'magic_link', timedelta(minutes=15))
        db.commit()
        settings = get_settings()
        link = f"{settings.android_magic_link_base_url}?token={raw}"
        try:
            delivered = email_service.send(to=user.email, subject='Your BMAP22 sign-in link', text=f'Open this link in the BMAP22 app:\n\n{link}')
        except EmailDeliveryError:
            delivered = False
    return MessageResponse(message='If the account exists, a sign-in link will be sent.', delivered=delivered)


@router.post('/magic-link/consume', response_model=TokenResponse)
def magic_link_consume(payload: MagicLinkConsumeRequest, db: Session = Depends(get_db)):
    _, user = _consume_auth_token(db, payload.token, 'magic_link')
    db.commit()
    return issue_tokens(db, user)


@router.post('/google', response_model=TokenResponse)
def google_sign_in(id_token: str, db: Session = Depends(get_db)):
    settings = get_settings()
    if not settings.google_client_id:
        raise HTTPException(status_code=503, detail='Google Sign-In is not configured')
    try:
        response = httpx.get('https://oauth2.googleapis.com/tokeninfo', params={'id_token': id_token}, timeout=10)
        response.raise_for_status()
        claims = response.json()
    except (httpx.HTTPError, ValueError):
        raise HTTPException(status_code=401, detail='Invalid Google ID token')
    if claims.get('aud') != settings.google_client_id or claims.get('email_verified') != 'true' or not claims.get('email'):
        raise HTTPException(status_code=401, detail='Google ID token validation failed')
    email = claims['email'].lower()
    user = db.scalar(select(User).where(User.email == email))
    if user is None:
        user = User(email=email, password_hash=hash_password(secrets.token_urlsafe(32)), mode='client', is_email_verified=True)
        user.profile = UserProfile(full_name=claims.get('name') or email.split('@')[0])
        db.add(user)
        db.commit()
        db.refresh(user)
    return issue_tokens(db, user)


@router.get('/me', response_model=MeResponse)
def me(user: User = Depends(current_user)):
    return user
