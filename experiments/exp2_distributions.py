import json
import random
import statistics
import time
from pathlib import Path

import _setup  # noqa: F401

import matplotlib.pyplot as plt

from analysis_backend.geometry import Point
from analysis_backend.triangulation import generators
from analysis_backend.triangulation.ric import triangulate
from analysis_backend.triangulation.trace import TraceRecorder

N_POINTS = 1_000
TRIALS = 30
DISTRIBUTIONS = ["uniform", "clustered", "grid", "near-collinear"]
BBOX = (0.0, 0.0, 1.0, 1.0)

RESULTS_DIR = Path(__file__).parent / "results"
PLOTS_DIR = Path(__file__).parent / "plots"
RESULTS_DIR.mkdir(exist_ok=True)
PLOTS_DIR.mkdir(exist_ok=True)


def _hull_size(mesh) -> int:
    edge_count: dict[frozenset[int], int] = {}
    for f in mesh.alive_faces():
        if f.is_outer:
            continue
        a, b, c = mesh.face_vertices(f.id)
        for e in (frozenset({a, b}), frozenset({b, c}), frozenset({a, c})):
            edge_count[e] = edge_count.get(e, 0) + 1
    hull_pts: set[int] = set()
    for e, count in edge_count.items():
        if count == 1:
            hull_pts.update(e)
    return len(hull_pts)


def run_one(kind: str, seed: int) -> dict:
    pts = generators.generate(kind=kind, count=N_POINTS, bbox=BBOX, seed=seed)
    pts_for_run = [Point(p.x, p.y) for p in pts]

    try:
        t0 = time.perf_counter()
        mesh_timed = triangulate(pts_for_run, rng_seed=seed)
        elapsed = time.perf_counter() - t0
    except ValueError as e:
        return {
            "kind": kind,
            "seed": seed,
            "error": str(e).split(";")[0],
        }

    triangle_count = sum(
        1 for f in mesh_timed.alive_faces() if not f.is_outer
    )
    hull_size = _hull_size(mesh_timed)

    pts_for_trace = [Point(p.x, p.y) for p in pts]
    rec = TraceRecorder()
    try:
        triangulate(pts_for_trace, rng_seed=seed, recorder=rec)
    except ValueError as e:
        return {
            "kind": kind,
            "seed": seed,
            "error": str(e).split(";")[0],
        }
    flip_total = sum(
        1 for e in rec.events if e["type"] in ("flip", "hull_cleanup_flip")
    )
    cleanup_flips = sum(
        1 for e in rec.events if e["type"] == "hull_cleanup_flip"
    )
    incircle_tests = sum(
        1 for e in rec.events if e["type"] == "incircle_test"
    )

    return {
        "kind": kind,
        "seed": seed,
        "time_s": elapsed,
        "flips": flip_total,
        "cleanup_flips": cleanup_flips,
        "incircle_tests": incircle_tests,
        "triangles": triangle_count,
        "hull_size": hull_size,
    }


def main() -> None:
    rows: list[dict] = []
    failure_rates: dict[str, float] = {}
    for kind in DISTRIBUTIONS:
        print(f"== {kind} ==")
        kind_rows = []
        for trial in range(TRIALS):
            row = run_one(kind, seed=trial)
            rows.append(row)
            kind_rows.append(row)

        successes = [r for r in kind_rows if "error" not in r]
        failures = [r for r in kind_rows if "error" in r]
        failure_rates[kind] = len(failures) / TRIALS
        if not successes:
            print(
                f"  ALL {TRIALS} trials failed; first error: "
                f"{failures[0]['error'] if failures else 'n/a'}"
            )
            continue
        ts = [r["time_s"] for r in successes]
        fs = [r["flips"] for r in successes]
        cs = [r["cleanup_flips"] for r in successes]
        hs = [r["hull_size"] for r in successes]
        print(
            f"  successes: {len(successes)}/{TRIALS}    "
            f"failures: {len(failures)} (degenerate)"
        )
        print(
            f"  median over successes: "
            f"time={statistics.median(ts)*1000:.1f}ms  "
            f"flips={statistics.median(fs):.0f}  "
            f"cleanup_flips={statistics.median(cs):.0f}  "
            f"hull={statistics.median(hs):.0f}"
        )

    with (RESULTS_DIR / "distributions.json").open("w") as f:
        json.dump(
            {
                "n": N_POINTS,
                "trials": TRIALS,
                "rows": rows,
                "failure_rates": failure_rates,
            },
            f,
            indent=2,
        )

    fig, axes = plt.subplots(2, 2, figsize=(11, 8))

    metrics = [
        ("time_s", "time (s)", lambda v: v),
        ("flips", "total flips", lambda v: v),
        ("cleanup_flips", "hull-cleanup flips", lambda v: v),
        ("hull_size", "hull size", lambda v: v),
    ]

    colors = {
        "uniform":       "#1f77b4",
        "clustered":     "#2ca02c",
        "grid":          "#d62728",
        "near-collinear":"#9467bd",
    }

    for ax, (key, label, transform) in zip(axes.flat, metrics):
        data = [
            [transform(r[key]) for r in rows
             if r["kind"] == k and "error" not in r]
            for k in DISTRIBUTIONS
        ]
        data = [d if d else [0] for d in data]
        bp = ax.boxplot(
            data,
            tick_labels=DISTRIBUTIONS,
            patch_artist=True,
            widths=0.55,
        )
        for patch, k in zip(bp["boxes"], DISTRIBUTIONS):
            patch.set_facecolor(colors[k])
            patch.set_alpha(0.55)
        ax.set_ylabel(label)
        ax.grid(True, axis="y", alpha=0.3)
        for tick in ax.get_xticklabels():
            tick.set_rotation(15)
        for i, k in enumerate(DISTRIBUTIONS, start=1):
            fr = failure_rates.get(k, 0.0)
            if fr > 0:
                ax.text(
                    i,
                    ax.get_ylim()[1] * 0.95,
                    f"{int(fr*100)}% fail",
                    ha="center",
                    fontsize=8,
                    color="#d62728",
                )

    fig.suptitle(
        f"RIC behaviour by input distribution (n={N_POINTS}, "
        f"{TRIALS} trials/dist)",
        fontsize=13,
    )
    fig.tight_layout()
    fig.savefig(PLOTS_DIR / "exp2_distributions.png", dpi=150)
    plt.close(fig)
    print(
        f"Saved plots/exp2_distributions.png  +  results/distributions.json"
    )


if __name__ == "__main__":
    main()
