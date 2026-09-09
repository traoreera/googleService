"""
Tests du GmailMixin — mock complet de l'API Gmail v1.

Couvre messages (send/list/get/trash/untrash/delete/modify/attachment/batch),
threads (list/get/trash/untrash/delete/modify), labels (list/get/create/update/delete),
drafts (list/get/create/update/send/delete), profil, watch/stop, history.
Aucun appel réseau réel.
"""

from __future__ import annotations

import json
import base64
import pytest
import httpx

from googleService.service import GoogleServiceClient
from googleService.errors import GoogleAPIError
from googleService.services.gmail import _build_mime_message


# ── Helpers ──────────────────────────────────────────────────────────────────

async def _build_client(handler) -> GoogleServiceClient:
    transport = httpx.MockTransport(handler)
    client = GoogleServiceClient(config={"timeout": 5})
    client._client = httpx.AsyncClient(transport=transport)
    client._status = "ready"
    return client


def _json_response(data: dict | list | None, status_code: int = 200) -> httpx.Response:
    body = json.dumps(data).encode() if data is not None else b""
    return httpx.Response(status_code, content=body, headers={"Content-Type": "application/json"})


def _empty_response(status_code: int = 204) -> httpx.Response:
    return httpx.Response(status_code, content=b"")


# ── Tests: _build_mime_message ───────────────────────────────────────────────

def test_build_mime_message_text_only():
    raw = _build_mime_message("to@test.com", "Sujet", body_text="Bonjour")
    decoded = base64.urlsafe_b64decode(raw).decode()
    assert "Bonjour" in decoded
    assert "to@test.com" in decoded
    assert "Sujet" in decoded


def test_build_mime_message_html_only():
    raw = _build_mime_message("to@test.com", "Sujet", body_html="<p>Bonjour</p>")
    decoded = base64.urlsafe_b64decode(raw).decode()
    assert "<p>Bonjour</p>" in decoded
    assert "text/html" in decoded


def test_build_mime_message_alt():
    raw = _build_mime_message("to@test.com", "Sujet", body_text="Texte", body_html="<p>HTML</p>")
    decoded = base64.urlsafe_b64decode(raw).decode()
    assert "text/plain" in decoded
    assert "text/html" in decoded


def test_build_mime_message_no_body_raises():
    with pytest.raises(ValueError):
        _build_mime_message("to@test.com", "Sujet")


def test_build_mime_message_cc_bcc():
    raw = _build_mime_message("to@test.com", "Sujet", body_text="Hi", cc="cc@test.com", bcc="bcc@test.com")
    decoded = base64.urlsafe_b64decode(raw).decode()
    assert "cc@test.com" in decoded
    assert "bcc@test.com" in decoded


# ── Tests: send_email ────────────────────────────────────────────────────────

@pytest.mark.anyio
async def test_send_email():
    async def handler(request: httpx.Request) -> httpx.Response:
        assert "POST" == request.method
        assert "/messages/send" in request.url.path
        body = json.loads(request.content)
        assert "raw" in body
        raw_decoded = base64.urlsafe_b64decode(body["raw"]).decode()
        assert "jean@test.com" in raw_decoded
        return _json_response({"id": "msg_123", "labelIds": ["SENT"]})

    client = await _build_client(handler)
    result = await client.send_email("tok", "jean@test.com", "Test", body_text="Contenu")
    assert result["id"] == "msg_123"
    assert "SENT" in result["labelIds"]


@pytest.mark.anyio
async def test_send_email_with_cc():
    async def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        raw_decoded = base64.urlsafe_b64decode(body["raw"]).decode()
        assert "cc@test.com" in raw_decoded
        return _json_response({"id": "msg_cc"})

    client = await _build_client(handler)
    await client.send_email("tok", "to@test.com", "CC test", body_text="Hi", cc="cc@test.com")


# ── Tests: list_messages ─────────────────────────────────────────────────────

@pytest.mark.anyio
async def test_list_messages_basic():
    async def handler(request: httpx.Request) -> httpx.Response:
        assert "/messages" in request.url.path
        assert request.url.params["maxResults"] == "50"
        return _json_response({"messages": [{"id": "m1"}, {"id": "m2"}], "resultSizeEstimate": 2})

    client = await _build_client(handler)
    result = await client.list_messages("tok")
    assert len(result["messages"]) == 2


@pytest.mark.anyio
async def test_list_messages_with_query():
    async def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.params["q"] == "is:unread from:test@example.com"
        return _json_response({"messages": []})

    client = await _build_client(handler)
    await client.list_messages("tok", query="is:unread from:test@example.com")


