import random
from typing import TYPE_CHECKING

from ..dcel import Mesh
from ..geometry import Point, circumcircle, in_circle
from .buckets import locate, rebucket_after_flip, rebucket_after_split, seed

if TYPE_CHECKING:
    from .trace import TraceRecorder


def triangulate(
    points: list[Point],
    rng_seed: int | None = None,
    strip_ghosts: bool = True,
    recorder: "TraceRecorder | None" = None,
) -> Mesh:
    if not points:
        raise ValueError("triangulate: need at least one input point")

    mesh = Mesh()
    super_face = mesh.init_super_triangle(points)
    seed(mesh, super_face)

    rng = random.Random(rng_seed)
    insertion_order = list(range(len(points)))
    rng.shuffle(insertion_order)

    for v in insertion_order:
        insert(mesh, v, recorder=recorder)

    from .hull_cleanup import cleanup_non_convex_hull
    if recorder is not None:
        recorder.begin_hull_cleanup()
    cleanup_non_convex_hull(mesh, recorder=recorder)

    if strip_ghosts:
        mesh.strip_ghost_faces(recorder=recorder)

    return mesh


def insert(
    mesh: Mesh,
    vertex_id: int,
    recorder: "TraceRecorder | None" = None,
) -> None:
    if recorder is not None:
        v = mesh.vertices[vertex_id]
        recorder.begin_insert(vertex_id, (v.x, v.y))

    f = locate(mesh, vertex_id)

    if recorder is not None:
        old_face_vertices = mesh.face_vertices(f)

    new_faces = mesh.split_face_3(f, vertex_id)
    f_abv, f_bcv, f_cav = new_faces

    if recorder is not None:
        new_faces_for_event = [
            (f_abv, mesh.face_vertices(f_abv)),
            (f_bcv, mesh.face_vertices(f_bcv)),
            (f_cav, mesh.face_vertices(f_cav)),
        ]
        recorder.split3(f, old_face_vertices, new_faces_for_event)

    rebucket_after_split(mesh, f, new_faces, vertex_id, recorder=recorder)

    initial_suspects = [
        mesh.faces[f_abv].outer_edge,
        mesh.faces[f_bcv].outer_edge,
        mesh.faces[f_cav].outer_edge,
    ]
    _swap_test_loop(mesh, initial_suspects, recorder=recorder)


def _swap_test_loop(
    mesh: Mesh,
    initial_edges: list[int],
    recorder: "TraceRecorder | None" = None,
) -> None:
    stack = list(initial_edges)
    while stack:
        he_id = stack.pop()
        he = mesh.half_edges[he_id]

        if not mesh.faces[he.face].alive:
            continue
        if mesh.is_boundary(he_id):
            continue

        a = he.origin
        b = mesh.half_edges[he.next].origin
        p = mesh.opposite_vertex(he_id)
        d = mesh.opposite_vertex(he.twin)

        a_pt = mesh._vertex_point(a)
        b_pt = mesh._vertex_point(b)
        p_pt = mesh._vertex_point(p)
        d_pt = mesh._vertex_point(d)

        ic = in_circle(a_pt, b_pt, p_pt, d_pt)
        passed = ic <= 0

        if recorder is not None:
            circle = circumcircle(a_pt, b_pt, p_pt)
            recorder.incircle_test(he_id, a, b, p, d, circle, passed)

        if not passed:
            old_faces = (he.face, mesh.half_edges[he.twin].face)
            f_apd, f_pbd = mesh.flip_edge(he_id)

            if recorder is not None:
                new_faces_for_event = [
                    (f_apd, mesh.face_vertices(f_apd)),
                    (f_pbd, mesh.face_vertices(f_pbd)),
                ]
                recorder.flip(
                    old_diagonal=(a, b),
                    new_diagonal=(p, d),
                    old_face_ids=old_faces,
                    new_faces=new_faces_for_event,
                )

            rebucket_after_flip(mesh, old_faces, (f_apd, f_pbd), recorder=recorder)

            stack.append(mesh.faces[f_apd].outer_edge)
            stack.append(mesh.faces[f_pbd].outer_edge)
