from typing import TYPE_CHECKING

from ..dcel.mesh import Mesh
from ..geometry import orient2d
from .ric import _swap_test_loop

if TYPE_CHECKING:
    from .trace import TraceRecorder


def cleanup_non_convex_hull(
    mesh: Mesh,
    recorder: "TraceRecorder | None" = None,
) -> int:
    flips = 0
    safety = max(1000, 10 * len(mesh.vertices))
    while True:
        bump = _find_simple_bump(mesh)
        if bump is None:
            return flips
        a, c, he_b_to_ghost_id = bump

        if recorder is not None:
            pre_he = mesh.half_edges[he_b_to_ghost_id]
            pre_a = pre_he.origin
            pre_b = mesh.half_edges[pre_he.next].origin
            pre_p = mesh.opposite_vertex(he_b_to_ghost_id)
            pre_d = mesh.opposite_vertex(pre_he.twin)
            pre_old_faces = (pre_he.face, mesh.half_edges[pre_he.twin].face)

        f_apd, f_pbd = mesh.flip_edge(he_b_to_ghost_id)
        flips += 1

        if recorder is not None:
            new_faces_for_event = [
                (f_apd, mesh.face_vertices(f_apd)),
                (f_pbd, mesh.face_vertices(f_pbd)),
            ]
            recorder.flip(
                old_diagonal=(pre_a, pre_b),
                new_diagonal=(pre_p, pre_d),
                old_face_ids=pre_old_faces,
                new_faces=new_faces_for_event,
            )

        outer_edge_id = mesh.faces[f_apd].outer_edge
        next_id = mesh.half_edges[outer_edge_id].next
        next_next_id = mesh.half_edges[next_id].next
        _swap_test_loop(mesh, [outer_edge_id, next_next_id], recorder=recorder)

        if flips > safety:
            raise RuntimeError(
                f"cleanup_non_convex_hull: too many iterations ({flips})"
            )


def _find_simple_bump(mesh: Mesh) -> tuple[int, int, int] | None:
    for v in mesh.vertices:
        if v.is_ghost:
            continue
        if v.incident_edge is None:
            continue
        info = _hull_neighbors_simple_wedge(mesh, v.id)
        if info is None:
            continue
        a, c, he_b_to_ghost_id = info
        if (
            orient2d(
                mesh._vertex_point(a),
                mesh._vertex_point(v.id),
                mesh._vertex_point(c),
            )
            <= 0
        ):
            return (a, c, he_b_to_ghost_id)
    return None


def _hull_neighbors_simple_wedge(
    mesh: Mesh, b: int
) -> tuple[int, int, int] | None:
    he_ids = list(mesh.walk_around_vertex(b))
    n = len(he_ids)
    if n == 0:
        return None

    in_real = []
    for he_id in he_ids:
        f = mesh.faces[mesh.half_edges[he_id].face]
        in_real.append(f.alive and not f.is_outer and not f.is_ghost)

    real_count = sum(1 for x in in_real if x)
    if real_count == 0 or real_count == n:
        return None

    trans = None
    for i in range(n):
        if in_real[i] and not in_real[(i + 1) % n]:
            trans = i
            break
    if trans is None:
        return None

    ghost_block: list[int] = []
    j = (trans + 1) % n
    while not in_real[j]:
        ghost_block.append(j)
        j = (j + 1) % n
        if j == (trans + 1) % n:
            return None

    if len(ghost_block) != 2:
        return None

    transitions_real_to_ghost = sum(
        1
        for i in range(n)
        if in_real[i] and not in_real[(i + 1) % n]
    )
    if transitions_real_to_ghost != 1:
        return None

    he_C = mesh.half_edges[he_ids[trans]]
    c = mesh.half_edges[he_C.next].origin

    he_A = mesh.half_edges[he_ids[ghost_block[1]]]
    a = mesh.half_edges[he_A.next].origin

    he_b_to_ghost_id = he_ids[ghost_block[0]]
    dest = mesh.half_edges[mesh.half_edges[he_b_to_ghost_id].next].origin
    if not mesh.vertices[dest].is_ghost:
        return None
    if mesh.vertices[a].is_ghost or mesh.vertices[c].is_ghost:
        return None
    if a == c:
        return None

    return (a, c, he_b_to_ghost_id)
