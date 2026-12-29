from functools import lru_cache
from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file='.env', env_file_encoding='utf-8', extra='ignore')
    app_name: str = 'BMAP22 API'
    environment: str = 'development'
    database_url: str = 'sqlite:///./bmap22.db'
    jwt_secret: str = 'development-only-change-me'
    jwt_algorithm: str = 'HS256'
    access_token_minutes: int = 15
    refresh_token_days: int = 30
    cors_origins: str = 'http://localhost:3000'
    gmail_sender_email: str = ''
    gmail_oauth_client_id: str = ''
    gmail_oauth_client_secret: str = ''
    gmail_oauth_refresh_token: str = ''
    storage_provider: str = 'unconfigured'
    payment_provider: str = 'unconfigured'
    commission_bps: int = 300
    founding_user_limit: int = 500
    public_base_url: str = 'http://localhost:8000'
    android_magic_link_base_url: str = 'bmap22://auth/magic-link'
    google_client_id: str = ''

    @model_validator(mode='after')
    def validate_production_security(self):
        if self.environment.lower() == 'production':
            if len(self.jwt_secret) < 32 or self.jwt_secret == 'development-only-change-me':
                raise ValueError('JWT_SECRET must be a unique random value of at least 32 characters in production')
            if not self.database_url.startswith(('postgresql://', 'postgresql+psycopg://')):
                raise ValueError('Production must use a PostgreSQL DATABASE_URL')
        return self

    @property
    def cors_origin_list(self) -> list[str]:
        return [item.strip() for item in self.cors_origins.split(',') if item.strip()]

@lru_cache
def get_settings() -> Settings:
    return Settings()
