"""Grid helpers for maps and fog of war (a plain set of revealed cells)."""

Cell = tuple[int, int]
MAX_CELLS_PER_REQUEST = 500


def in_bounds(x: int, y: int, width: int, height: int) -> bool:
    return 0 <= x < width and 0 <= y < height


def rect_cells(x: int, y: int, width: int, height: int) -> list[Cell]:
    return [(cx, cy) for cx in range(x, x + width) for cy in range(y, y + height)]


def to_set(stored: list[list[int]]) -> set[Cell]:
    return {(c[0], c[1]) for c in stored}


def to_stored(cells: set[Cell]) -> list[list[int]]:
    return [[x, y] for x, y in sorted(cells)]
