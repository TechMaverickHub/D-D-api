from app.rules.map_rules import rect_cells
from tests.helpers import (
    join,
    make_character,
    make_room,
    maps_by_key,
    player_token,
    start_game,
)


async def test_start_adventure_rules(client):
    dm, code, room_id = await make_room(client)
    alice = await join(client, code)
    assert (
        await client.post(f"/rooms/{room_id}/start-adventure", headers=alice.h)
    ).status_code == 403
    r = await client.post(f"/rooms/{room_id}/start-adventure", headers=dm.h)
    assert r.status_code == 409 and "character" in r.json()["error"]["message"]
    await make_character(client, alice, room_id)
    r = await client.post(f"/rooms/{room_id}/start-adventure", headers=dm.h)
    assert r.status_code == 201
    assert r.json()["adventure_id"] == "whispering_woods"
    assert r.json()["story_state"]["scene"] == "thornwick"
    assert (await client.get(f"/rooms/{room_id}", headers=dm.h)).json()["status"] == "active"
    assert (await client.post(f"/rooms/{room_id}/start-adventure", headers=dm.h)).status_code == 409


async def test_campaign_before_start_is_404(client):
    dm, _, room_id = await make_room(client)
    assert (await client.get(f"/rooms/{room_id}/campaign", headers=dm.h)).status_code == 404


async def test_maps_are_gated_by_discovery(client):
    dm, (alice, _), room_id, _ = await start_game(client)
    maps = await maps_by_key(client, dm, room_id)
    assert list(maps) == [
        "thornwick",
        "whispering_path",
        "sunken_ruins",
        "heart_chamber",
        "thornwick_dawn",
    ]
    campaign = (await client.get(f"/rooms/{room_id}/campaign", headers=alice.h)).json()
    seen = (await client.get(f"/campaigns/{campaign['id']}/maps", headers=alice.h)).json()
    assert [m["key"] for m in seen] == ["thornwick"]
    boss = maps["heart_chamber"]["id"]
    assert (await client.get(f"/maps/{boss}", headers=alice.h)).status_code == 404
    assert (await client.get(f"/maps/{boss}", headers=dm.h)).status_code == 200


async def test_players_get_a_token_per_character_on_start(client):
    dm, (alice, bob), room_id, chars = await start_game(client)
    maps = await maps_by_key(client, dm, room_id)
    view = (await client.get(f"/maps/{maps['thornwick']['id']}", headers=bob.h)).json()
    owners = {t["character_id"] for t in view["tokens"] if t["token_type"] == "player"}
    assert owners == {c["id"] for c in chars}
    assert {(t["grid_x"], t["grid_y"]) for t in view["tokens"]}  # positions set


async def test_activate_map_dm_only_and_discovers(client, publisher):
    dm, (alice, _), room_id, _ = await start_game(client)
    maps = await maps_by_key(client, dm, room_id)
    path = maps["whispering_path"]["id"]
    assert (
        await client.post(f"/maps/{path}/activate", headers=alice.h)
    ).status_code == 404  # not discovered
    publisher.events.clear()
    r = await client.post(f"/maps/{path}/activate", headers=dm.h)
    assert r.status_code == 200 and r.json()["is_active"]
    assert {"map.changed", "campaign.updated"} <= {e.event_type for e in publisher.events}
    campaign = (await client.get(f"/rooms/{room_id}/campaign", headers=alice.h)).json()
    assert (
        campaign["current_map_id"] == path and campaign["story_state"]["scene"] == "whispering_path"
    )
    assert (await client.get(f"/maps/{path}", headers=alice.h)).status_code == 200


async def test_player_view_hides_enemy_stats_and_hidden_tokens(client):
    dm, (alice, _), room_id, _ = await start_game(client)
    maps = await maps_by_key(client, dm, room_id)
    path = maps["whispering_path"]["id"]
    await client.post(f"/maps/{path}/activate", headers=dm.h)
    dm_view = (await client.get(f"/maps/{path}", headers=dm.h)).json()
    enemy = next(t for t in dm_view["tokens"] if t["token_type"] == "enemy")
    assert enemy["metadata"]["hp"] == enemy["metadata"]["max_hp"]
    hide = await client.patch(
        f"/map-tokens/{enemy['id']}/visibility", headers=dm.h, json={"visible_to_players": False}
    )
    assert hide.status_code == 200
    view = (await client.get(f"/maps/{path}", headers=alice.h)).json()
    assert enemy["id"] not in {t["id"] for t in view["tokens"]}
    await client.patch(
        f"/map-tokens/{enemy['id']}/visibility", headers=dm.h, json={"visible_to_players": True}
    )
    view = (await client.get(f"/maps/{path}", headers=alice.h)).json()
    seen = next(t for t in view["tokens"] if t["id"] == enemy["id"])
    assert seen["metadata"] == {"status": "healthy"}
    assert (
        await client.patch(
            f"/map-tokens/{enemy['id']}/visibility",
            headers=alice.h,
            json={"visible_to_players": False},
        )
    ).status_code == 403


