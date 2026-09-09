"""
Tests du ContactsMixin (Google People API) — mock complet.

Couvre les contacts (list/get/create/update/delete/search) et les
groupes de contacts (list/get/create/delete/modify members).
Aucun appel réseau réel.
"""

from __future__ import annotations

import json
import pytest
import httpx

from googleService.service import GoogleServiceClient
from googleService.errors import GoogleAPIError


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


# ── Tests: list_contacts ─────────────────────────────────────────────────────

@pytest.mark.anyio
async def test_list_contacts_basic():
    async def handler(request: httpx.Request) -> httpx.Response:
        assert "GET" == request.method
        assert "/v1/people/me/connections" in request.url.path
        assert request.url.params["personFields"] == "names,emailAddresses"
        return _json_response({
            "connections": [{"resourceName": "people/c1", "names": [{"displayName": "Alice"}]}],
            "totalItems": 1,
        })

    client = await _build_client(handler)
    result = await client.list_contacts("tok", person_fields="names,emailAddresses")
    assert result["totalItems"] == 1
    assert result["connections"][0]["names"][0]["displayName"] == "Alice"


@pytest.mark.anyio
async def test_list_contacts_pagination_and_size():
    async def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.params["pageToken"] == "token123"
        assert request.url.params["pageSize"] == "250"
        return _json_response({"connections": [], "nextPageToken": "token456"})

    client = await _build_client(handler)
    result = await client.list_contacts("tok", page_token="token123", page_size=250)
    assert result["nextPageToken"] == "token456"


@pytest.mark.anyio
async def test_list_contacts_page_size_clamped():
    async def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.params["pageSize"] == "1000"
        return _json_response({"connections": []})

    client = await _build_client(handler)
    await client.list_contacts("tok", page_size=5000)


@pytest.mark.anyio
async def test_list_contacts_sort_order():
    async def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.params["sortOrder"] == "FIRST_NAME_ASCENDING"
        return _json_response({"connections": []})

    client = await _build_client(handler)
    await client.list_contacts("tok", sort_order="FIRST_NAME_ASCENDING")


# ── Tests: get_contact ───────────────────────────────────────────────────────

@pytest.mark.anyio
async def test_get_contact():
    async def handler(request: httpx.Request) -> httpx.Response:
        assert "/v1/people/c123" in request.url.path
        return _json_response({
            "resourceName": "people/c123",
            "names": [{"givenName": "Jean", "familyName": "Dupont"}],
        })

    client = await _build_client(handler)
    result = await client.get_contact("tok", "people/c123")
    assert result["names"][0]["givenName"] == "Jean"


# ── Tests: create_contact ────────────────────────────────────────────────────

@pytest.mark.anyio
async def test_create_contact():
    async def handler(request: httpx.Request) -> httpx.Response:
        assert "POST" == request.method
        assert "/v1/people:createContact" in request.url.path
        body = json.loads(request.content)
        assert body["names"]["givenName"] == "Alice"
        assert body["emailAddresses"] == [{"value": "alice@example.com"}]
        return _json_response({
            "resourceName": "people/c_new",
            "names": [{"givenName": "Alice"}],
        })

    client = await _build_client(handler)
    result = await client.create_contact(
        "tok",
        {"names": {"givenName": "Alice", "familyName": "Martin"},
         "emailAddresses": [{"value": "alice@example.com"}]},
    )
    assert result["resourceName"] == "people/c_new"


# ── Tests: update_contact ────────────────────────────────────────────────────

@pytest.mark.anyio
async def test_update_contact():
    async def handler(request: httpx.Request) -> httpx.Response:
        assert "PATCH" == request.method
        assert "/v1/people/c123" in request.url.path
        assert request.url.params["updatePersonFields"] == "names,emailAddresses"
        body = json.loads(request.content)
        assert body["names"] == {"givenName": "Bob"}
        return _json_response({"resourceName": "people/c123", "names": [{"givenName": "Bob"}]})

    client = await _build_client(handler)
    result = await client.update_contact(
        "tok", "people/c123", {"names": {"givenName": "Bob"}},
        update_person_fields="names,emailAddresses",
    )
    assert result["names"][0]["givenName"] == "Bob"


# ── Tests: delete_contact ────────────────────────────────────────────────────

@pytest.mark.anyio
async def test_delete_contact():
    deleted = False

    async def handler(request: httpx.Request) -> httpx.Response:
        nonlocal deleted
        assert "DELETE" == request.method
        assert "/v1/people/c123:deleteContact" in request.url.path
        deleted = True
        return _empty_response(204)

    client = await _build_client(handler)
    await client.delete_contact("tok", "people/c123")
    assert deleted


# ── Tests: search_contacts ───────────────────────────────────────────────────

