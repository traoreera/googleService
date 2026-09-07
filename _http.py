"""
Mixin HTTP partagé entre GmailMixin (gmail.py), CalendarMixin (calendar.py)
et DriveMixin (drive.py) — requête authentifiée Bearer + gestion d'erreur
commune aux trois API.

Suppose `self._client: httpx.AsyncClient | None`, posé par `GoogleServiceClient`
(voir service.py) qui compose les mixins ; ce module ne s'instancie jamais seul.
"""

from __future__ import annotations

import json
from typing import Any, Optional

import httpx

from .errors import GoogleAPIError


class GoogleHTTPMixin:
    _client: Optional[httpx.AsyncClient]

    def _headers(self, access_token: str) -> dict[str, str]:
        return {"Authorization": f"Bearer {access_token}"}

    async def _request(self, method: str, url: str, access_token: str, **kwargs) -> Any:
        if self._client is None:
            raise RuntimeError("GoogleServiceClient non initialisé")
        resp = await self._client.request(method, url, headers=self._headers(access_token), **kwargs)
        if resp.status_code >= 400:
            try:
                detail = resp.json()
            except Exception:
                detail = resp.text
            raise GoogleAPIError(resp.status_code, detail)
        if resp.status_code == 204 or not resp.content:
            return None
        return resp.json()

    async def _request_upload(
        self,
        method: str,
        url: str,
        access_token: str,
        metadata: dict,
        file_content: bytes,
        mime_type: str,
        *,
        fields: Optional[str] = None,
        extra_params: Optional[dict[str, str]] = None,
    ) -> Any:
        """Upload multipart (metadata + fichier) — pour Google Drive API.

        Encode le body au format ``multipart/related`` (RFC 2387) avec deux
        parties : le JSON des métadonnées et le contenu binaire du fichier.
        """
        if self._client is None:
            raise RuntimeError("GoogleServiceClient non initialisé")

        boundary = "xcore_google_boundary"

        meta_json = json.dumps(metadata).encode("utf-8")
        body = (
            f"--{boundary}\r\n"
            f"Content-Type: application/json; charset=UTF-8\r\n\r\n"
        ).encode("utf-8") + meta_json + (
            f"\r\n--{boundary}\r\n"
            f"Content-Type: {mime_type}\r\n\r\n"
        ).encode("utf-8") + file_content + (
            f"\r\n--{boundary}--\r\n"
        ).encode("utf-8")

        headers = self._headers(access_token)
        headers["Content-Type"] = f"multipart/related; boundary={boundary}"
        headers["Content-Length"] = str(len(body))

        params: dict[str, str] = {}
        if extra_params:
            params.update(extra_params)
        if fields:
            params["fields"] = fields

        resp = await self._client.request(method, url, headers=headers, content=body, params=params)
        if resp.status_code >= 400:
            try:
                detail = resp.json()
            except Exception:
                detail = resp.text
            raise GoogleAPIError(resp.status_code, detail)
        if resp.status_code == 204 or not resp.content:
            return None
        return resp.json()
