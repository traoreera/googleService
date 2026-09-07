"""
Extension Xcore — point d'entrée `ext.google` : gestion complète Gmail,
Google Calendar, Google Drive et Google Contacts (People API) au nom d'un
utilisateur ayant lié son compte Google.

`GoogleServiceClient` compose les quatre API (gmail.py, calendar.py, drive.py,
contacts.py) et gère le cycle de vie `BaseService` (client HTTP partagé).

Configuration dans integration.yaml :
    extensions:
      google:
        module: extensions.googleService.service:GoogleServiceClient
        config:
          timeout: 10

Accès depuis un plugin :
    google = self.get_service("ext.google")
    await google.send_email(access_token, to="a@b.com", subject="Hi", body_text="...")
    await google.create_event(access_token, {"summary": "Réunion", "start": {...}, "end": {...}})
    await google.upload_file(access_token, "photo.jpg", content, "image/jpeg")
    await google.list_contacts(access_token)
    await google.create_contact(access_token, {...})
"""

from __future__ import annotations

from typing import Any, Optional

import httpx
from xcore.services.base import BaseService, ServiceStatus
from xcore.sdk import get_logger

from .services.calendar import CalendarMixin
from .services.contacts import ContactsMixin
from .services.drive import DriveMixin
from .services.gmail import GmailMixin

logger = get_logger("ext.google")

__all__ = ["GoogleServiceClient", "GoogleAPIError"]


class GoogleServiceClient(GmailMixin, CalendarMixin, DriveMixin, ContactsMixin, BaseService):
    """Wrapper HTTP autour des API Gmail (`GmailMixin`, gmail.py),
    Google Calendar (`CalendarMixin`, calendar.py) et
    Google Drive (`DriveMixin`, drive.py)."""

    name = "google"

    def __init__(self, config: dict[str, Any]) -> None:
        super().__init__()
        self._timeout = float(config.get("timeout", 10))
        self._client: Optional[httpx.AsyncClient] = None

    async def init(self) -> None:
        self._client = httpx.AsyncClient(timeout=self._timeout)
        self._status = ServiceStatus.READY

    async def shutdown(self) -> None:
        if self._client:
            await self._client.aclose()
        self._status = ServiceStatus.STOPPED

    async def health_check(self) -> tuple[bool, str]:
        return (self._client is not None), "ok" if self._client else "not initialized"

    def status(self) -> dict[str, Any]:
        return {"name": self.name, "status": self._status.value}
