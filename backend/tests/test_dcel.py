import pytest

from backend.dcel import Mesh, assert_invariants
from backend.geometry import Point


def _three_ccw_vertices(mesh: Mesh) -> tuple[int, int, int]:
    a = mesh._add_vertex(0.0, 0.0)
    b = mesh._add_vertex(1.0, 0.0)
    c = mesh._add_vertex(0.0, 1.0)
    return a, b, c


def test_make_triangle_creates_two_faces_and_six_half_edges():
    mesh = Mesh()
    a, b, c = _three_ccw_vertices(mesh)

    inner = mesh.make_triangle(a, b, c)

    assert len(mesh.faces) == 2
    assert len(mesh.half_edges) == 6
    assert mesh.faces[inner].is_outer is False
    other = 1 - inner
    assert mesh.faces[other].is_outer is True
    assert_invariants(mesh)


def test_make_triangle_sets_vertex_incident_edges():
    mesh = Mesh()
    a, b, c = _three_ccw_vertices(mesh)
    mesh.make_triangle(a, b, c)

    for vid in (a, b, c):
        v = mesh.vertices[vid]
        assert v.incident_edge is not None
        assert mesh.half_edges[v.incident_edge].origin == vid


def test_make_triangle_inner_cycle_is_ccw():
    mesh = Mesh()
    a, b, c = _three_ccw_vertices(mesh)
    inner = mesh.make_triangle(a, b, c)

    f = mesh.faces[inner]
    he0 = mesh.half_edges[f.outer_edge]
    he1 = mesh.half_edges[he0.next]
    he2 = mesh.half_edges[he1.next]

    assert mesh.half_edges[he2.next].id == he0.id
    origins = (he0.origin, he1.origin, he2.origin)
    assert set(origins) == {a, b, c}


def test_make_triangle_outer_face_is_reverse_cycle():
    mesh = Mesh()
    a, b, c = _three_ccw_vertices(mesh)
    inner = mesh.make_triangle(a, b, c)

    outer = mesh.faces[1 - inner]
    he0 = mesh.half_edges[outer.outer_edge]
    he1 = mesh.half_edges[he0.next]
    he2 = mesh.half_edges[he1.next]

    assert mesh.half_edges[he2.next].id == he0.id
    assert {he0.origin, he1.origin, he2.origin} == {a, b, c}
    assert mesh.half_edges[he0.twin].face == inner
    assert mesh.half_edges[he1.twin].face == inner
    assert mesh.half_edges[he2.twin].face == inner


def test_make_triangle_rejects_cw():
    mesh = Mesh()
    a = mesh._add_vertex(0.0, 0.0)
    b = mesh._add_vertex(0.0, 1.0)
    c = mesh._add_vertex(1.0, 0.0)
    with pytest.raises(ValueError, match="CCW"):
        mesh.make_triangle(a, b, c)


def test_make_triangle_rejects_collinear():
    mesh = Mesh()
    a = mesh._add_vertex(0.0, 0.0)
    b = mesh._add_vertex(1.0, 0.0)
    c = mesh._add_vertex(2.0, 0.0)
    with pytest.raises(ValueError, match="CCW"):
        mesh.make_triangle(a, b, c)


def test_make_triangle_rejects_already_connected():
    mesh = Mesh()
    a, b, c = _three_ccw_vertices(mesh)
    mesh.make_triangle(a, b, c)
    d = mesh._add_vertex(2.0, 2.0)
    with pytest.raises(ValueError, match="unconnected"):
        mesh.make_triangle(a, b, d)


def test_init_super_triangle_basic():
    mesh = Mesh()
    points = [Point(0.5, 0.5), Point(0.3, 0.7), Point(0.8, 0.2)]
    super_face = mesh.init_super_triangle(points)

    assert len(mesh.vertices) == 6
    assert all(not v.is_ghost for v in mesh.vertices[:3])
    assert all(v.is_ghost for v in mesh.vertices[3:])

    assert all(v.incident_edge is None for v in mesh.vertices[:3])
    assert all(v.incident_edge is not None for v in mesh.vertices[3:])

    assert mesh.faces[super_face].is_ghost is True
    assert mesh.faces[super_face].is_outer is False
    outer = next(f for f in mesh.faces if f.is_outer)
    assert outer.is_ghost is False

    assert_invariants(mesh)


