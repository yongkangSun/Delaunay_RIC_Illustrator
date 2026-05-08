# Delaunay Triangulation Illustrator

An interactive web demo of the **Randomized Incremental Construction**
(RIC) algorithm for Delaunay triangulation. Place points by hand or
generate a distribution, then watch the algorithm run in slow motion:
every triangle split, in-circle test, edge flip, and bucket
redistribution is animated and scrubbable.

Built for CSE 555 — Computational Geometry.

## Documentation

- [doc/project_proposal.md](doc/project_proposal.md) — overall proposal
- [doc/plan_RIC.md](doc/plan_RIC.md) — algorithm design and invariants
- [doc/geometry.md](doc/geometry.md) — `orient2d` / `in_circle` predicates with Shewchuk-filter error analysis
- [doc/dcel.md](doc/dcel.md) — DCEL data structure
- [doc/frontend.md](doc/frontend.md) — frontend architecture
- [doc/backend.md](doc/backend.md) — HTTP API + event schema
- [experiments/report.md](experiments/report.md) — empirical study (scaling, distribution sensitivity, per-insertion cost, profiling)

## Running locally

Two servers run side by side. The frontend's Vite dev proxy forwards
`/api/*` to the backend, so the browser sees them as same-origin.

**Terminal 1 — backend** (from `code/`):

```bash
.venv/bin/uvicorn backend.api:app --host 127.0.0.1 --port 8000 --reload
```

**Terminal 2 — frontend** (from `code/frontend/`):

```bash
npm run dev
```

Open <http://localhost:5173/>.

Quick health check:

```bash
curl -sS http://127.0.0.1:8000/health           # direct
curl -sS http://localhost:5173/api/health       # via Vite proxy
```

To stop background servers:

```bash
lsof -ti:8000 | xargs kill   # backend
lsof -ti:5173 | xargs kill   # frontend
```

## Repository layout

```
code/
├── doc/                  # design docs
├── backend/              # Python + FastAPI
│   ├── geometry/         # Point, orient2d, in_circle (Shewchuk-filtered)
│   ├── dcel/             # half-edge mesh + invariants
│   ├── triangulation/    # RIC, bucketing, hull cleanup, trace recorder
│   ├── api.py            # HTTP endpoints
│   └── tests/            # pytest suite
├── frontend/             # Vite + React + TypeScript
│   └── src/
│       ├── api.ts        # fetch wrappers — /health, /generate-points, /triangulate
│       ├── types.ts      # TS mirror of the event schema
│       ├── validate.ts   # runtime schema + ordering check
│       ├── replay.ts     # event → mesh state replay
│       └── App.tsx       # UI + canvas rendering
├── experiments/          # empirical study + reports
├── pyproject.toml
└── README.md
```

## Backend — Python environment

Requires Python 3.10+ (developed against 3.13).

### One-time setup

From the `code/` directory:

```bash
python3 -m venv .venv
.venv/bin/pip install --upgrade pip
.venv/bin/pip install -e ".[dev]"
```

`-e .` installs the project in editable mode with its runtime
dependencies (FastAPI, uvicorn, pydantic). `[dev]` adds the test-time
extras (pytest, httpx, scipy, numpy). All dependencies are declared in
[pyproject.toml](pyproject.toml). The venv is **not** checked into git —
recreate it on a fresh machine with the steps above.

For a deployment-only install (no tests, no scipy cross-validation):

```bash
.venv/bin/pip install -e .
```

### Running tests

```bash
.venv/bin/pytest          # run the whole suite
.venv/bin/pytest -v       # verbose
```

`pyproject.toml` configures pytest to discover tests under
`backend/tests/` and to put the repo root on `sys.path` so
`from backend.geometry import ...` works.

### Activating the venv (optional)

```bash
source .venv/bin/activate    # then plain `pytest`, `python`, etc.
deactivate                   # leave the venv
```

## Frontend — Node environment

Vite + React + TypeScript.

### One-time setup

Requires Node 20+. If Node isn't installed:

```bash
brew install node
```

Then install JS dependencies:

```bash
cd frontend
npm install
```

### Type-check / build

```bash
npx tsc --noEmit       # type-check only
npm run build          # production bundle into dist/
```

## AI assistance declaration

AI assistance was used on this project for the following parts:

- **Frontend animation** — canvas-based playback of insertion pulses,
  split / flip animations, in-circle visualization, and scrubbing.
- **UI polish and styling** — layout, color palette, control-panel
  affordances.
- **Empirical experiments** — the four scripts under `experiments/`
  (scaling, distribution sensitivity, per-insertion cost, time
  profile), plotting code, and the experiment write-up.
- **Frontend / backend wire-up** — Vite dev proxy configuration,
  fetch client, runtime trace-schema validator, FastAPI request /
  response glue, CORS setup.
- **Documentation** — design docs in `doc/`, the experiment report,
  and this README.

**All geometry-related core algorithms were implemented by hand.**
This includes the Shewchuk-filtered `orient2d` / `in_circle` /
`circumcircle` predicates, the DCEL data structure and its topological
operators (`make_triangle`, `split_face_3`, `flip_edge`,
`strip_ghost_faces`), the bucketing scheme for O(1) point location, the
randomized incremental construction loop with iterative
`_swap_test_loop` legalization, and the hull-cleanup pass for
non-convex bumps.
