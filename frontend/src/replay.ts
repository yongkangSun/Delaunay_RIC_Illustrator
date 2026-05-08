// Compute the mesh state at any step of a /triangulate trace.
//
// `step` semantics: number of events APPLIED, in [0, events.length].
//   step = 0                → no events applied; faces map is empty
//                             (the implicit super-triangle is the only thing
//                             alive, but its face id is not yet known)
//   step = events.length    → all events applied; faces == final triangulation
//
// In addition to the live face set, we track a per-face `status` for the
// CURRENT cascade (per-insertion or hull-cleanup):
//   - 'pending': face was just produced by split3 / flip / hull_cleanup_flip;
//                its in-circle test hasn't fired yet
//   - 'passed' : in-circle test passed → no flip
//   - 'failed' : in-circle test failed → a flip will remove this face shortly
//
// Status lifetime:
//   - cleared at every `begin_insert` (each per-p cascade gets a fresh slate)
//   - cleared on transition from per-p phase to hull-cleanup phase
//     (i.e., the first event with point_index === null after a non-null one)
//   - cleared entirely at `strip_ghosts` so the final display has no tints

import type { TraceEvent, Triangle } from './types'

export type FaceStatus = 'pending' | 'passed' | 'failed'

export interface MeshState {
  /** face_id → CCW vertex triple */
  faces: Map<number, Triangle>
  /** face_id → in-cascade status */
  status: Map<number, FaceStatus>
  /** Have we entered the hull-cleanup phase yet? */
  inHullCleanup: boolean
  /** Input vertex ids that have been begun-inserted so far */
  insertedPoints: Set<number>
}

export function emptyMesh(): MeshState {
  return {
    faces: new Map(),
    status: new Map(),
    inHullCleanup: false,
    insertedPoints: new Set(),
  }
}

/** Find the face_id whose 3 vertex ids equal {a, b, c} as a set. O(faces.size). */
function findFaceByVertexSet(
  faces: Map<number, Triangle>,
  a: number,
  b: number,
  c: number,
): number | null {
  for (const [id, [v1, v2, v3]] of faces) {
    if (
      (v1 === a || v2 === a || v3 === a) &&
      (v1 === b || v2 === b || v3 === b) &&
      (v1 === c || v2 === c || v3 === c)
    ) {
      return id
    }
  }
  return null
}

function applyEvent(state: MeshState, ev: TraceEvent): void {
  // Per-p cascade → hull-cleanup phase transition: clear leftover status
  if (ev.point_index === null && !state.inHullCleanup) {
    state.status.clear()
    state.inHullCleanup = true
  }

  switch (ev.type) {
    case 'begin_insert':
      state.status.clear()
      state.inHullCleanup = false
      state.insertedPoints.add(ev.vertex_id)
      break
    case 'split3':
      state.faces.delete(ev.old_face.id)
      state.status.delete(ev.old_face.id)
      for (const f of ev.new_faces) {
        state.faces.set(f.id, f.vertices)
        state.status.set(f.id, 'pending')
      }
      break
    case 'flip':
    case 'hull_cleanup_flip':
      for (const id of ev.old_face_ids) {
        state.faces.delete(id)
        state.status.delete(id)
      }
      for (const f of ev.new_faces) {
        state.faces.set(f.id, f.vertices)
        state.status.set(f.id, 'pending')
      }
      break
    case 'incircle_test': {
      const { a, b, p } = ev.kite_vertices
      const fid = findFaceByVertexSet(state.faces, a, b, p)
      if (fid !== null) {
        state.status.set(fid, ev.passed ? 'passed' : 'failed')
      }
      break
    }
    case 'strip_ghosts':
      // Final state: every tint goes away, only the clean triangulation remains
      state.status.clear()
      for (const id of ev.removed_face_ids) {
        state.faces.delete(id)
      }
      break
    default:
      // rebucket_after_split, rebucket_after_flip — no face state change
      break
  }
}

export function replayTo(events: TraceEvent[], step: number): MeshState {
  const s = emptyMesh()
  const limit = Math.max(0, Math.min(step, events.length))
  for (let i = 0; i < limit; i++) applyEvent(s, events[i])
  return s
}
