import json
from uuid import uuid4

import httpx

from app.core.config import Settings
from app.realtime.events import Envelope
from app.realtime.publisher import NullPublisher, SupabasePublisher, build_publisher
from tests.conftest import make_settings
from tests.helpers import make_character, maps_by_key, setup_party, start_game


async def say(client, who, room_id, content, **extra):
    return await client.post(
        f"/rooms/{room_id}/messages", headers=who.h, json={"content": content, **extra}
    )


async def read(client, who, room_id):
    r = await client.get(f"/rooms/{room_id}/messages", headers=who.h)
    assert r.status_code == 200
    return [m["content"] for m in r.json()]


async def test_shared_chat_reaches_everyone_on_the_room_channel(client, publisher):
    dm, (alice, bob), room_id = await setup_party(client)
    publisher.events.clear()
    assert (await say(client, alice, room_id, "hello table")).status_code == 201
    for who in (dm, alice, bob):
        assert await read(client, who, room_id) == ["hello table"]
    ev = publisher.of_type("chat.message")[0]
    assert ev.topics() == [f"room:{room_id}"] and ev.payload["message"]["content"] == "hello table"


async def test_dm_only_whisper_is_not_shared(client, publisher):
    dm, (alice, bob), room_id = await setup_party(client)
    publisher.events.clear()
    assert (await say(client, alice, room_id, "psst", visibility="dm_only")).status_code == 201
    assert await read(client, dm, room_id) == ["psst"]
    assert await read(client, alice, room_id) == ["psst"]
    assert await read(client, bob, room_id) == []
    assert publisher.of_type("chat.message")[0].topics() == [f"room:{room_id}:dm"]


async def test_private_messages_reach_only_the_recipient(client, publisher):
    dm, (alice, bob), room_id = await setup_party(client)
    publisher.events.clear()
    r = await client.post(
        f"/rooms/{room_id}/messages/private",
        headers=alice.h,
        json={"recipient_id": bob.participant_id, "content": "secret plan"},
    )
    assert r.status_code == 201 and r.json()["visibility"] == "private"
    assert await read(client, alice, room_id) == ["secret plan"]
    assert await read(client, bob, room_id) == ["secret plan"]
    assert await read(client, dm, room_id) == []  # the DM does not read private player chat
    ev = publisher.of_type("chat.message")[0]
    assert ev.topics() == [f"room:{room_id}:p:{bob.participant_id}"]
    assert all(f"room:{room_id}" not in e.topics() for e in publisher.events)


async def test_private_message_validation(client):
    dm, (alice, bob), room_id = await setup_party(client)
    url = f"/rooms/{room_id}/messages/private"
    me = {"recipient_id": alice.participant_id, "content": "x"}
    assert (await client.post(url, headers=alice.h, json=me)).status_code == 422
    ghost = {"recipient_id": str(uuid4()), "content": "x"}
    assert (await client.post(url, headers=alice.h, json=ghost)).status_code == 404
    _, (eve, _), _ = await setup_party(client)
    foreign = {"recipient_id": eve.participant_id, "content": "x"}
    assert (await client.post(url, headers=alice.h, json=foreign)).status_code == 404
    to_dm = {"recipient_id": dm.participant_id, "content": "hi dm"}
    assert (await client.post(url, headers=alice.h, json=to_dm)).status_code == 201
    assert await read(client, dm, room_id) == ["hi dm"]
    r = await say(client, alice, room_id, "x", visibility="private")
    assert r.status_code == 422


async def test_narration_and_announcements_are_dm_only(client):
    dm, (alice, _), room_id = await setup_party(client)
    for kind in ("narration", "announcement", "system"):
        assert (await say(client, alice, room_id, "x", message_type=kind)).status_code == 403
    assert (await say(client, dm, room_id, "x", message_type="system")).status_code == 403
    ok = await say(client, dm, room_id, "The wind rises.", message_type="narration")
    assert ok.status_code == 201 and ok.json()["message_type"] == "narration"
    assert (
        await say(client, dm, room_id, "x", message_type="announcement", visibility="dm_only")
    ).status_code == 422
    assert (
        await say(client, dm, room_id, "notes to self", visibility="dm_only")
    ).status_code == 201


async def test_content_validation_and_membership(client):
    _, (alice, _), room_id = await setup_party(client)
    _, (eve, _), _ = await setup_party(client)
    assert (await say(client, alice, room_id, "")).status_code == 422
    assert (await say(client, alice, room_id, "x" * 2001)).status_code == 422
    assert (await say(client, eve, room_id, "hi")).status_code == 403
    assert (await client.get(f"/rooms/{room_id}/messages", headers=eve.h)).status_code == 403


async def test_message_pagination(client):
    _, (alice, _), room_id = await setup_party(client)
    for i in range(5):
        await say(client, alice, room_id, f"m{i}")
    r = await client.get(f"/rooms/{room_id}/messages", headers=alice.h, params={"limit": 2})
    assert [m["content"] for m in r.json()] == ["m3", "m4"]
    before = r.json()[0]["created_at"]
    r = await client.get(
        f"/rooms/{room_id}/messages", headers=alice.h, params={"limit": 2, "before": before}
    )
    assert [m["content"] for m in r.json()] == ["m1", "m2"]


async def test_chat_rate_limit(app, client):
    _, (alice, _), room_id = await setup_party(client)
    app.state.settings = make_settings(rate_chat_limit=2)
    codes = [(await say(client, alice, room_id, "spam")).status_code for _ in range(3)]
    assert codes == [201, 201, 429]


