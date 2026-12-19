"""Dice expressions: a restricted `NdS+M` grammar, never `eval`, with a CSPRNG."""

import re
import secrets
from dataclasses import dataclass
from typing import Literal, Protocol

SIDES = (4, 6, 8, 10, 12, 20)
MAX_DICE = 20
MAX_MODIFIER = 100
Mode = Literal["normal", "advantage", "disadvantage"]

_EXPR = re.compile(r"^(\d{0,2})d(\d{1,2})((?:[+-]\d{1,3})*)$")
_TERM = re.compile(r"[+-]\d+")


class Rng(Protocol):
    def randint(self, a: int, b: int) -> int: ...


_RNG: Rng = secrets.SystemRandom()  # tests replace this with a scripted source


class DiceError(ValueError):
    """The expression or options are not allowed."""


@dataclass(frozen=True)
class DiceSpec:
    count: int
    sides: int
    modifier: int

    @property
    def text(self) -> str:
        return f"{self.count}d{self.sides}" + (f"{self.modifier:+d}" if self.modifier else "")


def parse(expression: str) -> DiceSpec:
    compact = re.sub(r"\s+", "", expression).lower()
    match = _EXPR.match(compact)
    if not match:
        raise DiceError("Use a form like 1d20, 2d6+3 or 1d8-1")
    count = int(match.group(1) or 1)
    sides = int(match.group(2))
    if sides not in SIDES:
        raise DiceError(f"Dice must be one of {', '.join(f'd{s}' for s in SIDES)}")
    if not 1 <= count <= MAX_DICE:
        raise DiceError(f"Roll between 1 and {MAX_DICE} dice")
    modifier = sum(int(t) for t in _TERM.findall(match.group(3)))
    if abs(modifier) > MAX_MODIFIER:
        raise DiceError(f"Modifier must be between -{MAX_MODIFIER} and +{MAX_MODIFIER}")
    return DiceSpec(count, sides, modifier)


def roll(spec: DiceSpec, mode: Mode = "normal", rng: Rng | None = None) -> dict:
    """Roll `spec`. Advantage and disadvantage apply to a single d20 only."""
    rng = rng or _RNG
    discarded: list[int] = []
    if mode != "normal":
        if (spec.count, spec.sides) != (1, 20):
            raise DiceError("Advantage and disadvantage only apply to a single d20")
        first, second = rng.randint(1, 20), rng.randint(1, 20)
        keep, drop = (max, min) if mode == "advantage" else (min, max)
        dice, discarded = [keep(first, second)], [drop(first, second)]
    else:
        dice = [rng.randint(1, spec.sides) for _ in range(spec.count)]
    return {
        "expression": spec.text,
        "count": spec.count,
        "sides": spec.sides,
        "modifier": spec.modifier,
        "mode": mode,
        "dice": dice,
        "discarded": discarded,
        "total": sum(dice) + spec.modifier,
    }


def resolve_mode(advantage: bool, disadvantage: bool) -> Mode:
    """Both together cancel out, as in the usual tabletop rule."""
    if advantage == disadvantage:
        return "normal"
    return "advantage" if advantage else "disadvantage"
