import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")

from fastapi.testclient import TestClient  # noqa: E402

from backend.api import app  # noqa: E402

client = TestClient(app)


def test_health_ok():
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}


def _square_payload(trace=True):
    return {
        "points": [[0.0, 0.0], [1.0, 0.0], [1.0, 1.0], [0.0, 1.0]],
        "rng_seed": 0,
        "trace": trace,
    }


def test_triangulate_full_response_shape():
    r = client.post("/triangulate", json=_square_payload(trace=True))
    assert r.status_code == 200
    body = r.json()
    assert set(body.keys()) >= {
        "input_points",
        "super_vertices",
        "super_vertex_ids",
        "final_triangles",
        "events",
        "insertion_order",
    }
    assert len(body["input_points"]) == 4
    assert len(body["super_vertices"]) == 3
    assert body["super_vertex_ids"] == [4, 5, 6]
    assert len(body["final_triangles"]) == 2
    assert sorted(body["insertion_order"]) == [0, 1, 2, 3]


def test_triangulate_trace_false_returns_only_final():
    r = client.post("/triangulate", json=_square_payload(trace=False))
    assert r.status_code == 200
    body = r.json()
    assert set(body.keys()) == {"final_triangles"}
    assert len(body["final_triangles"]) == 2


def test_triangulate_empty_points_400():
    r = client.post(
        "/triangulate",
        json={"points": [], "rng_seed": 0, "trace": True},
    )
    assert r.status_code == 400


def test_triangulate_malformed_point_400():
    r = client.post(
        "/triangulate",
        json={"points": [[0.0, 0.0], [1.0]], "rng_seed": 0, "trace": True},
    )
    assert r.status_code == 400


def test_triangulate_event_step_monotonic_via_api():
    r = client.post("/triangulate", json=_square_payload(trace=True))
    events = r.json()["events"]
    steps = [e["step"] for e in events]
    assert steps == sorted(steps)
    assert len(set(steps)) == len(steps)


def test_generate_uniform_default_bbox():
    r = client.post(
        "/generate-points",
        json={"kind": "uniform", "count": 25, "seed": 0},
    )
    assert r.status_code == 200
    pts = r.json()["points"]
    assert len(pts) == 25
    for x, y in pts:
        assert 0.0 <= x <= 1.0
        assert 0.0 <= y <= 1.0


@pytest.mark.parametrize(
    "kind", ["uniform", "clustered", "grid", "near-collinear"]
)
def test_generate_each_kind(kind):
    r = client.post(
        "/generate-points",
        json={"kind": kind, "count": 30, "seed": 1},
    )
    assert r.status_code == 200
    pts = r.json()["points"]
    assert len(pts) == 30


def test_generate_invalid_kind_422():
    r = client.post(
        "/generate-points",
        json={"kind": "spiral", "count": 10, "seed": 0},
    )
    assert r.status_code == 422


def test_generate_invalid_bbox_400():
    r = client.post(
        "/generate-points",
        json={
            "kind": "uniform",
            "count": 10,
            "seed": 0,
            "bbox": [1.0, 1.0, 0.0, 0.0],
        },
    )
    assert r.status_code == 400


def test_generate_then_triangulate_roundtrip():
    r1 = client.post(
        "/generate-points",
        json={"kind": "uniform", "count": 50, "seed": 42},
    )
    assert r1.status_code == 200
    pts = r1.json()["points"]

    r2 = client.post(
        "/triangulate",
        json={"points": pts, "rng_seed": 42, "trace": True},
    )
    assert r2.status_code == 200
    body = r2.json()
    assert len(body["input_points"]) == 50
    assert len(body["events"]) > 0
    assert sorted(body["insertion_order"]) == list(range(50))