@pytest.mark.anyio
async def test_list_messages_labels_and_pagination():
    async def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.params["labelIds"] == "INBOX"
        assert request.url.params["pageToken"] == "page1"
        assert request.url.params["includeSpamTrash"] == "true"
        return _json_response({"messages": []})

    client = await _build_client(handler)
    await client.list_messages("tok", label_ids=["INBOX"], page_token="page1", include_spam_trash=True)


# ── Tests: get_message ───────────────────────────────────────────────────────

@pytest.mark.anyio
async def test_get_message():
    async def handler(request: httpx.Request) -> httpx.Response:
        assert "/messages/msg_abc" in request.url.path
        assert request.url.params["format"] == "full"
        return _json_response({"id": "msg_abc", "snippet": "Test snippet"})

    client = await _build_client(handler)
    result = await client.get_message("tok", "msg_abc")
    assert result["snippet"] == "Test snippet"


# ── Tests: trash/untrash ─────────────────────────────────────────────────────

@pytest.mark.anyio
async def test_trash_message():
    async def handler(request: httpx.Request) -> httpx.Response:
        assert "POST" == request.method
        assert "/messages/msg_abc/trash" in request.url.path
        return _json_response({"id": "msg_abc", "labelIds": ["TRASH"]})

    client = await _build_client(handler)
    result = await client.trash_message("tok", "msg_abc")
    assert "TRASH" in result["labelIds"]


@pytest.mark.anyio
async def test_untrash_message():
    async def handler(request: httpx.Request) -> httpx.Response:
        assert "/messages/msg_abc/untrash" in request.url.path
        return _json_response({"id": "msg_abc", "labelIds": ["INBOX"]})

    client = await _build_client(handler)
    result = await client.untrash_message("tok", "msg_abc")
    assert "INBOX" in result["labelIds"]


# ── Tests: delete_message ────────────────────────────────────────────────────

@pytest.mark.anyio
async def test_delete_message():
    deleted = False

    async def handler(request: httpx.Request) -> httpx.Response:
        nonlocal deleted
        assert "DELETE" == request.method
        assert "/messages/msg_to_delete" in request.url.path
        deleted = True
        return _empty_response(204)

    client = await _build_client(handler)
    await client.delete_message("tok", "msg_to_delete")
    assert deleted


# ── Tests: modify_message_labels ─────────────────────────────────────────────

@pytest.mark.anyio
async def test_modify_message_labels():
    async def handler(request: httpx.Request) -> httpx.Response:
        assert "POST" == request.method
        assert "/messages/msg_abc/modify" in request.url.path
        body = json.loads(request.content)
        assert body["addLabelIds"] == ["IMPORTANT"]
        assert body["removeLabelIds"] == ["UNREAD"]
        return _json_response({"id": "msg_abc", "labelIds": ["INBOX", "IMPORTANT"]})

    client = await _build_client(handler)
    result = await client.modify_message_labels(
        "tok", "msg_abc", add_label_ids=["IMPORTANT"], remove_label_ids=["UNREAD"],
    )
    assert "IMPORTANT" in result["labelIds"]


# ── Tests: get_attachment ────────────────────────────────────────────────────

@pytest.mark.anyio
async def test_get_attachment():
    async def handler(request: httpx.Request) -> httpx.Response:
        assert "/messages/msg_abc/attachments/att_123" in request.url.path
        return _json_response({"size": 1024, "data": "base64encoded"})

    client = await _build_client(handler)
    result = await client.get_attachment("tok", "msg_abc", "att_123")
    assert result["size"] == 1024


# ── Tests: threads ───────────────────────────────────────────────────────────

@pytest.mark.anyio
async def test_list_threads():
    async def handler(request: httpx.Request) -> httpx.Response:
        assert "/threads" in request.url.path
        return _json_response({"threads": [{"id": "t1"}, {"id": "t2"}]})

    client = await _build_client(handler)
    result = await client.list_threads("tok")
    assert len(result["threads"]) == 2


@pytest.mark.anyio
async def test_get_thread():
    async def handler(request: httpx.Request) -> httpx.Response:
        assert "/threads/thread_abc" in request.url.path
        return _json_response({"id": "thread_abc", "messages": [{"id": "m1"}]})

    client = await _build_client(handler)
    result = await client.get_thread("tok", "thread_abc")
    assert len(result["messages"]) == 1


