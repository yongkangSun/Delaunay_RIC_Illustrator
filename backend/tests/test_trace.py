import random

from backend.geometry import Point
from backend.triangulation.ric import triangulate
from backend.triangulation.trace import TraceRecorder


_VALID_TYPES = {
    "begin_insert",
    "split3",
    "rebucket_after_split",
    "incircle_test",
    "flip",
    "rebucket_after_flip",
    "hull_cleanup_flip",
    "strip_ghosts",
}


def _run_with_trace(points, rng_seed=0):
    rec = TraceRecorder()
    mesh = triangulate(points, rng_seed=rng_seed, recorder=rec)
    return mesh, rec


def test_recorder_records_events_for_basic_run():
    rng = random.Random(0)
    points = [Point(rng.uniform(0, 1), rng.uniform(0, 1)) for _ in range(10)]
    _, rec = _run_with_trace(points, rng_seed=0)

    assert len(rec.events) > 0
    for e in rec.events:
        assert "step" in e and isinstance(e["step"], int)
        assert "point_index" in e
        assert e["type"] in _VALID_TYPES


def test_recorder_step_is_strictly_monotonic():
    rng = random.Random(1)
    points = [Point(rng.uniform(0, 1), rng.uniform(0, 1)) for _ in range(20)]
    _, rec = _run_with_trace(points, rng_seed=42)

    steps = [e["step"] for e in rec.events]
    assert steps == sorted(steps)
    assert len(set(steps)) == len(steps)
    assert steps[0] == 0


def test_recorder_begin_insert_count_matches_n():
    rng = random.Random(2)
    n = 15
    points = [Point(rng.uniform(0, 1), rng.uniform(0, 1)) for _ in range(n)]
    _, rec = _run_with_trace(points, rng_seed=7)

    begins = [e for e in rec.events if e["type"] == "begin_insert"]
    assert len(begins) == n
    assert {e["vertex_id"] for e in begins} == set(range(n))


def test_recorder_split_count_matches_insertions():
    rng = random.Random(3)
    n = 20
    points = [Point(rng.uniform(0, 1), rng.uniform(0, 1)) for _ in range(n)]
    _, rec = _run_with_trace(points, rng_seed=99)

    splits = [e for e in rec.events if e["type"] == "split3"]
    assert len(splits) == n
    for s in splits:
        assert len(s["new_faces"]) == 3
        assert all(set(f.keys()) == {"id", "vertices"} for f in s["new_faces"])
        assert all(len(f["vertices"]) == 3 for f in s["new_faces"])


def test_recorder_point_index_transitions_to_none_at_cleanup():
    rng = random.Random(4)
    points = [Point(rng.uniform(0, 1), rng.uniform(0, 1)) for _ in range(30)]
    _, rec = _run_with_trace(points, rng_seed=11)

    seen_int_pid = False
    saw_none_after_int = False
    for e in rec.events:
        if isinstance(e["point_index"], int):
            seen_int_pid = True
            assert not saw_none_after_int, (
                f"int point_index {e['point_index']} appeared after None"
            )
        else:
            assert e["point_index"] is None
            if seen_int_pid:
                saw_none_after_int = True

    assert seen_int_pid


def test_recorder_strip_ghosts_is_last_event_when_strip_enabled():
    rng = random.Random(5)
    points = [Point(rng.uniform(0, 1), rng.uniform(0, 1)) for _ in range(8)]
    _, rec = _run_with_trace(points, rng_seed=0)

    last = rec.events[-1]
    assert last["type"] == "strip_ghosts"
    assert isinstance(last["removed_face_ids"], list)
    assert last["point_index"] is None


def test_recorder_hull_cleanup_flips_have_null_point_index():
    rng = random.Random(1)
    points = [Point(rng.uniform(0, 1), rng.uniform(0, 1)) for _ in range(50)]
    _, rec = _run_with_trace(points, rng_seed=1)

    cleanup_flips = [e for e in rec.events if e["type"] == "hull_cleanup_flip"]
    if cleanup_flips:
        for e in cleanup_flips:
            assert e["point_index"] is None


def test_recorder_incircle_test_emits_passed_flag():
    rng = random.Random(6)
    points = [Point(rng.uniform(0, 1), rng.uniform(0, 1)) for _ in range(15)]
    _, rec = _run_with_trace(points, rng_seed=0)

    incircle_events = [e for e in rec.events if e["type"] == "incircle_test"]
    assert len(incircle_events) > 0
    for e in incircle_events:
        assert isinstance(e["passed"], bool)
        assert set(e["kite_vertices"].keys()) == {"a", "b", "p", "d"}
        assert set(e["circle"].keys()) == {"cx", "cy", "r"}
        assert e["circle"]["r"] >= 0


def test_recorder_flip_event_has_consistent_diagonals():
    rng = random.Random(7)
    points = [Point(rng.uniform(0, 1), rng.uniform(0, 1)) for _ in range(40)]
    _, rec = _run_with_trace(points, rng_seed=0)

    flips = [e for e in rec.events if e["type"] in ("flip", "hull_cleanup_flip")]
    assert len(flips) > 0
    for e in flips:
        a, b = e["old_diagonal"]
        p, d = e["new_diagonal"]
        assert len({a, b, p, d}) == 4
        for nf in e["new_faces"]:
            assert set(nf["vertices"]).issubset({a, b, p, d})
            assert len(nf["vertices"]) == 3


def test_recorder_disabled_path_is_no_op():
    rng = random.Random(8)
    points = [Point(rng.uniform(0, 1), rng.uniform(0, 1)) for _ in range(20)]

    m1 = triangulate(points, rng_seed=42)
    m2 = triangulate(points, rng_seed=42, recorder=TraceRecorder())

    t1 = sorted(
        tuple(sorted(m1.face_vertices(f.id)))
        for f in m1.alive_faces() if not f.is_outer
    )
    t2 = sorted(
        tuple(sorted(m2.face_vertices(f.id)))
        for f in m2.alive_faces() if not f.is_outer
    )
    assert t1 == t2
