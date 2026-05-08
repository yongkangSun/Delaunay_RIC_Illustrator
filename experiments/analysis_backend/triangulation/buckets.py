from typing import TYPE_CHECKING

from ..dcel.mesh import Mesh
from ..geometry import orient2d

if TYPE_CHECKING:
    from .trace import TraceRecorder


def seed(mesh: Mesh, super_face_id: int) -> None:
    for v in mesh.vertices:
        if v.is_ghost or v.incident_edge is not None:
            continue
        _link(mesh, super_face_id, v.id)


def locate(mesh: Mesh, vertex_id: int) -> int:
    v = mesh.vertices[vertex_id]
    if v.bucket_face is None:
        raise ValueError(
            f"locate: vertex {vertex_id} is not in any bucket"
        )
    return v.bucket_face


def rebucket_after_split(
    mesh: Mesh,
    old_face_id: int,
    new_faces: tuple[int, int, int],
    inserted_vertex_id: int,
    recorder: "TraceRecorder | None" = None,
) -> None:
    f_abv, f_bcv, f_cav = new_faces
    v = inserted_vertex_id

    a = mesh.half_edges[mesh.faces[f_abv].outer_edge].origin
    b = mesh.half_edges[mesh.faces[f_bcv].outer_edge].origin
    c = mesh.half_edges[mesh.faces[f_cav].outer_edge].origin

    a_pt = mesh._vertex_point(a)
    b_pt = mesh._vertex_point(b)
    c_pt = mesh._vertex_point(c)
    v_pt = mesh._vertex_point(v)

    moves: list[tuple[int, int]] = []

    q = mesh.faces[old_face_id].bucket_head
    while q is not None:
        next_q = mesh.vertices[q].bucket_next

        if q == v:
            _unlink(mesh, q)
        else:
            q_pt = mesh._vertex_point(q)
            sa = orient2d(v_pt, a_pt, q_pt)
            sb = orient2d(v_pt, b_pt, q_pt)
            sc = orient2d(v_pt, c_pt, q_pt)

            if sa > 0 and sb < 0:
                target = f_abv
            elif sb > 0 and sc < 0:
                target = f_bcv
            elif sc > 0 and sa < 0:
                target = f_cav
            else:
                raise ValueError(
                    f"rebucket_after_split: vertex {q} lies on a spoke "
                    f"from inserted vertex {v} "
                    f"(orient2d signs sa={sa}, sb={sb}, sc={sc})"
                )

            _unlink(mesh, q)
            _link(mesh, target, q)
            moves.append((q, target))

        q = next_q

    mesh.faces[old_face_id].bucket_head = None
    mesh.faces[old_face_id].bucket_size = 0

    if recorder is not None:
        recorder.rebucket_after_split(old_face_id, moves)


def rebucket_after_flip(
    mesh: Mesh,
    old_faces: tuple[int, int],
    new_faces: tuple[int, int],
    recorder: "TraceRecorder | None" = None,
) -> None:
    f1, f2 = old_faces
    f_apd, f_pbd = new_faces

    he_ad = mesh.half_edges[mesh.faces[f_apd].outer_edge]
    he_dp = mesh.half_edges[he_ad.next]
    he_pa = mesh.half_edges[he_dp.next]
    a = he_ad.origin
    d = he_dp.origin
    p = he_pa.origin

    a_pt = mesh._vertex_point(a)
    p_pt = mesh._vertex_point(p)
    d_pt = mesh._vertex_point(d)

    side_a = orient2d(p_pt, d_pt, a_pt)
    if side_a == 0:
        raise ValueError(
            "rebucket_after_flip: a is collinear with p, d"
        )

    moves: list[tuple[int, int]] = []
    for old_face_id in (f1, f2):
        q = mesh.faces[old_face_id].bucket_head
        while q is not None:
            next_q = mesh.vertices[q].bucket_next

            q_pt = mesh._vertex_point(q)
            side_q = orient2d(p_pt, d_pt, q_pt)
            if side_q == 0:
                raise ValueError(
                    f"rebucket_after_flip: vertex {q} lies on the new diagonal pd"
                )

            target = f_apd if side_a * side_q > 0 else f_pbd
            _unlink(mesh, q)
            _link(mesh, target, q)
            moves.append((q, target))

            q = next_q

        mesh.faces[old_face_id].bucket_head = None
        mesh.faces[old_face_id].bucket_size = 0

    if recorder is not None:
        recorder.rebucket_after_flip(old_faces, moves)


def _link(mesh: Mesh, face_id: int, vertex_id: int) -> None:
    face = mesh.faces[face_id]
    if not face.alive:
        raise ValueError(f"_link: face {face_id} is dead")
    if face.is_outer:
        raise ValueError(f"_link: cannot link into outer face {face_id}")

    v = mesh.vertices[vertex_id]
    if v.bucket_face is not None:
        raise ValueError(
            f"_link: vertex {vertex_id} already in bucket {v.bucket_face}"
        )
    if v.incident_edge is not None:
        raise ValueError(
            f"_link: vertex {vertex_id} is already inserted"
        )

    head = face.bucket_head
    v.bucket_face = face_id
    v.bucket_prev = None
    v.bucket_next = head
    if head is not None:
        mesh.vertices[head].bucket_prev = vertex_id
    face.bucket_head = vertex_id
    face.bucket_size += 1


def _unlink(mesh: Mesh, vertex_id: int) -> None:
    v = mesh.vertices[vertex_id]
    if v.bucket_face is None:
        raise ValueError(
            f"_unlink: vertex {vertex_id} is not in any bucket"
        )

    face = mesh.faces[v.bucket_face]
    prev_id = v.bucket_prev
    next_id = v.bucket_next

    if prev_id is not None:
        mesh.vertices[prev_id].bucket_next = next_id
    else:
        face.bucket_head = next_id

    if next_id is not None:
        mesh.vertices[next_id].bucket_prev = prev_id

    v.bucket_face = None
    v.bucket_prev = None
    v.bucket_next = None
    face.bucket_size -= 1
