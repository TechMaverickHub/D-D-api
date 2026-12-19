from dataclasses import dataclass

import pytest

from tests.helpers import maps_by_key, start_game


@dataclass
class Ctx:
    client: object
    dm: object
    alice: object
    bob: object
    room_id: str
    chars: list
    map_id: str
    combat_id: str
    combat: dict

    def token(self, name_or_id):
        return name_or_id


async def setup(client, rng) -> Ctx:
    dm, (alice, bob), room_id, chars = await start_game(client)
    maps = await maps_by_key(client, dm, room_id)
    path = maps["whispering_path"]["id"]
    await client.post(f"/maps/{path}/activate", headers=dm.h)
    r = await client.post(f"/rooms/{room_id}/combat/start", headers=dm.h)
    assert r.status_code == 201, r.text
    c = r.json()
    return Ctx(client, dm, alice, bob, room_id, chars, path, c["id"], c)


async def tokens(ctx):
    view = (await ctx.client.get(f"/maps/{ctx.map_id}", headers=ctx.dm.h)).json()
    return view["tokens"]


async def current(ctx, who=None):
    who = who or ctx.dm
    return (await ctx.client.get(f"/rooms/{ctx.room_id}/combat/current", headers=who.h)).json()


async def advance_to(ctx, token_id):
    for _ in range(12):
        cur = await current(ctx)
        if cur["active_token_id"] == token_id:
            return cur
        r = await ctx.client.post(f"/combat/{ctx.combat_id}/actions/end-turn", headers=ctx.dm.h)
        assert r.status_code == 200, r.text
    raise AssertionError("never reached the turn")


async def place(ctx, token_id, x, y):
    r = await ctx.client.patch(
        f"/map-tokens/{token_id}/position", headers=ctx.dm.h, json={"grid_x": x, "grid_y": y}
    )
    assert r.status_code == 200, r.text


async def act(ctx, who, action, body=None):
    return await ctx.client.post(
        f"/combat/{ctx.combat_id}/actions/{action}",
        headers=who.h,
        json=body if body is not None else None,
    )


def by_char(tks, char_id):
    return next(t for t in tks if t["character_id"] == char_id)


def enemies(tks):
    return [t for t in tks if t["token_type"] == "enemy"]


async def test_start_rolls_initiative_and_orders(client, rng, publisher):
    ctx = await setup(client, rng)
    order = ctx.combat["order"]
    assert len(order) == 5 and ctx.combat["round_number"] == 1
    scores = [(o["initiative"]) for o in order]
    assert scores == sorted(scores, reverse=True)
    assert order[0]["is_active"] and ctx.combat["active_token_id"] == order[0]["token_id"]
    hist = (await client.get(f"/rooms/{ctx.room_id}/dice/history", headers=ctx.dm.h)).json()
    assert [h["purpose"] for h in hist].count("initiative") == 5
    started = publisher.of_type("combat.started")[0].payload
    assert all(o["hp"] is None for o in started["order"] if o["kind"] == "enemy")


async def test_initiative_tie_breaks_by_modifier_then_name(client, rng):
    from app.rules.combat_rules import sort_initiative

    entries = [
        {"initiative": 12, "bonus": 1, "name": "B", "token_id": "2"},
        {"initiative": 12, "bonus": 3, "name": "Z", "token_id": "1"},
        {"initiative": 15, "bonus": 0, "name": "A", "token_id": "3"},
        {"initiative": 12, "bonus": 1, "name": "A", "token_id": "4"},
    ]
    assert [e["token_id"] for e in sort_initiative(entries)] == ["3", "1", "4", "2"]


async def test_start_rules(client, rng):
    dm, (alice, _), room_id, _ = await start_game(client)
    assert (await client.post(f"/rooms/{room_id}/combat/start", headers=alice.h)).status_code == 403
    r = await client.post(f"/rooms/{room_id}/combat/start", headers=dm.h)
    assert r.status_code == 409  # the village is an exploration map
    maps = await maps_by_key(client, dm, room_id)
    await client.post(f"/maps/{maps['whispering_path']['id']}/activate", headers=dm.h)
    assert (await client.post(f"/rooms/{room_id}/combat/start", headers=dm.h)).status_code == 201
    assert (await client.post(f"/rooms/{room_id}/combat/start", headers=dm.h)).status_code == 409
    assert (
        await client.post(f"/maps/{maps['sunken_ruins']['id']}/activate", headers=dm.h)
    ).status_code == 409


