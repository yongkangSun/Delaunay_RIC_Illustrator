import math
import random as _random

from ..geometry import Point


def uniform(
    count: int, bbox: tuple[float, float, float, float], seed: int | None = None
) -> list[Point]:
    rng = _random.Random(seed)
    xmin, ymin, xmax, ymax = bbox
    return [
        Point(rng.uniform(xmin, xmax), rng.uniform(ymin, ymax))
        for _ in range(count)
    ]


def clustered(
    count: int, bbox: tuple[float, float, float, float], seed: int | None = None
) -> list[Point]:
    rng = _random.Random(seed)
    xmin, ymin, xmax, ymax = bbox
    n_clusters = rng.randint(3, 5)
    centers = [
        (rng.uniform(xmin, xmax), rng.uniform(ymin, ymax))
        for _ in range(n_clusters)
    ]
    sigma = min(xmax - xmin, ymax - ymin) * 0.06
    out: list[Point] = []
    for _ in range(count):
        cx, cy = centers[rng.randint(0, n_clusters - 1)]
        x = max(xmin, min(xmax, rng.gauss(cx, sigma)))
        y = max(ymin, min(ymax, rng.gauss(cy, sigma)))
        out.append(Point(x, y))
    return out


def grid(
    count: int, bbox: tuple[float, float, float, float], seed: int | None = None
) -> list[Point]:
    rng = _random.Random(seed)
    xmin, ymin, xmax, ymax = bbox
    side = max(1, int(math.sqrt(count)))
    dx = (xmax - xmin) / (side + 1)
    dy = (ymax - ymin) / (side + 1)
    jitter = 0.1 * min(dx, dy)
    out: list[Point] = []
    for i in range(side):
        for j in range(side):
            if len(out) >= count:
                break
            x = xmin + (i + 1) * dx + rng.uniform(-jitter, jitter)
            y = ymin + (j + 1) * dy + rng.uniform(-jitter, jitter)
            out.append(Point(x, y))
    while len(out) < count:
        x = rng.uniform(xmin, xmax)
        y = rng.uniform(ymin, ymax)
        out.append(Point(x, y))
    return out


def near_collinear(
    count: int, bbox: tuple[float, float, float, float], seed: int | None = None
) -> list[Point]:
    rng = _random.Random(seed)
    xmin, ymin, xmax, ymax = bbox
    cx = 0.5 * (xmin + xmax)
    cy = 0.5 * (ymin + ymax)
    span = 0.5 * min(xmax - xmin, ymax - ymin) * 0.95
    angle = rng.uniform(0.0, math.pi)
    dx, dy = math.cos(angle), math.sin(angle)
    nx, ny = -dy, dx
    thickness = 0.005 * min(xmax - xmin, ymax - ymin)
    out: list[Point] = []
    for _ in range(count):
        t = rng.uniform(-span, span)
        s = rng.uniform(-thickness, thickness)
        x = max(xmin, min(xmax, cx + t * dx + s * nx))
        y = max(ymin, min(ymax, cy + t * dy + s * ny))
        out.append(Point(x, y))
    return out


_GENERATORS = {
    "uniform": uniform,
    "clustered": clustered,
    "grid": grid,
    "near-collinear": near_collinear,
}


def generate(
    kind: str,
    count: int,
    bbox: tuple[float, float, float, float],
    seed: int | None = None,
) -> list[Point]:
    if kind not in _GENERATORS:
        raise ValueError(
            f"unknown generator kind {kind!r}; "
            f"expected one of {sorted(_GENERATORS)}"
        )
    return _GENERATORS[kind](count, bbox, seed)