@pytest.mark.anyio
async def test_trash_thread():
    async def handler(request: httpx.Request) -> httpx.Response:
        assert "/threads/thread_abc/trash" in request.url.path
        return _json_response({"id": "thread_abc"})

    client = await _build_client(handler)
    await client.trash_thread("tok", "thread_abc")


@pytest.mark.anyio
async def test_modify_thread_labels():
    async def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        assert body["addLabelIds"] == ["STARRED"]
        assert body["removeLabelIds"] == ["UNREAD"]
        return _json_response({"id": "thread_abc"})

    client = await _build_client(handler)
    await client.modify_thread_labels("tok", "thread_abc", add_label_ids=["STARRED"], remove_label_ids=["UNREAD"])


# ── Tests: labels ────────────────────────────────────────────────────────────

@pytest.mark.anyio
async def test_list_labels():
    async def handler(request: httpx.Request) -> httpx.Response:
        assert "/labels" in request.url.path
        return _json_response({"labels": [{"id": "INBOX", "name": "INBOX"}]})

    client = await _build_client(handler)
    labels = await client.list_labels("tok")
    assert labels[0]["id"] == "INBOX"


@pytest.mark.anyio
async def test_get_label():
    async def handler(request: httpx.Request) -> httpx.Response:
        assert "/labels/LABEL_1" in request.url.path
        return _json_response({"id": "LABEL_1", "name": "Custom"})

    client = await _build_client(handler)
    result = await client.get_label("tok", "LABEL_1")
    assert result["name"] == "Custom"


@pytest.mark.anyio
async def test_create_label():
    async def handler(request: httpx.Request) -> httpx.Response:
        assert "POST" == request.method
        body = json.loads(request.content)
        assert body["name"] == "Nouveau Label"
        return _json_response({"id": "LABEL_NEW", "name": "Nouveau Label"})

    client = await _build_client(handler)
    result = await client.create_label("tok", "Nouveau Label")
    assert result["name"] == "Nouveau Label"


@pytest.mark.anyio
async def test_update_label():
    async def handler(request: httpx.Request) -> httpx.Response:
        assert "PATCH" == request.method
        body = json.loads(request.content)
        assert body["name"] == "Label Renommé"
        return _json_response({"id": "LABEL_1", "name": "Label Renommé"})

    client = await _build_client(handler)
    result = await client.update_label("tok", "LABEL_1", {"name": "Label Renommé"})
    assert result["name"] == "Label Renommé"


@pytest.mark.anyio
async def test_delete_label():
    deleted = False

    async def handler(request: httpx.Request) -> httpx.Response:
        nonlocal deleted
        assert "DELETE" == request.method
        assert "/labels/LABEL_TO_DELETE" in request.url.path
        deleted = True
        return _empty_response(204)

    client = await _build_client(handler)
    await client.delete_label("tok", "LABEL_TO_DELETE")
    assert deleted


# ── Tests: drafts ────────────────────────────────────────────────────────────

@pytest.mark.anyio
async def test_list_drafts():
    async def handler(request: httpx.Request) -> httpx.Response:
        assert "/drafts" in request.url.path
        return _json_response({"drafts": [{"id": "d1"}]})

    client = await _build_client(handler)
    result = await client.list_drafts("tok")
    assert result["drafts"][0]["id"] == "d1"


@pytest.mark.anyio
async def test_get_draft():
    async def handler(request: httpx.Request) -> httpx.Response:
        assert "/drafts/draft_abc" in request.url.path
        return _json_response({"id": "draft_abc"})

    client = await _build_client(handler)
    result = await client.get_draft("tok", "draft_abc")
    assert result["id"] == "draft_abc"


@pytest.mark.anyio
async def test_create_draft():
    async def handler(request: httpx.Request) -> httpx.Response:
        assert "POST" == request.method
        body = json.loads(request.content)
        assert "message" in body
        assert "raw" in body["message"]
        return _json_response({"id": "draft_new"})

    client = await _build_client(handler)
    result = await client.create_draft("tok", "to@test.com", "Draft", body_text="Brouillon")
    assert result["id"] == "draft_new"


@pytest.mark.anyio
async def test_update_draft():
    async def handler(request: httpx.Request) -> httpx.Response:
        assert "PUT" == request.method
        return _json_response({"id": "draft_abc"})

    client = await _build_client(handler)
    result = await client.update_draft("tok", "draft_abc", "to@test.com", "Updated", body_text="Modifié")
    assert result["id"] == "draft_abc"