async def test_fog_reveal_and_hide(client, publisher):
    dm, (alice, _), room_id, _ = await start_game(client)
    thornwick = (await maps_by_key(client, dm, room_id))["thornwick"]["id"]
    before = (await client.get(f"/maps/{thornwick}", headers=alice.h)).json()["revealed"]
    assert [20, 5] not in before
    body = {"rect": {"x": 18, "y": 4, "width": 3, "height": 3}}
    assert (
        await client.post(f"/maps/{thornwick}/reveal", headers=alice.h, json=body)
    ).status_code == 403
    r = await client.post(f"/maps/{thornwick}/reveal", headers=dm.h, json=body)
    assert r.status_code == 200 and [20, 5] in r.json()["revealed"]
    assert publisher.of_type("map.revealed")[-1].payload["hidden"] is False
    r = await client.post(
        f"/maps/{thornwick}/reveal", headers=dm.h, json={"cells": [[20, 5]], "hide": True}
    )
    assert [20, 5] not in r.json()["revealed"] and [19, 5] in r.json()["revealed"]


async def test_reveal_validation(client):
    dm, _, room_id, _ = await start_game(client)
    tid = (await maps_by_key(client, dm, room_id))["thornwick"]["id"]
    url = f"/maps/{tid}/reveal"
    assert (await client.post(url, headers=dm.h, json={})).status_code == 422
    both = {"cells": [[1, 1]], "rect": {"x": 0, "y": 0, "width": 1, "height": 1}}
    assert (await client.post(url, headers=dm.h, json=both)).status_code == 422
    assert (await client.post(url, headers=dm.h, json={"cells": [[99, 99]]})).status_code == 422


async def test_player_moves_own_token_in_exploration(client, publisher):
    dm, (alice, bob), room_id, chars = await start_game(client)
    tid = (await maps_by_key(client, dm, room_id))["thornwick"]["id"]
    mine = await player_token(client, alice, tid, chars[0]["id"])
    theirs = await player_token(client, alice, tid, chars[1]["id"])
    url = lambda t: f"/map-tokens/{t['id']}/position"  # noqa: E731
    publisher.events.clear()
    r = await client.patch(url(mine), headers=alice.h, json={"grid_x": 5, "grid_y": 10})
    assert r.status_code == 200 and (r.json()["grid_x"], r.json()["grid_y"]) == (5, 10)
    ev = publisher.of_type("token.moved")[0]
    assert ev.audience == "room" and ev.payload["to"] == [5, 10]
    r = await client.patch(url(theirs), headers=alice.h, json={"grid_x": 5, "grid_y": 11})
    assert r.status_code == 403
    far = await client.patch(url(mine), headers=alice.h, json={"grid_x": 12, "grid_y": 10})
    assert far.status_code == 422  # inside the map but still in the fog
    occupied = await client.patch(url(mine), headers=alice.h, json={"grid_x": 6, "grid_y": 8})
    assert occupied.status_code == 409  # Elder Maren stands there


async def test_player_cannot_move_into_fog_or_outside_map_or_too_far(client):
    dm, (alice, _), room_id, chars = await start_game(client)
    tid = (await maps_by_key(client, dm, room_id))["thornwick"]["id"]
    mine = await player_token(client, alice, tid, chars[0]["id"])
    url = f"/map-tokens/{mine['id']}/position"
    assert (
        await client.patch(url, headers=alice.h, json={"grid_x": 12, "grid_y": 8})
    ).status_code == 422
    assert (
        await client.patch(url, headers=alice.h, json={"grid_x": 50, "grid_y": 8})
    ).status_code == 422
    await client.post(
        f"/maps/{tid}/reveal",
        headers=dm.h,
        json={"rect": {"x": 0, "y": 0, "width": 24, "height": 16}},
    )
    assert (
        await client.patch(url, headers=alice.h, json={"grid_x": 20, "grid_y": 8})
    ).status_code == 422
    assert (
        await client.patch(url, headers=alice.h, json={"grid_x": 10, "grid_y": 8})
    ).status_code == 200