def test_init_super_triangle_contains_all_inputs():
    from backend.geometry import orient2d

    mesh = Mesh()
    points = [Point(0.5, 0.5), Point(0.3, 0.7), Point(0.8, 0.2),
              Point(-0.2, 0.4), Point(1.3, -0.1)]
    super_face = mesh.init_super_triangle(points)

    f = mesh.faces[super_face]
    he0 = mesh.half_edges[f.outer_edge]
    he1 = mesh.half_edges[he0.next]
    he2 = mesh.half_edges[he1.next]
    corners = [mesh._vertex_point(he.origin) for he in (he0, he1, he2)]

    for i, p in enumerate(points):
        for k in range(3):
            a, b = corners[k], corners[(k + 1) % 3]
            assert orient2d(a, b, p) == 1, (
                f"point {i} not strictly inside super-triangle (edge {k})"
            )


def test_init_super_triangle_rejects_empty_input():
    mesh = Mesh()
    with pytest.raises(ValueError, match="at least one"):
        mesh.init_super_triangle([])


def test_init_super_triangle_rejects_non_empty_mesh():
    mesh = Mesh()
    mesh.init_super_triangle([Point(0.0, 0.0)])
    with pytest.raises(ValueError, match="must be empty"):
        mesh.init_super_triangle([Point(1.0, 1.0)])


def test_init_super_triangle_handles_single_point():
    mesh = Mesh()
    mesh.init_super_triangle([Point(0.0, 0.0)])
    assert_invariants(mesh)


def test_alive_faces_skips_tombstones():
    mesh = Mesh()
    mesh.init_super_triangle([Point(0.0, 0.0)])
    assert len(list(mesh.alive_faces())) == 2

    mesh.faces[0].alive = False
    alive = list(mesh.alive_faces())
    assert len(alive) == 1
    assert alive[0].id == 1


def test_split_face_3_basic_structure():
    mesh = Mesh()
    super_face = mesh.init_super_triangle([Point(0.0, 0.0)])
    n_he_before = len(mesh.half_edges)
    n_face_before = len(mesh.faces)

    new_faces = mesh.split_face_3(super_face, 0)

    assert len(new_faces) == 3
    assert len(mesh.half_edges) == n_he_before + 6
    assert len(mesh.faces) == n_face_before + 3

    assert mesh.faces[super_face].alive is False
    for fid in new_faces:
        assert mesh.faces[fid].alive is True

    assert mesh.vertices[0].incident_edge is not None
    assert mesh.half_edges[mesh.vertices[0].incident_edge].origin == 0

    assert_invariants(mesh)


def test_split_face_3_returns_correct_face_layout():
    mesh = Mesh()
    super_face = mesh.init_super_triangle([Point(0.0, 0.0)])
    a, b, c = mesh.face_vertices(super_face)

    f_abv, f_bcv, f_cav = mesh.split_face_3(super_face, 0)

    assert set(mesh.face_vertices(f_abv)) == {a, b, 0}
    assert set(mesh.face_vertices(f_bcv)) == {b, c, 0}
    assert set(mesh.face_vertices(f_cav)) == {c, a, 0}

    for new_fid, (u, v) in zip(
        (f_abv, f_bcv, f_cav),
        ((a, b), (b, c), (c, a)),
    ):
        he = mesh.half_edges[mesh.faces[new_fid].outer_edge]
        assert he.origin == u
        assert mesh.half_edges[he.next].origin == v


