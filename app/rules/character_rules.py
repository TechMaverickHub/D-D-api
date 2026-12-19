"""Character creation rules. Everything numeric is generated here, never taken from clients."""

from dataclasses import dataclass
from enum import StrEnum

ABILITIES = ("str", "dex", "con", "int", "wis", "cha")
STANDARD_ARRAY = (15, 14, 13, 12, 10, 8)


class Species(StrEnum):
    HUMAN = "Human"
    ELF = "Elf"
    DWARF = "Dwarf"
    HALFLING = "Halfling"


class CharacterClass(StrEnum):
    WARRIOR = "Warrior"
    MAGE = "Mage"
    ROGUE = "Rogue"
    CLERIC = "Cleric"


# Species bonuses sum to +2 for every species, so no species is strictly better.
SPECIES_BONUS = {
    Species.HUMAN: {"con": 1, "cha": 1},
    Species.ELF: {"dex": 2},
    Species.DWARF: {"con": 2},
    Species.HALFLING: {"dex": 1, "wis": 1},
}


@dataclass(frozen=True)
class ClassRules:
    priority: tuple[str, ...]  # abilities from highest to lowest score
    hit_points: int  # level-1 base before the CON modifier
    armor_base: int
    armor_uses_dex: bool
    attack_ability: str
    attack_die: str
    attack_range: int  # in grid cells; 1 = adjacent
    abilities: tuple[tuple[str, str], ...]
    equipment: tuple[tuple[str, str], ...]


CLASS_RULES = {
    CharacterClass.WARRIOR: ClassRules(
        ("str", "con", "dex", "wis", "cha", "int"),
        12,
        16,
        False,
        "str",
        "1d8",
        1,
        (
            ("Power Strike", "Add a heavy blow to an attack."),
            ("Second Wind", "Catch your breath and steady yourself."),
        ),
        (("Longsword", "weapon"), ("Chain Mail", "armor"), ("Rations", "supply")),
    ),
    CharacterClass.MAGE: ClassRules(
        ("int", "dex", "con", "wis", "cha", "str"),
        6,
        10,
        True,
        "int",
        "1d6",
        6,
        (
            ("Arcane Bolt", "Hurl a bolt of force from a distance."),
            ("Ward", "Shield yourself from a hit."),
        ),
        (("Oak Staff", "weapon"), ("Spellbook", "tool"), ("Rations", "supply")),
    ),
    CharacterClass.ROGUE: ClassRules(
        ("dex", "cha", "con", "int", "wis", "str"),
        8,
        11,
        True,
        "dex",
        "1d6",
        5,
        (
            ("Sneak Attack", "Strike a distracted foe for extra harm."),
            ("Evasive Step", "Slip out of reach."),
        ),
        (("Shortbow", "weapon"), ("Leather Armor", "armor"), ("Lockpicks", "tool")),
    ),
    CharacterClass.CLERIC: ClassRules(
        ("wis", "con", "str", "cha", "dex", "int"),
        10,
        15,
        False,
        "wis",
        "1d6",
        1,
        (
            ("Healing Word", "Mend an ally's wounds."),
            ("Sacred Light", "Shine light that reveals what hides."),
        ),
        (("Mace", "weapon"), ("Scale Mail", "armor"), ("Holy Symbol", "tool")),
    ),
}


def modifier(score: int) -> int:
    return (score - 10) // 2


def generate(species: Species, character_class: CharacterClass) -> dict:
    rules = CLASS_RULES[character_class]
    stats = dict(zip(rules.priority, STANDARD_ARRAY, strict=True))
    for ability, bonus in SPECIES_BONUS[species].items():
        stats[ability] += bonus
    max_hp = max(1, rules.hit_points + modifier(stats["con"]))
    armor = rules.armor_base + (modifier(stats["dex"]) if rules.armor_uses_dex else 0)
    return {
        "stats": {a: stats[a] for a in ABILITIES},
        "max_hp": max_hp,
        "armor": armor,
        "abilities": [{"name": n, "description": d} for n, d in rules.abilities],
        "equipment": [{"name": n, "kind": k} for n, k in rules.equipment],
    }
