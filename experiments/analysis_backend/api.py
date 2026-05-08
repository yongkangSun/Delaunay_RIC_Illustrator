from typing import Any, Literal

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from .geometry import Point
from .triangulation import generators
from .triangulation.ric import triangulate
from .triangulation.serialize import final_only_response, to_response
from .triangulation.trace import TraceRecorder

app = FastAPI(title="Delaunay RIC API", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
)


class TriangulateRequest(BaseModel):
    points: list[list[float]]
    rng_seed: int | None = None
    trace: bool = True


GeneratorKind = Literal["uniform", "clustered", "grid", "near-collinear"]


class GeneratePointsRequest(BaseModel):
    kind: GeneratorKind
    count: int = Field(..., ge=1, le=20000)
    seed: int | None = None
    bbox: list[float] = [0.0, 0.0, 1.0, 1.0]


@app.post("/triangulate")
def post_triangulate(req: TriangulateRequest) -> dict[str, Any]:
    if not req.points:
        raise HTTPException(status_code=400, detail="points must be non-empty")
    for i, p in enumerate(req.points):
        if len(p) != 2:
            raise HTTPException(
                status_code=400,
                detail=f"points[{i}] must be [x, y]",
            )

    pts = [Point(p[0], p[1]) for p in req.points]
    recorder = TraceRecorder() if req.trace else None
    mesh = triangulate(pts, rng_seed=req.rng_seed, recorder=recorder)

    if req.trace:
        return to_response(mesh, n_inputs=len(pts), recorder=recorder)
    return final_only_response(mesh)


@app.post("/generate-points")
def post_generate_points(req: GeneratePointsRequest) -> dict[str, Any]:
    if len(req.bbox) != 4:
        raise HTTPException(
            status_code=400, detail="bbox must be [xmin, ymin, xmax, ymax]"
        )
    xmin, ymin, xmax, ymax = req.bbox
    if not (xmin < xmax and ymin < ymax):
        raise HTTPException(
            status_code=400, detail="bbox must satisfy xmin<xmax and ymin<ymax"
        )

    pts = generators.generate(
        kind=req.kind,
        count=req.count,
        bbox=(xmin, ymin, xmax, ymax),
        seed=req.seed,
    )
    return {"points": [[p.x, p.y] for p in pts]}


@app.get("/health")
def get_health() -> dict[str, str]:
    return {"status": "ok"}