def test_split_face_3_chained_splits():
    mesh = Mesh()
    super_face = mesh.init_super_triangle([Point(0.1, 0.1), Point(0.4, 0.4)])

    f0, f1, f2 = mesh.split_face_3(super_face, 0)
    assert_invariants(mesh)

    target = _locate_alive_face(mesh, mesh._vertex_point(1))
    mesh.split_face_3(target, 1)
    assert_invariants(mesh)

    assert mesh.vertices[0].incident_edge is not None
    assert mesh.vertices[1].incident_edge is not None

    alive = list(mesh.alive_faces())
    assert len(alive) == 6


def test_split_face_3_ghost_inheritance():
    mesh = Mesh()
    super_face = mesh.init_super_triangle([Point(0.0, 0.0)])
    new_faces = mesh.split_face_3(super_face, 0)

    for fid in new_faces:
        assert mesh.faces[fid].is_ghost is True


def test_split_face_3_rejects_dead_face():
    mesh = Mesh()
    super_face = mesh.init_super_triangle([Point(0.0, 0.0), Point(0.2, 0.2)])
    mesh.split_face_3(super_face, 0)
    with pytest.raises(ValueError, match="dead"):
        mesh.split_face_3(super_face, 1)


def test_split_face_3_rejects_outer_face():
    mesh = Mesh()
    mesh.init_super_triangle([Point(0.0, 0.0)])
    outer = next(f for f in mesh.faces if f.is_outer)
    with pytest.raises(ValueError, match="outer"):
        mesh.split_face_3(outer.id, 0)


def test_split_face_3_rejects_already_inserted_vertex():
    mesh = Mesh()
    super_face = mesh.init_super_triangle([Point(0.0, 0.0)])
    mesh.split_face_3(super_face, 0)
    target = next(f.id for f in mesh.alive_faces() if not f.is_outer)
    with pytest.raises(ValueError, match="already inserted"):
        mesh.split_face_3(target, 0)


def _build_kite(a_xy, b_xy, p_xy, d_xy) -> tuple[Mesh, int]:
    from backend.dcel.records import Face, HalfEdge

    mesh = Mesh()
    a = mesh._add_vertex(*a_xy)
    b = mesh._add_vertex(*b_xy)
    p = mesh._add_vertex(*p_xy)
    d = mesh._add_vertex(*d_xy)

    f1, f2, outer = 0, 1, 2
    he_ab, he_bp, he_pa = 0, 1, 2
    he_ba, he_ad, he_db = 3, 4, 5
    he_pb, he_ap, he_da, he_bd = 6, 7, 8, 9

    mesh.half_edges.append(HalfEdge(id=he_ab, origin=a, twin=he_ba, next=he_bp, face=f1))
    mesh.half_edges.append(HalfEdge(id=he_bp, origin=b, twin=he_pb, next=he_pa, face=f1))
    mesh.half_edges.append(HalfEdge(id=he_pa, origin=p, twin=he_ap, next=he_ab, face=f1))
    mesh.half_edges.append(HalfEdge(id=he_ba, origin=b, twin=he_ab, next=he_ad, face=f2))
    mesh.half_edges.append(HalfEdge(id=he_ad, origin=a, twin=he_da, next=he_db, face=f2))
    mesh.half_edges.append(HalfEdge(id=he_db, origin=d, twin=he_bd, next=he_ba, face=f2))
    mesh.half_edges.append(HalfEdge(id=he_pb, origin=p, twin=he_bp, next=he_bd, face=outer))
    mesh.half_edges.append(HalfEdge(id=he_ap, origin=a, twin=he_pa, next=he_pb, face=outer))
    mesh.half_edges.append(HalfEdge(id=he_da, origin=d, twin=he_ad, next=he_ap, face=outer))
    mesh.half_edges.append(HalfEdge(id=he_bd, origin=b, twin=he_db, next=he_da, face=outer))

    mesh.faces.append(Face(id=f1, outer_edge=he_ab))
    mesh.faces.append(Face(id=f2, outer_edge=he_ba))
    mesh.faces.append(Face(id=outer, outer_edge=he_pb, is_outer=True))

    mesh.vertices[a].incident_edge = he_ab
    mesh.vertices[b].incident_edge = he_ba
    mesh.vertices[p].incident_edge = he_pa
    mesh.vertices[d].incident_edge = he_db

    assert_invariants(mesh)
    return mesh, he_ab


