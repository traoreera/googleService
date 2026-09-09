"""
Mixin HTTP partagé entre GmailMixin (gmail.py), CalendarMixin (calendar.py),
DriveMixin (drive.py) et ContactsMixin (contacts.py) — requête authentifiée
Bearer, retry avec backoff exponentiel, gestion d'erreur commune.

Suppose `self._client: httpx.AsyncClient | None`, posé par `GoogleServiceClient`
(voir service.py) qui compose les mixins ; ce module ne s'instancie jamais seul.
"""

from __future__ import annotations

import asyncio
import json
import uuid
from typing import Any, Optional

import httpx

from .errors import GoogleAPIError

# HTTP status codes retryable (transient Google errors)
_RETRYABLE_STATUS_CODES = {429, 500, 502, 503, 504}
_DEFAULT_MAX_RETRIES = 3
_DEFAULT_BASE_DELAY = 1.0  # seconds


class GoogleHTTPMixin:
    _client: Optional[httpx.AsyncClient]

    def _headers(self, access_token: str) -> dict[str, str]:
        return {"Authorization": f"Bearer {access_token}"}

    def _check_client(self) -> None:
        if self._client is None:
            raise RuntimeError("GoogleServiceClient non initialisé")

    def _raise_for_status(self, resp: httpx.Response) -> None:
        """Parse la réponse Google et lève GoogleAPIError si status >= 400."""
        if resp.status_code >= 400:
            try:
                detail = resp.json()
            except Exception:
                detail = resp.text
            raise GoogleAPIError(resp.status_code, detail)

    def _parse_response(self, resp: httpx.Response) -> Any:
        """Parse une réponse HTTP Google en JSON ou None."""
        self._raise_for_status(resp)
        if resp.status_code == 204 or not resp.content:
            return None
        return resp.json()

    async def _request(self, method: str, url: str, access_token: str, **kwargs) -> Any:
        """Requête HTTP avec retry automatique sur erreurs transitoires.

        Retry sur : 429 (rate limit), 500, 502, 503, 504.
        Backoff exponentiel avec jitter : delay = base * 2^attempt + random(0, base).
        Respecte le header Retry-After de Google si présent.
        """
        self._check_client()

        max_retries = kwargs.pop("max_retries", _DEFAULT_MAX_RETRIES)
        last_exc: Optional[Exception] = None

        for attempt in range(max_retries + 1):
            resp = await self._client.request(
                method, url, headers=self._headers(access_token), **kwargs,
            )

            if resp.status_code not in _RETRYABLE_STATUS_CODES:
                return self._parse_response(resp)

            last_exc = GoogleAPIError(resp.status_code, resp.text)

            if attempt < max_retries:
                delay = _DEFAULT_BASE_DELAY * (2 ** attempt)
                # Respect Retry-After header if present
                retry_after = resp.headers.get("retry-after")
                if retry_after:
                    try:
                        delay = max(delay, float(retry_after))
                    except (ValueError, TypeError):
                        pass
                await asyncio.sleep(delay)

        raise last_exc  # type: ignore[misc]

    async def _request_raw(
        self, method: str, url: str, access_token: str, **kwargs,
    ) -> httpx.Response:
        """Requête HTTP retournant la réponse brute (pour download, export).

        Retry sur erreurs transitoires.
        """
        self._check_client()

        max_retries = kwargs.pop("max_retries", _DEFAULT_MAX_RETRIES)
        last_exc: Optional[Exception] = None

        for attempt in range(max_retries + 1):
            resp = await self._client.request(
                method, url, headers=self._headers(access_token), **kwargs,
            )

            if resp.status_code not in _RETRYABLE_STATUS_CODES:
                self._raise_for_status(resp)
                return resp

            last_exc = GoogleAPIError(resp.status_code, resp.text)

            if attempt < max_retries:
                delay = _DEFAULT_BASE_DELAY * (2 ** attempt)
                retry_after = resp.headers.get("retry-after")
                if retry_after:
                    try:
                        delay = max(delay, float(retry_after))
                    except (ValueError, TypeError):
                        pass
                await asyncio.sleep(delay)

        raise last_exc  # type: ignore[misc]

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
        Boundary aléatoire pour éviter les collisions avec le contenu fichier.
        """
        self._check_client()

        boundary = uuid.uuid4().hex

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
        return self._parse_response(resp)
