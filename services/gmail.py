"""
Gmail — messages, threads, labels, drafts, profil.

`GmailMixin` est composé dans `GoogleServiceClient` (voir service.py), jamais
instancié seul : il suppose `_request`/`_headers` de `GoogleHTTPMixin`
(_http.py) déjà présents sur `self`.

Scopes requis :
  - gmail.readonly  : list_messages, get_message, list_threads, etc.
  - gmail.modify    : modify_message_labels, trash/untrash
  - gmail.send      : send_email, create_draft, send_draft
  - gmail.labels    : create/update/delete_label
  - mail.google.com : delete_message (suppression permanente)
"""

from __future__ import annotations

import base64
import mimetypes
from email.message import EmailMessage
from typing import Any, Optional

from .._http import GoogleHTTPMixin

_GMAIL_BASE_URL = "https://gmail.googleapis.com/gmail/v1/users/me"


# ── Helpers ──────────────────────────────────────────────────────────────────


def _build_mime_message(
    to: str,
    subject: str,
    body_text: Optional[str] = None,
    body_html: Optional[str] = None,
    *,
    cc: Optional[str] = None,
    bcc: Optional[str] = None,
    in_reply_to: Optional[str] = None,
    references: Optional[str] = None,
    attachments: Optional[list[dict[str, Any]]] = None,
) -> str:
    """Construit un message MIME et retourne le base64url-encoded.

    Args:
        to: destinataire (adresse email).
        subject: sujet du message.
        body_text: corps en texte brut.
        body_html: corps en HTML.
        cc: destinataire en copie.
        bcc: destinataire en copie cachée.
        in_reply_to: ID du message auquel on répond (pour threading).
        references: en-tête References pour le threading.
        attachments: liste de dicts ``{"filename": str, "content": bytes,
            "mime_type": str}`` — content est le binaire brut du fichier.

    Returns:
        Message MIME encodé en base64url (prêt pour l'API Gmail).
    """
    if not body_text and not body_html:
        raise ValueError("Un message nécessite body_text et/ou body_html.")

    msg = EmailMessage()

    # Corps du message
    if body_html and body_text:
        msg.set_content(body_text)
        msg.add_alternative(body_html, subtype="html")
    elif body_html:
        msg.set_content(body_html, subtype="html")
    else:
        msg.set_content(body_text)

    # Headers
    msg["To"] = to
    msg["Subject"] = subject
    if cc:
        msg["Cc"] = cc
    if bcc:
        msg["Bcc"] = bcc
    if in_reply_to:
        msg["In-Reply-To"] = in_reply_to
    if references:
        msg["References"] = references

    # Pièces jointes
    if attachments:
        for att in attachments:
            content = att["content"]
            mime_type = att.get("mime_type")
            filename = att["filename"]

            if not mime_type:
                mime_type, _ = mimetypes.guess_type(filename)
                if not mime_type:
                    mime_type = "application/octet-stream"

            maintype, subtype = mime_type.split("/", 1)
            msg.add_attachment(content, maintype=maintype, subtype=subtype, filename=filename)

    return base64.urlsafe_b64encode(msg.as_bytes()).decode()