@pytest.mark.anyio
async def test_send_draft():
    async def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        assert body["id"] == "draft_abc"
        return _json_response({"id": "msg_sent"})

    client = await _build_client(handler)
    result = await client.send_draft("tok", "draft_abc")
    assert result["id"] == "msg_sent"


@pytest.mark.anyio
async def test_delete_draft():
    deleted = False

    async def handler(request: httpx.Request) -> httpx.Response:
        nonlocal deleted
        assert "DELETE" == request.method
        assert "/drafts/draft_to_delete" in request.url.path
        deleted = True
        return _empty_response(204)

    client = await _build_client(handler)
    await client.delete_draft("tok", "draft_to_delete")
    assert deleted


# ── Tests: profile ───────────────────────────────────────────────────────────

@pytest.mark.anyio
async def test_get_profile():
    async def handler(request: httpx.Request) -> httpx.Response:
        assert "/profile" in request.url.path
        return _json_response({
            "emailAddress": "user@example.com",
            "messagesTotal": 1234,
            "threadsTotal": 456,
            "historyId": "7890",
        })

    client = await _build_client(handler)
    result = await client.get_profile("tok")
    assert result["emailAddress"] == "user@example.com"
    assert result["messagesTotal"] == 1234


# ── Tests: error handling ────────────────────────────────────────────────────

@pytest.mark.anyio
async def test_gmail_error_permission():
    async def handler(request: httpx.Request) -> httpx.Response:
        return _json_response(
            {"error": {"code": 403, "message": "Insufficient permission"}},
            status_code=403,
        )

    client = await _build_client(handler)
    with pytest.raises(GoogleAPIError) as exc_info:
        await client.send_email("tok", "a@b.com", "Subj", body_text="Hi")
    assert exc_info.value.status_code == 403


@pytest.mark.anyio
async def test_gmail_not_initialized():
    client = GoogleServiceClient(config={"timeout": 5})
    with pytest.raises(RuntimeError, match="non initialisé"):
        await client.list_messages("tok")


# ── Tests: attachments ───────────────────────────────────────────────────────

def test_build_mime_message_with_attachment():
    att_content = b"\x89PNG\r\n\x1a\nfake_png_data"
    raw = _build_mime_message(
        "to@test.com", "Avec PJ",
        body_text="Voir pièce jointe",
        attachments=[{"filename": "image.png", "content": att_content, "mime_type": "image/png"}],
    )
    decoded = base64.urlsafe_b64decode(raw).decode(errors="replace")
    assert "Voir pièce jointe" in decoded
    assert "image.png" in decoded


def test_build_mime_message_auto_detect_mime():
    att_content = b"%PDF-1.4 fake"
    raw = _build_mime_message(
        "to@test.com", "PDF",
        body_text="Voici le PDF",
        attachments=[{"filename": "doc.pdf", "content": att_content}],
    )
    decoded = base64.urlsafe_b64decode(raw).decode(errors="replace")
    assert "application/pdf" in decoded


@pytest.mark.anyio
async def test_send_email_with_attachments():
    async def handler(request: httpx.Request) -> httpx.Response:
        assert "POST" == request.method
        body = json.loads(request.content)
        raw_decoded = base64.urlsafe_b64decode(body["raw"]).decode(errors="replace")
        assert "doc.pdf" in raw_decoded
        assert "Contenu du mail" in raw_decoded
        return _json_response({"id": "msg_att", "labelIds": ["SENT"]})

    client = await _build_client(handler)
    result = await client.send_email(
        "tok", "to@test.com", "Avec PJ",
        body_text="Contenu du mail",
        attachments=[{"filename": "doc.pdf", "content": b"fake_pdf", "mime_type": "application/pdf"}],
    )
    assert result["id"] == "msg_att"


# ── Tests: reply headers ─────────────────────────────────────────────────────

@pytest.mark.anyio
async def test_send_email_with_reply_headers():
    async def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        raw_decoded = base64.urlsafe_b64decode(body["raw"]).decode(errors="replace")
        assert "In-Reply-To" in raw_decoded
        assert "original_msg_123" in raw_decoded
        assert "References" in raw_decoded
        return _json_response({"id": "msg_reply"})

    client = await _build_client(handler)
    result = await client.send_email(
        "tok", "to@test.com", "Re: Test",
        body_text="Réponse",
        in_reply_to="original_msg_123",
        references="original_msg_123",
    )
    assert result["id"] == "msg_reply"


# ── Tests: batch operations ──────────────────────────────────────────────────

