import cProfile
import json
import pstats
import random
from io import StringIO
from pathlib import Path

import _setup  # noqa: F401

import matplotlib.pyplot as plt

from analysis_backend.geometry import Point
from analysis_backend.triangulation.ric import triangulate

N_PROFILE = 5_000

RESULTS_DIR = Path(__file__).parent / "results"
PLOTS_DIR = Path(__file__).parent / "plots"
RESULTS_DIR.mkdir(exist_ok=True)
PLOTS_DIR.mkdir(exist_ok=True)


def _category_for(filename: str, funcname: str) -> str:
    if "geometry/predicates" in filename or "predicates.py" in filename:
        return "geometry predicates (orient2d / in_circle / circumcircle)"
    if "dcel/mesh" in filename or "mesh.py" in filename:
        return "DCEL operators (split / flip / strip)"
    if "dcel/invariants" in filename:
        return "DCEL invariant checks"
    if "buckets.py" in filename:
        return "bucketing (locate / rebucket / link)"
    if "hull_cleanup.py" in filename:
        return "hull cleanup"
    if "ric.py" in filename:
        return "RIC main loop (insert / swap_test_loop)"
    if "trace.py" in filename:
        return "trace recorder (would be 0 with recorder=None)"
    if "<built-in>" in filename or "method" in funcname:
        return "Python built-ins / runtime"
    if "geometry/point" in filename or "records.py" in filename:
        return "small dataclasses (Point / records)"
    return "other"


def main() -> None:
    rng = random.Random(0)
    pts = [Point(rng.uniform(0, 1), rng.uniform(0, 1)) for _ in range(N_PROFILE)]

    triangulate(pts, rng_seed=99)

    pr = cProfile.Profile()
    pr.enable()
    triangulate(pts, rng_seed=42)
    pr.disable()

    pstats_path = RESULTS_DIR / "profile.pstats"
    pr.dump_stats(str(pstats_path))

    ps = pstats.Stats(pr)
    by_category: dict[str, dict[str, float]] = {}
    grand_tt = 0.0
    for func, (cc, nc, tt, ct, _callers) in ps.stats.items():
        filename, _line, funcname = func
        cat = _category_for(str(filename), str(funcname))
        slot = by_category.setdefault(
            cat, {"self_time": 0.0, "calls": 0, "top_functions": []}
        )
        slot["self_time"] += tt
        slot["calls"] += cc
        slot["top_functions"].append((tt, funcname, str(filename), cc))
        grand_tt += tt

    rows = []
    for cat, data in by_category.items():
        data["top_functions"].sort(reverse=True)
        top3 = [
            {
                "name": fn,
                "file": fl,
                "self_time_s": tt,
                "calls": cc,
            }
            for (tt, fn, fl, cc) in data["top_functions"][:3]
        ]
        rows.append(
            {
                "category": cat,
                "self_time_s": data["self_time"],
                "self_time_pct": (
                    100.0 * data["self_time"] / grand_tt if grand_tt > 0 else 0.0
                ),
                "calls": data["calls"],
                "top_functions": top3,
            }
        )
    rows.sort(key=lambda r: r["self_time_s"], reverse=True)

    print(f"Total self-time captured: {grand_tt*1000:.1f} ms")
    print(f"{'category':<55} {'self_t (ms)':>12} {'%':>6} {'calls':>10}")
    print("-" * 90)
    for r in rows:
        print(
            f"{r['category']:<55} {r['self_time_s']*1000:>12.2f} "
            f"{r['self_time_pct']:>6.1f} {r['calls']:>10}"
        )

    text_buf = StringIO()
    ps_sorted = pstats.Stats(pr, stream=text_buf).sort_stats("cumulative")
    ps_sorted.print_stats(30)
    top_text = text_buf.getvalue()
    (RESULTS_DIR / "profile_top30.txt").write_text(top_text)

    with (RESULTS_DIR / "profile.json").open("w") as f:
        json.dump(
            {"n": N_PROFILE, "grand_self_time_s": grand_tt, "categories": rows},
            f,
            indent=2,
        )

    fig, ax = plt.subplots(figsize=(11, max(4, 0.5 * len(rows) + 1)))
    cats = [r["category"] for r in rows][::-1]
    times = [r["self_time_s"] * 1000 for r in rows][::-1]
    pct = [r["self_time_pct"] for r in rows][::-1]
    bars = ax.barh(cats, times, color="#1f77b4", alpha=0.85)
    ax.set_xlabel("self time (ms)")
    ax.set_title(
        f"RIC time profile by category — n={N_PROFILE}, "
        f"total {grand_tt*1000:.0f} ms"
    )
    for bar, t, p in zip(bars, times, pct):
        ax.text(
            bar.get_width() + max(times) * 0.005,
            bar.get_y() + bar.get_height() / 2,
            f"{t:.1f} ms  ({p:.1f}%)",
            va="center",
            fontsize=9,
        )
    ax.grid(True, axis="x", alpha=0.3)
    fig.tight_layout()
    fig.savefig(PLOTS_DIR / "exp5_profile.png", dpi=150)
    plt.close(fig)
    print(f"Saved plots/exp5_profile.png  +  results/profile.{{json,pstats,top30.txt}}")


if __name__ == "__main__":
    main()
