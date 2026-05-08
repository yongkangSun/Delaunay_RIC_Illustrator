import json
import random
import statistics
from collections import Counter
from pathlib import Path

import _setup  # noqa: F401

import matplotlib.pyplot as plt
import numpy as np

from analysis_backend.geometry import Point
from analysis_backend.triangulation.ric import triangulate
from analysis_backend.triangulation.trace import TraceRecorder

N_REPRESENTATIVE = 1_000
MANY_RUNS = 20
SCAN_SIZES = [100, 200, 500, 1_000, 2_000, 5_000]
SCAN_TRIALS_EACH = 5

RESULTS_DIR = Path(__file__).parent / "results"
PLOTS_DIR = Path(__file__).parent / "plots"
RESULTS_DIR.mkdir(exist_ok=True)
PLOTS_DIR.mkdir(exist_ok=True)


def per_insertion_flips(events: list[dict]) -> list[int]:
    out: list[int] = []
    cur = 0
    seen_any = False
    for e in events:
        t = e["type"]
        if t == "begin_insert":
            if seen_any:
                out.append(cur)
            cur = 0
            seen_any = True
        elif t == "flip":
            cur += 1
    if seen_any:
        out.append(cur)
    return out


def per_insertion_incircle(events: list[dict]) -> list[int]:
    out: list[int] = []
    cur = 0
    seen_any = False
    for e in events:
        t = e["type"]
        if t == "begin_insert":
            if seen_any:
                out.append(cur)
            cur = 0
            seen_any = True
        elif t == "incircle_test" and e["point_index"] is not None:
            cur += 1
    if seen_any:
        out.append(cur)
    return out


def gen_uniform(n: int, seed: int) -> list[Point]:
    rng = random.Random(seed)
    return [Point(rng.uniform(0, 1), rng.uniform(0, 1)) for _ in range(n)]


