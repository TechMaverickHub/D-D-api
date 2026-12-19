"""Pure combat maths: distances, attack resolution, turn order, health labels."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal

from app.rules import character_rules, dice_rules

Cell = tuple[int, int]
PROFICIENCY = 2
DEFEND_BONUS = 2  # armor bonus until the defender's next turn
DEFAULT_SPEED = 6  # cells per turn
Outcome = Literal["crit", "hit", "miss"]


@dataclass(frozen=True)
class AttackProfile:
    bonus: int
    damage: str  # a dice expression
    range: int


def distance(a: Cell, b: Cell) -> int:
    """Chebyshev distance: a diagonal step costs the same as a straight one."""
    return max(abs(a[0] - b[0]), abs(a[1] - b[1]))


def health_status(hp: int, max_hp: int) -> str:
    """What players are told about an enemy instead of its exact HP."""
    if hp <= 0:
        return "defeated"
    return "bloodied" if hp * 2 <= max_hp else "healthy"


def with_modifier(dice: str, modifier: int) -> str:
    return f"{dice}{modifier:+d}" if modifier else dice


def player_profile(character_class: str, stats: dict[str, int]) -> AttackProfile:
    rules = character_rules.CLASS_RULES[character_rules.CharacterClass(character_class)]
    mod = character_rules.modifier(stats[rules.attack_ability])
    return AttackProfile(
        mod + PROFICIENCY, with_modifier(rules.attack_die, mod), rules.attack_range
    )


def enemy_profile(meta: dict) -> AttackProfile:
    return AttackProfile(meta["attack_bonus"], meta["damage"], meta.get("range", 1))


def resolve_attack(natural: int, total: int, armor: int) -> Outcome:
    """A natural 20 always hits (and is critical), a natural 1 always misses."""
    if natural == 20:
        return "crit"
    if natural == 1:
        return "miss"
    return "hit" if total >= armor else "miss"


def crit_expression(expression: str) -> str:
    """Critical hits roll the damage dice twice."""
    spec = dice_rules.parse(expression)
    doubled = dice_rules.DiceSpec(
        min(spec.count * 2, dice_rules.MAX_DICE), spec.sides, spec.modifier
    )
    return doubled.text


def sort_initiative(entries: list[dict]) -> list[dict]:
    """Highest total first; ties go to the better modifier, then name, for a stable order."""
    return sorted(entries, key=lambda e: (-e["initiative"], -e["bonus"], e["name"], e["token_id"]))


def next_turn(count: int, current: int, is_down: Callable[[int], bool]) -> tuple[int, bool] | None:
    """Index of the next combatant still standing and whether the round wrapped.

    Returns None when everyone is down (the caller ends the combat).
    """
    wrapped = False
    index = current
    for _ in range(count):
        index += 1
        if index >= count:
            index, wrapped = 0, True
        if not is_down(index):
            return index, wrapped
    return None
