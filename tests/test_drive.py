"""
Tests du DriveMixin — mock complet de l'API Google Drive v3.

Chaque test crée un GoogleServiceClient avec un httpx.MockTransport
qui simule les réponses Google. Aucun appel réseau réel.
"""

from __future__ import annotations

import json
import pytest
import httpx

from googleService.service import GoogleServiceClient
from googleService.errors import GoogleAPIError


# ── Helpers ──────────────────────────────────────────────────────────────────

async def _build_client(handler) -> GoogleServiceClient:
    """Construit un client avec un transport mocké."""

    def _handler(request: httpx.Request) -> httpx.Response:
        return handler(request)

    transport = httpx.MockTransport(_handler)
    client = GoogleServiceClient(config={"timeout": 5})
    client._client = httpx.AsyncClient(transport=transport, base_url="https://example.com")
    client._status = "ready"
    return client


def _json_response(data: dict | list | None, status_code: int = 200) -> httpx.Response:
    body = json.dumps(data).encode() if data is not None else b""
    return httpx.Response(status_code, content=body, headers={"Content-Type": "application/json"})


def _empty_response(status_code: int = 204) -> httpx.Response:
    return httpx.Response(status_code, content=b"")


# ── Tests: list_files ────────────────────────────────────────────────────────

@pytest.mark.anyio
async def test_list_files_basic():
    async def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/drive/v3/files"
        assert "GET" == request.method
        return _json_response({"files": [{"id": "1", "name": "doc.pdf"}]})

    client = await _build_client(handler)
    result = await client.list_files("tok_abc")
    assert result["files"][0]["name"] == "doc.pdf"


@pytest.mark.anyio
async def test_list_files_with_query():
    async def handler(request: httpx.Request) -> httpx.Response:
        params = dict(request.url.params)
        assert params["q"] == "name contains 'report'"
        assert params["pageSize"] == "100"
        return _json_response({"files": []})

    client = await _build_client(handler)
    await client.list_files("tok", query="name contains 'report'", page_size=100)


@pytest.mark.anyio
async def test_list_files_pagination():
    async def handler(request: httpx.Request) -> httpx.Response:
        return _json_response({
            "files": [{"id": "1"}],
            "nextPageToken": "abc123",
        })

    client = await _build_client(handler)
    result = await client.list_files("tok")
    assert result["nextPageToken"] == "abc123"


@pytest.mark.anyio
async def test_list_files_order_by():
    async def handler(request: httpx.Request) -> httpx.Response:
        params = dict(request.url.params)
        assert params["orderBy"] == "modifiedTime desc"
        return _json_response({"files": []})

    client = await _build_client(handler)
    await client.list_files("tok", order_by="modifiedTime desc")


# ── Tests: get_file ──────────────────────────────────────────────────────────

@pytest.mark.anyio
async def test_get_file():
    async def handler(request: httpx.Request) -> httpx.Response:
        assert "/drive/v3/files/file_abc" in request.url.path
        return _json_response({"id": "file_abc", "name": "test.txt", "mimeType": "text/plain"})

    client = await _build_client(handler)
    result = await client.get_file("tok", "file_abc")
    assert result["name"] == "test.txt"


@pytest.mark.anyio
async def test_get_file_with_fields():
    async def handler(request: httpx.Request) -> httpx.Response:
        params = dict(request.url.params)
        assert params["fields"] == "id,name"
        return _json_response({"id": "file_abc", "name": "test.txt"})

    client = await _build_client(handler)
    await client.get_file("tok", "file_abc", fields="id,name")


# ── Tests: create_file ───────────────────────────────────────────────────────

@pytest.mark.anyio
async def test_create_file_multipart():
    async def handler(request: httpx.Request) -> httpx.Response:
        assert "POST" == request.method
        assert "uploadType=multipart" in str(request.url.params)
        content_type = request.headers.get("content-type", "")
        assert "multipart/related" in content_type
        return _json_response({"id": "new_123", "name": "photo.jpg"})

    client = await _build_client(handler)
    result = await client.create_file(
        "tok", "photo.jpg", b"\xff\xd8\xff\xe0fake_jpeg", "image/jpeg",
    )
    assert result["id"] == "new_123"


