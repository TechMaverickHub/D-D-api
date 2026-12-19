import pytest

from tests.helpers import join, make_room


async def test_create_room_returns_code_and_credentials_only_once(client):
    dm, code, room_id = await make_room(client)
    assert len(code) == 6 and code.isalnum() and code == code.upper()
    assert dm.recovery_code
    r = await client.get(f"/rooms/{room_id}", headers=dm.h)
    assert r.status_code == 200
    body = r.text
    assert "pin" not in body.lower() and "hash" not in body.lower() and dm.token not in body


async def test_responses_never_contain_hashes(client):
    dm, code, room_id = await make_room(client)
    await join(client, code)
    r = await client.get(f"/rooms/{room_id}/participants", headers=dm.h)
    assert r.status_code == 200 and len(r.json()) == 2
    assert "hash" not in r.text


async def test_join_is_case_insensitive_and_checks_room(client):
    _, code, _ = await make_room(client)
    assert (await join(client, code.lower())).token
    r = await client.post("/rooms/join", json={"room_code": "ZZZZZZ", "display_name": "X"})
    assert r.status_code == 404 and r.json()["error"]["code"] == "NOT_FOUND"


async def test_room_full_after_four_players(client):
    _, code, _ = await make_room(client)
    for n in ("A", "B", "C", "D"):
        await join(client, code, n)
    r = await client.post("/rooms/join", json={"room_code": code, "display_name": "E"})
    assert r.status_code == 409 and "full" in r.json()["error"]["message"]


async def test_duplicate_display_name_rejected(client):
    _, code, _ = await make_room(client)
    await join(client, code, "Alice")
    r = await client.post("/rooms/join", json={"room_code": code, "display_name": "alice"})
    assert r.status_code == 409


async def test_leave_frees_slot_and_invalidates_token(client):
    dm, code, room_id = await make_room(client)
    players = [await join(client, code, n) for n in ("A", "B", "C", "D")]
    assert (await client.post(f"/rooms/{room_id}/leave", headers=players[0].h)).status_code == 204
    assert (await client.get(f"/rooms/{room_id}", headers=players[0].h)).status_code == 401
    await join(client, code, "E")


async def test_dm_cannot_leave(client):
    dm, _, room_id = await make_room(client)
    assert (await client.post(f"/rooms/{room_id}/leave", headers=dm.h)).status_code == 409


@pytest.mark.parametrize(
    "headers", [{}, {"Authorization": "Bearer nope"}, {"Authorization": "Basic abc"}]
)
async def test_protected_endpoints_need_a_valid_token(client, headers):
    _, _, room_id = await make_room(client)
    assert (await client.get(f"/rooms/{room_id}", headers=headers)).status_code == 401


async def test_members_only(client):
    _, _, room_a = await make_room(client)
    _, code_b, room_b = await make_room(client)
    outsider = await join(client, code_b, "Eve")
    r = await client.get(f"/rooms/{room_a}", headers=outsider.h)
    assert r.status_code == 403


async def test_only_dm_archives(client):
    dm, code, room_id = await make_room(client)
    p = await join(client, code)
    assert (await client.post(f"/rooms/{room_id}/archive", headers=p.h)).status_code == 403
    r = await client.post(f"/rooms/{room_id}/archive", headers=dm.h)
    assert r.json()["status"] == "archived"
    r = await client.post("/rooms/join", json={"room_code": code, "display_name": "Late"})
    assert r.status_code == 409


async def test_verify_host_rotates_dm_token(client):
    dm, _, room_id = await make_room(client, pin="s3cret")
    bad = await client.post(f"/rooms/{room_id}/verify-host", json={"pin": "wrong"})
    assert bad.status_code == 403
    ok = await client.post(f"/rooms/{room_id}/verify-host", json={"pin": "s3cret"})
    assert ok.status_code == 200 and ok.json()["participant"]["role"] == "dm"
    new = ok.json()["session_token"]
    assert new != dm.token
    assert (await client.get(f"/rooms/{room_id}", headers=dm.h)).status_code == 401
    assert (
        await client.get(f"/rooms/{room_id}", headers={"Authorization": f"Bearer {new}"})
    ).status_code == 200


async def test_reconnect_with_token_returns_snapshot(client):
    dm, code, room_id = await make_room(client)
    p = await join(client, code)
    r = await client.post(f"/rooms/{room_id}/reconnect", headers=p.h)
    assert r.status_code == 200
    d = r.json()
    assert d["session_token"] is None and len(d["snapshot"]["participants"]) == 2
    assert d["snapshot"]["last_sequence"] >= 1


async def test_reconnect_with_recovery_code_replaces_token(client):
    dm, code, room_id = await make_room(client)
    p = await join(client, code)
    bad = await client.post(
        f"/rooms/{room_id}/reconnect",
        json={"participant_id": p.participant_id, "recovery_code": "x" * 20},
    )
    assert bad.status_code == 403
    r = await client.post(
        f"/rooms/{room_id}/reconnect",
        json={"participant_id": p.participant_id, "recovery_code": p.recovery_code},
    )
    assert r.status_code == 200
    new = r.json()["session_token"]
    assert new and new != p.token
    assert (await client.get(f"/rooms/{room_id}", headers=p.h)).status_code == 401
    assert (
        await client.get(f"/rooms/{room_id}", headers={"Authorization": f"Bearer {new}"})
    ).status_code == 200


async def test_reconnect_without_credentials_rejected(client):
    _, _, room_id = await make_room(client)
    assert (await client.post(f"/rooms/{room_id}/reconnect")).status_code == 403


async def test_unknown_fields_and_short_pin_rejected(client):
    r = await client.post("/rooms", json={"name": "x", "pin": "12"})
    assert r.status_code == 422 and "12" not in r.text
    r = await client.post("/rooms", json={"name": "x", "pin": "1234", "admin": True})
    assert r.status_code == 422


async def test_join_publishes_event_after_commit(client, publisher):
    _, code, _ = await make_room(client)
    await join(client, code)
    assert [e.event_type for e in publisher.events] == ["participant.joined"]


async def test_publish_failure_does_not_fail_request(client, publisher):
    _, code, _ = await make_room(client)
    publisher.fail = True
    assert (await join(client, code)).token


async def test_rate_limit_on_join(app, client):
    from tests.conftest import make_settings

    app.state.settings = make_settings(rate_join_limit=1)
    _, code, _ = await make_room(client)
    await join(client, code, "A")
    r = await client.post("/rooms/join", json={"room_code": code, "display_name": "B"})
    assert r.status_code == 429 and "retry-after" in r.headers
