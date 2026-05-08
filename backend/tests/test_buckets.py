import random

import pytest

from backend.dcel import Mesh, assert_bucket_invariants, assert_invariants
from backend.dcel.records import Face, HalfEdge
from backend.geometry import Point
from backend.triangulation.buckets import (
    _link,
    _unlink,
    locate,
    rebucket_after_flip,
    rebucket_after_split,
    seed,
)


def test_seed_links_all_inputs():
    points = [Point(0.0, 0.0), Point(0.3, 0.7), Point(-0.5, 0.2)]
    mesh = Mesh()
    sf = mesh.init_super_triangle(points)
    seed(mesh, sf)

    for vid in range(3):
        assert mesh.vertices[vid].bucket_face == sf
    assert mesh.faces[sf].bucket_size == 3

    for vid in range(3, 6):
        assert mesh.vertices[vid].bucket_face is None

    assert_invariants(mesh)
    assert_bucket_invariants(mesh)


def test_seed_skips_already_inserted_vertices():
    points = [Point(0.0, 0.0), Point(0.3, 0.7)]
    mesh = Mesh()
    sf = mesh.init_super_triangle(points)
    mesh.vertices[0].incident_edge = mesh.faces[sf].outer_edge
    seed(mesh, sf)

    assert mesh.vertices[0].bucket_face is None
    assert mesh.vertices[1].bucket_face == sf


def test_locate_returns_bucket_face():
    points = [Point(0.0, 0.0), Point(0.3, 0.7)]
    mesh = Mesh()
    sf = mesh.init_super_triangle(points)
    seed(mesh, sf)
    assert locate(mesh, 0) == sf
    assert locate(mesh, 1) == sf


def test_locate_raises_for_uninbucketed_vertex():
    points = [Point(0.0, 0.0)]
    mesh = Mesh()
    mesh.init_super_triangle(points)
    with pytest.raises(ValueError, match="not in any bucket"):
        locate(mesh, 0)


def test_rebucket_after_split_classifies_three_wedges():
    points = [
        Point(0.0, 0.0),
        Point(0.5, 0.1),
        Point(-0.5, 0.1),
        Point(0.0, -0.5),
    ]
    mesh = Mesh()
    sf = mesh.init_super_triangle(points)
    seed(mesh, sf)
    assert_bucket_invariants(mesh)

    f_abv, f_bcv, f_cav = mesh.split_face_3(sf, 0)
    rebucket_after_split(mesh, sf, (f_abv, f_bcv, f_cav), 0)

    assert mesh.vertices[0].bucket_face is None

    assert mesh.vertices[1].bucket_face == f_bcv
    assert mesh.vertices[2].bucket_face == f_cav
    assert mesh.vertices[3].bucket_face == f_abv

    assert_invariants(mesh)
    assert_bucket_invariants(mesh)


def test_rebucket_after_split_unlinks_inserted_vertex():
    points = [Point(0.0, 0.0), Point(0.3, 0.0)]
    mesh = Mesh()
    sf = mesh.init_super_triangle(points)
    seed(mesh, sf)

    new_faces = mesh.split_face_3(sf, 0)
    rebucket_after_split(mesh, sf, new_faces, 0)

    v = mesh.vertices[0]
    assert v.bucket_face is None
    assert v.bucket_prev is None
    assert v.bucket_next is None


def test_rebucket_after_split_zeros_dead_face_bookkeeping():
    points = [Point(0.0, 0.0), Point(0.3, 0.2), Point(-0.4, 0.1)]
    mesh = Mesh()
    sf = mesh.init_super_triangle(points)
    seed(mesh, sf)

    new_faces = mesh.split_face_3(sf, 0)
    rebucket_after_split(mesh, sf, new_faces, 0)

    assert mesh.faces[sf].bucket_head is None
    assert mesh.faces[sf].bucket_size == 0


def test_rebucket_after_split_raises_on_spoke():
    points = [
        Point(0.0, 0.0),
        Point(0.0, 0.5),
    ]
    mesh = Mesh()
    sf = mesh.init_super_triangle(points)
    seed(mesh, sf)

    new_faces = mesh.split_face_3(sf, 0)
    with pytest.raises(ValueError, match="spoke"):
        rebucket_after_split(mesh, sf, new_faces, 0)


def _build_kite_mesh(a_xy, b_xy, p_xy, d_xy):
    mesh = Mesh()
    a = mesh._add_vertex(*a_xy)
    b = mesh._add_vertex(*b_xy)
    p = mesh._add_vertex(*p_xy)
    d = mesh._add_vertex(*d_xy)

    f1, f2, outer = 0, 1, 2
    he_ab, he_bp, he_pa = 0, 1, 2
    he_ba, he_ad, he_db = 3, 4, 5
    he_pb, he_ap, he_da, he_bd = 6, 7, 8, 9

    mesh.half_edges += [
        HalfEdge(id=he_ab, origin=a, twin=he_ba, next=he_bp, face=f1),
        HalfEdge(id=he_bp, origin=b, twin=he_pb, next=he_pa, face=f1),
        HalfEdge(id=he_pa, origin=p, twin=he_ap, next=he_ab, face=f1),
        HalfEdge(id=he_ba, origin=b, twin=he_ab, next=he_ad, face=f2),
        HalfEdge(id=he_ad, origin=a, twin=he_da, next=he_db, face=f2),
        HalfEdge(id=he_db, origin=d, twin=he_bd, next=he_ba, face=f2),
        HalfEdge(id=he_pb, origin=p, twin=he_bp, next=he_bd, face=outer),
        HalfEdge(id=he_ap, origin=a, twin=he_pa, next=he_pb, face=outer),
        HalfEdge(id=he_da, origin=d, twin=he_ad, next=he_ap, face=outer),
        HalfEdge(id=he_bd, origin=b, twin=he_db, next=he_da, face=outer),
    ]
    mesh.faces += [
        Face(id=f1, outer_edge=he_ab),
        Face(id=f2, outer_edge=he_ba),
        Face(id=outer, outer_edge=he_pb, is_outer=True),
    ]
    mesh.vertices[a].incident_edge = he_ab
    mesh.vertices[b].incident_edge = he_ba
    mesh.vertices[p].incident_edge = he_pa
    mesh.vertices[d].incident_edge = he_db
    assert_invariants(mesh)
    return mesh, he_ab