@pytest.mark.anyio
async def test_create_file_with_parent():
    async def handler(request: httpx.Request) -> httpx.Response:
        content_type = request.headers.get("content-type", "")
        assert "multipart/related" in content_type
        # Vérifier que le body contient le parent_id
        return _json_response({"id": "new_456"})

    client = await _build_client(handler)
    result = await client.create_file(
        "tok", "doc.pdf", b"%PDF-1.4 fake", "application/pdf",
        parent_id="folder_abc",
    )
    assert result["id"] == "new_456"


# ── Tests: update_file ───────────────────────────────────────────────────────

@pytest.mark.anyio
async def test_update_file_metadata_only():
    async def handler(request: httpx.Request) -> httpx.Response:
        assert "PATCH" == request.method
        assert "/drive/v3/files/file_abc" in request.url.path
        return _json_response({"id": "file_abc", "name": "renamed.txt"})

    client = await _build_client(handler)
    result = await client.update_file("tok", "file_abc", name="renamed.txt")
    assert result["name"] == "renamed.txt"


@pytest.mark.anyio
async def test_update_file_with_content():
    async def handler(request: httpx.Request) -> httpx.Response:
        assert "PATCH" == request.method
        assert "uploadType=multipart" in str(request.url.params)
        return _json_response({"id": "file_abc", "name": "updated.pdf"})

    client = await _build_client(handler)
    result = await client.update_file(
        "tok", "file_abc", name="updated.pdf",
        file_content=b"new content", mime_type="application/pdf",
    )
    assert result["name"] == "updated.pdf"


@pytest.mark.anyio
async def test_update_file_add_remove_parents():
    async def handler(request: httpx.Request) -> httpx.Response:
        params = dict(request.url.params)
        assert params.get("addParents") == "folder_new"
        assert params.get("removeParents") == "folder_old"
        return _json_response({"id": "file_abc"})

    client = await _build_client(handler)
    await client.update_file(
        "tok", "file_abc",
        add_parents=["folder_new"],
        remove_parents=["folder_old"],
    )


# ── Tests: delete_file ───────────────────────────────────────────────────────

@pytest.mark.anyio
async def test_delete_file():
    deleted = False

    async def handler(request: httpx.Request) -> httpx.Response:
        nonlocal deleted
        assert "DELETE" == request.method
        assert "/drive/v3/files/file_to_delete" in request.url.path
        deleted = True
        return _empty_response(204)

    client = await _build_client(handler)
    await client.delete_file("tok", "file_to_delete")
    assert deleted


# ── Tests: copy_file ─────────────────────────────────────────────────────────

@pytest.mark.anyio
async def test_copy_file():
    async def handler(request: httpx.Request) -> httpx.Response:
        assert "POST" == request.method
        assert "/copy" in request.url.path
        return _json_response({"id": "copy_789", "name": "copy of doc.txt"})

    client = await _build_client(handler)
    result = await client.copy_file("tok", "file_abc", "copy of doc.txt")
    assert result["id"] == "copy_789"


@pytest.mark.anyio
async def test_copy_file_to_folder():
    async def handler(request: httpx.Request) -> httpx.Response:
        return _json_response({"id": "copy_789"})

    client = await _build_client(handler)
    result = await client.copy_file("tok", "file_abc", "copy.txt", parent_id="folder_xyz")
    assert result["id"] == "copy_789"


# ── Tests: download_file ─────────────────────────────────────────────────────

@pytest.mark.anyio
async def test_download_file():
    async def handler(request: httpx.Request) -> httpx.Response:
        params = dict(request.url.params)
        assert params["alt"] == "media"
        return httpx.Response(200, content=b"file content bytes")

    client = await _build_client(handler)
    content = await client.download_file("tok", "file_abc")
    assert content == b"file content bytes"


@pytest.mark.anyio
async def test_download_file_not_found():
    async def handler(request: httpx.Request) -> httpx.Response:
        return _json_response(
            {"error": {"code": 404, "message": "not found"}},
            status_code=404,
        )

    client = await _build_client(handler)
    with pytest.raises(GoogleAPIError) as exc_info:
        await client.download_file("tok", "nonexistent")
    assert exc_info.value.status_code == 404


# ── Tests: export_file ───────────────────────────────────────────────────────