async def test_players_do_not_see_enemy_hp(client, rng):
    ctx = await setup(client, rng)
    for e in (await current(ctx, ctx.alice))["order"]:
        assert (e["hp"] is None) if e["kind"] == "enemy" else (e["hp"]["max"] > 0)
    assert any(e["hp"] for e in (await current(ctx))["order"] if e["kind"] == "enemy")


async def test_current_404_without_combat(client, rng):
    dm, _, room_id, _ = await start_game(client)
    assert (await client.get(f"/rooms/{room_id}/combat/current", headers=dm.h)).status_code == 404


async def test_turn_enforcement(client, rng):
    ctx = await setup(client, rng)
    tks = await tokens(ctx)
    alice_t = by_char(tks, ctx.chars[0]["id"])
    bob_t = by_char(tks, ctx.chars[1]["id"])
    await advance_to(ctx, alice_t["id"])
    assert (await act(ctx, ctx.bob, "end-turn")).status_code == 403
    assert (await act(ctx, ctx.bob, "defend")).status_code == 403
    assert (await act(ctx, ctx.bob, "move", {"grid_x": 3, "grid_y": 3})).status_code == 403
    assert (await act(ctx, ctx.alice, "defend")).status_code == 200
    # an enemy's turn is the DM's: a player cannot act
    foe = enemies(tks)[0]
    await advance_to(ctx, foe["id"])
    assert (await act(ctx, ctx.alice, "end-turn")).status_code == 403
    assert (await act(ctx, ctx.dm, "end-turn")).status_code == 200
    assert bob_t["id"]


async def test_hit_damage_and_defeat(client, rng, publisher):
    ctx = await setup(client, rng)
    tks = await tokens(ctx)
    alice_t, sprite = by_char(tks, ctx.chars[0]["id"]), enemies(tks)[0]
    await place(ctx, alice_t["id"], 5, 5)
    await place(ctx, sprite["id"], 6, 5)
    await advance_to(ctx, alice_t["id"])
    rng.queue = [15, 6]  # attack d20, then 1d8
    r = await act(ctx, ctx.alice, "attack", {"target_token_id": sprite["id"]})
    assert r.status_code == 200, r.text
    res = r.json()["result"]
    assert res["outcome"] == "hit" and res["natural"] == 15
    assert res["attack_total"] == 15 + 4  # STR +2, proficiency +2
    assert res["damage"] == 6 + 2 and res["target_status"] == "defeated"  # sprite has 7 HP
    after = [t for t in await tokens(ctx) if t["id"] == sprite["id"]][0]
    assert after["metadata"]["hp"] == 0 and after["metadata"]["defeated"]
    hist = (await client.get(f"/rooms/{ctx.room_id}/dice/history", headers=ctx.dm.h)).json()
    assert {"attack", "damage"} <= {h["purpose"] for h in hist}
    assert publisher.of_type("combat.action")[-1].payload["outcome"] == "hit"
    assert (
        await act(ctx, ctx.alice, "attack", {"target_token_id": sprite["id"]})
    ).status_code == 409


async def test_miss_natural_one_and_natural_twenty(client, rng):
    ctx = await setup(client, rng)
    tks = await tokens(ctx)
    alice_t, sprite = by_char(tks, ctx.chars[0]["id"]), enemies(tks)[0]
    await place(ctx, alice_t["id"], 5, 5)
    await place(ctx, sprite["id"], 6, 5)
    await advance_to(ctx, alice_t["id"])
    rng.queue = [1]
    miss = (await act(ctx, ctx.alice, "attack", {"target_token_id": sprite["id"]})).json()["result"]
    assert miss["outcome"] == "miss" and miss["damage"] == 0 and miss["damage_roll_id"] is None
    await act(ctx, ctx.alice, "end-turn")
    await advance_to(ctx, alice_t["id"])
    rng.queue = [20, 3, 3]  # crit: damage dice are doubled
    crit = (await act(ctx, ctx.alice, "attack", {"target_token_id": sprite["id"]})).json()["result"]
    assert crit["outcome"] == "crit" and crit["damage"] == 3 + 3 + 2
    roll = (await client.get(f"/rooms/{ctx.room_id}/dice/history", headers=ctx.dm.h)).json()[0]
    assert roll["dice_expression"] == "2d8+2"