class GmailMixin(GoogleHTTPMixin):
    """Nécessite le scope `gmail.modify` (lecture/écriture, hors suppression
    permanente — voir `delete_message`) accordé au consentement OAuth (voir
    app/auth/src/providers/google.py)."""

    # ── Messages ─────────────────────────────────────────────────────────────

    async def send_email(
        self,
        access_token: str,
        to: str,
        subject: str,
        body_text: Optional[str] = None,
        body_html: Optional[str] = None,
        *,
        cc: Optional[str] = None,
        bcc: Optional[str] = None,
        in_reply_to: Optional[str] = None,
        references: Optional[str] = None,
        attachments: Optional[list[dict[str, Any]]] = None,
    ) -> dict[str, Any]:
        """Envoie un email avec pièces jointes optionnelles.

        Args:
            to: destinataire.
            subject: sujet.
            body_text: corps texte brut.
            body_html: corps HTML.
            cc: copie.
            bcc: copie cachée.
            in_reply_to: ID du message parent (pour replier dans un thread).
            references: en-tête References (pour threading).
            attachments: liste de ``{"filename": str, "content": bytes,
                "mime_type": str}`` — mime_type est optionnel (auto-détecté).

        Scope : ``gmail.send`` (inclus dans ``gmail.modify``).
        """
        raw = _build_mime_message(
            to, subject, body_text, body_html,
            cc=cc, bcc=bcc, in_reply_to=in_reply_to, references=references,
            attachments=attachments,
        )
        return await self._request(
            "POST", f"{_GMAIL_BASE_URL}/messages/send", access_token, json={"raw": raw}
        )

    async def list_messages(
        self,
        access_token: str,
        *,
        query: Optional[str] = None,
        label_ids: Optional[list[str]] = None,
        max_results: int = 50,
        page_token: Optional[str] = None,
        include_spam_trash: bool = False,
    ) -> dict[str, Any]:
        """Liste les messages (`q` = syntaxe de recherche Gmail, ex.
        "from:x@y.com is:unread")."""
        params: dict[str, Any] = {
            "maxResults": max_results,
            "includeSpamTrash": str(include_spam_trash).lower(),
        }
        if query:
            params["q"] = query
        if label_ids:
            params["labelIds"] = label_ids
        if page_token:
            params["pageToken"] = page_token
        return await self._request("GET", f"{_GMAIL_BASE_URL}/messages", access_token, params=params)

    async def get_message(
        self, access_token: str, message_id: str, *, format: str = "full"
    ) -> dict[str, Any]:
        """`format` : full | metadata | minimal | raw."""
        return await self._request(
            "GET", f"{_GMAIL_BASE_URL}/messages/{message_id}", access_token,
            params={"format": format},
        )

    async def trash_message(self, access_token: str, message_id: str) -> dict[str, Any]:
        return await self._request(
            "POST", f"{_GMAIL_BASE_URL}/messages/{message_id}/trash", access_token
        )

    async def untrash_message(self, access_token: str, message_id: str) -> dict[str, Any]:
        return await self._request(
            "POST", f"{_GMAIL_BASE_URL}/messages/{message_id}/untrash", access_token
        )

    async def delete_message(self, access_token: str, message_id: str) -> None:
        """Suppression PERMANENTE (contourne la corbeille) — irréversible.
        Nécessite le scope restreint `https://mail.google.com/`, non demandé
        par défaut (voir providers/google.py) : 403 tant qu'il n'est pas
        explicitement ajouté et re-consenti. Préférer `trash_message`."""
        await self._request("DELETE", f"{_GMAIL_BASE_URL}/messages/{message_id}", access_token)

    async def modify_message_labels(
        self,
        access_token: str,
        message_id: str,
        *,
        add_label_ids: Optional[list[str]] = None,
        remove_label_ids: Optional[list[str]] = None,
    ) -> dict[str, Any]:
        body = {
            "addLabelIds": add_label_ids or [],
            "removeLabelIds": remove_label_ids or [],
        }
        return await self._request(
            "POST", f"{_GMAIL_BASE_URL}/messages/{message_id}/modify", access_token, json=body
        )

    async def batch_modify_messages(
        self,
        access_token: str,
        message_ids: list[str],
        *,
        add_label_ids: Optional[list[str]] = None,
        remove_label_ids: Optional[list[str]] = None,
    ) -> None:
        """Modifie les labels de plusieurs messages en une seule requête.

        Args:
            message_ids: liste d'IDs de messages (max 1000 par requête).
            add_label_ids: labels à ajouter.
            remove_label_ids: labels à retirer.
        """
        body = {
            "ids": message_ids[:1000],
            "addLabelIds": add_label_ids or [],
            "removeLabelIds": remove_label_ids or [],
        }
        await self._request("POST", f"{_GMAIL_BASE_URL}/messages/batchModify", access_token, json=body)

    async def batch_delete_messages(
        self,
        access_token: str,
        message_ids: list[str],
    ) -> None:
        """Supprime définitivement plusieurs messages en une seule requête.

        Args:
            message_ids: liste d'IDs de messages (max 1000 par requête).
        """
        body = {"ids": message_ids[:1000]}
        await self._request("POST", f"{_GMAIL_BASE_URL}/messages/batchDelete", access_token, json=body)

    async def get_attachment(
        self, access_token: str, message_id: str, attachment_id: str
    ) -> dict[str, Any]:
        """Retourne `{"size": int, "data": <base64url>}` — décoder avec
        `base64.urlsafe_b64decode` pour les octets bruts de la pièce jointe."""
        return await self._request(
            "GET", f"{_GMAIL_BASE_URL}/messages/{message_id}/attachments/{attachment_id}",
            access_token,
        )

    # ── Push notifications ──────────────────────────────────────────────────

    async def watch_messages(
        self,
        access_token: str,
        topic_name: str,
        *,
        label_ids: Optional[list[str]] = None,
        label_filter_behavior: str = "INCLUDE",
    ) -> dict[str, Any]:
        """S'abonne aux notifications push via Pub/Sub.

        Args:
            topic_name: nom du topic Pub/Sub (ex: ``"projects/myproject/topics/gmail"``).
            label_ids: labels à surveiller (défaut : INBOX).
            label_filter_behavior: ``"INCLUDE"`` ou ``"EXCLUDE"``.

        Returns:
            ``{"historyId": str, "expiration": str}`` — expiration en timestamp Unix.
        """
        body: dict[str, Any] = {
            "topicName": topic_name,
            "labelIds": label_ids or ["INBOX"],
            "labelFilterBehavior": label_filter_behavior,
        }
        return await self._request("POST", f"{_GMAIL_BASE_URL}/watch", access_token, json=body)

    async def stop_messages(self, access_token: str) -> None:
        """Arrête les notifications push (annule un `watch_messages` précédent)."""
        await self._request("POST", f"{_GMAIL_BASE_URL}/stop", access_token)

    # ── History (sync incrémentale) ─────────────────────────────────────────

    async def list_history(
        self,
        access_token: str,
        start_history_id: str,
        *,
        label_id: Optional[str] = None,
        history_types: Optional[list[str]] = None,
        page_token: Optional[str] = None,
        max_results: int = 100,
    ) -> dict[str, Any]:
        """Liste les changements depuis un historyId donné.

        Args:
            start_history_id: historyId de départ (obtenu via `get_profile` ou `watch_messages`).
            label_id: filtrer par label (ex: ``"INBOX"``).
            history_types: types d'histoires (``"messageAdded"``, ``"messageDeleted"``,
                ``"labelAdded"``, ``"labelRemoved"``).
            page_token: token de pagination.
            max_results: max résultats par page.

        Returns:
            ``{"history": [...], "historyId": str, "nextPageToken": str}``.
        """
        params: dict[str, Any] = {
            "startHistoryId": start_history_id,
            "maxResults": max_results,
        }
        if label_id:
            params["labelId"] = label_id
        if history_types:
            params["historyTypes"] = history_types
        if page_token:
            params["pageToken"] = page_token

        return await self._request("GET", f"{_GMAIL_BASE_URL}/history", access_token, params=params)

    # ── Threads ──────────────────────────────────────────────────────────────

    async def list_threads(
        self,
        access_token: str,
        *,
        query: Optional[str] = None,
        label_ids: Optional[list[str]] = None,
        max_results: int = 50,
        page_token: Optional[str] = None,
    ) -> dict[str, Any]:
        params: dict[str, Any] = {"maxResults": max_results}
        if query:
            params["q"] = query
        if label_ids:
            params["labelIds"] = label_ids
        if page_token:
            params["pageToken"] = page_token
        return await self._request("GET", f"{_GMAIL_BASE_URL}/threads", access_token, params=params)

    async def get_thread(
        self, access_token: str, thread_id: str, *, format: str = "full"
    ) -> dict[str, Any]:
        return await self._request(
            "GET", f"{_GMAIL_BASE_URL}/threads/{thread_id}", access_token, params={"format": format}
        )

    async def trash_thread(self, access_token: str, thread_id: str) -> dict[str, Any]:
        return await self._request(
            "POST", f"{_GMAIL_BASE_URL}/threads/{thread_id}/trash", access_token
        )

    async def untrash_thread(self, access_token: str, thread_id: str) -> dict[str, Any]:
        """Restaure un thread depuis la corbeille."""
        return await self._request(
            "POST", f"{_GMAIL_BASE_URL}/threads/{thread_id}/untrash", access_token
        )

    async def delete_thread(self, access_token: str, thread_id: str) -> None:
        """Suppression PERMANENTE d'un thread — irréversible.

        Nécessite le scope ``https://mail.google.com/``.
        """
        await self._request("DELETE", f"{_GMAIL_BASE_URL}/threads/{thread_id}", access_token)

    async def modify_thread_labels(
        self,
        access_token: str,
        thread_id: str,
        *,
        add_label_ids: Optional[list[str]] = None,
        remove_label_ids: Optional[list[str]] = None,
    ) -> dict[str, Any]:
        body = {"addLabelIds": add_label_ids or [], "removeLabelIds": remove_label_ids or []}
        return await self._request(
            "POST", f"{_GMAIL_BASE_URL}/threads/{thread_id}/modify", access_token, json=body
        )

    # ── Labels ───────────────────────────────────────────────────────────────

    async def list_labels(self, access_token: str) -> list[dict[str, Any]]:
        data = await self._request("GET", f"{_GMAIL_BASE_URL}/labels", access_token)
        return (data or {}).get("labels", [])

    async def get_label(self, access_token: str, label_id: str) -> dict[str, Any]:
        return await self._request("GET", f"{_GMAIL_BASE_URL}/labels/{label_id}", access_token)

    async def create_label(
        self,
        access_token: str,
        name: str,
        *,
        label_list_visibility: str = "labelShow",
        message_list_visibility: str = "show",
    ) -> dict[str, Any]:
        body = {
            "name": name,
            "labelListVisibility": label_list_visibility,
            "messageListVisibility": message_list_visibility,
        }
        return await self._request("POST", f"{_GMAIL_BASE_URL}/labels", access_token, json=body)

    async def update_label(
        self, access_token: str, label_id: str, patch: dict[str, Any]
    ) -> dict[str, Any]:
        return await self._request(
            "PATCH", f"{_GMAIL_BASE_URL}/labels/{label_id}", access_token, json=patch
        )

    async def delete_label(self, access_token: str, label_id: str) -> None:
        await self._request("DELETE", f"{_GMAIL_BASE_URL}/labels/{label_id}", access_token)

    # ── Drafts ───────────────────────────────────────────────────────────────

    async def list_drafts(
        self, access_token: str, *, max_results: int = 50, page_token: Optional[str] = None
    ) -> dict[str, Any]:
        params: dict[str, Any] = {"maxResults": max_results}
        if page_token:
            params["pageToken"] = page_token
        return await self._request("GET", f"{_GMAIL_BASE_URL}/drafts", access_token, params=params)

    async def get_draft(self, access_token: str, draft_id: str) -> dict[str, Any]:
        return await self._request("GET", f"{_GMAIL_BASE_URL}/drafts/{draft_id}", access_token)

    async def create_draft(
        self,
        access_token: str,
        to: str,
        subject: str,
        body_text: Optional[str] = None,
        body_html: Optional[str] = None,
        *,
        attachments: Optional[list[dict[str, Any]]] = None,
    ) -> dict[str, Any]:
        raw = _build_mime_message(to, subject, body_text, body_html, attachments=attachments)
        return await self._request(
            "POST", f"{_GMAIL_BASE_URL}/drafts", access_token, json={"message": {"raw": raw}}
        )

    async def update_draft(
        self,
        access_token: str,
        draft_id: str,
        to: str,
        subject: str,
        body_text: Optional[str] = None,
        body_html: Optional[str] = None,
        *,
        attachments: Optional[list[dict[str, Any]]] = None,
    ) -> dict[str, Any]:
        raw = _build_mime_message(to, subject, body_text, body_html, attachments=attachments)
        return await self._request(
            "PUT", f"{_GMAIL_BASE_URL}/drafts/{draft_id}", access_token, json={"message": {"raw": raw}}
        )

    async def send_draft(self, access_token: str, draft_id: str) -> dict[str, Any]:
        return await self._request(
            "POST", f"{_GMAIL_BASE_URL}/drafts/send", access_token, json={"id": draft_id}
        )

    async def delete_draft(self, access_token: str, draft_id: str) -> None:
        await self._request("DELETE", f"{_GMAIL_BASE_URL}/drafts/{draft_id}", access_token)

    # ── Profil ───────────────────────────────────────────────────────────────

    async def get_profile(self, access_token: str) -> dict[str, Any]:
        """`{"emailAddress", "messagesTotal", "threadsTotal", "historyId"}`."""
        return await self._request("GET", f"{_GMAIL_BASE_URL}/profile", access_token)
