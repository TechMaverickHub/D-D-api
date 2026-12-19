from tests.helpers import setup_party

BODY = {
    "name": "Brienne",
    "species": "human",
    "character_class": "warrior",
    "background": "Village guard",
    "appearance": "Tall",
}


async def make_char(client, guest, room_id, **over):
    return await client.post(f"/rooms/{room_id}/characters", headers=guest.h, json={**BODY, **over})


async def test_character_stats_come_from_rules_not_client(client):
    dm, (alice, _), room_id = await setup_party(client)
    r = await make_char(client, alice, room_id)
    assert r.status_code == 201
    c = r.json()
    assert c["species"] == "Human" and c["character_class"] == "Warrior"
    assert c["stats"]["str"] == 15 and c["stats"]["con"] == 15  # 14 + human bonus
    assert c["max_hp"] == c["current_hp"] == 14  # 12 + CON modifier (+2)
    assert c["armor"] == 16 and c["level"] == 1 and c["abilities"] and c["equipment"]


async def test_client_cannot_set_numbers(client):
    _, (alice, _), room_id = await setup_party(client)
    for extra in ({"max_hp": 999}, {"stats": {"str": 20}}, {"armor": 30}, {"level": 9}):
        assert (await make_char(client, alice, room_id, **extra)).status_code == 422


async def test_invalid_species_class_and_duplicate(client):
    _, (alice, _), room_id = await setup_party(client)
    assert (await make_char(client, alice, room_id, species="orc")).status_code == 422
    assert (await make_char(client, alice, room_id, character_class="bard")).status_code == 422
    assert (await make_char(client, alice, room_id)).status_code == 201
    assert (await make_char(client, alice, room_id)).status_code == 409


async def test_dm_cannot_create_character(client):
    dm, _, room_id = await setup_party(client)
    assert (await make_char(client, dm, room_id)).status_code == 403


async def test_stat_balance_across_all_combinations(client):
    from app.rules import character_rules as cr

    totals = {
        sum(cr.generate(s, c)["stats"].values()) for s in cr.Species for c in cr.CharacterClass
    }
    assert totals == {72 + 2}  # the standard array plus +2 from any species
    for s in cr.Species:
        for c in cr.CharacterClass:
            sheet = cr.generate(s, c)
            assert sheet["max_hp"] >= 1 and max(sheet["stats"].values()) <= 17


async def test_read_and_edit_permissions(client):
    dm, (alice, bob), room_id = await setup_party(client)
    cid = (await make_char(client, alice, room_id)).json()["id"]
    assert (await client.get(f"/characters/{cid}", headers=bob.h)).status_code == 200
    assert len((await client.get(f"/rooms/{room_id}/characters", headers=bob.h)).json()) == 1
    deny = await client.patch(f"/characters/{cid}", headers=bob.h, json={"name": "Hacked"})
    assert deny.status_code == 403
    ok = await client.patch(f"/characters/{cid}", headers=alice.h, json={"name": "Brienne II"})
    assert ok.json()["name"] == "Brienne II"
    assert (
        await client.patch(f"/characters/{cid}", headers=dm.h, json={"appearance": "Scarred"})
    ).status_code == 200
    assert (
        await client.patch(f"/characters/{cid}", headers=alice.h, json={"current_hp": 99})
    ).status_code == 422


async def test_character_in_other_room_is_404(client):
    _, (alice, _), room_id = await setup_party(client)
    cid = (await make_char(client, alice, room_id)).json()["id"]
    _, (eve, _), _ = await setup_party(client)
    assert (await client.get(f"/characters/{cid}", headers=eve.h)).status_code == 404


async def test_roll_persists_and_publishes(client, publisher):
    _, (alice, _), room_id = await setup_party(client)
    r = await client.post(
        f"/rooms/{room_id}/dice/roll",
        headers=alice.h,
        json={"expression": "2d6+3", "purpose": "damage"},
    )
    assert r.status_code == 201
    body = r.json()
    assert body["result"]["total"] == sum(body["result"]["dice"]) + 3
    hist = await client.get(f"/rooms/{room_id}/dice/history", headers=alice.h)
    assert [h["id"] for h in hist.json()] == [body["id"]]
    assert publisher.of_type("dice.rolled")[0].payload["roll"]["id"] == body["id"]


async def test_roll_rejects_bad_input(client):
    _, (alice, _), room_id = await setup_party(client)
    url = f"/rooms/{room_id}/dice/roll"
    for expr in ("1d20+x", "__import__('os')", "1d7", "100d6"):
        r = await client.post(url, headers=alice.h, json={"expression": expr})
        assert r.status_code == 422, expr
    r = await client.post(url, headers=alice.h, json={"expression": "1d20", "result": 20})
    assert r.status_code == 422  # a claimed result is not accepted
    r = await client.post(url, headers=alice.h, json={"expression": "2d6", "advantage": True})
    assert r.status_code == 422


async def test_advantage_roll_records_discarded_die(client):
    _, (alice, _), room_id = await setup_party(client)
    r = await client.post(
        f"/rooms/{room_id}/dice/roll",
        headers=alice.h,
        json={"expression": "1d20+2", "purpose": "ability_check", "advantage": True},
    )
    res = r.json()["result"]
    assert res["mode"] == "advantage" and len(res["discarded"]) == 1
    assert res["dice"][0] >= res["discarded"][0]


async def test_cannot_roll_for_someone_elses_character(client):
    dm, (alice, bob), room_id = await setup_party(client)
    cid = (await make_char(client, alice, room_id)).json()["id"]
    url = f"/rooms/{room_id}/dice/roll"
    assert (
        await client.post(url, headers=bob.h, json={"expression": "1d20", "character_id": cid})
    ).status_code == 403
    assert (
        await client.post(url, headers=alice.h, json={"expression": "1d20", "character_id": cid})
    ).status_code == 201
    assert (
        await client.post(url, headers=dm.h, json={"expression": "1d20", "character_id": cid})
    ).status_code == 201


async def test_dice_requires_membership_and_rate_limit(app, client):
    from tests.conftest import make_settings

    _, (alice, _), room_id = await setup_party(client)
    _, (eve, _), _ = await setup_party(client)
    url = f"/rooms/{room_id}/dice/roll"
    assert (await client.post(url, headers=eve.h, json={"expression": "1d20"})).status_code == 403
    assert (await client.post(url, json={"expression": "1d20"})).status_code == 401
    app.state.settings = make_settings(rate_dice_limit=2)
    for _ in range(2):
        assert (
            await client.post(url, headers=alice.h, json={"expression": "1d20"})
        ).status_code == 201
    assert (await client.post(url, headers=alice.h, json={"expression": "1d20"})).status_code == 429