async def test_attack_validation(client, rng):
    ctx = await setup(client, rng)
    tks = await tokens(ctx)
    alice_t, bob_t = by_char(tks, ctx.chars[0]["id"]), by_char(tks, ctx.chars[1]["id"])
    sprite = enemies(tks)[0]
    await place(ctx, alice_t["id"], 1, 1)
    await place(ctx, sprite["id"], 9, 9)
    await advance_to(ctx, alice_t["id"])
    body = {"target_token_id": sprite["id"]}
    assert (await act(ctx, ctx.alice, "attack", body)).status_code == 422  # out of range
    own = {"target_token_id": bob_t["id"]}
    assert (await act(ctx, ctx.alice, "attack", own)).status_code == 422  # same side
    bogus = {"target_token_id": "00000000-0000-0000-0000-000000000000"}
    assert (await act(ctx, ctx.alice, "attack", bogus)).status_code == 422
    forced = {**body, "override": {"hit": True}}
    assert (await act(ctx, ctx.alice, "attack", forced)).status_code == 403
    assert (await act(ctx, ctx.alice, "attack", {**body, "damage": 99})).status_code == 422


async def test_mage_has_range(client, rng):
    ctx = await setup(client, rng)
    tks = await tokens(ctx)
    bob_t, sprite = by_char(tks, ctx.chars[1]["id"]), enemies(tks)[0]
    await place(ctx, bob_t["id"], 1, 1)
    await place(ctx, sprite["id"], 6, 1)
    await advance_to(ctx, bob_t["id"])
    rng.queue = [19, 2]
    r = await act(ctx, ctx.bob, "attack", {"target_token_id": sprite["id"]})
    assert r.status_code == 200 and r.json()["result"]["outcome"] == "hit"


async def test_dm_override_and_enemy_attack_damages_player(client, rng, publisher):
    ctx = await setup(client, rng)
    tks = await tokens(ctx)
    alice_t, sprite = by_char(tks, ctx.chars[0]["id"]), enemies(tks)[0]
    await place(ctx, alice_t["id"], 5, 5)
    await place(ctx, sprite["id"], 6, 5)
    await advance_to(ctx, sprite["id"])
    rng.queue = [2]  # a plain miss...
    forced = {"target_token_id": alice_t["id"], "override": {"hit": True, "damage": 5}}
    r = await act(ctx, ctx.dm, "attack", forced)  # ...overridden into a 5-damage hit
    res = r.json()["result"]
    assert res["outcome"] == "hit" and res["damage"] == 5 and res["overridden"]
    char = (await client.get(f"/characters/{ctx.chars[0]['id']}", headers=ctx.alice.h)).json()
    assert char["current_hp"] == char["max_hp"] - 5
    ev = publisher.of_type("character.hp_changed")[-1].payload
    assert ev["before"] - ev["after"] == 5 and ev["reason"] == "combat"


async def test_defend_raises_armor_until_next_turn(client, rng):
    ctx = await setup(client, rng)
    tks = await tokens(ctx)
    bob_t, sprite = by_char(tks, ctx.chars[1]["id"]), enemies(tks)[0]  # mage armor 12
    await place(ctx, bob_t["id"], 5, 5)
    await place(ctx, sprite["id"], 6, 5)
    await advance_to(ctx, bob_t["id"])
    assert (await act(ctx, ctx.bob, "defend")).status_code == 200
    assert (await act(ctx, ctx.bob, "defend")).status_code == 409  # one action per turn
    await advance_to(ctx, sprite["id"])
    rng.queue = [9, 4]  # 9 + 3 = 12 would hit armor 12, but defending makes it 14
    res = (await act(ctx, ctx.dm, "attack", {"target_token_id": bob_t["id"]})).json()["result"]
    assert res["outcome"] == "miss"
    await advance_to(ctx, bob_t["id"])
    cur = await current(ctx)
    assert not [o for o in cur["order"] if o["token_id"] == bob_t["id"]][0]["defending"]


async def test_move_budget_bounds_and_occupancy(client, rng):
    ctx = await setup(client, rng)
    tks = await tokens(ctx)
    alice_t = by_char(tks, ctx.chars[0]["id"])
    await place(ctx, alice_t["id"], 1, 1)
    await advance_to(ctx, alice_t["id"])
    r = await act(ctx, ctx.alice, "move", {"grid_x": 4, "grid_y": 4})
    assert r.status_code == 200 and r.json()["result"]["cost"] == 3
    assert r.json()["combat"]["movement_left"] == 3
    assert (await act(ctx, ctx.alice, "move", {"grid_x": 8, "grid_y": 4})).status_code == 422
    assert (await act(ctx, ctx.alice, "move", {"grid_x": 40, "grid_y": 4})).status_code == 422
    assert (await act(ctx, ctx.alice, "move", {"grid_x": 4, "grid_y": 4})).status_code == 422
    other = by_char(tks, ctx.chars[1]["id"])
    await place(ctx, other["id"], 5, 4)
    assert (await act(ctx, ctx.alice, "move", {"grid_x": 5, "grid_y": 4})).status_code == 409
    assert (await act(ctx, ctx.alice, "move", {"grid_x": 7, "grid_y": 4})).status_code == 200
    await act(ctx, ctx.alice, "end-turn")
    await advance_to(ctx, alice_t["id"])
    assert (await current(ctx))["movement_left"] == 6