def test_kite_fixture_passes_invariants():
    mesh, _ = _build_kite((0, 0), (2, 0), (1, 1), (1, -1))
    assert_invariants(mesh)


def test_flip_edge_basic_structure():
    mesh, he_ab = _build_kite((0, 0), (2, 0), (1, 1), (1, -1))
    a, b, p, d = 0, 1, 2, 3
    f1, f2 = 0, 1
    n_he_before = len(mesh.half_edges)
    n_face_before = len(mesh.faces)

    f_apd, f_pbd = mesh.flip_edge(he_ab)

    assert len(mesh.half_edges) == n_he_before + 2
    assert len(mesh.faces) == n_face_before + 2
    assert mesh.faces[f1].alive is False
    assert mesh.faces[f2].alive is False
    assert mesh.faces[f_apd].alive is True
    assert mesh.faces[f_pbd].alive is True

    assert set(mesh.face_vertices(f_apd)) == {a, p, d}
    assert set(mesh.face_vertices(f_pbd)) == {b, p, d}

    assert_invariants(mesh)


def test_flip_edge_returned_outer_edges():
    mesh, he_ab = _build_kite((0, 0), (2, 0), (1, 1), (1, -1))
    a, b, d = 0, 1, 3

    f_apd, f_pbd = mesh.flip_edge(he_ab)

    he_ad = mesh.half_edges[mesh.faces[f_apd].outer_edge]
    assert he_ad.origin == a
    assert mesh.half_edges[he_ad.next].origin == d

    he_db = mesh.half_edges[mesh.faces[f_pbd].outer_edge]
    assert he_db.origin == d
    assert mesh.half_edges[he_db.next].origin == b


def test_flip_edge_repoints_vertex_incident_edge():
    mesh, he_ab = _build_kite((0, 0), (2, 0), (1, 1), (1, -1))
    a, b = 0, 1

    assert mesh.vertices[a].incident_edge == he_ab
    he_ba = mesh.half_edges[he_ab].twin
    assert mesh.vertices[b].incident_edge == he_ba

    mesh.flip_edge(he_ab)

    he_a = mesh.half_edges[mesh.vertices[a].incident_edge]
    assert he_a.origin == a
    assert mesh.faces[he_a.face].alive

    he_b = mesh.half_edges[mesh.vertices[b].incident_edge]
    assert he_b.origin == b
    assert mesh.faces[he_b.face].alive


def test_flip_edge_rejects_boundary():
    mesh, he_ab = _build_kite((0, 0), (2, 0), (1, 1), (1, -1))
    he_pa = mesh.half_edges[he_ab].next
    he_pa = mesh.half_edges[he_pa].next
    assert mesh.is_boundary(he_pa)
    with pytest.raises(ValueError, match="boundary"):
        mesh.flip_edge(he_pa)


def test_flip_edge_rejects_dead_face():
    mesh, he_ab = _build_kite((0, 0), (2, 0), (1, 1), (1, -1))
    mesh.flip_edge(he_ab)
    with pytest.raises(ValueError, match="dead"):
        mesh.flip_edge(he_ab)


def test_flip_edge_twice_restores_topology():
    mesh, he_ab = _build_kite((0, 0), (2, 0), (1, 1), (1, -1))
    f_apd, f_pbd = mesh.flip_edge(he_ab)

    he_ad = mesh.faces[f_apd].outer_edge
    he_dp = mesh.half_edges[he_ad].next
    f_dpb, f_pdb_new = mesh.flip_edge(he_dp)

    alive = [f for f in mesh.alive_faces() if not f.is_outer]
    assert len(alive) == 2
    vertex_sets = {frozenset(mesh.face_vertices(f.id)) for f in alive}
    assert vertex_sets == {frozenset({0, 1, 2}), frozenset({0, 1, 3})}

    assert_invariants(mesh)


