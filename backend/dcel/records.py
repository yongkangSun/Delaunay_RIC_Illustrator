from dataclasses import dataclass


@dataclass
class Vertex:
    id: int
    x: float
    y: float
    is_ghost: bool = False
    incident_edge: int | None = None
    bucket_face: int | None = None
    bucket_next: int | None = None
    bucket_prev: int | None = None


@dataclass
class HalfEdge:
    id: int
    origin: int
    twin: int
    next: int
    face: int


@dataclass
class Face:
    id: int
    outer_edge: int
    is_outer: bool = False
    is_ghost: bool = False
    alive: bool = True
    bucket_head: int | None = None
    bucket_size: int = 0