@pytest.mark.anyio
async def test_batch_modify_messages():
    modified = False

    async def handler(request: httpx.Request) -> httpx.Response:
        nonlocal modified
        assert "POST" == request.method
        assert "/messages/batchModify" in request.url.path
        body = json.loads(request.content)
        assert body["ids"] == ["m1", "m2", "m3"]
        assert body["addLabelIds"] == ["STARRED"]
        assert body["removeLabelIds"] == ["UNREAD"]
        modified = True
        return _empty_response(200)

    client = await _build_client(handler)
    await client.batch_modify_messages(
        "tok", ["m1", "m2", "m3"],
        add_label_ids=["STARRED"], remove_label_ids=["UNREAD"],
    )
    assert modified


@pytest.mark.anyio
async def test_batch_delete_messages():
    deleted = False

    async def handler(request: httpx.Request) -> httpx.Response:
        nonlocal deleted
        assert "POST" == request.method
        assert "/messages/batchDelete" in request.url.path
        body = json.loads(request.content)
        assert body["ids"] == ["m_del1", "m_del2"]
        deleted = True
        return _empty_response(204)

    client = await _build_client(handler)
    await client.batch_delete_messages("tok", ["m_del1", "m_del2"])
    assert deleted


# ── Tests: watch / stop ─────────────────────────────────────────────────────

@pytest.mark.anyio
async def test_watch_messages():
    async def handler(request: httpx.Request) -> httpx.Response:
        assert "POST" == request.method
        assert "/watch" in request.url.path
        body = json.loads(request.content)
        assert body["topicName"] == "projects/my/topics/gmail"
        assert "INBOX" in body["labelIds"]
        return _json_response({"historyId": "12345", "expiration": "1700000000"})

    client = await _build_client(handler)
    result = await client.watch_messages("tok", "projects/my/topics/gmail")
    assert result["historyId"] == "12345"


@pytest.mark.anyio
async def test_stop_messages():
    stopped = False

    async def handler(request: httpx.Request) -> httpx.Response:
        nonlocal stopped
        assert "POST" == request.method
        assert "/stop" in request.url.path
        stopped = True
        return _empty_response(204)

    client = await _build_client(handler)
    await client.stop_messages("tok")
    assert stopped


# ── Tests: history ───────────────────────────────────────────────────────────

@pytest.mark.anyio
async def test_list_history():
    async def handler(request: httpx.Request) -> httpx.Response:
        assert "/history" in request.url.path
        params = dict(request.url.params)
        assert params["startHistoryId"] == "12345"
        assert params["labelId"] == "INBOX"
        return _json_response({
            "history": [{"id": "h1", "messagesAdded": [{"message": {"id": "m1"}}]}],
            "historyId": "12350",
        })

    client = await _build_client(handler)
    result = await client.list_history("tok", "12345", label_id="INBOX")
    assert result["historyId"] == "12350"
    assert len(result["history"]) == 1


# ── Tests: thread untrash / delete ───────────────────────────────────────────

@pytest.mark.anyio
async def test_untrash_thread():
    async def handler(request: httpx.Request) -> httpx.Response:
        assert "/threads/thread_abc/untrash" in request.url.path
        return _json_response({"id": "thread_abc"})

    client = await _build_client(handler)
    result = await client.untrash_thread("tok", "thread_abc")
    assert result["id"] == "thread_abc"


@pytest.mark.anyio
async def test_delete_thread():
    deleted = False

    async def handler(request: httpx.Request) -> httpx.Response:
        nonlocal deleted
        assert "DELETE" == request.method
        assert "/threads/thread_to_delete" in request.url.path
        deleted = True
        return _empty_response(204)

    client = await _build_client(handler)
    await client.delete_thread("tok", "thread_to_delete")
    assert deleted


# ── Tests: draft with attachments ────────────────────────────────────────────

@pytest.mark.anyio
async def test_create_draft_with_attachment():
    async def handler(request: httpx.Request) -> httpx.Response:
        assert "POST" == request.method
        body = json.loads(request.content)
        raw_decoded = base64.urlsafe_b64decode(body["message"]["raw"]).decode(errors="replace")
        assert "report.csv" in raw_decoded
        return _json_response({"id": "draft_att"})

    client = await _build_client(handler)
    result = await client.create_draft(
        "tok", "to@test.com", "Draft avec PJ",
        body_text="Voir le CSV",
        attachments=[{"filename": "report.csv", "content": b"a,b,c", "mime_type": "text/csv"}],
    )
    assert result["id"] == "draft_att"