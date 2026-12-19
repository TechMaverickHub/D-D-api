"""The Whispering Woods: an original starter adventure, kept as plain data.

Map art and token art are hosted by the frontend under `/assets/...`; this file only names
them. Enemy numbers are tuned for a party of two to four level-1 characters.
"""

from typing import Any

ADVENTURE_ID = "whispering_woods"
TITLE = "The Whispering Woods"


def _full(width: int, height: int) -> list[tuple[int, int]]:
    return [(x, y) for x in range(width) for y in range(height)]


def _enemy(
    name: str,
    pos: tuple[int, int],
    hp: int,
    armor: int,
    attack: int,
    damage: str,
    *,
    range_: int = 1,
    initiative: int = 0,
    hidden: bool = False,
) -> dict[str, Any]:
    return {
        "token_type": "enemy",
        "name": name,
        "pos": pos,
        "visible": not hidden,
        "stats": {
            "max_hp": hp,
            "armor": armor,
            "attack_bonus": attack,
            "damage": damage,
            "range": range_,
            "initiative_bonus": initiative,
        },
    }


def _npc(name: str, pos: tuple[int, int]) -> dict[str, Any]:
    return {"token_type": "npc", "name": name, "pos": pos, "visible": True}


MAPS: list[dict[str, Any]] = [
    {
        "key": "thornwick",
        "name": "Thornwick Village",
        "map_type": "exploration",
        "grid": (24, 16),
        "revealed": [(x, y) for x in range(0, 12) for y in range(16)],
        "player_start": [(2, 8), (2, 9), (3, 8), (3, 9)],
        "narration": (
            "Smoke from supper fires drifts over Thornwick, but the village is quiet. Three "
            "children have wandered into the Whispering Woods and not returned. Elder Maren "
            "waits by the well, twisting a ring of oak leaves in her hands."
        ),
        "tokens": [_npc("Elder Maren", (6, 8)), _npc("Tamsin the Innkeeper", (9, 5))],
    },
    {
        "key": "whispering_path",
        "name": "The Whispering Path",
        "map_type": "tactical",
        "grid": (16, 12),
        "revealed": _full(16, 12),
        "player_start": [(1, 5), (1, 6), (2, 5), (2, 6)],
        "narration": (
            "The trees lean close and the wind speaks in half-words. Brambles stir across the "
            "path: something has been waiting for travellers."
        ),
        "tokens": [
            _enemy("Bramble Sprite", (10, 4), 7, 11, 3, "1d4+1", initiative=2),
            _enemy("Bramble Sprite", (11, 7), 7, 11, 3, "1d4+1", initiative=2),
            _enemy("Thorn Hound", (13, 5), 11, 12, 3, "1d6+1", initiative=1),
        ],
    },
    {
        "key": "sunken_ruins",
        "name": "The Sunken Ruins",
        "map_type": "tactical",
        "grid": (18, 14),
        "revealed": _full(18, 14),
        "player_start": [(1, 6), (1, 7), (2, 6), (2, 7)],
        "narration": (
            "Beyond a curtain of ivy lie the ruins of a forgotten watchpost, half drowned in "
            "black water. Hollow armour stands where guards once stood, and it is not empty."
        ),
        "tokens": [
            _enemy("Hollow Guard", (9, 5), 13, 14, 4, "1d8+1"),
            _enemy("Hollow Guard", (9, 8), 13, 14, 4, "1d8+1"),
            _enemy("Moss Archer", (15, 6), 9, 12, 4, "1d6+1", range_=6, initiative=1),
            _npc("Lost Child", (16, 12)),
        ],
    },
    {
        "key": "heart_chamber",
        "name": "The Heart of the Woods",
        "map_type": "tactical",
        "grid": (14, 14),
        "revealed": _full(14, 14),
        "player_start": [(1, 6), (1, 7), (2, 6), (2, 7)],
        "narration": (
            "Roots coil around a hollow glade. At its centre the Hollow Warden rises, antlered "
            "and ancient, and the whispering becomes a single, patient voice: stay."
        ),
        "tokens": [
            _enemy("The Hollow Warden", (10, 6), 38, 14, 5, "1d10+2", initiative=1),
            _enemy("Thorn Wisp", (8, 3), 8, 13, 4, "1d6", range_=5, initiative=3),
            _enemy("Thorn Wisp", (8, 10), 8, 13, 4, "1d6", range_=5, initiative=3),
        ],
    },
    {
        "key": "thornwick_dawn",
        "name": "Thornwick at Dawn",
        "map_type": "exploration",
        "grid": (24, 16),
        "revealed": _full(24, 16),
        "player_start": [(10, 8), (10, 9), (11, 8), (11, 9)],
        "narration": (
            "The whispering is gone. Birdsong returns to the woods, and the children run to the "
            "village green with the first light. Thornwick will remember you."
        ),
        "tokens": [_npc("Elder Maren", (12, 8)), _npc("Tamsin the Innkeeper", (14, 6))],
    },
]