def test_face_vertices_returns_ccw_cycle():
    mesh = Mesh()
    super_face = mesh.init_super_triangle([Point(0.0, 0.0)])
    verts = mesh.face_vertices(super_face)

    from backend.geometry import orient2d
    pts = [mesh._vertex_point(v) for v in verts]
    assert orient2d(*pts) == 1
    assert all(mesh.vertices[v].is_ghost for v in verts)


def test_opposite_vertex():
    mesh, he_ab = _build_kite((0, 0), (2, 0), (1, 1), (1, -1))
    assert mesh.opposite_vertex(he_ab) == 2
    he_ba = mesh.half_edges[he_ab].twin
    assert mesh.opposite_vertex(he_ba) == 3


def test_is_boundary():
    mesh, he_ab = _build_kite((0, 0), (2, 0), (1, 1), (1, -1))
    assert mesh.is_boundary(he_ab) is False
    he_pb = 6
    assert mesh.is_boundary(he_pb) is True
    he_bp = mesh.half_edges[he_ab].next
    assert mesh.is_boundary(he_bp) is True


def test_walk_face_yields_three_in_cycle():
    mesh = Mesh()
    super_face = mesh.init_super_triangle([Point(0.0, 0.0)])
    he_ids = list(mesh.walk_face(super_face))
    assert len(he_ids) == 3
    for i, he_id in enumerate(he_ids):
        assert mesh.half_edges[he_id].next == he_ids[(i + 1) % 3]


def test_walk_around_vertex_interior():
    mesh = Mesh()
    super_face = mesh.init_super_triangle([Point(0.5, 0.5)])
    mesh.split_face_3(super_face, 0)

    he_ids = list(mesh.walk_around_vertex(0))
    assert len(he_ids) == 3
    for he_id in he_ids:
        assert mesh.half_edges[he_id].origin == 0


def test_walk_around_vertex_boundary():
    mesh = Mesh()
    mesh.init_super_triangle([Point(0.5, 0.5)])
    he_ids = list(mesh.walk_around_vertex(3))
    assert len(he_ids) == 2
    for he_id in he_ids:
        assert mesh.half_edges[he_id].origin == 3


def test_walk_around_vertex_uninserted_yields_nothing():
    mesh = Mesh()
    mesh.init_super_triangle([Point(0.5, 0.5)])
    assert list(mesh.walk_around_vertex(0)) == []


def _locate_alive_face(mesh: Mesh, point: Point) -> int:
    from backend.geometry import orient2d
    for f in mesh.alive_faces():
        if f.is_outer:
            continue
        a, b, c = mesh.face_vertices(f.id)
        pa = mesh._vertex_point(a)
        pb = mesh._vertex_point(b)
        pc = mesh._vertex_point(c)
        if (
            orient2d(pa, pb, point) > 0
            and orient2d(pb, pc, point) > 0
            and orient2d(pc, pa, point) > 0
        ):
            return f.id
    raise AssertionError(f"no alive face strictly contains {point}")


def test_property_random_splits_preserve_invariants():
    import random

    rng = random.Random(2026)
    n = 50
    points = [Point(rng.uniform(0.0, 1.0), rng.uniform(0.0, 1.0)) for _ in range(n)]

    mesh = Mesh()
    mesh.init_super_triangle(points)
    assert_invariants(mesh)

    insertion_order = list(range(n))
    rng.shuffle(insertion_order)

    for vid in insertion_order:
        f = _locate_alive_face(mesh, mesh._vertex_point(vid))
        mesh.split_face_3(f, vid)
        assert_invariants(mesh)

    for vid in range(n):
        assert mesh.vertices[vid].incident_edge is not None

    alive = list(mesh.alive_faces())
    assert len(alive) == 1 + 2 * n + 1