async def test_dm_moves_any_token_and_hidden_moves_stay_private(client, publisher):
    dm, (alice, _), room_id, chars = await start_game(client)
    path = (await maps_by_key(client, dm, room_id))["whispering_path"]["id"]
    await client.post(f"/maps/{path}/activate", headers=dm.h)
    view = (await client.get(f"/maps/{path}", headers=dm.h)).json()
    enemy = next(t for t in view["tokens"] if t["token_type"] == "enemy")
    await client.patch(
        f"/map-tokens/{enemy['id']}/visibility", headers=dm.h, json={"visible_to_players": False}
    )
    publisher.events.clear()
    r = await client.patch(
        f"/map-tokens/{enemy['id']}/position", headers=dm.h, json={"grid_x": 9, "grid_y": 9}
    )
    assert r.status_code == 200
    ev = publisher.of_type("token.moved")[0]
    assert ev.audience == "dm" and ev.topics() == [f"room:{room_id}:dm"]
    assert (
        await client.patch(
            f"/map-tokens/{enemy['id']}/position", headers=alice.h, json={"grid_x": 1, "grid_y": 1}
        )
    ).status_code == 404


async def test_players_cannot_move_on_tactical_map(client):
    dm, (alice, _), room_id, chars = await start_game(client)
    maps = await maps_by_key(client, dm, room_id)
    tid = maps["thornwick"]["id"]
    mine = await player_token(client, alice, tid, chars[0]["id"])
    path = maps["whispering_path"]["id"]
    await client.post(f"/maps/{path}/activate", headers=dm.h)
    mine = await player_token(client, alice, path, chars[0]["id"])
    r = await client.patch(
        f"/map-tokens/{mine['id']}/position", headers=alice.h, json={"grid_x": 2, "grid_y": 3}
    )
    assert r.status_code == 409


async def test_dm_adds_tokens(client):
    dm, (alice, _), room_id, _ = await start_game(client)
    tid = (await maps_by_key(client, dm, room_id))["thornwick"]["id"]
    url = f"/maps/{tid}/tokens"
    enemy = {
        "token_type": "enemy",
        "name": "Wolf",
        "grid_x": 3,
        "grid_y": 3,
        "stats": {"max_hp": 9, "armor": 12, "attack_bonus": 3, "damage": "1d6+1"},
    }
    assert (await client.post(url, headers=alice.h, json=enemy)).status_code == 403
    r = await client.post(url, headers=dm.h, json=enemy)
    assert r.status_code == 201 and r.json()["metadata"]["hp"] == 9
    no_stats = {k: v for k, v in enemy.items() if k != "stats"}
    assert (await client.post(url, headers=dm.h, json=no_stats)).status_code == 422
    bad_dmg = {**enemy, "stats": {**enemy["stats"], "damage": "oops"}}
    assert (await client.post(url, headers=dm.h, json=bad_dmg)).status_code == 422
    off = {**enemy, "grid_x": 99}
    assert (await client.post(url, headers=dm.h, json=off)).status_code == 422
    npc = {"token_type": "npc", "name": "Bard", "grid_x": 4, "grid_y": 4}
    assert (await client.post(url, headers=dm.h, json=npc)).status_code == 201


async def test_late_character_gets_token_on_current_map(client):
    dm, guests, room_id, _ = await start_game(client)
    code = (await client.get(f"/rooms/{room_id}", headers=dm.h)).json()["room_code"]
    carol = await join(client, code, "Carol")
    char = await make_character(
        client, carol, room_id, name="Carol's hero", character_class="rogue"
    )
    tid = (await maps_by_key(client, dm, room_id))["thornwick"]["id"]
    assert (await player_token(client, carol, tid, char["id"]))["token_type"] == "player"


async def test_campaign_survives_backend_restart(client, app, engine, publisher):
    from httpx import ASGITransport, AsyncClient

    from app.db.session import make_session_factory
    from app.main import create_app
    from tests.conftest import make_settings

    dm, (alice, _), room_id, _ = await start_game(client)
    path = (await maps_by_key(client, dm, room_id))["whispering_path"]["id"]
    await client.post(f"/maps/{path}/activate", headers=dm.h)
    restarted = create_app(
        make_settings(), session_factory=make_session_factory(engine), publisher=publisher
    )
    async with AsyncClient(
        transport=ASGITransport(app=restarted), base_url="http://test/api/v1"
    ) as c2:
        r = await c2.post(f"/rooms/{room_id}/reconnect", headers=alice.h)
    snap = r.json()["snapshot"]
    assert snap["campaign"]["story_state"]["scene"] == "whispering_path"
    assert snap["current_map"]["id"] == path and len(snap["characters"]) == 2


def test_rect_cells():
    assert len(rect_cells(1, 1, 3, 2)) == 6
