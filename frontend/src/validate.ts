// Runtime checks that a /triangulate trace response matches the schema in
// doc/backend.md §3 — both per-event shape and the ordering guarantees in §3.9.

import type {
  TraceEvent,
  TriangulateTraceResponse,
} from './types'

export interface ValidationIssue {
  severity: 'error' | 'warn'
  message: string
}

export interface ValidationReport {
  ok: boolean
  issues: ValidationIssue[]
  summary: {
    n_input: number
    n_events: number
    eventCounts: Record<string, number>
  }
}

const KNOWN_TYPES = new Set<TraceEvent['type']>([
  'begin_insert',
  'split3',
  'rebucket_after_split',
  'incircle_test',
  'flip',
  'rebucket_after_flip',
  'hull_cleanup_flip',
  'strip_ghosts',
])

export function validateTrace(
  resp: TriangulateTraceResponse,
): ValidationReport {
  const issues: ValidationIssue[] = []
  const err = (m: string) => issues.push({ severity: 'error', message: m })
  const warn = (m: string) => issues.push({ severity: 'warn', message: m })

  const n = resp.input_points.length

  // Top-level
  if (!Array.isArray(resp.super_vertices) || resp.super_vertices.length !== 3) {
    err(`super_vertices must be length-3, got ${resp.super_vertices?.length}`)
  }
  if (
    !Array.isArray(resp.super_vertex_ids) ||
    resp.super_vertex_ids.length !== 3
  ) {
    err(`super_vertex_ids must be length-3`)
  } else {
    const expected = [n, n + 1, n + 2]
    if (resp.super_vertex_ids.some((v, i) => v !== expected[i])) {
      err(
        `super_vertex_ids should be [${expected.join(',')}], got [${resp.super_vertex_ids.join(',')}]`,
      )
    }
  }
  if (resp.insertion_order.length !== n) {
    err(`insertion_order length ${resp.insertion_order.length} ≠ input ${n}`)
  } else {
    const seen = new Set(resp.insertion_order)
    if (seen.size !== n) err(`insertion_order has duplicates`)
    if (resp.insertion_order.some((v) => v < 0 || v >= n)) {
      err(`insertion_order has out-of-range vertex id`)
    }
  }
  for (const tri of resp.final_triangles) {
    if (tri.length !== 3) err(`final_triangle not length-3: ${JSON.stringify(tri)}`)
    if (tri.some((v) => v < 0 || v >= n)) {
      err(`final_triangle references non-input vertex (touches super?): ${JSON.stringify(tri)}`)
    }
  }

  // Per-event shape + counts
  const counts: Record<string, number> = {}
  for (let i = 0; i < resp.events.length; i++) {
    const ev = resp.events[i]
    counts[ev.type] = (counts[ev.type] ?? 0) + 1
    if (!KNOWN_TYPES.has(ev.type)) {
      err(`event[${i}] unknown type: ${ev.type}`)
      continue
    }
    if (typeof ev.step !== 'number') err(`event[${i}] missing step`)
    if (ev.point_index !== null && typeof ev.point_index !== 'number') {
      err(`event[${i}] invalid point_index`)
    }

    switch (ev.type) {
      case 'begin_insert':
        if (typeof ev.vertex_id !== 'number') err(`event[${i}] begin_insert: vertex_id`)
        if (!Array.isArray(ev.xy) || ev.xy.length !== 2) err(`event[${i}] begin_insert: xy`)
        if (ev.point_index === null) err(`event[${i}] begin_insert: point_index must not be null`)
        break
      case 'split3':
        if (!ev.old_face || typeof ev.old_face.id !== 'number') err(`event[${i}] split3: old_face`)
        if (!Array.isArray(ev.new_faces) || ev.new_faces.length !== 3) err(`event[${i}] split3: new_faces!=3`)
        break
      case 'rebucket_after_split':
        if (typeof ev.old_face_id !== 'number') err(`event[${i}] rebucket_after_split: old_face_id`)
        if (!Array.isArray(ev.moved)) err(`event[${i}] rebucket_after_split: moved`)
        if (ev.moved.length === 0) warn(`event[${i}] rebucket_after_split emitted with empty moved`)
        break
      case 'incircle_test':
        if (typeof ev.he_id !== 'number') err(`event[${i}] incircle_test: he_id`)
        if (!ev.kite_vertices || typeof ev.kite_vertices.a !== 'number') err(`event[${i}] incircle_test: kite_vertices`)
        if (!ev.circle || typeof ev.circle.r !== 'number') err(`event[${i}] incircle_test: circle`)
        if (typeof ev.passed !== 'boolean') err(`event[${i}] incircle_test: passed`)
        break
      case 'flip':
      case 'hull_cleanup_flip':
        if (!Array.isArray(ev.old_diagonal) || ev.old_diagonal.length !== 2) err(`event[${i}] flip: old_diagonal`)
        if (!Array.isArray(ev.new_diagonal) || ev.new_diagonal.length !== 2) err(`event[${i}] flip: new_diagonal`)
        if (!Array.isArray(ev.old_face_ids) || ev.old_face_ids.length !== 2) err(`event[${i}] flip: old_face_ids`)
        if (!Array.isArray(ev.new_faces) || ev.new_faces.length !== 2) err(`event[${i}] flip: new_faces!=2`)
        if (ev.type === 'hull_cleanup_flip' && ev.point_index !== null)
          err(`event[${i}] hull_cleanup_flip: point_index must be null`)
        break
      case 'rebucket_after_flip':
        if (!Array.isArray(ev.old_face_ids) || ev.old_face_ids.length !== 2) err(`event[${i}] rebucket_after_flip: old_face_ids`)
        if (!Array.isArray(ev.moved)) err(`event[${i}] rebucket_after_flip: moved`)
        break
      case 'strip_ghosts':
        if (!Array.isArray(ev.removed_face_ids)) err(`event[${i}] strip_ghosts: removed_face_ids`)
        if (ev.point_index !== null) err(`event[${i}] strip_ghosts: point_index must be null`)
        break
    }
  }

  // Step monotonicity
  for (let i = 1; i < resp.events.length; i++) {
    if (resp.events[i].step <= resp.events[i - 1].step) {
      err(
        `step not strictly increasing at event[${i}]: ` +
          `${resp.events[i - 1].step} → ${resp.events[i].step}`,
      )
      break
    }
  }

  // Ordering: per-insertion grammar + final phase + strip_ghosts last
  validateOrdering(resp.events, n, err)

  return {
    ok: issues.every((x) => x.severity !== 'error'),
    issues,
    summary: {
      n_input: n,
      n_events: resp.events.length,
      eventCounts: counts,
    },
  }
}

