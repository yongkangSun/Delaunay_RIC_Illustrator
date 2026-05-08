import pytest

from backend.triangulation import generators


_BBOX = (0.0, 0.0, 1.0, 1.0)


@pytest.mark.parametrize(
    "kind", ["uniform", "clustered", "grid", "near-collinear"]
)
def test_count_matches_request(kind):
    pts = generators.generate(kind, 50, _BBOX, seed=0)
    assert len(pts) == 50


@pytest.mark.parametrize(
    "kind", ["uniform", "clustered", "grid", "near-collinear"]
)
def test_points_in_bbox(kind):
    xmin, ymin, xmax, ymax = _BBOX
    pts = generators.generate(kind, 100, _BBOX, seed=42)
    for p in pts:
        assert xmin <= p.x <= xmax
        assert ymin <= p.y <= ymax


@pytest.mark.parametrize(
    "kind", ["uniform", "clustered", "grid", "near-collinear"]
)
def test_seed_is_deterministic(kind):
    a = generators.generate(kind, 30, _BBOX, seed=7)
    b = generators.generate(kind, 30, _BBOX, seed=7)
    assert [(p.x, p.y) for p in a] == [(p.x, p.y) for p in b]


def test_unknown_kind_raises():
    with pytest.raises(ValueError, match="unknown generator kind"):
        generators.generate("nonsense", 10, _BBOX, seed=0)


def test_grid_distinct_buckets_in_grid_dimension():
    pts = generators.generate("grid", 64, _BBOX, seed=0)
    cols = {}
    for p in pts:
        col = min(7, int(p.x * 8))
        cols.setdefault(col, 0)
        cols[col] += 1
    assert len(cols) >= 6


def test_near_collinear_points_close_to_a_line():
    pts = generators.generate("near-collinear", 100, _BBOX, seed=3)
    xs = [p.x for p in pts]
    ys = [p.y for p in pts]
    n = len(pts)
    mx = sum(xs) / n
    my = sum(ys) / n
    sxx = sum((x - mx) ** 2 for x in xs)
    sxy = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    if abs(sxx) < 1e-12:
        spread = max(xs) - min(xs)
        assert spread < 0.05
        return
    slope = sxy / sxx
    intercept = my - slope * mx
    max_v = max(abs(y - (slope * x + intercept)) for x, y in zip(xs, ys))
    assert max_v < 0.05
