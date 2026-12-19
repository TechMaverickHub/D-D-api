from tests.helpers import make_character, maps_by_key, player_token, setup_party, start_game


async def test_hp_endpoints_dm_only_with_bounds(client, publisher):
    dm, (alice, bob), room_id = await setup_party(client)
    char = await make_character(client, alice, room_id)
    cid, max_hp = char["id"], char["max_hp"]
    for path, body in (
        ("damage", {"amount": 3}),
        ("heal", {"amount": 3}),
        ("hp", {"current_hp": 1}),
    ):
        method = client.patch if path == "hp" else client.post
        r = await method(f"/characters/{cid}/{path}", headers=alice.h, json=body)
        assert r.status_code == 403, path  # not even the owner may set their own HP
    r = await client.post(f"/characters/{cid}/damage", headers=dm.h, json={"amount": 5})
    assert r.json()["current_hp"] == max_hp - 5
    r = await client.post(f"/characters/{cid}/heal", headers=dm.h, json={"amount": 100})
    assert r.json()["current_hp"] == max_hp  # healing stops at the maximum
    r = await client.post(f"/characters/{cid}/damage", headers=dm.h, json={"amount": 999})
    assert r.json()["current_hp"] == 0  # damage stops at zero
    r = await client.post(f"/characters/{cid}/damage", headers=dm.h, json={"amount": 0})
    assert r.status_code == 422
    r = await client.patch(f"/characters/{cid}/hp", headers=dm.h, json={"current_hp": max_hp + 1})
    assert r.status_code == 422
    r = await client.patch(
        f"/characters/{cid}/hp", headers=dm.h, json={"max_hp": 30, "current_hp": 25}
    )
    assert (r.json()["max_hp"], r.json()["current_hp"]) == (30, 25)
    assert (await client.patch(f"/characters/{cid}/hp", headers=dm.h, json={})).status_code == 422
    last = publisher.of_type("character.hp_changed")[-1].payload
    assert last["after"] == 25 and last["reason"] == "dm_adjust"


async def test_hp_of_another_room_is_404(client):
    dm, (alice, _), room_id = await setup_party(client)
    cid = (await make_character(client, alice, room_id))["id"]
    other_dm, _, _ = await setup_party(client)
    assert (
        await client.post(f"/characters/{cid}/damage", headers=other_dm.h, json={"amount": 1})
    ).status_code == 404


async def test_pause_blocks_players_and_resume_restores(client, publisher):
    dm, (alice, _), room_id, chars = await start_game(client)
    tid = (await maps_by_key(client, dm, room_id))["thornwick"]["id"]
    mine = await player_token(client, alice, tid, chars[0]["id"])
    move = {"grid_x": 4, "grid_y": 9}
    assert (await client.post(f"/rooms/{room_id}/pause", headers=alice.h)).status_code == 403
    r = await client.post(f"/rooms/{room_id}/pause", headers=dm.h)
    assert r.json()["status"] == "paused" and publisher.of_type("room.paused")
    assert (await client.post(f"/rooms/{room_id}/pause", headers=dm.h)).status_code == 409
    r = await client.patch(f"/map-tokens/{mine['id']}/position", headers=alice.h, json=move)
    assert r.status_code == 409 and "paused" in r.json()["error"]["message"]
    assert (
        await client.patch(f"/map-tokens/{mine['id']}/position", headers=dm.h, json=move)
    ).status_code == 200  # the DM can still run the table
    assert (
        await client.post(
            f"/rooms/{room_id}/dice/roll", headers=alice.h, json={"expression": "1d20"}
        )
    ).status_code == 201
    assert (await client.post(f"/rooms/{room_id}/resume", headers=alice.h)).status_code == 403
    assert (await client.post(f"/rooms/{room_id}/resume", headers=dm.h)).json()[
        "status"
    ] == "active"
    assert (await client.post(f"/rooms/{room_id}/resume", headers=dm.h)).status_code == 409
    campaign = (await client.get(f"/rooms/{room_id}/campaign", headers=dm.h)).json()
    assert campaign["campaign_state"] == "active"


async def test_end_session_completes_everything(client, rng):
    dm, (alice, _), room_id, chars = await start_game(client)
    maps = await maps_by_key(client, dm, room_id)
    await client.post(f"/maps/{maps['whispering_path']['id']}/activate", headers=dm.h)
    combat = (await client.post(f"/rooms/{room_id}/combat/start", headers=dm.h)).json()
    assert (await client.post(f"/rooms/{room_id}/end-session", headers=alice.h)).status_code == 403
    r = await client.post(f"/rooms/{room_id}/end-session", headers=dm.h)
    assert r.json()["status"] == "completed"
    campaign = (await client.get(f"/rooms/{room_id}/campaign", headers=dm.h)).json()
    assert campaign["campaign_state"] == "completed"
    assert (
        await client.post(f"/combat/{combat['id']}/actions/end-turn", headers=dm.h)
    ).status_code == 409
    assert (
        await client.post(
            f"/rooms/{room_id}/dice/roll", headers=alice.h, json={"expression": "1d20"}
        )
    ).status_code == 409
    assert (await client.post(f"/rooms/{room_id}/end-session", headers=dm.h)).status_code == 409


async def test_lobby_cannot_be_paused_or_ended(client):
    dm, _, room_id = await setup_party(client)
    assert (await client.post(f"/rooms/{room_id}/pause", headers=dm.h)).status_code == 409
    assert (await client.post(f"/rooms/{room_id}/end-session", headers=dm.h)).status_code == 409
