"""Pure combat maths: distances, attack resolution, health labels."""

Cell = tuple[int, int]


def distance(a: Cell, b: Cell) -> int:
    """Chebyshev distance: a diagonal step costs the same as a straight one."""
    return max(abs(a[0] - b[0]), abs(a[1] - b[1]))


def health_status(hp: int, max_hp: int) -> str:
    """What players are told about an enemy instead of its exact HP."""
    if hp <= 0:
        return "defeated"
    return "bloodied" if hp * 2 <= max_hp else "healthy"
