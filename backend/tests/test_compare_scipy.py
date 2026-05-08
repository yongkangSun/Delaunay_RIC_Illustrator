import random

import pytest

scipy_spatial = pytest.importorskip("scipy.spatial")
import numpy as np  # noqa: E402

from backend.dcel import assert_delaunay_property  # noqa: E402
from backend.geometry import Point  # noqa: E402
from backend.triangulation.ric import triangulate  # noqa: E402


def _our_triangles(mesh) -> set[frozenset[int]]:
    return {
        frozenset(mesh.face_vertices(f.id))
        for f in mesh.alive_faces()
        if not f.is_outer
    }


def _scipy_triangles(points: list[Point]) -> set[frozenset[int]]:
    arr = np.array([[p.x, p.y] for p in points], dtype=float)
    d = scipy_spatial.Delaunay(arr)
    return {frozenset(int(i) for i in tri) for tri in d.simplices}


@pytest.mark.parametrize(
    "n,data_seed",
    [
        (50, 0),
        (50, 1),
        (50, 2),
        (200, 42),
        (500, 123),
        (1000, 7),
    ],
)
def test_match_scipy_random_general_position(n: int, data_seed: int):
    rng = random.Random(data_seed)
    points = [Point(rng.uniform(0.0, 1.0), rng.uniform(0.0, 1.0)) for _ in range(n)]

    mesh = triangulate(points, rng_seed=data_seed)

    assert_delaunay_property(mesh)

    ours = _our_triangles(mesh)
    theirs = _scipy_triangles(points)
    diff = ours.symmetric_difference(theirs)

    assert ours == theirs, (
        f"triangle set mismatch vs scipy at n={n}, data_seed={data_seed}: "
        f"|sym_diff|={len(diff)}, |ours|={len(ours)}, |theirs|={len(theirs)}, "
        f"only-in-ours={len(ours - theirs)}, "
        f"only-in-scipy={len(theirs - ours)}"
    )


@pytest.mark.parametrize("data_seed", [0, 1, 2, 42, 100])
def test_ric_output_invariant_of_rng_seed(data_seed: int):
    rng = random.Random(data_seed)
    n = 80
    points = [Point(rng.uniform(0.0, 1.0), rng.uniform(0.0, 1.0)) for _ in range(n)]

    rng_seeds = (1, 2, 3, 17, 1000)
    results = [_our_triangles(triangulate(points, rng_seed=s)) for s in rng_seeds]

    baseline = results[0]
    for s, r in zip(rng_seeds[1:], results[1:]):
        assert r == baseline, (
            f"data_seed={data_seed}: rng_seed {s} produced different triangulation "
            f"from rng_seed {rng_seeds[0]} (general position should be unique)"
        )

    assert baseline == _scipy_triangles(points)
