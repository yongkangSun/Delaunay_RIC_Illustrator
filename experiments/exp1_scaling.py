import json
import random
import statistics
import time
from pathlib import Path

import _setup  # noqa: F401

import matplotlib.pyplot as plt
import numpy as np
from scipy.spatial import Delaunay

from analysis_backend.geometry import Point
from analysis_backend.triangulation.ric import triangulate

SIZES = [100, 200, 500, 1_000, 2_000, 5_000, 10_000, 20_000]
TRIALS = 10

RESULTS_DIR = Path(__file__).parent / "results"
PLOTS_DIR = Path(__file__).parent / "plots"
RESULTS_DIR.mkdir(exist_ok=True)
PLOTS_DIR.mkdir(exist_ok=True)


def _gen_points(n: int, seed: int) -> tuple[list[Point], np.ndarray]:
    rng = random.Random(seed)
    raw = [(rng.uniform(0, 1), rng.uniform(0, 1)) for _ in range(n)]
    return [Point(*p) for p in raw], np.array(raw, dtype=float)


def time_ours(points: list[Point], seed: int) -> float:
    t0 = time.perf_counter()
    triangulate(points, rng_seed=seed)
    return time.perf_counter() - t0


def time_scipy(arr: np.ndarray) -> float:
    t0 = time.perf_counter()
    Delaunay(arr)
    return time.perf_counter() - t0


def main() -> None:
    ours: dict[int, list[float]] = {}
    scipy_t: dict[int, list[float]] = {}

    for n in SIZES:
        ours[n] = []
        scipy_t[n] = []
        warm_pts, warm_arr = _gen_points(n, seed=999)
        time_ours(warm_pts, 999)
        time_scipy(warm_arr)

        for trial in range(TRIALS):
            pts, arr = _gen_points(n, seed=trial)
            ours[n].append(time_ours(pts, trial))
            scipy_t[n].append(time_scipy(arr))
        ours_med = statistics.median(ours[n])
        scipy_med = statistics.median(scipy_t[n])
        print(
            f"  n={n:>6}  ours={ours_med*1000:7.1f} ms  "
            f"scipy={scipy_med*1000:7.2f} ms  "
            f"ratio={ours_med/scipy_med:6.1f}×"
        )

    with (RESULTS_DIR / "scaling.json").open("w") as f:
        json.dump(
            {"sizes": SIZES, "trials": TRIALS, "ours": ours, "scipy": scipy_t},
            f,
            indent=2,
        )

    ours_med = np.array([statistics.median(ours[n]) for n in SIZES])
    scipy_med = np.array([statistics.median(scipy_t[n]) for n in SIZES])
    n_arr = np.array(SIZES, dtype=float)

    fig, ax = plt.subplots(figsize=(8, 6))
    ax.loglog(n_arr, ours_med, "o-", color="#1f77b4", lw=2, ms=7,
              label="Our RIC (pure Python)")
    ax.loglog(n_arr, scipy_med, "s-", color="#ff7f0e", lw=2, ms=7,
              label="scipy.spatial.Delaunay (Qhull, C)")

    ref_idx = SIZES.index(1_000)
    ref_c_ours = ours_med[ref_idx] / (n_arr[ref_idx] * np.log(n_arr[ref_idx]))
    nlogn = n_arr * np.log(n_arr)
    ax.loglog(n_arr, ref_c_ours * nlogn, "--", color="grey", alpha=0.6,
              label="O(n log n) reference (fit at n=1000)")

    ax.set_xlabel("n  (number of points)")
    ax.set_ylabel("time  (s, median of {} trials)".format(TRIALS))
    ax.set_title("RIC asymptotic scaling — uniform random in [0,1]²")
    ax.grid(True, which="both", alpha=0.3)
    ax.legend(loc="upper left")

    fig.tight_layout()
    fig.savefig(PLOTS_DIR / "exp1_scaling.png", dpi=150)
    plt.close(fig)
    print(f"Saved plots/exp1_scaling.png  +  results/scaling.json")


if __name__ == "__main__":
    main()
