from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from app.core.config import get_settings
from app.database.connection import Base, engine
from app.database import models  # noqa: F401
from app.modules.authentication.router import router as auth_router
from app.modules.profiles.router import router as profile_router
from app.modules.jobs.router import router as jobs_router
from app.modules.applications.router import router as applications_router
from app.modules.projects.router import router as projects_router
from app.modules.messaging.router import router as messaging_router, ws_router as messaging_ws_router
from app.modules.reports.router import router as reports_router
from app.legal.pages import router as legal_router

@asynccontextmanager
async def lifespan(app: FastAPI):
    if get_settings().environment != 'production':
        Base.metadata.create_all(bind=engine)
    yield

settings = get_settings()
app = FastAPI(title=settings.app_name, version='0.1.0', description='BMAP22 work and professional opportunity marketplace API', lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origin_list, allow_credentials=True, allow_methods=['*'], allow_headers=['*'])

@app.get('/healthz', tags=['system'])
def healthz():
    try:
        with engine.connect() as connection:
            result = connection.execute(text('SELECT 1')).scalar_one()
            if result != 1:
                raise SQLAlchemyError('Database health query returned an unexpected result')
    except (SQLAlchemyError, OSError):
        return JSONResponse(
            status_code=503,
            content={
                'status': 'unhealthy',
                'environment': settings.environment,
                'database': 'unavailable',
                'payments': settings.payment_provider,
                'storage': settings.storage_provider,
            },
        )
    return {'status': 'ok', 'environment': settings.environment, 'database': 'connected', 'payments': settings.payment_provider, 'storage': settings.storage_provider}

@app.get('/', tags=['system'])
def root():
    return {'name': 'BMAP22 API', 'version': app.version, 'docs': '/docs'}

for router in (auth_router, profile_router, jobs_router, applications_router, projects_router, messaging_router, reports_router, legal_router):
    app.include_router(router)
app.include_router(messaging_ws_router)