async def test_rounds_advance_and_downed_players_are_skipped(client, rng):
    ctx = await setup(client, rng)
    order = ctx.combat["order"]
    for _ in range(5):
        await act(ctx, ctx.dm, "end-turn")
    assert (await current(ctx))["round_number"] == 2
    bob_t = by_char(await tokens(ctx), ctx.chars[1]["id"])
    if (await current(ctx))["active_token_id"] == bob_t["id"]:
        await act(ctx, ctx.dm, "end-turn")
    r = await client.post(
        f"/characters/{ctx.chars[1]['id']}/damage", headers=ctx.dm.h, json={"amount": 999}
    )
    assert r.json()["current_hp"] == 0
    seen = set()
    for _ in range(len(order)):
        await act(ctx, ctx.dm, "end-turn")
        seen.add((await current(ctx))["active_token_id"])
    assert bob_t["id"] not in seen and len(seen) == len(order) - 1


async def test_victory_when_every_enemy_is_defeated(client, rng):
    ctx = await setup(client, rng)
    tks = await tokens(ctx)
    alice_t = by_char(tks, ctx.chars[0]["id"])
    last = None
    for foe in enemies(tks):
        await advance_to(ctx, alice_t["id"])
        await place(ctx, foe["id"], 13, 0)
        await place(ctx, alice_t["id"], 12, 0)
        body = {"target_token_id": foe["id"], "override": {"hit": True, "damage": 99}}
        last = await act(ctx, ctx.dm, "attack", body)
        assert last.status_code == 200, last.text
        if last.json()["combat"]["status"] == "active":
            await act(ctx, ctx.dm, "end-turn")
    assert last.json()["combat"]["status"] == "completed"
    assert last.json()["combat"]["outcome"] == "victory"
    assert (
        await client.get(f"/rooms/{ctx.room_id}/combat/current", headers=ctx.dm.h)
    ).status_code == 404
    assert (await client.post(f"/combat/{ctx.combat_id}/end", headers=ctx.dm.h)).status_code == 409


async def test_dm_ends_combat_and_players_cannot(client, rng):
    ctx = await setup(client, rng)
    assert (
        await client.post(f"/combat/{ctx.combat_id}/end", headers=ctx.alice.h)
    ).status_code == 403
    r = await client.post(f"/combat/{ctx.combat_id}/end", headers=ctx.dm.h)
    assert r.status_code == 200 and r.json()["outcome"] == "ended_by_dm"
    assert (await act(ctx, ctx.dm, "end-turn")).status_code == 409


async def test_defeat_when_all_players_fall(client, rng):
    ctx = await setup(client, rng)
    tks = await tokens(ctx)
    alice_t, bob_t = by_char(tks, ctx.chars[0]["id"]), by_char(tks, ctx.chars[1]["id"])
    sprite = enemies(tks)[0]
    await place(ctx, alice_t["id"], 5, 5)
    await place(ctx, bob_t["id"], 5, 6)
    await place(ctx, sprite["id"], 6, 5)
    await client.post(
        f"/characters/{ctx.chars[1]['id']}/damage", headers=ctx.dm.h, json={"amount": 999}
    )
    await advance_to(ctx, sprite["id"])
    forced = {"target_token_id": alice_t["id"], "override": {"hit": True, "damage": 999}}
    r = await act(ctx, ctx.dm, "attack", forced)
    assert r.status_code == 200
    assert r.json()["combat"]["status"] == "completed" and r.json()["combat"]["outcome"] == "defeat"


@pytest.mark.parametrize("who", ["alice", "bob"])
async def test_combat_needs_membership(client, rng, who):
    ctx = await setup(client, rng)
    from tests.helpers import setup_party

    _, (eve, _), _ = await setup_party(client)
    assert (
        await client.post(f"/combat/{ctx.combat_id}/actions/end-turn", headers=eve.h)
    ).status_code == 404
