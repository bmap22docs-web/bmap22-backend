from collections import defaultdict
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, WebSocket, WebSocketDisconnect
from jwt import InvalidTokenError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.dependencies import current_user
from app.core.security import decode_access_token
from app.database.connection import SessionLocal, get_db
from app.database.models import Conversation, ConversationParticipant, Message, Project, User
from app.schemas import ConversationCreate, ConversationResponse, MessageCreate, MessageResponse, UnreadCountResponse

router = APIRouter(prefix='/api/v1/conversations', tags=['messaging'])
ws_router = APIRouter(tags=['messaging'])


class ConnectionManager:
    def __init__(self):
        self.connections: dict[str, set[WebSocket]] = defaultdict(set)

    async def connect(self, conversation_id: str, websocket: WebSocket):
        await websocket.accept()
        self.connections[conversation_id].add(websocket)

    def disconnect(self, conversation_id: str, websocket: WebSocket):
        sockets = self.connections.get(conversation_id, set())
        sockets.discard(websocket)
        if not sockets:
            self.connections.pop(conversation_id, None)

    async def broadcast(self, conversation_id: str, payload: dict[str, Any], exclude: WebSocket | None = None):
        stale = []
        for socket in list(self.connections.get(conversation_id, set())):
            if socket is exclude:
                continue
            try:
                await socket.send_json(payload)
            except Exception:
                stale.append(socket)
        for socket in stale:
            self.disconnect(conversation_id, socket)


manager = ConnectionManager()


def _membership(conversation_id: str, user_id: str, db: Session) -> ConversationParticipant:
    participant = db.scalar(select(ConversationParticipant).where(
        ConversationParticipant.conversation_id == conversation_id,
        ConversationParticipant.user_id == user_id,
    ))
    if participant is None:
        raise HTTPException(status_code=403, detail='You are not a participant in this conversation')
    return participant


def _unread_count(conversation_id: str, participant: ConversationParticipant, user_id: str, db: Session) -> int:
    query = select(func.count(Message.id)).where(Message.conversation_id == conversation_id, Message.sender_id != user_id)
    if participant.last_read_at is not None:
        query = query.where(Message.created_at > participant.last_read_at)
    return int(db.scalar(query) or 0)


