from typing import Any


class TraceRecorder:
    def __init__(self) -> None:
        self.events: list[dict[str, Any]] = []
        self._step = 0
        self._point_index: int | None = None

    def begin_insert(self, vertex_id: int, xy: tuple[float, float]) -> None:
        self._point_index = vertex_id
        self._emit({
            "type": "begin_insert",
            "vertex_id": vertex_id,
            "xy": [xy[0], xy[1]],
        })

    def begin_hull_cleanup(self) -> None:
        self._point_index = None

    def split3(
        self,
        old_face_id: int,
        old_face_vertices: tuple[int, int, int],
        new_faces: list[tuple[int, tuple[int, int, int]]],
    ) -> None:
        self._emit({
            "type": "split3",
            "old_face": {
                "id": old_face_id,
                "vertices": list(old_face_vertices),
            },
            "new_faces": [
                {"id": fid, "vertices": list(vs)} for fid, vs in new_faces
            ],
        })

    def rebucket_after_split(
        self,
        old_face_id: int,
        moved: list[tuple[int, int]],
    ) -> None:
        if not moved:
            return
        self._emit({
            "type": "rebucket_after_split",
            "old_face_id": old_face_id,
            "moved": [{"vertex_id": v, "to_face_id": f} for v, f in moved],
        })

    def incircle_test(
        self,
        he_id: int,
        a: int,
        b: int,
        p: int,
        d: int,
        circle: tuple[float, float, float],
        passed: bool,
    ) -> None:
        cx, cy, r = circle
        self._emit({
            "type": "incircle_test",
            "he_id": he_id,
            "kite_vertices": {"a": a, "b": b, "p": p, "d": d},
            "circle": {"cx": cx, "cy": cy, "r": r},
            "passed": passed,
        })

    def flip(
        self,
        old_diagonal: tuple[int, int],
        new_diagonal: tuple[int, int],
        old_face_ids: tuple[int, int],
        new_faces: list[tuple[int, tuple[int, int, int]]],
    ) -> None:
        is_cleanup = self._point_index is None
        self._emit({
            "type": "hull_cleanup_flip" if is_cleanup else "flip",
            "old_diagonal": list(old_diagonal),
            "new_diagonal": list(new_diagonal),
            "old_face_ids": list(old_face_ids),
            "new_faces": [
                {"id": fid, "vertices": list(vs)} for fid, vs in new_faces
            ],
        })

    def rebucket_after_flip(
        self,
        old_face_ids: tuple[int, int],
        moved: list[tuple[int, int]],
    ) -> None:
        if not moved:
            return
        self._emit({
            "type": "rebucket_after_flip",
            "old_face_ids": list(old_face_ids),
            "moved": [{"vertex_id": v, "to_face_id": f} for v, f in moved],
        })

    def strip_ghosts(self, removed_face_ids: list[int]) -> None:
        self._emit({
            "type": "strip_ghosts",
            "removed_face_ids": list(removed_face_ids),
        })

    def _emit(self, event: dict[str, Any]) -> None:
        event["step"] = self._step
        event["point_index"] = self._point_index
        self._step += 1
        self.events.append(event)