def test_rebucket_after_flip_classifies_correctly():
    mesh, he_ab = _build_kite_mesh((0, 0), (4, 0), (2, 2), (2, -2))
    f1, f2 = 0, 1

    q_ul = mesh._add_vertex(1.5, 0.5)
    q_ur = mesh._add_vertex(2.5, 0.5)
    q_ll = mesh._add_vertex(1.5, -0.5)
    q_lr = mesh._add_vertex(2.5, -0.5)

    _link(mesh, f1, q_ul)
    _link(mesh, f1, q_ur)
    _link(mesh, f2, q_ll)
    _link(mesh, f2, q_lr)
    assert_bucket_invariants(mesh)

    f_apd, f_pbd = mesh.flip_edge(he_ab)
    rebucket_after_flip(mesh, (f1, f2), (f_apd, f_pbd))

    assert mesh.vertices[q_ul].bucket_face == f_apd
    assert mesh.vertices[q_ll].bucket_face == f_apd
    assert mesh.vertices[q_ur].bucket_face == f_pbd
    assert mesh.vertices[q_lr].bucket_face == f_pbd

    assert_invariants(mesh)
    assert_bucket_invariants(mesh)


def test_rebucket_after_flip_zeros_dead_face_bookkeeping():
    mesh, he_ab = _build_kite_mesh((0, 0), (4, 0), (2, 2), (2, -2))
    f1, f2 = 0, 1
    q = mesh._add_vertex(1.5, 0.5)
    _link(mesh, f1, q)

    f_apd, f_pbd = mesh.flip_edge(he_ab)
    rebucket_after_flip(mesh, (f1, f2), (f_apd, f_pbd))

    for old in (f1, f2):
        assert mesh.faces[old].bucket_head is None
        assert mesh.faces[old].bucket_size == 0


def test_rebucket_after_flip_raises_on_diagonal():
    mesh, he_ab = _build_kite_mesh((0, 0), (4, 0), (2, 2), (2, -2))
    q = mesh._add_vertex(2.0, 0.5)
    _link(mesh, 0, q)

    f_apd, f_pbd = mesh.flip_edge(he_ab)
    with pytest.raises(ValueError, match="diagonal"):
        rebucket_after_flip(mesh, (0, 1), (f_apd, f_pbd))


def test_link_rejects_dead_face():
    mesh = Mesh()
    sf = mesh.init_super_triangle([Point(0.0, 0.0)])
    mesh.faces[sf].alive = False
    with pytest.raises(ValueError, match="dead"):
        _link(mesh, sf, 0)


def test_link_rejects_outer_face():
    mesh = Mesh()
    mesh.init_super_triangle([Point(0.0, 0.0)])
    outer = next(f.id for f in mesh.faces if f.is_outer)
    with pytest.raises(ValueError, match="outer"):
        _link(mesh, outer, 0)


def test_link_rejects_already_bucketed():
    mesh = Mesh()
    sf = mesh.init_super_triangle([Point(0.0, 0.0)])
    seed(mesh, sf)
    with pytest.raises(ValueError, match="already in bucket"):
        _link(mesh, sf, 0)


def test_link_rejects_inserted_vertex():
    mesh = Mesh()
    sf = mesh.init_super_triangle([Point(0.0, 0.0)])
    with pytest.raises(ValueError, match="already inserted"):
        _link(mesh, sf, 3)


def test_unlink_rejects_unbucketed_vertex():
    mesh = Mesh()
    mesh.init_super_triangle([Point(0.0, 0.0)])
    with pytest.raises(ValueError, match="not in any bucket"):
        _unlink(mesh, 0)


def test_link_unlink_round_trip_keeps_invariants():
    points = [Point(0.0, 0.0), Point(0.2, 0.3), Point(-0.4, 0.1)]
    mesh = Mesh()
    sf = mesh.init_super_triangle(points)
    seed(mesh, sf)
    assert_bucket_invariants(mesh)

    for vid in (1, 0, 2):
        _unlink(mesh, vid)
        _link(mesh, sf, vid)

    assert_bucket_invariants(mesh)


def test_property_random_splits_with_bucketing():
    rng = random.Random(2026)
    n = 30
    points = [Point(rng.uniform(0.0, 1.0), rng.uniform(0.0, 1.0)) for _ in range(n)]

    mesh = Mesh()
    sf = mesh.init_super_triangle(points)
    seed(mesh, sf)
    assert_invariants(mesh)
    assert_bucket_invariants(mesh)

    insertion_order = list(range(n))
    rng.shuffle(insertion_order)

    for vid in insertion_order:
        f = locate(mesh, vid)
        new_faces = mesh.split_face_3(f, vid)
        rebucket_after_split(mesh, f, new_faces, vid)
        assert_invariants(mesh)
        assert_bucket_invariants(mesh)

    for vid in range(n):
        v = mesh.vertices[vid]
        assert v.incident_edge is not None
        assert v.bucket_face is None

    for f in mesh.alive_faces():
        assert f.bucket_head is None
        assert f.bucket_size == 0
