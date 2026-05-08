from typing import TYPE_CHECKING, Any

from ..dcel.mesh import Mesh

if TYPE_CHECKING:
    from .trace import TraceRecorder


def to_response(
    mesh: Mesh,
    n_inputs: int,
    recorder: "TraceRecorder | None" = None,
) -> dict[str, Any]:
    input_points = [[mesh.vertices[i].x, mesh.vertices[i].y] for i in range(n_inputs)]
    super_vertex_ids = [n_inputs, n_inputs + 1, n_inputs + 2]
    super_vertices = [
        [mesh.vertices[i].x, mesh.vertices[i].y] for i in super_vertex_ids
    ]
    final_triangles = [
        list(mesh.face_vertices(f.id))
        for f in mesh.alive_faces()
        if not f.is_outer
    ]

    response: dict[str, Any] = {
        "input_points": input_points,
        "super_vertices": super_vertices,
        "super_vertex_ids": super_vertex_ids,
        "final_triangles": final_triangles,
    }

    if recorder is not None:
        response["insertion_order"] = [
            e["vertex_id"] for e in recorder.events if e["type"] == "begin_insert"
        ]
        response["events"] = recorder.events

    return response


def final_only_response(mesh: Mesh) -> dict[str, Any]:
    return {
        "final_triangles": [
            list(mesh.face_vertices(f.id))
            for f in mesh.alive_faces()
            if not f.is_outer
        ]
    }
