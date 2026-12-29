from __future__ import annotations

import base64
from email.message import EmailMessage
from typing import Any

import httpx

from app.core.config import get_settings


class EmailDeliveryError(RuntimeError):
    pass


class GmailEmailService:
    token_url = "https://oauth2.googleapis.com/token"
    send_url = "https://gmail.googleapis.com/gmail/v1/users/me/messages/send"

    def configured(self) -> bool:
        settings = get_settings()
        return all((settings.gmail_sender_email, settings.gmail_oauth_client_id,
                    settings.gmail_oauth_client_secret, settings.gmail_oauth_refresh_token))

    def _access_token(self) -> str:
        settings = get_settings()
        if not self.configured():
            raise EmailDeliveryError("Gmail API is not configured")
        response = httpx.post(self.token_url, data={
            "client_id": settings.gmail_oauth_client_id,
            "client_secret": settings.gmail_oauth_client_secret,
            "refresh_token": settings.gmail_oauth_refresh_token,
            "grant_type": "refresh_token",
        }, timeout=15)
        if response.is_error:
            raise EmailDeliveryError(f"Gmail OAuth token request failed ({response.status_code})")
        token = response.json().get("access_token")
        if not token:
            raise EmailDeliveryError("Gmail OAuth response did not include an access token")
        return token

    def send(self, *, to: str, subject: str, text: str) -> bool:
        settings = get_settings()
        message = EmailMessage()
        message["To"] = to
        message["From"] = settings.gmail_sender_email
        message["Subject"] = subject
        message.set_content(text)
        raw = base64.urlsafe_b64encode(message.as_bytes()).decode().rstrip("=")
        response = httpx.post(
            self.send_url,
            headers={"Authorization": f"Bearer {self._access_token()}", "Content-Type": "application/json"},
            json={"raw": raw},
            timeout=15,
        )
        if response.is_error:
            raise EmailDeliveryError(f"Gmail message delivery failed ({response.status_code})")
        return True


email_service = GmailEmailService()
