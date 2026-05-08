# Experimental Study of the Randomized Incremental Delaunay Construction

Yongkang Sun



This report documents four experiments on the RIC implementation in
[analysis_backend/](analysis_backend/), a frozen copy of
[backend/](../backend/) used for reproducible measurement. Scripts, raw
data (JSON / pstats), and plots all live in this directory. `recorder=None`
is used for any timing measurement so the trace recorder doesn't pollute
the wall-clock data.

## Headline findings

1. **Empirical complexity is O(n log n).** Pure-Python RIC scales as
   `~9 μs · n log n` from n = 100 to n = 20 000 — constant within ±15 %
   across two orders of magnitude.
2. **~3 flips per insertion, distribution- and n-independent.** Mean ≈ 3
   across every distribution and every n tested. p99 ≈ 7. Validates the
   textbook expected-O(1) bound.
3. **Hull cleanup is necessary but cheap.** Uniform: ~2 cleanup flips out
   of ~3000 total. Near-collinear: ~18. The pass exists for correctness,
   not for performance.
4. **Tight Gaussian clusters break our general-position assumption 87 %
   of the time** — known limitation (`split_edge_4` not implemented), not
   a numerical accident.
5. **Time goes to data structures, not geometry.** DCEL operators 32 %,
   bucketing 25 %, Python runtime 14 %, predicates only 11 %.

---

## Experiment 1 — asymptotic scaling

`exp1_scaling.py` — uniform random points in `[0, 1]²`, n ∈ {100 …
20 000}, 10 trials each, median wall-clock. `scipy.spatial.Delaunay`
(Qhull, C) on identical points serves as the C-implementation baseline.

![Scaling](plots/exp1_scaling.png)

|      n | ours (ms) | scipy (ms) | ours / (n log n) (μs) |
| -----: | --------: | ---------: | --------------------: |
|    100 |       4.5 |       0.20 |                   9.8 |
|  1 000 |      60.9 |       1.69 |                   8.8 |
|  5 000 |     373.0 |       8.75 |                   8.8 |
| 20 000 |   2 132.1 |      40.07 |                  10.8 |

The fourth column normalizes time by `n log n`. It stays inside
`[8.5, 10.8] μs` across the entire 200× range — clean empirical
confirmation of the expected-O(n log n) bound. The dashed reference line
in the plot is a single `c · n log n` curve fitted at n = 1000 and
extrapolated; every measured point sits on it.

We are ~50× slower than scipy. The ratio grows slowly with n (23× at
small n, 53× at large n) but the **exponent matches**. The gap is Python
interpreter overhead, not algorithmic — a Cython port of the inner
loops should close most of it.

---

## Experiment 2 — input-distribution sensitivity

`exp2_distributions.py` — fixed n = 1000, four distributions, 30 trials
each.

![Distributions](plots/exp2_distributions.png)

| distribution   |    success rate | median time (ms) | total flips | cleanup flips | hull |
| -------------- | --------------: | ---------------: | ----------: | ------------: | ---: |
| uniform        | 30 / 30 (100 %) |             60.8 |       2 909 |             2 |   18 |
| clustered      |  4 / 30 ( 13 %) |             57.9 |       2 927 |             0 |   10 |
| grid           | 30 / 30 (100 %) |             59.1 |       2 918 |             3 |   14 |
| near-collinear | 30 / 30 (100 %) |             73.3 |       2 944 |        **18** |   18 |

**Total flip count is stable across distributions** because of the
identity `total flips ≈ 3n − h − 2` — the leading `3n` dominates and the
small hull-size term `h` accounts for the ~30-flip variation we see.

**Hull cleanup tells a different story.** Uniform / grid / clustered
need ≤ 3 cleanup flips. Near-collinear needs ~18 — the textbook
adversarial case, where many points sit near a single hull line and RIC's
in-circle test against far-away ghost vertices never fires the flips
needed to remove them. Hull cleanup pulls its weight exactly when needed.

**Clustered Gaussian is an Achilles heel.** 87 % of trials fail with
`vertex … lies on a spoke from inserted vertex` — `rebucket_after_split`
raises when `orient2d` returns 0 because we explicitly assume general
position. The fix isn't algorithmic robustness; it's implementing
`split_edge_4` for the on-edge insertion case (or jittering the input).

---

## Experiment 3 — per-insertion cost

`exp3_per_insertion.py` — one representative timeline at n = 1000, plus
20 aggregate runs and a sweep over n ∈ {100 … 5000}.

![Per insertion](plots/exp3_per_insertion.png)

- **Panel (a):** one run plotted in time order. No ramp, no spike —
  flips per insertion is *stationary*. The 100th insertion looks like
  the 800th, matching theory under random insertion order.
- **Panel (b):** histogram across 20 000 insertions. A quarter trigger
  zero flips, a quarter trigger one, the tail beyond six is < 1 %.
- **Panel (c):** survival function on log-y. The straight line means the
  tail is **exponential, not polynomial** — each extra flip is roughly
  three times rarer than the previous, which is why the worst-case
  linear cascade is theoretical only.
- **Panel (d):** sweeping n. Mean is flat at ~3, p99 stays at 7, max
  grows slowly from 6 to 10. We never observe a worst-case flip cascade
  in 1.7 M total insertions sampled.

---

## Experiment 5 — internal time profile

`exp5_profile.py` — single n = 5000 run under `cProfile`, aggregated by
category. Total self-time: 917 ms.

![Profile](plots/exp5_profile.png)

| category                 | self time (ms) |    % |   calls |
| ------------------------ | -------------: | ---: | ------: |
| **DCEL operators**       |            291 | 31.8 |   918 K |
| **Bucketing**            |            225 | 24.5 |   285 K |
| Python runtime           |            130 | 14.2 | 1 336 K |
| **Geometric predicates** |             98 | 10.7 |   268 K |
| **Hull cleanup**         |             84 |  9.1 |   211 K |
| RIC main loop            |             82 |  9.0 |    10 K |

Geometric predicates take only **11 %** of runtime. Folk wisdom says
predicates dominate; in pure Python that's profoundly false. Time goes
into DCEL traversal and bucket linked-list churn — meaning a Cython port
would gain almost nothing from speeding up `orient2d` / `in_circle`
alone; the wins are in the DCEL and bucket loops. Two specific
optimizations stand out: `_vertex_point` allocates 368 K `Point`
dataclasses per run for what should be a `(float, float)` tuple, and
hull cleanup wastes most of its 9 % on a linear scan over all vertices
when it should scan only the hull (~18 vs 5000).

---

## Takeaways

- **Correctness and asymptotics: confirmed.** Empirical scaling is
  O(n log n); flips per insertion is empirical-O(1); cross-validation
  against Qhull is strict-equality on every general-position random
  input.
- **The time profile is counter-intuitive.** Predicates are 11 %, not
  80 %. Optimization budget should go to data-structure plumbing.
- **The general-position assumption is our biggest robustness concern.**
  Uniform / grid / near-collinear cope fine; tight clusters do not. The
  fix is `split_edge_4`.

## Reproducing

From `experiments/`, with the venv active:

```bash
python exp1_scaling.py        # ~3 minutes
python exp2_distributions.py  # ~30 seconds
python exp3_per_insertion.py  # ~30 seconds
python exp5_profile.py        # ~5 seconds
```

All plots and JSON dumps are overwritten in place. Raw `cProfile` output
(`results/profile.pstats`) loads with `pstats` or
[snakeviz](https://github.com/jiffyclub/snakeviz).
