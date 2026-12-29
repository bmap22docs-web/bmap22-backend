from datetime import datetime
from pydantic import BaseModel, ConfigDict, EmailStr, Field

class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)

class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(min_length=2, max_length=160)
    mode: str = Field(default='client', pattern='^(client|expert)$')

class LoginRequest(BaseModel):
    email: EmailStr
    password: str

class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = 'bearer'

class RegistrationResponse(BaseModel):
    user_id: str
    email: EmailStr
    email_verification_required: bool = True
    verification_email_sent: bool

class EmailTokenRequest(BaseModel):
    token: str = Field(min_length=32, max_length=256)

class EmailRequest(BaseModel):
    email: EmailStr

class ResetPasswordRequest(BaseModel):
    token: str = Field(min_length=32, max_length=256)
    new_password: str = Field(min_length=8, max_length=128)

class MagicLinkConsumeRequest(BaseModel):
    token: str = Field(min_length=32, max_length=256)

class MessageResponse(BaseModel):
    message: str
    delivered: bool | None = None

class ProfileResponse(ORMModel):
    full_name: str
    username: str | None = None
    headline: str | None = None
    bio: str | None = None
    location: str | None = None
    skills: str | None = None
    avatar_url: str | None = None

class MeResponse(ORMModel):
    id: str
    email: EmailStr
    role: str
    mode: str
    is_email_verified: bool
    profile: ProfileResponse

class ProfileUpdate(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=160)
    username: str | None = Field(default=None, max_length=80)
    headline: str | None = Field(default=None, max_length=160)
    bio: str | None = None
    location: str | None = Field(default=None, max_length=160)
    skills: str | None = None
    avatar_url: str | None = Field(default=None, max_length=500)

class JobCreate(BaseModel):
    title: str = Field(min_length=3, max_length=200)
    description: str = Field(min_length=10)
    category: str | None = None
    skills: str | None = None
    location: str | None = None
    work_mode: str = Field(default='remote', pattern='^(remote|hybrid|onsite)$')
    job_type: str = Field(default='freelance', pattern='^(freelance|employment|service)$')
    budget_minor: int | None = Field(default=None, ge=0)
    currency: str = Field(default='USD', min_length=3, max_length=3)

class JobResponse(ORMModel):
    id: str
    client_id: str
    title: str
    description: str
    category: str | None
    skills: str | None
    location: str | None
    work_mode: str
    job_type: str
    budget_minor: int | None
    currency: str
    status: str
    created_at: datetime
    updated_at: datetime

class ApplicationCreate(BaseModel):
    cover_note: str | None = Field(default=None, max_length=4000)

class ApplicationResponse(ORMModel):
    id: str
    job_id: str
    expert_id: str
    cover_note: str | None
    status: str
    created_at: datetime

class ApplicationDecision(BaseModel):
    status: str = Field(pattern='^(accepted|rejected)$')

class ApplicationDecisionResponse(BaseModel):
    application: ApplicationResponse
    project_id: str | None = None

class ProjectCreate(BaseModel):
    title: str = Field(min_length=3, max_length=200)
    description: str | None = Field(default=None, max_length=10000)
    due_at: datetime | None = None

class ProjectUpdate(BaseModel):
    status: str | None = Field(default=None, pattern='^(active|paused|completed|cancelled)$')
    progress_percent: int | None = Field(default=None, ge=0, le=100)
    due_at: datetime | None = None

class ProjectResponse(ORMModel):
    id: str
    application_id: str
    job_id: str
    client_id: str
    expert_id: str
    title: str
    description: str | None
    status: str
    progress_percent: int
    due_at: datetime | None
    created_at: datetime
    updated_at: datetime

class MilestoneCreate(BaseModel):
    title: str = Field(min_length=2, max_length=200)
    description: str | None = Field(default=None, max_length=5000)
    due_at: datetime | None = None

class MilestoneUpdate(BaseModel):
    status: str | None = Field(default=None, pattern='^(pending|in_progress|completed|cancelled)$')
    title: str | None = Field(default=None, min_length=2, max_length=200)
    description: str | None = Field(default=None, max_length=5000)
    due_at: datetime | None = None

class MilestoneResponse(ORMModel):
    id: str
    project_id: str
    title: str
    description: str | None
    due_at: datetime | None
    status: str
    created_at: datetime
    completed_at: datetime | None

class ProjectActivityResponse(ORMModel):
    id: str
    project_id: str
    actor_id: str
    event_type: str
    detail: str | None
    created_at: datetime

class ConversationCreate(BaseModel):
    participant_id: str
    project_id: str | None = None

class ConversationResponse(ORMModel):
    id: str
    project_id: str | None
    created_at: datetime
    updated_at: datetime

class MessageCreate(BaseModel):
    body: str | None = Field(default=None, max_length=10000)
    message_type: str = Field(default='text', pattern='^(text|attachment|voice_note)$')
    attachment_url: str | None = Field(default=None, max_length=1000)
    voice_note_url: str | None = Field(default=None, max_length=1000)
    client_message_id: str | None = Field(default=None, max_length=100)

class MessageResponse(ORMModel):
    id: str
    conversation_id: str
    sender_id: str
    body: str | None
    message_type: str
    attachment_url: str | None
    voice_note_url: str | None
    client_message_id: str | None
    created_at: datetime

class UnreadCountResponse(BaseModel):
    conversation_id: str
    unread_count: int

class ReportCreate(BaseModel):
    target_type: str = Field(pattern='^(job|user|post|comment|message|application)$')
    target_id: str
    category: str = Field(min_length=3, max_length=80)
    description: str | None = Field(default=None, max_length=4000)
