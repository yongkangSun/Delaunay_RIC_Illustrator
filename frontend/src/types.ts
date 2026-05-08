// Mirrors doc/backend.md §3. Keep in sync with backend/triangulation/trace.py
// and backend/api.py response models.

export type Point = [number, number]
export type Triangle = [number, number, number]

export type GeneratorKind =
  | 'uniform'
  | 'clustered'
  | 'grid'
  | 'near-collinear'

// --- requests ---

export interface TriangulateRequest {
  points: Point[]
  rng_seed?: number | null
  trace?: boolean
}

export interface GeneratePointsRequest {
  kind: GeneratorKind
  count: number
  seed?: number | null
  bbox?: [number, number, number, number]
}

// --- responses ---

export interface TriangulateTraceResponse {
  input_points: Point[]
  super_vertices: [Point, Point, Point]
  super_vertex_ids: [number, number, number]
  insertion_order: number[]
  final_triangles: Triangle[]
  events: TraceEvent[]
}

export interface TriangulateFinalOnlyResponse {
  final_triangles: Triangle[]
}

export interface GeneratePointsResponse {
  points: Point[]
}

// --- events (discriminated union on `type`) ---

interface EventBase {
  step: number
  point_index: number | null
}

export interface BeginInsertEvent extends EventBase {
  type: 'begin_insert'
  point_index: number
  vertex_id: number
  xy: Point
}

export interface FaceRecord {
  id: number
  vertices: Triangle
}

export interface Split3Event extends EventBase {
  type: 'split3'
  point_index: number
  old_face: FaceRecord
  new_faces: [FaceRecord, FaceRecord, FaceRecord]
}

export interface RebucketAfterSplitEvent extends EventBase {
  type: 'rebucket_after_split'
  point_index: number
  old_face_id: number
  moved: { vertex_id: number; to_face_id: number }[]
}

export interface IncircleTestEvent extends EventBase {
  type: 'incircle_test'
  he_id: number
  kite_vertices: { a: number; b: number; p: number; d: number }
  circle: { cx: number; cy: number; r: number }
  passed: boolean
}

export interface FlipEvent extends EventBase {
  type: 'flip'
  point_index: number
  old_diagonal: [number, number]
  new_diagonal: [number, number]
  old_face_ids: [number, number]
  new_faces: [FaceRecord, FaceRecord]
}

export interface RebucketAfterFlipEvent extends EventBase {
  type: 'rebucket_after_flip'
  point_index: number
  old_face_ids: [number, number]
  moved: { vertex_id: number; to_face_id: number }[]
}

export interface HullCleanupFlipEvent extends EventBase {
  type: 'hull_cleanup_flip'
  point_index: null
  old_diagonal: [number, number]
  new_diagonal: [number, number]
  old_face_ids: [number, number]
  new_faces: [FaceRecord, FaceRecord]
}

export interface StripGhostsEvent extends EventBase {
  type: 'strip_ghosts'
  point_index: null
  removed_face_ids: number[]
}

export type TraceEvent =
  | BeginInsertEvent
  | Split3Event
  | RebucketAfterSplitEvent
  | IncircleTestEvent
  | FlipEvent
  | RebucketAfterFlipEvent
  | HullCleanupFlipEvent
  | StripGhostsEvent