@router.post('', response_model=ConversationResponse, status_code=201)
def create_conversation(payload: ConversationCreate, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if payload.participant_id == user.id:
        raise HTTPException(status_code=400, detail='A conversation requires another participant')
    other = db.get(User, payload.participant_id)
    if other is None or not other.is_active:
        raise HTTPException(status_code=404, detail='Participant not found')
    if payload.project_id:
        project = db.get(Project, payload.project_id)
        if project is None or user.id not in {project.client_id, project.expert_id} or payload.participant_id not in {project.client_id, project.expert_id}:
            raise HTTPException(status_code=403, detail='Conversation participants must belong to the project')
    conversation = Conversation(project_id=payload.project_id)
    db.add(conversation)
    db.flush()
    db.add_all([
        ConversationParticipant(conversation_id=conversation.id, user_id=user.id),
        ConversationParticipant(conversation_id=conversation.id, user_id=other.id),
    ])
    db.commit()
    db.refresh(conversation)
    return conversation


@router.get('', response_model=list[ConversationResponse])
def list_conversations(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return list(db.scalars(select(Conversation).join(ConversationParticipant).where(
        ConversationParticipant.user_id == user.id).order_by(Conversation.updated_at.desc())).unique().all())


@router.get('/{conversation_id}/messages', response_model=list[MessageResponse])
def list_messages(conversation_id: str, before: datetime | None = None, limit: int = 50, user: User = Depends(current_user), db: Session = Depends(get_db)):
    participant = _membership(conversation_id, user.id, db)
    limit = max(1, min(limit, 100))
    query = select(Message).where(Message.conversation_id == conversation_id).order_by(Message.created_at.desc()).limit(limit)
    if before:
        query = query.where(Message.created_at < before)
    messages = list(db.scalars(query).all())
    return list(reversed(messages))


@router.post('/{conversation_id}/messages', response_model=MessageResponse, status_code=201)
def send_message(conversation_id: str, payload: MessageCreate, user: User = Depends(current_user), db: Session = Depends(get_db)):
    _membership(conversation_id, user.id, db)
    if not payload.body and not payload.attachment_url and not payload.voice_note_url:
        raise HTTPException(status_code=422, detail='A message requires text or a media reference')
    if payload.message_type == 'voice_note' and not payload.voice_note_url:
        raise HTTPException(status_code=422, detail='voice_note_url is required for voice notes')
    if payload.message_type == 'attachment' and not payload.attachment_url:
        raise HTTPException(status_code=422, detail='attachment_url is required for attachments')
    if payload.client_message_id:
        existing = db.scalar(select(Message).where(Message.conversation_id == conversation_id, Message.sender_id == user.id, Message.client_message_id == payload.client_message_id))
        if existing:
            return existing
    message = Message(conversation_id=conversation_id, sender_id=user.id, body=payload.body, message_type=payload.message_type,
                      attachment_url=payload.attachment_url, voice_note_url=payload.voice_note_url, client_message_id=payload.client_message_id)
    db.add(message)
    conversation = db.get(Conversation, conversation_id)
    conversation.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(message)
    return message


@router.post('/{conversation_id}/read', response_model=UnreadCountResponse)
def mark_read(conversation_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    participant = _membership(conversation_id, user.id, db)
    participant.last_read_at = datetime.now(timezone.utc)
    db.commit()
    return UnreadCountResponse(conversation_id=conversation_id, unread_count=0)


@router.get('/{conversation_id}/unread', response_model=UnreadCountResponse)
def unread(conversation_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    participant = _membership(conversation_id, user.id, db)
    return UnreadCountResponse(conversation_id=conversation_id, unread_count=_unread_count(conversation_id, participant, user.id, db))


@ws_router.websocket('/api/v1/ws/conversations/{conversation_id}')
async def conversation_socket(websocket: WebSocket, conversation_id: str):
    token = websocket.query_params.get('token')
    if not token:
        await websocket.close(code=1008)
        return
    try:
        claims = decode_access_token(token)
    except InvalidTokenError:
        await websocket.close(code=1008)
        return
    db = SessionLocal()
    try:
        user = db.get(User, claims['sub'])
        participant = db.scalar(select(ConversationParticipant).where(
            ConversationParticipant.conversation_id == conversation_id,
            ConversationParticipant.user_id == claims['sub']))
        if user is None or not user.is_active or participant is None:
            await websocket.close(code=1008)
            return
        await manager.connect(conversation_id, websocket)
        await websocket.send_json({'type': 'connected', 'conversation_id': conversation_id})
        while True:
            event = await websocket.receive_json()
            if event.get('type') == 'read':
                participant.last_read_at = datetime.now(timezone.utc)
                db.commit()
                continue
            if event.get('type') != 'message':
                await websocket.send_json({'type': 'error', 'detail': 'Unsupported event type'})
                continue
            payload = MessageCreate.model_validate(event.get('message', {}))
            if not payload.body and not payload.attachment_url and not payload.voice_note_url:
                await websocket.send_json({'type': 'error', 'detail': 'A message requires text or a media reference'})
                continue
            message = Message(conversation_id=conversation_id, sender_id=user.id, body=payload.body,
                              message_type=payload.message_type, attachment_url=payload.attachment_url,
                              voice_note_url=payload.voice_note_url, client_message_id=payload.client_message_id)
            db.add(message)
            conversation = db.get(Conversation, conversation_id)
            conversation.updated_at = datetime.now(timezone.utc)
            db.commit()
            db.refresh(message)
            await manager.broadcast(conversation_id, {'type': 'message', 'message': MessageResponse.model_validate(message).model_dump(mode='json')}, exclude=websocket)
            await websocket.send_json({'type': 'accepted', 'message_id': message.id})
    except WebSocketDisconnect:
        pass
    finally:
        manager.disconnect(conversation_id, websocket)
        db.close()
