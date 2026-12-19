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
