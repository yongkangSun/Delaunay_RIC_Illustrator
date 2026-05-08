from typing import Iterator

from ..geometry import Point, orient2d
from .records import Face, HalfEdge, Vertex


class Mesh:
    def __init__(self) -> None:
        self.vertices: list[Vertex] = []
        self.half_edges: list[HalfEdge] = []
        self.faces: list[Face] = []

    def alive_faces(self) -> Iterator[Face]:
        for f in self.faces:
            if f.alive:
                yield f

    def _add_vertex(self, x: float, y: float, is_ghost: bool = False) -> int:
        v = Vertex(id=len(self.vertices), x=x, y=y, is_ghost=is_ghost)
        self.vertices.append(v)
        return v.id

    def _vertex_point(self, vid: int) -> Point:
        v = self.vertices[vid]
        return Point(v.x, v.y)

    def make_triangle(self, a: int, b: int, c: int) -> int:
        va, vb, vc = self.vertices[a], self.vertices[b], self.vertices[c]
        if (
            va.incident_edge is not None
            or vb.incident_edge is not None
            or vc.incident_edge is not None
        ):
            raise ValueError("make_triangle: all three vertices must be unconnected")
        if orient2d(self._vertex_point(a), self._vertex_point(b), self._vertex_point(c)) != 1:
            raise ValueError("make_triangle: vertices must be in CCW order")

        inner_id = len(self.faces)
        outer_id = inner_id + 1
        he_ab = len(self.half_edges)
        he_bc = he_ab + 1
        he_ca = he_ab + 2
        he_ba = he_ab + 3
        he_cb = he_ab + 4
        he_ac = he_ab + 5

        self.half_edges.append(HalfEdge(id=he_ab, origin=a, twin=he_ba, next=he_bc, face=inner_id))
        self.half_edges.append(HalfEdge(id=he_bc, origin=b, twin=he_cb, next=he_ca, face=inner_id))
        self.half_edges.append(HalfEdge(id=he_ca, origin=c, twin=he_ac, next=he_ab, face=inner_id))
        self.half_edges.append(HalfEdge(id=he_ba, origin=b, twin=he_ab, next=he_ac, face=outer_id))
        self.half_edges.append(HalfEdge(id=he_cb, origin=c, twin=he_bc, next=he_ba, face=outer_id))
        self.half_edges.append(HalfEdge(id=he_ac, origin=a, twin=he_ca, next=he_cb, face=outer_id))

        self.faces.append(Face(id=inner_id, outer_edge=he_ab, is_outer=False))
        self.faces.append(Face(id=outer_id, outer_edge=he_ba, is_outer=True))

        va.incident_edge = he_ab
        vb.incident_edge = he_bc
        vc.incident_edge = he_ca

        return inner_id

    def init_super_triangle(self, input_points: list[Point]) -> int:
        if not input_points:
            raise ValueError("init_super_triangle: need at least one input point")
        if self.vertices or self.half_edges or self.faces:
            raise ValueError("init_super_triangle: mesh must be empty")

        for p in input_points:
            self._add_vertex(p.x, p.y, is_ghost=False)

        xs = [p.x for p in input_points]
        ys = [p.y for p in input_points]
        xmin, xmax = min(xs), max(xs)
        ymin, ymax = min(ys), max(ys)
        cx = 0.5 * (xmin + xmax)
        cy = 0.5 * (ymin + ymax)
        delta = max(xmax - xmin, ymax - ymin, 1.0)
        m = 20.0 * delta

        g0 = self._add_vertex(cx - 2.0 * m, cy - m, is_ghost=True)
        g1 = self._add_vertex(cx + 2.0 * m, cy - m, is_ghost=True)
        g2 = self._add_vertex(cx, cy + 2.0 * m, is_ghost=True)

        super_face_id = self.make_triangle(g0, g1, g2)
        self.faces[super_face_id].is_ghost = True

        return super_face_id

    def split_face_3(self, face_id: int, vertex_id: int) -> tuple[int, int, int]:
        f = self.faces[face_id]
        if not f.alive:
            raise ValueError(f"split_face_3: face {face_id} is dead")
        if f.is_outer:
            raise ValueError(f"split_face_3: cannot split the outer face")
        v = self.vertices[vertex_id]
        if v.incident_edge is not None:
            raise ValueError(
                f"split_face_3: vertex {vertex_id} is already inserted"
            )

        he_ab_id = f.outer_edge
        he_ab = self.half_edges[he_ab_id]
        he_bc_id = he_ab.next
        he_bc = self.half_edges[he_bc_id]
        he_ca_id = he_bc.next
        he_ca = self.half_edges[he_ca_id]

        a = he_ab.origin
        b = he_bc.origin
        c = he_ca.origin
        v_id = vertex_id

        he_bv = len(self.half_edges)
        he_va = he_bv + 1
        he_cv = he_bv + 2
        he_vb = he_bv + 3
        he_av = he_bv + 4
        he_vc = he_bv + 5

        f_abv = len(self.faces)
        f_bcv = f_abv + 1
        f_cav = f_abv + 2

        self.half_edges.append(HalfEdge(
            id=he_bv, origin=b, twin=he_vb, next=he_va, face=f_abv
        ))
        self.half_edges.append(HalfEdge(
            id=he_va, origin=v_id, twin=he_av, next=he_ab_id, face=f_abv
        ))
        self.half_edges.append(HalfEdge(
            id=he_cv, origin=c, twin=he_vc, next=he_vb, face=f_bcv
        ))
        self.half_edges.append(HalfEdge(
            id=he_vb, origin=v_id, twin=he_bv, next=he_bc_id, face=f_bcv
        ))
        self.half_edges.append(HalfEdge(
            id=he_av, origin=a, twin=he_va, next=he_vc, face=f_cav
        ))
        self.half_edges.append(HalfEdge(
            id=he_vc, origin=v_id, twin=he_cv, next=he_ca_id, face=f_cav
        ))

        self.half_edges[he_ab_id].face = f_abv
        self.half_edges[he_ab_id].next = he_bv
        self.half_edges[he_bc_id].face = f_bcv
        self.half_edges[he_bc_id].next = he_cv
        self.half_edges[he_ca_id].face = f_cav
        self.half_edges[he_ca_id].next = he_av

        self.faces.append(Face(id=f_abv, outer_edge=he_ab_id))
        self.faces.append(Face(id=f_bcv, outer_edge=he_bc_id))
        self.faces.append(Face(id=f_cav, outer_edge=he_ca_id))

        for new_fid, vs in (
            (f_abv, (a, b, v_id)),
            (f_bcv, (b, c, v_id)),
            (f_cav, (c, a, v_id)),
        ):
            if any(self.vertices[u].is_ghost for u in vs):
                self.faces[new_fid].is_ghost = True

        f.alive = False
        v.incident_edge = he_va

        return (f_abv, f_bcv, f_cav)

    def flip_edge(self, he_id: int) -> tuple[int, int]:
        he_ab = self.half_edges[he_id]
        if not self.faces[he_ab.face].alive:
            raise ValueError(f"flip_edge: half-edge {he_id} is in a dead face")
        if self.is_boundary(he_id):
            raise ValueError(f"flip_edge: half-edge {he_id} is on the boundary")

        he_ab_id = he_id
        he_ba_id = he_ab.twin
        he_ba = self.half_edges[he_ba_id]
        f1_id = he_ab.face
        f2_id = he_ba.face

        he_bp_id = he_ab.next
        he_bp = self.half_edges[he_bp_id]
        he_pa_id = he_bp.next
        he_ad_id = he_ba.next
        he_ad = self.half_edges[he_ad_id]
        he_db_id = he_ad.next
        he_db = self.half_edges[he_db_id]

        a = he_ab.origin
        b = he_bp.origin
        p = self.opposite_vertex(he_ab_id)
        d = he_db.origin

        he_dp_id = len(self.half_edges)
        he_pd_id = he_dp_id + 1
        f_apd_id = len(self.faces)
        f_pbd_id = f_apd_id + 1

        self.half_edges.append(HalfEdge(
            id=he_dp_id, origin=d, twin=he_pd_id, next=he_pa_id, face=f_apd_id
        ))
        self.half_edges.append(HalfEdge(
            id=he_pd_id, origin=p, twin=he_dp_id, next=he_db_id, face=f_pbd_id
        ))

        self.half_edges[he_ad_id].face = f_apd_id
        self.half_edges[he_ad_id].next = he_dp_id
        self.half_edges[he_pa_id].face = f_apd_id
        self.half_edges[he_pa_id].next = he_ad_id
        self.half_edges[he_bp_id].face = f_pbd_id
        self.half_edges[he_bp_id].next = he_pd_id
        self.half_edges[he_db_id].face = f_pbd_id
        self.half_edges[he_db_id].next = he_bp_id

        self.faces.append(Face(id=f_apd_id, outer_edge=he_ad_id))
        self.faces.append(Face(id=f_pbd_id, outer_edge=he_db_id))

        if any(self.vertices[u].is_ghost for u in (a, p, d)):
            self.faces[f_apd_id].is_ghost = True
        if any(self.vertices[u].is_ghost for u in (p, b, d)):
            self.faces[f_pbd_id].is_ghost = True

        self.faces[f1_id].alive = False
        self.faces[f2_id].alive = False

        if self.vertices[a].incident_edge == he_ab_id:
            self.vertices[a].incident_edge = he_ad_id
        if self.vertices[b].incident_edge == he_ba_id:
            self.vertices[b].incident_edge = he_bp_id

        return (f_apd_id, f_pbd_id)

    def is_boundary(self, he_id: int) -> bool:
        he = self.half_edges[he_id]
        if self.faces[he.face].is_outer:
            return True
        twin_face = self.half_edges[he.twin].face
        return self.faces[twin_face].is_outer

    def face_vertices(self, face_id: int) -> tuple[int, int, int]:
        f = self.faces[face_id]
        he0 = self.half_edges[f.outer_edge]
        he1 = self.half_edges[he0.next]
        he2 = self.half_edges[he1.next]
        return (he0.origin, he1.origin, he2.origin)

    def opposite_vertex(self, he_id: int) -> int:
        he = self.half_edges[he_id]
        next_he = self.half_edges[he.next]
        return self.half_edges[next_he.next].origin

    def walk_face(self, face_id: int) -> Iterator[int]:
        start = self.faces[face_id].outer_edge
        he_id = start
        for _ in range(3):
            yield he_id
            he_id = self.half_edges[he_id].next

    def walk_around_vertex(self, vertex_id: int) -> Iterator[int]:
        v = self.vertices[vertex_id]
        if v.incident_edge is None:
            return
        start = v.incident_edge
        he_id = start
        while True:
            yield he_id
            he_id = self.half_edges[self.half_edges[he_id].twin].next
            if he_id == start:
                return

    def strip_ghost_faces(self, recorder: "object | None" = None) -> None:
        removed: list[int] = []
        for f in self.faces:
            if f.alive and not f.is_outer and f.is_ghost:
                f.alive = False
                removed.append(f.id)

        incident: dict[int, int] = {}
        for he in self.half_edges:
            if not self.faces[he.face].alive:
                continue
            if he.origin not in incident:
                incident[he.origin] = he.id

        for v in self.vertices:
            if v.incident_edge is None:
                continue
            cur = self.half_edges[v.incident_edge]
            if self.faces[cur.face].alive:
                continue
            v.incident_edge = incident.get(v.id, None)

        if recorder is not None:
            recorder.strip_ghosts(removed)
