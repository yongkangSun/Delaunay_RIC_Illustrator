from ..geometry import in_circle, orient2d
from .mesh import Mesh

_MAX_OUTER_CYCLE = 1_000_000


def assert_invariants(mesh: Mesh) -> None:
    n_he = len(mesh.half_edges)
    n_face = len(mesh.faces)

    for f in mesh.faces:
        if not f.alive:
            continue
        if not (0 <= f.outer_edge < n_he):
            raise AssertionError(f"face {f.id}.outer_edge {f.outer_edge} out of range")
        seed = mesh.half_edges[f.outer_edge]
        if seed.face != f.id:
            raise AssertionError(
                f"face {f.id}.outer_edge -> he {seed.id} whose face is {seed.face}"
            )

    for f in mesh.faces:
        if not f.alive:
            continue

        max_steps = _MAX_OUTER_CYCLE if f.is_outer else 4

        start = f.outer_edge
        he_id = start
        seen: list[int] = []

        closed = False
        for _ in range(max_steps):
            seen.append(he_id)
            he = mesh.half_edges[he_id]

            if not (0 <= he.face < n_face) or not mesh.faces[he.face].alive:
                raise AssertionError(f"he {he.id}.face {he.face} is dead or out of range")
            if he.face != f.id:
                raise AssertionError(
                    f"face {f.id} cycle: he {he.id}.face = {he.face}, expected {f.id}"
                )
            if not (0 <= he.twin < n_he):
                raise AssertionError(f"he {he.id}.twin {he.twin} out of range")
            twin = mesh.half_edges[he.twin]
            if twin.twin != he.id:
                raise AssertionError(
                    f"twin symmetry: he {he.id}.twin.twin = {twin.twin}, expected {he.id}"
                )
            if twin.origin == he.origin:
                raise AssertionError(
                    f"he {he.id} and its twin share origin {he.origin}"
                )
            if not (0 <= he.next < n_he):
                raise AssertionError(f"he {he.id}.next {he.next} out of range")
            next_he = mesh.half_edges[he.next]
            if next_he.origin != twin.origin:
                raise AssertionError(
                    f"origin chain: he {he.id}: next.origin={next_he.origin}, "
                    f"twin.origin={twin.origin}"
                )

            he_id = he.next
            if he_id == start:
                closed = True
                break

        if not closed:
            raise AssertionError(
                f"face {f.id} cycle did not close after {max_steps} steps"
            )
        if not f.is_outer and len(seen) != 3:
            raise AssertionError(
                f"face {f.id} cycle has length {len(seen)}, expected 3 (non-outer)"
            )

    for v in mesh.vertices:
        if v.incident_edge is None:
            continue
        if not (0 <= v.incident_edge < n_he):
            raise AssertionError(
                f"vertex {v.id}.incident_edge {v.incident_edge} out of range"
            )
        he = mesh.half_edges[v.incident_edge]
        if he.origin != v.id:
            raise AssertionError(
                f"vertex {v.id}.incident_edge -> he {he.id} with origin {he.origin}"
            )
        if not mesh.faces[he.face].alive:
            raise AssertionError(
                f"vertex {v.id}.incident_edge -> he {he.id} whose face is dead"
            )


def assert_bucket_invariants(mesh: Mesh) -> None:
    for v in mesh.vertices:
        if v.is_ghost:
            if v.bucket_face is not None:
                raise AssertionError(
                    f"ghost vertex {v.id} has bucket_face = {v.bucket_face}"
                )
            continue
        if v.incident_edge is not None:
            if v.bucket_face is not None:
                raise AssertionError(
                    f"inserted vertex {v.id} still has bucket_face "
                    f"= {v.bucket_face}"
                )
            continue
        if v.bucket_face is None:
            raise AssertionError(
                f"uninserted vertex {v.id} has no bucket_face"
            )
        f = mesh.faces[v.bucket_face]
        if not f.alive:
            raise AssertionError(
                f"vertex {v.id}.bucket_face = {v.bucket_face} is dead"
            )
        if f.is_outer:
            raise AssertionError(
                f"vertex {v.id}.bucket_face = {v.bucket_face} is the outer face"
            )
        a, b, c = mesh.face_vertices(v.bucket_face)
        pa, pb, pc = (mesh._vertex_point(x) for x in (a, b, c))
        pv = mesh._vertex_point(v.id)
        if not (
            orient2d(pa, pb, pv) > 0
            and orient2d(pb, pc, pv) > 0
            and orient2d(pc, pa, pv) > 0
        ):
            raise AssertionError(
                f"vertex {v.id} not strictly inside its bucket_face "
                f"{v.bucket_face} = ({a}, {b}, {c})"
            )

    seen_via_buckets: set[int] = set()
    for f in mesh.alive_faces():
        forward: list[int] = []
        q = f.bucket_head
        while q is not None:
            forward.append(q)
            vrec = mesh.vertices[q]
            if vrec.bucket_face != f.id:
                raise AssertionError(
                    f"vertex {q} reached via face {f.id}.bucket_head but "
                    f"vertex.bucket_face = {vrec.bucket_face}"
                )
            q = vrec.bucket_next
        if len(forward) != f.bucket_size:
            raise AssertionError(
                f"face {f.id}: bucket_size = {f.bucket_size}, but walked "
                f"{len(forward)} via bucket_next"
            )

        if forward:
            backward: list[int] = []
            q = forward[-1]
            while q is not None:
                backward.append(q)
                q = mesh.vertices[q].bucket_prev
            if backward != list(reversed(forward)):
                raise AssertionError(
                    f"face {f.id}: bucket_prev links inconsistent with "
                    f"bucket_next links"
                )

        for q in forward:
            if q in seen_via_buckets:
                raise AssertionError(
                    f"vertex {q} appears in multiple buckets"
                )
            seen_via_buckets.add(q)

    expected = {
        v.id for v in mesh.vertices
        if v.incident_edge is None and not v.is_ghost
    }
    if seen_via_buckets != expected:
        missing = expected - seen_via_buckets
        extra = seen_via_buckets - expected
        raise AssertionError(
            f"bucket coverage mismatch: missing={sorted(missing)}, "
            f"extra={sorted(extra)}"
        )


def assert_delaunay_property(mesh: Mesh) -> None:
    n_he = len(mesh.half_edges)
    seen_edges: set[frozenset[int]] = set()

    for he_id in range(n_he):
        he = mesh.half_edges[he_id]
        if not mesh.faces[he.face].alive:
            continue
        if mesh.faces[he.face].is_outer or mesh.faces[he.face].is_ghost:
            continue
        twin = mesh.half_edges[he.twin]
        if not mesh.faces[twin.face].alive:
            continue
        if mesh.faces[twin.face].is_outer or mesh.faces[twin.face].is_ghost:
            continue

        edge_key = frozenset({he_id, he.twin})
        if edge_key in seen_edges:
            continue
        seen_edges.add(edge_key)

        a = he.origin
        b = mesh.half_edges[he.next].origin
        p = mesh.opposite_vertex(he_id)
        d = mesh.opposite_vertex(he.twin)

        a_pt = mesh._vertex_point(a)
        b_pt = mesh._vertex_point(b)
        p_pt = mesh._vertex_point(p)
        d_pt = mesh._vertex_point(d)

        result = in_circle(a_pt, b_pt, p_pt, d_pt)
        if result > 0:
            raise AssertionError(
                f"interior edge ({a}, {b}) is not locally Delaunay: "
                f"in_circle(a={a}, b={b}, p={p}, d={d}) = {result} "
                f"(apex {d} is strictly inside circumcircle of triangle "
                f"({a}, {b}, {p}))"
            )