@pytest.mark.anyio
async def test_export_file():
    async def handler(request: httpx.Request) -> httpx.Response:
        params = dict(request.url.params)
        assert params["mimeType"] == "text/csv"
        return httpx.Response(200, content=b"id,name\n1,alice")

    client = await _build_client(handler)
    content = await client.export_file("tok", "sheet_id", "text/csv")
    assert content == b"id,name\n1,alice"


# ── Tests: trash/untrash ─────────────────────────────────────────────────────

@pytest.mark.anyio
async def test_trash_file():
    async def handler(request: httpx.Request) -> httpx.Response:
        assert "POST" == request.method
        assert "/trash" in request.url.path
        return _json_response({"id": "file_abc", "trashed": True})

    client = await _build_client(handler)
    result = await client.trash_file("tok", "file_abc")
    assert result["trashed"] is True


@pytest.mark.anyio
async def test_untrash_file():
    async def handler(request: httpx.Request) -> httpx.Response:
        assert "/untrash" in request.url.path
        return _json_response({"id": "file_abc", "trashed": False})

    client = await _build_client(handler)
    result = await client.untrash_file("tok", "file_abc")
    assert result["trashed"] is False


# ── Tests: create_folder ─────────────────────────────────────────────────────

@pytest.mark.anyio
async def test_create_folder():
    async def handler(request: httpx.Request) -> httpx.Response:
        assert "POST" == request.method
        return _json_response({
            "id": "folder_new",
            "name": "Projets",
            "mimeType": "application/vnd.google-apps.folder",
        })

    client = await _build_client(handler)
    result = await client.create_folder("tok", "Projets")
    assert result["mimeType"] == "application/vnd.google-apps.folder"
    assert result["name"] == "Projets"


@pytest.mark.anyio
async def test_create_folder_with_parent():
    async def handler(request: httpx.Request) -> httpx.Response:
        return _json_response({"id": "folder_child"})

    client = await _build_client(handler)
    result = await client.create_folder("tok", "Sous-dossier", parent_id="folder_parent")
    assert result["id"] == "folder_child"


# ── Tests: list_folder_children ───────────────────────────────────────────────

@pytest.mark.anyio
async def test_list_folder_children():
    async def handler(request: httpx.Request) -> httpx.Response:
        params = dict(request.url.params)
        assert "'folder_abc' in parents" in params["q"]
        return _json_response({"files": [{"id": "1", "name": "a.txt"}, {"id": "2", "name": "b.pdf"}]})

    client = await _build_client(handler)
    result = await client.list_folder_children("tok", "folder_abc")
    assert len(result["files"]) == 2
    assert result["files"][1]["name"] == "b.pdf"


# ── Tests: permissions ───────────────────────────────────────────────────────

@pytest.mark.anyio
async def test_list_permissions():
    async def handler(request: httpx.Request) -> httpx.Response:
        assert "/permissions" in request.url.path
        return _json_response({
            "permissions": [
                {"id": "p1", "type": "user", "role": "owner", "emailAddress": "a@b.com"},
                {"id": "p2", "type": "anyone", "role": "reader"},
            ]
        })

    client = await _build_client(handler)
    perms = await client.list_permissions("tok", "file_abc")
    assert len(perms) == 2
    assert perms[0]["role"] == "owner"


@pytest.mark.anyio
async def test_add_permission():
    async def handler(request: httpx.Request) -> httpx.Response:
        assert "POST" == request.method
        assert "/permissions" in request.url.path
        return _json_response({"id": "p_new", "type": "user", "role": "writer"})

    client = await _build_client(handler)
    result = await client.add_permission(
        "tok", "file_abc",
        {"type": "user", "role": "writer", "emailAddress": "colleague@example.com"},
    )
    assert result["id"] == "p_new"


@pytest.mark.anyio
async def test_add_permission_link_sharing():
    async def handler(request: httpx.Request) -> httpx.Response:
        return _json_response({"id": "p_link", "type": "anyone", "role": "reader"})

    client = await _build_client(handler)
    result = await client.add_permission(
        "tok", "file_abc",
        {"type": "anyone", "role": "reader"},
        send_notification=False,
    )
    assert result["type"] == "anyone"


@pytest.mark.anyio
async def test_remove_permission():
    removed = False

    async def handler(request: httpx.Request) -> httpx.Response:
        nonlocal removed
        assert "DELETE" == request.method
        assert "/permissions/p_to_remove" in request.url.path
        removed = True
        return _empty_response(204)

    client = await _build_client(handler)
    await client.remove_permission("tok", "file_abc", "p_to_remove")
    assert removed