def main() -> None:
    pts = gen_uniform(N_REPRESENTATIVE, seed=2026)
    rec = TraceRecorder()
    triangulate(pts, rng_seed=42, recorder=rec)
    flips_seq = per_insertion_flips(rec.events)
    incircle_seq = per_insertion_incircle(rec.events)
    print(
        f"Representative run: n={N_REPRESENTATIVE}, "
        f"flips total={sum(flips_seq)}, "
        f"max flips in single insert={max(flips_seq)}, "
        f"in_circle tests total={sum(incircle_seq)}"
    )

    aggregated_flips: list[int] = []
    aggregated_incircle: list[int] = []
    for trial in range(MANY_RUNS):
        run_pts = gen_uniform(N_REPRESENTATIVE, seed=1_000 + trial)
        rec_trial = TraceRecorder()
        triangulate(run_pts, rng_seed=trial, recorder=rec_trial)
        aggregated_flips.extend(per_insertion_flips(rec_trial.events))
        aggregated_incircle.extend(per_insertion_incircle(rec_trial.events))

    scan: dict[int, dict] = {}
    for n in SCAN_SIZES:
        means = []
        p95s = []
        p99s = []
        maxes = []
        for trial in range(SCAN_TRIALS_EACH):
            scan_pts = gen_uniform(n, seed=trial)
            rec_s = TraceRecorder()
            triangulate(scan_pts, rng_seed=trial, recorder=rec_s)
            seq = per_insertion_flips(rec_s.events)
            means.append(statistics.mean(seq))
            sorted_seq = sorted(seq)
            p95s.append(sorted_seq[int(0.95 * len(sorted_seq))])
            p99s.append(sorted_seq[int(0.99 * len(sorted_seq))])
            maxes.append(max(seq))
        scan[n] = {
            "mean": statistics.mean(means),
            "p95": statistics.mean(p95s),
            "p99": statistics.mean(p99s),
            "max": statistics.mean(maxes),
        }
        print(
            f"  n={n:>5}: mean={scan[n]['mean']:.2f}  "
            f"p95={scan[n]['p95']:.1f}  p99={scan[n]['p99']:.1f}  "
            f"max={scan[n]['max']:.1f}"
        )

    with (RESULTS_DIR / "per_insertion.json").open("w") as f:
        json.dump(
            {
                "representative_n": N_REPRESENTATIVE,
                "flips_seq_representative": flips_seq,
                "incircle_seq_representative": incircle_seq,
                "aggregated_flips": aggregated_flips,
                "aggregated_incircle": aggregated_incircle,
                "scan": {str(k): v for k, v in scan.items()},
                "scan_trials_each": SCAN_TRIALS_EACH,
                "many_runs": MANY_RUNS,
            },
            f,
            indent=2,
        )

    fig, axes = plt.subplots(2, 2, figsize=(12, 9))

    ax = axes[0, 0]
    ax.plot(range(len(flips_seq)), flips_seq, ".", ms=2, color="#1f77b4")
    ax.set_xlabel("insertion order (0 = first inserted vertex)")
    ax.set_ylabel("flips during this insertion")
    ax.set_title(f"(a) Per-insertion flips (single run, n={N_REPRESENTATIVE})")
    ax.grid(True, alpha=0.3)

    ax = axes[0, 1]
    counts = Counter(aggregated_flips)
    max_k = max(counts)
    xs = list(range(0, max_k + 1))
    ys = [counts.get(k, 0) for k in xs]
    total = sum(ys)
    ax.bar(xs, [y / total for y in ys], width=0.8,
           color="#1f77b4", alpha=0.85)
    ax.set_xlabel("flips per insertion")
    ax.set_ylabel("fraction of insertions")
    ax.set_title(
        f"(b) Distribution of flips/insertion "
        f"(n={N_REPRESENTATIVE} × {MANY_RUNS} runs)"
    )
    ax.grid(True, axis="y", alpha=0.3)

    ax = axes[1, 0]
    sorted_flips = sorted(aggregated_flips)
    n_total = len(sorted_flips)
    ccdf = []
    ks = list(range(0, max(sorted_flips) + 2))
    j = 0
    for k in ks:
        while j < n_total and sorted_flips[j] < k:
            j += 1
        ccdf.append((n_total - j) / n_total)
    ax.semilogy(ks, [max(c, 1e-7) for c in ccdf], "o-", color="#d62728",
                ms=4)
    ax.set_xlabel("k")
    ax.set_ylabel("P[flips per insertion ≥ k]   (log scale)")
    ax.set_title("(c) Tail of the flip distribution (CCDF, log-y)")
    ax.grid(True, which="both", alpha=0.3)

    ax = axes[1, 1]
    sizes = list(scan.keys())
    ax.plot(sizes, [scan[n]["mean"] for n in sizes], "o-", lw=2, ms=7,
            label="mean", color="#1f77b4")
    ax.plot(sizes, [scan[n]["p95"] for n in sizes], "s-", lw=2, ms=7,
            label="p95", color="#ff7f0e")
    ax.plot(sizes, [scan[n]["p99"] for n in sizes], "^-", lw=2, ms=7,
            label="p99", color="#2ca02c")
    ax.plot(sizes, [scan[n]["max"] for n in sizes], "x--", lw=1.5, ms=8,
            label="max", color="#d62728")
    ax.set_xscale("log")
    ax.set_xlabel("n  (log scale)")
    ax.set_ylabel("flips per insertion")
    ax.set_title("(d) Flips/insertion: mean, p95, p99, max  vs  n")
    ax.legend()
    ax.grid(True, which="both", alpha=0.3)

    fig.suptitle("Per-insertion flip cost", fontsize=13)
    fig.tight_layout()
    fig.savefig(PLOTS_DIR / "exp3_per_insertion.png", dpi=150)
    plt.close(fig)
    print(f"Saved plots/exp3_per_insertion.png  +  results/per_insertion.json")


if __name__ == "__main__":
    main()
