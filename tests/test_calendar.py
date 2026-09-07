"""
Tests du CalendarMixin — mock complet de l'API Google Calendar v3.

Couvre calendarList, calendars, events (list/get/create/update/delete/move/quickAdd)
et freebusy.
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


# ── Tests: list_calendar_list ────────────────────────────────────────────────

@pytest.mark.anyio
async def test_list_calendar_list():
    async def handler(request: httpx.Request) -> httpx.Response:
        assert "/users/me/calendarList" in request.url.path
        return _json_response({
            "items": [
                {"id": "primary", "summary": "Personnel"},
                {"id": "other@group.calendar.google.com", "summary": "Pro"},
            ]
        })

    client = await _build_client(handler)
    cals = await client.list_calendar_list("tok")
    assert len(cals) == 2
    assert cals[0]["summary"] == "Personnel"


@pytest.mark.anyio
async def test_list_calendar_list_with_access_role():
    async def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.params["minAccessRole"] == "writer"
        return _json_response({"items": []})

    client = await _build_client(handler)
    await client.list_calendar_list("tok", min_access_role="writer")


# ── Tests: get_calendar_list_entry ───────────────────────────────────────────

@pytest.mark.anyio
async def test_get_calendar_list_entry():
    async def handler(request: httpx.Request) -> httpx.Response:
        assert "/users/me/calendarList/primary" in request.url.path
        return _json_response({"id": "primary", "summary": "Personnel", "accessRole": "owner"})

    client = await _build_client(handler)
    result = await client.get_calendar_list_entry("tok", "primary")
    assert result["accessRole"] == "owner"


# ── Tests: subscribe/unsubscribe calendar ─────────────────────────────────────

@pytest.mark.anyio
async def test_subscribe_calendar():
    async def handler(request: httpx.Request) -> httpx.Response:
        assert "POST" == request.method
        body = json.loads(request.content)
        assert body["id"] == "shared@group.calendar.google.com"
        return _json_response({"id": "shared@group.calendar.google.com"})

    client = await _build_client(handler)
    result = await client.subscribe_calendar("tok", "shared@group.calendar.google.com")
    assert result["id"] == "shared@group.calendar.google.com"


@pytest.mark.anyio
async def test_unsubscribe_calendar():
    deleted = False

    async def handler(request: httpx.Request) -> httpx.Response:
        nonlocal deleted
        assert "DELETE" == request.method
        assert "/users/me/calendarList/cal_to_remove" in request.url.path
        deleted = True
        return _empty_response(204)

    client = await _build_client(handler)
    await client.unsubscribe_calendar("tok", "cal_to_remove")
    assert deleted


# ── Tests: create_calendar ───────────────────────────────────────────────────

@pytest.mark.anyio
async def test_create_calendar():
    async def handler(request: httpx.Request) -> httpx.Response:
        assert "POST" == request.method
        body = json.loads(request.content)
        assert body["summary"] == "Réunions Pro"
        return _json_response({"id": "new_cal_id", "summary": "Réunions Pro"})

    client = await _build_client(handler)
    result = await client.create_calendar("tok", "Réunions Pro")
    assert result["id"] == "new_cal_id"


@pytest.mark.anyio
async def test_create_calendar_with_timezone():
    async def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        assert body["timeZone"] == "Europe/Paris"
        return _json_response({"id": "cal_tz"})

    client = await _build_client(handler)
    await client.create_calendar("tok", "Agenda TZ", time_zone="Europe/Paris")


# ── Tests: get_calendar ──────────────────────────────────────────────────────

@pytest.mark.anyio
async def test_get_calendar_primary():
    async def handler(request: httpx.Request) -> httpx.Response:
        assert "/calendars/primary" in request.url.path
        return _json_response({"id": "primary", "summary": "Personnel"})

    client = await _build_client(handler)
    result = await client.get_calendar("tok")
    assert result["summary"] == "Personnel"


@pytest.mark.anyio
async def test_get_calendar_by_id():
    async def handler(request: httpx.Request) -> httpx.Response:
        assert "/calendars/cal_xyz" in request.url.path
        return _json_response({"id": "cal_xyz"})

    client = await _build_client(handler)
    await client.get_calendar("tok", "cal_xyz")


# ── Tests: update_calendar ───────────────────────────────────────────────────

@pytest.mark.anyio
async def test_update_calendar():
    async def handler(request: httpx.Request) -> httpx.Response:
        assert "PATCH" == request.method
        body = json.loads(request.content)
        assert body["summary"] == "Renommé"
        return _json_response({"id": "cal_1", "summary": "Renommé"})

    client = await _build_client(handler)
    result = await client.update_calendar("tok", "cal_1", {"summary": "Renommé"})
    assert result["summary"] == "Renommé"


# ── Tests: delete_calendar ───────────────────────────────────────────────────

@pytest.mark.anyio
async def test_delete_calendar():
    deleted = False

    async def handler(request: httpx.Request) -> httpx.Response:
        nonlocal deleted
        assert "DELETE" == request.method
        assert "/calendars/cal_to_delete" in request.url.path
        deleted = True
        return _empty_response(204)

    client = await _build_client(handler)
    await client.delete_calendar("tok", "cal_to_delete")
    assert deleted


# ── Tests: clear_calendar ────────────────────────────────────────────────────

@pytest.mark.anyio
async def test_clear_calendar():
    cleared = False

    async def handler(request: httpx.Request) -> httpx.Response:
        nonlocal cleared
        assert "POST" == request.method
        assert "/calendars/primary/clear" in request.url.path
        cleared = True
        return _empty_response(204)

    client = await _build_client(handler)
    await client.clear_calendar("tok")
    assert cleared


# ── Tests: list_events ───────────────────────────────────────────────────────

@pytest.mark.anyio
async def test_list_events_basic():
    async def handler(request: httpx.Request) -> httpx.Response:
        assert "/events" in request.url.path
        params = dict(request.url.params)
        assert params["singleEvents"] == "true"
        assert params["maxResults"] == "50"
        return _json_response({
            "items": [{"id": "ev1", "summary": "Réunion"}],
        })

    client = await _build_client(handler)
    events = await client.list_events("tok")
    assert events[0]["summary"] == "Réunion"


@pytest.mark.anyio
async def test_list_events_with_time_range():
    async def handler(request: httpx.Request) -> httpx.Response:
        params = dict(request.url.params)
        assert params["timeMin"] == "2026-01-01T00:00:00Z"
        assert params["timeMax"] == "2026-01-31T23:59:59Z"
        return _json_response({"items": []})

    client = await _build_client(handler)
    await client.list_events(
        "tok", time_min="2026-01-01T00:00:00Z", time_max="2026-01-31T23:59:59Z",
    )


@pytest.mark.anyio
async def test_list_events_query_and_pagination():
    async def handler(request: httpx.Request) -> httpx.Response:
        params = dict(request.url.params)
        assert params["q"] == "déjeuner"
        assert params["pageToken"] == "ev_page2"
        return _json_response({"items": []})

    client = await _build_client(handler)
    await client.list_events("tok", query="déjeuner", page_token="ev_page2")


# ── Tests: get_event ─────────────────────────────────────────────────────────

@pytest.mark.anyio
async def test_get_event():
    async def handler(request: httpx.Request) -> httpx.Response:
        assert "/events/event_abc" in request.url.path
        return _json_response({"id": "event_abc", "summary": "Réunion", "status": "confirmed"})

    client = await _build_client(handler)
    result = await client.get_event("tok", "event_abc")
    assert result["status"] == "confirmed"


@pytest.mark.anyio
async def test_get_event_custom_calendar():
    async def handler(request: httpx.Request) -> httpx.Response:
        assert "/calendars/cal_pro/events/ev1" in request.url.path
        return _json_response({"id": "ev1"})

    client = await _build_client(handler)
    await client.get_event("tok", "ev1", calendar_id="cal_pro")


# ── Tests: create_event ──────────────────────────────────────────────────────

@pytest.mark.anyio
async def test_create_event():
    async def handler(request: httpx.Request) -> httpx.Response:
        assert "POST" == request.method
        assert "/events" in request.url.path
        body = json.loads(request.content)
        assert body["summary"] == "Réunion"
        return _json_response({"id": "new_event", "status": "confirmed"})

    client = await _build_client(handler)
    result = await client.create_event(
        "tok",
        {"summary": "Réunion", "start": {"dateTime": "2026-01-10T10:00:00Z"}, "end": {"dateTime": "2026-01-10T11:00:00Z"}},
    )
    assert result["id"] == "new_event"


@pytest.mark.anyio
async def test_create_event_with_send_updates():
    async def handler(request: httpx.Request) -> httpx.Response:
        params = dict(request.url.params)
        assert params["sendUpdates"] == "all"
        return _json_response({"id": "ev_notified"})

    client = await _build_client(handler)
    await client.create_event(
        "tok", {"summary": "Test"}, send_updates="all",
    )


# ── Tests: update_event ──────────────────────────────────────────────────────

@pytest.mark.anyio
async def test_update_event():
    async def handler(request: httpx.Request) -> httpx.Response:
        assert "PATCH" == request.method
        assert "/events/ev_abc" in request.url.path
        body = json.loads(request.content)
        assert body["summary"] == "Renommé"
        return _json_response({"id": "ev_abc", "summary": "Renommé"})

    client = await _build_client(handler)
    result = await client.update_event("tok", "ev_abc", {"summary": "Renommé"})
    assert result["summary"] == "Renommé"


# ── Tests: delete_event ──────────────────────────────────────────────────────

@pytest.mark.anyio
async def test_delete_event():
    deleted = False

    async def handler(request: httpx.Request) -> httpx.Response:
        nonlocal deleted
        assert "DELETE" == request.method
        assert "/events/ev_to_delete" in request.url.path
        deleted = True
        return _empty_response(204)

    client = await _build_client(handler)
    await client.delete_event("tok", "ev_to_delete")
    assert deleted


# ── Tests: move_event ────────────────────────────────────────────────────────

@pytest.mark.anyio
async def test_move_event():
    async def handler(request: httpx.Request) -> httpx.Response:
        assert "POST" == request.method
        assert "/events/ev_abc/move" in request.url.path
        params = dict(request.url.params)
        assert params["destination"] == "cal_destination"
        return _json_response({"id": "ev_abc", "calendarId": "cal_destination"})

    client = await _build_client(handler)
    result = await client.move_event("tok", "ev_abc", "cal_destination")
    assert result["calendarId"] == "cal_destination"


# ── Tests: quick_add_event ───────────────────────────────────────────────────

@pytest.mark.anyio
async def test_quick_add_event():
    async def handler(request: httpx.Request) -> httpx.Response:
        assert "/events/quickAdd" in request.url.path
        params = dict(request.url.params)
        assert "Déjeuner" in params["text"]
        return _json_response({"id": "quick_ev", "summary": "Déjeuner vendredi"})

    client = await _build_client(handler)
    result = await client.quick_add_event("tok", "Déjeuner avec Alice vendredi")
    assert result["summary"] == "Déjeuner vendredi"


# ── Tests: query_freebusy ────────────────────────────────────────────────────

@pytest.mark.anyio
async def test_query_freebusy():
    async def handler(request: httpx.Request) -> httpx.Response:
        assert "POST" == request.method
        assert "/freeBusy" in request.url.path
        body = json.loads(request.content)
        assert body["timeMin"] == "2026-01-10T09:00:00Z"
        assert body["timeMax"] == "2026-01-10T17:00:00Z"
        assert len(body["items"]) == 2
        assert body["items"][0]["id"] == "primary"
        return _json_response({
            "calendars": {
                "primary": {"busy": [{"start": "2026-01-10T10:00:00Z", "end": "2026-01-10T11:00:00Z"}]},
                "other@group.calendar.google.com": {"busy": []},
            }
        })

    client = await _build_client(handler)
    result = await client.query_freebusy(
        "tok", "2026-01-10T09:00:00Z", "2026-01-10T17:00:00Z",
        ["primary", "other@group.calendar.google.com"],
    )
    assert len(result["calendars"]["primary"]["busy"]) == 1
    assert result["calendars"]["other@group.calendar.google.com"]["busy"] == []


# ── Tests: error handling ────────────────────────────────────────────────────

@pytest.mark.anyio
async def test_calendar_error_404():
    async def handler(request: httpx.Request) -> httpx.Response:
        return _json_response(
            {"error": {"code": 404, "message": "Not Found"}},
            status_code=404,
        )

    client = await _build_client(handler)
    with pytest.raises(GoogleAPIError) as exc_info:
        await client.get_event("tok", "nonexistent_event")
    assert exc_info.value.status_code == 404


@pytest.mark.anyio
async def test_calendar_not_initialized():
    client = GoogleServiceClient(config={"timeout": 5})
    with pytest.raises(RuntimeError, match="non initialisé"):
        await client.list_events("tok")