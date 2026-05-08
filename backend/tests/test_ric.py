import random

import pytest

from backend.dcel import (
    Mesh,
    assert_bucket_invariants,
    assert_delaunay_property,
    assert_invariants,
)
from backend.geometry import Point
from backend.triangulation.buckets import seed as bucket_seed
from backend.triangulation.ric import insert, triangulate


def test_triangulate_empty_raises():
    with pytest.raises(ValueError, match="at least one"):
        triangulate([], rng_seed=0)


def test_triangulate_n_3_simple():
    points = [Point(0.0, 0.0), Point(1.0, 0.0), Point(0.5, 1.0)]
    mesh = triangulate(points, rng_seed=0)

    for v in mesh.vertices[:3]:
        assert v.incident_edge is not None

    real = [f for f in mesh.alive_faces() if not f.is_outer]
    assert len(real) == 1
    assert set(mesh.face_vertices(real[0].id)) == {0, 1, 2}

    assert_invariants(mesh)
    assert_delaunay_property(mesh)


def test_triangulate_n_4_cocircular_square():
    points = [Point(0.0, 0.0), Point(1.0, 0.0), Point(1.0, 1.0), Point(0.0, 1.0)]
    mesh = triangulate(points, rng_seed=0)

    real = [f for f in mesh.alive_faces() if not f.is_outer]
    assert len(real) == 2

    triangles = [set(mesh.face_vertices(f.id)) for f in real]
    assert all(t.issubset({0, 1, 2, 3}) and len(t) == 3 for t in triangles)
    assert set.union(*triangles) == {0, 1, 2, 3}

    assert_invariants(mesh)
    assert_delaunay_property(mesh)


def test_triangulate_n_5_pentagon():
    import math
    points = [
        Point(math.cos(2 * math.pi * i / 5), math.sin(2 * math.pi * i / 5))
        for i in range(5)
    ]
    mesh = triangulate(points, rng_seed=0)

    real = [f for f in mesh.alive_faces() if not f.is_outer]
    assert len(real) == 3

    assert_invariants(mesh)
    assert_delaunay_property(mesh)


def test_insert_per_step_keeps_invariants():
    points = [
        Point(0.1, 0.1),
        Point(0.7, 0.2),
        Point(0.4, 0.8),
        Point(0.5, 0.5),
        Point(0.2, 0.6),
    ]
    mesh = Mesh()
    sf = mesh.init_super_triangle(points)
    bucket_seed(mesh, sf)

    for vid in range(len(points)):
        insert(mesh, vid)
        assert_invariants(mesh)
        assert_bucket_invariants(mesh)
        assert mesh.vertices[vid].incident_edge is not None

    assert_delaunay_property(mesh)


def test_triangulate_strip_ghosts_default():
    rng = random.Random(0)
    points = [Point(rng.uniform(0.0, 1.0), rng.uniform(0.0, 1.0)) for _ in range(20)]
    mesh = triangulate(points, rng_seed=0)

    for f in mesh.alive_faces():
        if f.is_outer:
            continue
        assert not f.is_ghost, f"face {f.id} is ghost but still alive"


def test_triangulate_no_strip_keeps_ghost_faces():
    rng = random.Random(0)
    points = [Point(rng.uniform(0.0, 1.0), rng.uniform(0.0, 1.0)) for _ in range(5)]
    mesh = triangulate(points, rng_seed=0, strip_ghosts=False)

    ghost_alive = [
        f for f in mesh.alive_faces() if f.is_ghost and not f.is_outer
    ]
    assert len(ghost_alive) > 0


def test_triangulate_random_30():
    rng = random.Random(2026)
    n = 30
    points = [
        Point(rng.uniform(0.0, 1.0), rng.uniform(0.0, 1.0)) for _ in range(n)
    ]
    mesh = triangulate(points, rng_seed=42, strip_ghosts=False)

    for v in mesh.vertices[:n]:
        assert v.incident_edge is not None

    for f in mesh.alive_faces():
        assert f.bucket_size == 0
        assert f.bucket_head is None

    assert_invariants(mesh)
    assert_delaunay_property(mesh)


def test_triangulate_random_200():
    rng = random.Random(123)
    n = 200
    points = [
        Point(rng.uniform(0.0, 1.0), rng.uniform(0.0, 1.0)) for _ in range(n)
    ]
    mesh = triangulate(points, rng_seed=42)

    for v in mesh.vertices[:n]:
        assert v.incident_edge is not None

    assert_invariants(mesh)
    assert_delaunay_property(mesh)

    real_faces = [f for f in mesh.alive_faces() if not f.is_outer]
    assert len(real_faces) >= n - 5


def test_triangulate_triggers_flips():
    rng = random.Random(42)
    n = 30
    points = [
        Point(rng.uniform(0.0, 1.0), rng.uniform(0.0, 1.0)) for _ in range(n)
    ]
    mesh = triangulate(points, rng_seed=0, strip_ghosts=False)

    total_face_records = len(mesh.faces)
    flips = (total_face_records - 2 - 3 * n) // 2
    assert flips > 0, f"expected at least one flip for n={n} random points"


def test_triangulate_seeded_is_deterministic():
    rng = random.Random(7)
    points = [
        Point(rng.uniform(0.0, 1.0), rng.uniform(0.0, 1.0)) for _ in range(20)
    ]
    m1 = triangulate(points, rng_seed=99)
    m2 = triangulate(points, rng_seed=99)

    real1 = sorted(
        tuple(sorted(m1.face_vertices(f.id)))
        for f in m1.alive_faces() if not f.is_outer
    )
    real2 = sorted(
        tuple(sorted(m2.face_vertices(f.id)))
        for f in m2.alive_faces() if not f.is_outer
    )
    assert real1 == real2
