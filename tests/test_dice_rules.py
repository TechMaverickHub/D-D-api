import random

import pytest

from app.rules import dice_rules as d


class Scripted:
    def __init__(self, *values):
        self.values = list(values)

    def randint(self, a, b):
        v = self.values.pop(0)
        assert a <= v <= b
        return v


@pytest.mark.parametrize(
    "expr,spec",
    [
        ("1d20+3", d.DiceSpec(1, 20, 3)),
        ("d20", d.DiceSpec(1, 20, 0)),
        ("2D6", d.DiceSpec(2, 6, 0)),
        (" 1d8 - 1 ", d.DiceSpec(1, 8, -1)),
        ("3d4+2+1-5", d.DiceSpec(3, 4, -2)),
    ],
)
def test_parse_accepts(expr, spec):
    assert d.parse(expr) == spec


@pytest.mark.parametrize(
    "expr",
    [
        "",
        "d",
        "1d3",
        "1d100",
        "0d6",
        "21d6",
        "1d20+",
        "1d20*2",
        "__import__('os')",
        "1d20+1000",
        "1d20 + abs(1)",
        "2d6;",
        "1e3",
        "1d20+3d6",
        "-1d6",
    ],
)
def test_parse_rejects(expr):
    with pytest.raises(d.DiceError):
        d.parse(expr)


def test_roll_total_and_bounds():
    result = d.roll(d.parse("3d6+2"), rng=random.Random(1))
    assert len(result["dice"]) == 3 and all(1 <= x <= 6 for x in result["dice"])
    assert result["total"] == sum(result["dice"]) + 2


def test_advantage_and_disadvantage():
    spec = d.parse("1d20+3")
    adv = d.roll(spec, "advantage", Scripted(4, 17))
    assert adv["dice"] == [17] and adv["discarded"] == [4] and adv["total"] == 20
    dis = d.roll(spec, "disadvantage", Scripted(4, 17))
    assert dis["dice"] == [4] and dis["total"] == 7


def test_advantage_needs_single_d20():
    with pytest.raises(d.DiceError):
        d.roll(d.parse("2d20"), "advantage")
    with pytest.raises(d.DiceError):
        d.roll(d.parse("1d8"), "disadvantage")


def test_both_modes_cancel():
    assert d.resolve_mode(True, True) == "normal"
    assert d.resolve_mode(True, False) == "advantage"
    assert d.resolve_mode(False, True) == "disadvantage"


def test_default_rng_is_cryptographic():
    import secrets

    assert isinstance(d._RNG, secrets.SystemRandom)