@pytest.mark.anyio
async def test_search_contacts():
    async def handler(request: httpx.Request) -> httpx.Response:
        assert "/v1/people:searchContacts" in request.url.path
        assert request.url.params["query"] == "Alice"
        return _json_response({
            "results": [{"person": {"resourceName": "people/c1", "names": [{"displayName": "Alice"}]}}]
        })

    client = await _build_client(handler)
    results = await client.search_contacts("tok", "Alice")
    assert isinstance(results, list)
    assert results[0]["person"]["names"][0]["displayName"] == "Alice"


@pytest.mark.anyio
async def test_search_contacts_no_results():
    async def handler(request: httpx.Request) -> httpx.Response:
        return _json_response({})

    client = await _build_client(handler)
    results = await client.search_contacts("tok", "nobody")
    assert results == []


# ── Tests: list_contact_groups ───────────────────────────────────────────────

@pytest.mark.anyio
async def test_list_contact_groups():
    async def handler(request: httpx.Request) -> httpx.Response:
        assert "/v1/contactGroups" in request.url.path
        return _json_response({
            "contactGroups": [{"resourceName": "contactGroups/grp1", "name": "Clients"}],
            "totalItems": 1,
        })

    client = await _build_client(handler)
    result = await client.list_contact_groups("tok")
    assert result["contactGroups"][0]["name"] == "Clients"


# ── Tests: get_contact_group ─────────────────────────────────────────────────

@pytest.mark.anyio
async def test_get_contact_group():
    async def handler(request: httpx.Request) -> httpx.Response:
        assert "/v1/contactGroups/grp1" in request.url.path
        return _json_response({"resourceName": "contactGroups/grp1", "name": "Clients", "memberCount": 5})

    client = await _build_client(handler)
    result = await client.get_contact_group("tok", "contactGroups/grp1")
    assert result["memberCount"] == 5


# ── Tests: create_contact_group ──────────────────────────────────────────────

@pytest.mark.anyio
async def test_create_contact_group():
    async def handler(request: httpx.Request) -> httpx.Response:
        assert "POST" == request.method
        assert "/v1/contactGroups" in request.url.path
        body = json.loads(request.content)
        assert body["contactGroup"]["name"] == "VIP"
        return _json_response({"resourceName": "contactGroups/grp_vip", "name": "VIP"})

    client = await _build_client(handler)
    result = await client.create_contact_group("tok", "VIP")
    assert result["name"] == "VIP"


# ── Tests: delete_contact_group ──────────────────────────────────────────────

@pytest.mark.anyio
async def test_delete_contact_group():
    deleted = False

    async def handler(request: httpx.Request) -> httpx.Response:
        nonlocal deleted
        assert "DELETE" == request.method
        assert "/v1/contactGroups/grp1" in request.url.path
        assert request.url.params["deleteContacts"] == "true"
        deleted = True
        return _empty_response(204)

    client = await _build_client(handler)
    await client.delete_contact_group("tok", "contactGroups/grp1", delete_contacts=True)
    assert deleted


# ── Tests: add/remove members ────────────────────────────────────────────────

@pytest.mark.anyio
async def test_add_to_contact_group():
    async def handler(request: httpx.Request) -> httpx.Response:
        assert "POST" == request.method
        assert "/v1/contactGroups/grp1/members:modify" in request.url.path
        body = json.loads(request.content)
        assert body["resourceNamesToAdd"] == ["people/c1", "people/c2"]
        assert body["resourceNamesToRemove"] == []
        return _json_response({"notFoundResourceNames": []})

    client = await _build_client(handler)
    result = await client.add_to_contact_group(
        "tok", "contactGroups/grp1", ["people/c1", "people/c2"]
    )
    assert result["notFoundResourceNames"] == []


@pytest.mark.anyio
async def test_remove_from_contact_group():
    async def handler(request: httpx.Request) -> httpx.Response:
        assert "POST" == request.method
        assert "/members:modify" in request.url.path
        body = json.loads(request.content)
        assert body["resourceNamesToRemove"] == ["people/c1"]
        assert body["resourceNamesToAdd"] == []
        return _json_response({"notFoundResourceNames": ["people/c2"]})

    client = await _build_client(handler)
    result = await client.remove_from_contact_group("tok", "contactGroups/grp1", ["people/c1"])
    assert result["notFoundResourceNames"] == ["people/c2"]


# ── Tests: error handling ────────────────────────────────────────────────────

@pytest.mark.anyio
async def test_contacts_error_permission_denied():
    async def handler(request: httpx.Request) -> httpx.Response:
        return _json_response(
            {"error": {"code": 403, "message": "Scope not granted"}},
            status_code=403,
        )

    client = await _build_client(handler)
    with pytest.raises(GoogleAPIError) as exc_info:
        await client.list_contacts("tok")
    assert exc_info.value.status_code == 403


@pytest.mark.anyio
async def test_contacts_raw_content_error():
    async def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, content=b"Internal Server Error")

    client = await _build_client(handler)
    with pytest.raises(GoogleAPIError) as exc_info:
        await client.list_contacts("tok")
    assert exc_info.value.status_code == 500