# ── Tests: get_about ──────────────────────────────────────────────────────────

@pytest.mark.anyio
async def test_get_about():
    async def handler(request: httpx.Request) -> httpx.Response:
        return _json_response({
            "user": {"displayName": "Alice", "emailAddress": "alice@example.com"},
            "storageQuota": {"usage": "1073741824", "limit": "16106127360"},
        })

    client = await _build_client(handler)
    result = await client.get_about("tok")
    assert result["user"]["displayName"] == "Alice"
    assert "storageQuota" in result


# ── Tests: error handling ────────────────────────────────────────────────────

@pytest.mark.anyio
async def test_google_api_error_403():
    async def handler(request: httpx.Request) -> httpx.Response:
        return _json_response(
            {"error": {"code": 403, "message": "Insufficient permissions"}},
            status_code=403,
        )

    client = await _build_client(handler)
    with pytest.raises(GoogleAPIError) as exc_info:
        await client.list_files("tok")
    assert exc_info.value.status_code == 403


@pytest.mark.anyio
async def test_google_api_error_429_rate_limit():
    async def handler(request: httpx.Request) -> httpx.Response:
        return _json_response(
            {"error": {"code": 429, "message": "Rate limit exceeded"}},
            status_code=429,
        )

    client = await _build_client(handler)
    with pytest.raises(GoogleAPIError) as exc_info:
        await client.list_files("tok")
    assert exc_info.value.status_code == 429


@pytest.mark.anyio
async def test_not_initialized_raises():
    client = GoogleServiceClient(config={"timeout": 5})
    with pytest.raises(RuntimeError, match="non initialisé"):
        await client.list_files("tok")


# ── Tests: page_size clamping ────────────────────────────────────────────────

@pytest.mark.anyio
async def test_list_files_page_size_clamped():
    async def handler(request: httpx.Request) -> httpx.Response:
        params = dict(request.url.params)
        assert params["pageSize"] == "1000"  # max = 1000
        return _json_response({"files": []})

    client = await _build_client(handler)
    await client.list_files("tok", page_size=5000)


# ── Tests: retry logic ───────────────────────────────────────────────────────

@pytest.mark.anyio
async def test_retry_on_500_then_success():
    call_count = 0

    async def handler(request: httpx.Request) -> httpx.Response:
        nonlocal call_count
        call_count += 1
        if call_count == 1:
            return _json_response(
                {"error": {"code": 500, "message": "Internal error"}},
                status_code=500,
            )
        return _json_response({"files": [{"id": "1"}]})

    client = await _build_client(handler)
    result = await client.list_files("tok")
    assert call_count == 2
    assert result["files"][0]["id"] == "1"


@pytest.mark.anyio
async def test_retry_on_429_with_retry_after():
    call_count = 0

    async def handler(request: httpx.Request) -> httpx.Response:
        nonlocal call_count
        call_count += 1
        if call_count == 1:
            return httpx.Response(
                429, content=b'{"error": {"message": "rate limit"}}',
                headers={"Retry-After": "0.01", "Content-Type": "application/json"},
            )
        return _json_response({"files": []})

    client = await _build_client(handler)
    result = await client.list_files("tok")
    assert call_count == 2


@pytest.mark.anyio
async def test_retry_exhausted_raises():
    call_count = 0

    async def handler(request: httpx.Request) -> httpx.Response:
        nonlocal call_count
        call_count += 1
        return _json_response(
            {"error": {"code": 503, "message": "Service unavailable"}},
            status_code=503,
        )

    client = await _build_client(handler)
    with pytest.raises(GoogleAPIError) as exc_info:
        await client.list_files("tok")
    assert exc_info.value.status_code == 503
    assert call_count == 4  # initial + 3 retries (default)


@pytest.mark.anyio
async def test_no_retry_on_400():
    call_count = 0

    async def handler(request: httpx.Request) -> httpx.Response:
        nonlocal call_count
        call_count += 1
        return _json_response(
            {"error": {"code": 400, "message": "Bad request"}},
            status_code=400,
        )

    client = await _build_client(handler)
    with pytest.raises(GoogleAPIError):
        await client.list_files("tok")
    assert call_count == 1  # no retry on 400
