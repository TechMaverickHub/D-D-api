"""Small helpers that drive the API the way a client would."""

from dataclasses import dataclass
from uuid import UUID


@dataclass
class Guest:
    participant_id: str
    token: str
    recovery_code: str | None
    room_id: str

    @property
    def h(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.token}"}


async def make_room(client, pin="1234", name="Test Room"):
    r = await client.post("/rooms", json={"name": name, "pin": pin})
    assert r.status_code == 201, r.text
    d = r.json()
    dm = Guest(d["participant"]["id"], d["session_token"], d["recovery_code"], d["room"]["id"])
    return dm, d["room"]["room_code"], d["room"]["id"]


async def join(client, code, name="Alice") -> Guest:
    r = await client.post("/rooms/join", json={"room_code": code, "display_name": name})
    assert r.status_code == 201, r.text
    d = r.json()
    return Guest(d["participant"]["id"], d["session_token"], d["recovery_code"], d["room"]["id"])


async def setup_party(client, players=("Alice", "Bob")):
    dm, code, room_id = await make_room(client)
    guests = [await join(client, code, n) for n in players]
    return dm, guests, room_id


def uuid_str(value) -> str:
    return str(UUID(str(value)))


async def make_character(
    client, guest, room_id, name="Hero", species="human", character_class="warrior"
):
    r = await client.post(
        f"/rooms/{room_id}/characters",
        headers=guest.h,
        json={"name": name, "species": species, "character_class": character_class},
    )
    assert r.status_code == 201, r.text
    return r.json()


async def start_game(client, players=(("Alice", "warrior"), ("Bob", "mage"))):
    """A room with characters and the adventure started. Returns dm, guests, room_id, chars."""
    dm, code, room_id = await make_room(client)
    guests, chars = [], []
    for name, cls in players:
        g = await join(client, code, name)
        guests.append(g)
        chars.append(
            await make_character(client, g, room_id, name=f"{name}'s hero", character_class=cls)
        )
    r = await client.post(f"/rooms/{room_id}/start-adventure", headers=dm.h)
    assert r.status_code == 201, r.text
    return dm, guests, room_id, chars


async def maps_by_key(client, dm, room_id):
    campaign = (await client.get(f"/rooms/{room_id}/campaign", headers=dm.h)).json()
    maps = (await client.get(f"/campaigns/{campaign['id']}/maps", headers=dm.h)).json()
    return {m["key"]: m for m in maps}


async def player_token(client, guest, map_id, character_id):
    view = (await client.get(f"/maps/{map_id}", headers=guest.h)).json()
    return next(t for t in view["tokens"] if t["character_id"] == character_id)