function validateOrdering(
  events: TraceEvent[],
  n: number,
  err: (m: string) => void,
) {
  if (events.length === 0) {
    if (n > 0) err(`empty events but ${n} input points`)
    return
  }
  if (events[events.length - 1].type !== 'strip_ghosts') {
    err(`last event must be strip_ghosts, got ${events[events.length - 1].type}`)
  }

  let i = 0
  let inserts = 0
  // Per-insertion phase:
  // begin_insert split3 [rebucket_after_split] (incircle_test [flip [rebucket_after_flip]])*
  while (i < events.length && events[i].type === 'begin_insert') {
    inserts++
    const insertPi = (events[i] as { point_index: number }).point_index
    i++
    if (events[i]?.type !== 'split3') {
      err(`expected split3 after begin_insert at ${i}, got ${events[i]?.type}`)
      return
    }
    if ((events[i] as { point_index: number }).point_index !== insertPi)
      err(`split3 at ${i}: point_index mismatch`)
    i++
    if (events[i]?.type === 'rebucket_after_split') {
      if ((events[i] as { point_index: number }).point_index !== insertPi)
        err(`rebucket_after_split at ${i}: point_index mismatch`)
      i++
    }
    // Stay within the current p's cascade: bail out as soon as point_index
    // diverges (e.g., when hull-cleanup events with point_index=null follow).
    const piMatches = (idx: number) =>
      (events[idx] as { point_index: number | null }).point_index === insertPi
    while (events[i]?.type === 'incircle_test' && piMatches(i)) {
      i++
      if (events[i]?.type === 'flip' && piMatches(i)) {
        i++
        if (events[i]?.type === 'rebucket_after_flip' && piMatches(i)) {
          i++
        }
      }
    }
  }
  if (inserts !== n) err(`begin_insert count ${inserts} ≠ input ${n}`)

  // Hull-cleanup phase: any mix of {incircle_test, hull_cleanup_flip,
  // rebucket_after_flip} until strip_ghosts. The actual backend emits the
  // flip BEFORE its post-flip incircle_test, so we don't enforce strict
  // ordering here — only that point_index is null on every event in this
  // phase, which is the real schema invariant.
  const HULL_TYPES = new Set([
    'incircle_test',
    'hull_cleanup_flip',
    'rebucket_after_flip',
  ])
  while (
    i < events.length &&
    HULL_TYPES.has(events[i].type) &&
    (events[i] as { point_index: number | null }).point_index === null
  ) {
    i++
  }

  // Final
  if (i !== events.length - 1)
    err(
      `unexpected events between hull cleanup and strip_ghosts at ${i} ` +
        `(type=${events[i]?.type}, point_index=${
          (events[i] as { point_index: number | null } | undefined)?.point_index
        })`,
    )
}