async def test_server_narration_and_system_messages(client, rng):
    dm, (alice, _), room_id, _ = await start_game(client)
    assert any("Thornwick" in m for m in await read(client, alice, room_id))
    maps = await maps_by_key(client, dm, room_id)
    await client.post(f"/maps/{maps['whispering_path']['id']}/activate", headers=dm.h)
    await client.post(f"/rooms/{room_id}/combat/start", headers=dm.h)
    r = await client.get(f"/rooms/{room_id}/messages", headers=alice.h)
    kinds = [m["message_type"] for m in r.json()]
    assert kinds.count("narration") == 2 and kinds[-1] == "system"


async def test_events_endpoint_recovers_durable_state(client, publisher):
    dm, (alice, bob), room_id = await setup_party(client)
    cid = (await make_character(client, alice, room_id))["id"]
    await client.post(f"/characters/{cid}/damage", headers=dm.h, json={"amount": 2})
    r = await client.get(f"/rooms/{room_id}/events", headers=bob.h)
    events = r.json()
    assert [e["event_type"] for e in events] == ["character.created", "character.hp_changed"]
    seqs = [e["sequence"] for e in events]
    assert seqs == sorted(seqs) and len(set(seqs)) == len(seqs)
    later = await client.get(f"/rooms/{room_id}/events", headers=bob.h, params={"after": seqs[0]})
    assert [e["event_type"] for e in later.json()] == ["character.hp_changed"]


async def test_published_events_match_stored_ones_for_deduplication(client, publisher):
    dm, (alice, _), room_id = await setup_party(client)
    cid = (await make_character(client, alice, room_id))["id"]
    await client.post(f"/characters/{cid}/heal", headers=dm.h, json={"amount": 1})
    await client.post(f"/characters/{cid}/damage", headers=dm.h, json={"amount": 1})
    stored = (await client.get(f"/rooms/{room_id}/events", headers=dm.h)).json()
    published = {str(e.event_id): e for e in publisher.events}
    assert len(published) == len(publisher.events)  # no duplicate event ids
    for event in stored:
        sent = published[event["event_id"]]
        assert sent.sequence == event["sequence"] and sent.event_type == event["event_type"]
    sequences = [e.sequence for e in publisher.events]
    assert sequences == sorted(sequences) and len(set(sequences)) == len(sequences)


async def test_dm_only_events_are_not_served_to_players(client, rng):
    dm, (alice, _), room_id, _ = await start_game(client)
    maps = await maps_by_key(client, dm, room_id)
    path = maps["whispering_path"]["id"]
    await client.post(f"/maps/{path}/activate", headers=dm.h)
    view = (await client.get(f"/maps/{path}", headers=dm.h)).json()
    enemy = next(t for t in view["tokens"] if t["token_type"] == "enemy")
    await client.patch(
        f"/map-tokens/{enemy['id']}/visibility", headers=dm.h, json={"visible_to_players": False}
    )
    await client.patch(
        f"/map-tokens/{enemy['id']}/position", headers=dm.h, json={"grid_x": 9, "grid_y": 9}
    )
    dm_events = (await client.get(f"/rooms/{room_id}/events", headers=dm.h)).json()
    player_events = (await client.get(f"/rooms/{room_id}/events", headers=alice.h)).json()
    hidden_move = [e for e in dm_events if e["event_type"] == "token.moved"]
    assert hidden_move and not [e for e in player_events if e["event_type"] == "token.moved"]
    assert enemy["name"] not in json.dumps(player_events)


async def test_events_require_membership_and_reject_bad_query(client):
    _, (alice, _), room_id = await setup_party(client)
    _, (eve, _), _ = await setup_party(client)
    assert (await client.get(f"/rooms/{room_id}/events", headers=eve.h)).status_code == 403
    assert (
        await client.get(f"/rooms/{room_id}/events", headers=alice.h, params={"after": -1})
    ).status_code == 422


async def test_supabase_publisher_posts_to_broadcast_endpoint():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["auth"] = request.headers["authorization"]
        seen["body"] = json.loads(request.content)
        return httpx.Response(202)

    settings = Settings(
        _env_file=None,
        app_secret_key="k" * 40,
        database_url="sqlite+aiosqlite://",
        supabase_url="https://x.supabase.co",
        supabase_service_role_key="svc-key",
    )
    client = httpx.AsyncClient(
        base_url="https://x.supabase.co",
        transport=httpx.MockTransport(handler),
        headers={"Authorization": "Bearer svc-key"},
    )
    publisher = SupabasePublisher(settings, client)
    room, pid = uuid4(), uuid4()
    from datetime import UTC, datetime

    env = Envelope(
        uuid4(), "chat.message", room, pid, 7, datetime.now(UTC), {"a": 1}, "participants", (pid,)
    )
    await publisher.publish(env)
    msg = seen["body"]["messages"][0]
    assert seen["url"].endswith("/realtime/v1/api/broadcast")
    assert msg["topic"] == f"room:{room}:p:{pid}" and msg["private"] is True
    assert msg["payload"]["sequence"] == 7 and "audience" not in msg["payload"]
    await publisher.aclose()


def test_publisher_selection():
    assert isinstance(build_publisher(make_settings()), NullPublisher)
    configured = make_settings(
        supabase_url="https://x.supabase.co", supabase_service_role_key="svc"
    )
    assert isinstance(build_publisher(configured), SupabasePublisher)
