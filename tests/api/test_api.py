import os
os.environ['DATABASE_URL'] = 'sqlite:///./test_bmap22.db'
os.environ['JWT_SECRET'] = 'test-secret-for-bmap22-at-least-32-bytes'
if os.path.exists('test_bmap22.db'):
    os.remove('test_bmap22.db')
from fastapi.testclient import TestClient
from app.main import app
import app.main as main_module
from app.database.connection import Base, engine, SessionLocal
from app.database import models  # noqa: F401
from app.database.models import User
from sqlalchemy import select

Base.metadata.create_all(bind=engine)
client = TestClient(app)

def test_health_and_legal():
    health = client.get('/healthz')
    assert health.status_code == 200
    assert health.json()['status'] == 'ok'
    assert health.json()['database'] == 'connected'
    assert client.get('/legal/privacy-policy').status_code == 200

def test_health_reports_database_failure_without_details(monkeypatch):
    class FailingEngine:
        def connect(self):
            raise OSError('secret database connection details must not escape')

    monkeypatch.setattr(main_module, 'engine', FailingEngine())
    response = client.get('/healthz')
    assert response.status_code == 503
    assert response.json()['status'] == 'unhealthy'
    assert response.json()['database'] == 'unavailable'
    assert 'secret database connection details' not in response.text

def register(email: str, mode: str = 'client'):
    response = client.post('/api/v1/auth/register', json={'email': email, 'password': 'StrongPass123!', 'full_name': 'BMAP User', 'mode': mode})
    assert response.status_code == 201
    return response.json()

def verify_for_test(email: str):
    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.email == email))
        user.is_email_verified = True
        db.commit()

def login(email: str):
    response = client.post('/api/v1/auth/login', json={'email': email, 'password': 'StrongPass123!'})
    assert response.status_code == 200
    return response.json()

def test_register_login_and_profile():
    registered = register('client@example.com')
    assert registered['email_verification_required'] is True
    verify_for_test('client@example.com')
    tokens = login('client@example.com')
    headers = {'Authorization': f"Bearer {tokens['access_token']}"}
    me = client.get('/api/v1/auth/me', headers=headers)
    assert me.status_code == 200
    assert me.json()['mode'] == 'client'
    updated = client.patch('/api/v1/profiles/me', headers=headers, json={'headline': 'Studio client'})
    assert updated.status_code == 200
    login_response = client.post('/api/v1/auth/login', json={'email': 'client@example.com', 'password': 'StrongPass123!'})
    assert login_response.status_code == 200

def test_job_and_duplicate_application():
    owner = register('owner@example.com', 'client')
    expert = register('expert@example.com', 'expert')
    verify_for_test('owner@example.com')
    verify_for_test('expert@example.com')
    client_tokens = login('owner@example.com')
    expert_tokens = login('expert@example.com')
    client_headers = {'Authorization': f"Bearer {client_tokens['access_token']}"}
    expert_headers = {'Authorization': f"Bearer {expert_tokens['access_token']}"}
    job = client.post('/api/v1/jobs', headers=client_headers, json={'title': 'Python API engineer', 'description': 'Build and test a secure API.', 'skills': 'Python, FastAPI', 'work_mode': 'remote', 'job_type': 'freelance'}).json()
    first = client.post(f"/api/v1/applications/jobs/{job['id']}", headers=expert_headers, json={'cover_note': 'I can help.'})
    assert first.status_code == 201
    second = client.post(f"/api/v1/applications/jobs/{job['id']}", headers=expert_headers, json={'cover_note': 'Again.'})
    assert second.status_code == 409
    application_id = first.json()['id']
    decision = client.patch(f'/api/v1/applications/{application_id}/decision', headers=client_headers, json={'status': 'accepted'})
    assert decision.status_code == 200
    project_id = decision.json()['project_id']
    project = client.get(f'/api/v1/projects/{project_id}', headers=expert_headers)
    assert project.status_code == 200
    milestone = client.post(f'/api/v1/projects/{project_id}/milestones', headers=expert_headers, json={'title': 'API delivery'})
    assert milestone.status_code == 201
    updated = client.patch(f"/api/v1/projects/{project_id}/milestones/{milestone.json()['id']}", headers=client_headers, json={'status': 'completed'})
    assert updated.status_code == 200
    assert updated.json()['completed_at'] is not None
    activity = client.get(f'/api/v1/projects/{project_id}/activity', headers=client_headers)
    assert activity.status_code == 200
    assert len(activity.json()) >= 2
    conversation = client.post('/api/v1/conversations', headers=client_headers, json={'participant_id': expert['user_id'], 'project_id': project_id})
    assert conversation.status_code == 201
    conversation_id = conversation.json()['id']
    sent = client.post(f'/api/v1/conversations/{conversation_id}/messages', headers=client_headers, json={'body': 'Welcome to the project', 'client_message_id': 'welcome-1'})
    assert sent.status_code == 201
    duplicate = client.post(f'/api/v1/conversations/{conversation_id}/messages', headers=client_headers, json={'body': 'Should not duplicate', 'client_message_id': 'welcome-1'})
    assert duplicate.status_code == 201
    assert duplicate.json()['id'] == sent.json()['id']
    unread = client.get(f'/api/v1/conversations/{conversation_id}/unread', headers=expert_headers)
    assert unread.status_code == 200
    assert unread.json()['unread_count'] == 1
    messages = client.get(f'/api/v1/conversations/{conversation_id}/messages', headers=expert_headers)
    assert messages.status_code == 200
    assert len(messages.json()) == 1
    marked = client.post(f'/api/v1/conversations/{conversation_id}/read', headers=expert_headers)
    assert marked.status_code == 200
    assert marked.json()['unread_count'] == 0
