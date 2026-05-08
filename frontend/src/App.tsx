import { useEffect, useRef, useState } from 'react'
import {
  generatePoints,
  triangulate,
} from './api'
import type {
  GeneratorKind,
  Point,
  TraceEvent,
  Triangle,
  TriangulateTraceResponse,
} from './types'
import { validateTrace, type ValidationReport } from './validate'
import { replayTo, type FaceStatus } from './replay'
import './App.css'

const PAD = 24
const PANEL_BODY_WIDTH = 300
const TAB_WIDTH = 30 // narrow vertical "folder tab" toggle
const MIN_CANVAS_W = 400
const MIN_CANVAS_H = 300

type Viewport = { zoom: number; panX: number; panY: number }
const DEFAULT_VIEWPORT: Viewport = { zoom: 1, panX: 0, panY: 0 }

// Playback speed/detail level (per doc/frontend.md):
//   L1 — slowest, full detail (incircle circle + rings, rebucket pending tint)
//   L2 — faster, drops the in-circle circle/rings + rebucket pending tint
//   L3 — per-point: each event renders instantly with no overlay
//   L4 — instant: jump straight to final triangulation (default)
type Level = 1 | 2 | 3 | 4

const LEVEL_LABELS: Record<Level, string> = {
  1: 'L1 — full detail',
  2: 'L2 — fast',
  3: 'L3 — per-point',
  4: 'L4 — instant',
}

function animMsForLevel(
  level: Level,
  type: TraceEvent['type'],
): number | undefined {
  if (level >= 3) return undefined // L3, L4: no per-event animation
  const L1: Partial<Record<TraceEvent['type'], number>> = {
    begin_insert: 750,
    split3: 800,
    rebucket_after_split: 1000,
    incircle_test: 1000,
    flip: 750,
    rebucket_after_flip: 850,
    hull_cleanup_flip: 750,
    strip_ghosts: 900,
  }
  if (level === 1) return L1[type]
  // L2: shorter durations; in-circle keeps a brief edge pulse, rebucket skipped
  const L2: Partial<Record<TraceEvent['type'], number>> = {
    begin_insert: 450,
    split3: 450,
    incircle_test: 300,
    flip: 450,
    hull_cleanup_flip: 450,
    strip_ghosts: 600,
  }
  return L2[type]
}

function colorForFace(id: number): string {
  // Warm, low-saturation earth-tone palette (avoids pure primaries).
  // Deterministic per face_id via golden-angle hue stepping, but kept dim.
  const hue = (id * 137.508) % 360
  return `hsl(${hue}, 38%, 42%)`
}

function settleMsForLevel(
  level: Level,
  hadAnim: boolean,
  type?: TraceEvent['type'] | null,
): number {
  if (level === 3) return hadAnim ? 80 : 70
  if (level === 2) return hadAnim ? 120 : 50
  // L1 — pause after each event so the user can read the result.
  // Events with info-rich overlays get longer hold times.
  if (hadAnim) {
    if (type === 'incircle_test') return 650
    if (type === 'rebucket_after_split' || type === 'rebucket_after_flip')
      return 550
    return 400
  }
  return 100
}

function niceGridStep(targetSpacing: number): number {
  if (!Number.isFinite(targetSpacing) || targetSpacing <= 0) return 0.1
  const k = Math.floor(Math.log10(targetSpacing))
  const base = Math.pow(10, k)
  const m = targetSpacing / base
  if (m < 1.5) return base
  if (m < 3.5) return 2 * base
  if (m < 7.5) return 5 * base
  return 10 * base
}

function drawGrid(
  ctx: CanvasRenderingContext2D,
  canvas: HTMLCanvasElement,
  base: { wcx: number; wcy: number; baseScale: number },
  viewport: Viewport,
  tx: (x: number) => number,
  ty: (y: number) => number,
) {
  const s = base.baseScale * viewport.zoom
  const cx = canvas.width / 2 + viewport.panX
  const cy = canvas.height / 2 + viewport.panY
  const wxMin = base.wcx + (0 - cx) / s
  const wxMax = base.wcx + (canvas.width - cx) / s
  const wyMax = base.wcy - (0 - cy) / s
  const wyMin = base.wcy - (canvas.height - cy) / s
  const step = niceGridStep((wxMax - wxMin) / 10)
  if (!Number.isFinite(step) || step <= 0) return

  ctx.save()
  ctx.strokeStyle = '#ecebe5'
  ctx.lineWidth = 0.5
  ctx.setLineDash([])
  ctx.beginPath()

  const x0 = Math.ceil(wxMin / step) * step
  for (let x = x0; x <= wxMax + step / 2; x += step) {
    const sx = tx(x)
    ctx.moveTo(sx, 0)
    ctx.lineTo(sx, canvas.height)
  }
  const y0 = Math.ceil(wyMin / step) * step
  for (let y = y0; y <= wyMax + step / 2; y += step) {
    const sy = ty(y)
    ctx.moveTo(0, sy)
    ctx.lineTo(canvas.width, sy)
  }
  ctx.stroke()
  ctx.restore()
}

function downloadBlob(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = filename
  document.body.appendChild(a)
  a.click()
  document.body.removeChild(a)
  URL.revokeObjectURL(url)
}

export default function App() {
  const [kind, setKind] = useState<GeneratorKind>('uniform')
  const [countInput, setCountInput] = useState('50')
  const [resp, setResp] = useState<TriangulateTraceResponse | null>(null)
  const [report, setReport] = useState<ValidationReport | null>(null)
  const [error, setError] = useState<string>('')
  const [busy, setBusy] = useState(false)
  const [inputPoints, setInputPoints] = useState<Point[]>([])
  const [step, setStep] = useState(0)
  const [viewport, setViewport] = useState<Viewport>(DEFAULT_VIEWPORT)
  const [playing, setPlaying] = useState(false)
  const playingRef = useRef(playing)
  playingRef.current = playing
  const [level, setLevel] = useState<Level>(4)
  const [showReport, setShowReport] = useState(true)
  const [showLog, setShowLog] = useState(false)
  const [showGrid, setShowGrid] = useState(true)
  const [solo, setSolo] = useState<{
    point: number
    beginStep: number
    endStep: number
    bboxWorld: { xmin: number; xmax: number; ymin: number; ymax: number } | null
  } | null>(null)
  const [canvasW, setCanvasW] = useState(800)
  const [canvasH, setCanvasH] = useState(600)
  const canvasRef = useRef<HTMLCanvasElement | null>(null)
  const layoutRef = useRef<HTMLElement | null>(null)
  const scrubberRef = useRef<HTMLDivElement | null>(null)

  useEffect(() => {
    function measure() {
      const layout = layoutRef.current
      if (!layout) return
      const anyOpen = showReport || showLog
      const sidePanel = TAB_WIDTH + (anyOpen ? PANEL_BODY_WIDTH : 0)
      const layoutGap = 16 // .layout gap
      const w = Math.max(
        MIN_CANVAS_W,
        layout.clientWidth - sidePanel - layoutGap,
      )
      const scrubber = scrubberRef.current
      const scrubberH = scrubber ? scrubber.offsetHeight + 8 : 0 // 8 = margin-top
      const h = Math.max(MIN_CANVAS_H, layout.clientHeight - scrubberH)
      setCanvasW(w)
      setCanvasH(h)
    }
    measure()
    const ro = new ResizeObserver(measure)
    if (layoutRef.current) ro.observe(layoutRef.current)
    if (scrubberRef.current) ro.observe(scrubberRef.current)
    window.addEventListener('resize', measure)
    return () => {
      ro.disconnect()
      window.removeEventListener('resize', measure)
    }
  }, [showReport, showLog, resp])

  // Mirror latest resp into a ref so the wheel listener (installed once)
  // can read the current input_points without re-binding.
  const respRef = useRef<TriangulateTraceResponse | null>(null)
  respRef.current = resp

  async function generateRandom() {
    setError('')
    setBusy(true)
    const count = Math.max(1, Math.min(500, parseInt(countInput, 10) || 50))
    try {
      const gen = await generatePoints({ kind, count })
      setInputPoints(gen.points)
      setResp(null)
      setReport(null)
      setStep(0)
      setPlaying(false)
      setSolo(null)
      setViewport(DEFAULT_VIEWPORT)
    } catch (e) {
      setError(String(e))
    } finally {
      setBusy(false)
    }
  }

  async function runTriangulate() {
    if (inputPoints.length < 3) {
      setError('need at least 3 points')
      return
    }
    setError('')
    setBusy(true)
    try {
      const tr = await triangulate({
        points: inputPoints,
        trace: true,
      })
      setResp(tr)
      setReport(validateTrace(tr))
      setSolo(null)
      // Keep viewport — points stay where the user placed them
      if (level === 4) {
        setStep(tr.events.length)
        setPlaying(false)
      } else {
        setStep(0)
        setPlaying(true)
      }
    } catch (e) {
      setError(String(e))
    } finally {
      setBusy(false)
    }
  }

  function clearAll() {
    setError('')
    setInputPoints([])
    setResp(null)
    setReport(null)
    setStep(0)
    setPlaying(false)
    setSolo(null)
    setViewport(DEFAULT_VIEWPORT)
  }

  function exportJson() {
    if (inputPoints.length === 0) return
    const data = {
      points: inputPoints.map(([x, y]) => [x, y]),
      ...(resp ? { triangles: resp.final_triangles } : {}),
    }
    downloadBlob(
      new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' }),
      'delaunay-points.json',
    )
  }

  function exportPng() {
    const canvas = canvasRef.current
    if (!canvas) return
    canvas.toBlob((blob) => {
      if (blob) downloadBlob(blob, 'delaunay.png')
    }, 'image/png')
  }

  // --- animation lifecycle (decoupled from viewport) ---

  const animRafRef = useRef<number | null>(null)
  const animStartRef = useRef<number>(0)
  const lastStepKeyRef = useRef<string>('')
  const advanceTimerRef = useRef<number | null>(null)
  const soloRef = useRef(solo)
  soloRef.current = solo

  useEffect(() => {
    const canvas = canvasRef.current
    if (!canvas) return

    if (animRafRef.current !== null) {
      cancelAnimationFrame(animRafRef.current)
      animRafRef.current = null
    }
    if (advanceTimerRef.current !== null) {
      clearTimeout(advanceTimerRef.current)
      advanceTimerRef.current = null
    }

    // Input phase: no resp yet → just dots
    if (!resp) {
      drawScene(
        canvas,
        inputPoints,
        [[0, 0], [0, 0], [0, 0]],
        new Map(),
        new Map(),
        new Set(),
        null,
        1,
        viewport,
        level,
        showGrid,
        null,
        undefined,
      )
      return
    }

    const mesh = replayTo(resp.events, step)
    const currentEvent: TraceEvent | null =
      step > 0 ? resp.events[step - 1] : null

    // For strip_ghosts: snapshot the soon-to-die super-touching faces so we
    // can fade them out during the animation.
    let ghostFaces: Map<number, Triangle> | undefined
    if (currentEvent?.type === 'strip_ghosts') {
      const pre = replayTo(resp.events, step - 1)
      ghostFaces = new Map()
      for (const id of currentEvent.removed_face_ids) {
        const v = pre.faces.get(id)
        if (v) ghostFaces.set(id, v)
      }
    }

    const render = (phase: number) => {
      drawScene(
        canvas,
        resp.input_points,
        resp.super_vertices,
        mesh.faces,
        mesh.status,
        mesh.insertedPoints,
        currentEvent,
        phase,
        viewport,
        level,
        showGrid,
        solo,
        ghostFaces,
      )
    }

    const animMs = currentEvent
      ? animMsForLevel(level, currentEvent.type)
      : undefined

    const totalEvents = resp.events.length
    const soloEnd = soloRef.current?.endStep ?? totalEvents
    const playUpperBound = Math.min(totalEvents, soloEnd)

    const scheduleAdvance = (delay: number) => {
      advanceTimerRef.current = window.setTimeout(() => {
        advanceTimerRef.current = null
        if (!playingRef.current) return
        if (step >= playUpperBound) {
          setPlaying(false)
          return
        }
        setStep((s) => Math.min(playUpperBound, s + 1))
      }, delay)
    }

    if (animMs === undefined) {
      render(1)
      if (playingRef.current) {
        if (step >= playUpperBound) setPlaying(false)
        else
          scheduleAdvance(
            settleMsForLevel(level, false, currentEvent?.type ?? null),
          )
      }
      return () => {
        if (advanceTimerRef.current !== null) {
          clearTimeout(advanceTimerRef.current)
          advanceTimerRef.current = null
        }
      }
    }

    // Only restart animation timer when the underlying step truly changed.
    // Viewport-only changes keep the existing start time so dragging
    // doesn't perpetually reset the animation.
    const stepKey = `${resp.input_points.length}|${step}|${level}`
    if (stepKey !== lastStepKeyRef.current) {
      animStartRef.current = performance.now()
      lastStepKeyRef.current = stepKey
    }

    const tick = () => {
      const elapsed = performance.now() - animStartRef.current
      const phase = Math.min(1, elapsed / animMs)
      render(phase)
      if (phase < 1) {
        animRafRef.current = requestAnimationFrame(tick)
      } else {
        animRafRef.current = null
        if (playingRef.current) {
          if (step >= playUpperBound) setPlaying(false)
          else
            scheduleAdvance(
              settleMsForLevel(level, true, currentEvent?.type ?? null),
            )
        }
      }
    }
    animRafRef.current = requestAnimationFrame(tick)

    return () => {
      if (animRafRef.current !== null) {
        cancelAnimationFrame(animRafRef.current)
        animRafRef.current = null
      }
      if (advanceTimerRef.current !== null) {
        clearTimeout(advanceTimerRef.current)
        advanceTimerRef.current = null
      }
    }
  }, [
    resp,
    inputPoints,
    step,
    viewport,
    playing,
    level,
    canvasW,
    canvasH,
    solo,
    showGrid,
  ])

  // --- wheel zoom (installed once, reads via refs) ---

  useEffect(() => {
    const canvas = canvasRef.current
    if (!canvas) return
    const handler = (e: WheelEvent) => {
      const r = respRef.current
      if (!r) return
      e.preventDefault()
      const rect = canvas.getBoundingClientRect()
      const mx = e.clientX - rect.left
      const my = e.clientY - rect.top
      const factor = e.deltaY < 0 ? 1.15 : 1 / 1.15
      setViewport((v) =>
        zoomAtCursor(v, canvas, r.input_points, mx, my, factor),
      )
    }
    canvas.addEventListener('wheel', handler, { passive: false })
    return () => canvas.removeEventListener('wheel', handler)
  }, [])

  // --- drag pan ---

  const dragRef = useRef<{
    startX: number
    startY: number
    startPanX: number
    startPanY: number
    moved: boolean
  } | null>(null)
  const [erasing, setErasing] = useState(false)
  const erasingRef = useRef(false)
  erasingRef.current = erasing

  function eraseAtClient(e: { clientX: number; clientY: number }) {
    const canvas = canvasRef.current
    if (!canvas) return
    const rect = canvas.getBoundingClientRect()
    const mx = e.clientX - rect.left
    const my = e.clientY - rect.top
    setInputPoints((pts) => {
      const idx = findClickedPointId(canvas, [], pts, viewport, mx, my)
      return idx !== null ? pts.filter((_, i) => i !== idx) : pts
    })
  }

  const onMouseDown = (e: React.MouseEvent<HTMLCanvasElement>) => {
    // Right button = erase mode (input phase only). Erase under cursor
    // immediately on press; subsequent moves keep erasing while held.
    if (e.button === 2) {
      if (resp) return
      e.preventDefault()
      setErasing(true)
      eraseAtClient(e)
      return
    }
    dragRef.current = {
      startX: e.clientX,
      startY: e.clientY,
      startPanX: viewport.panX,
      startPanY: viewport.panY,
      moved: false,
    }
  }
  const onMouseMove = (e: React.MouseEvent<HTMLCanvasElement>) => {
    if (erasingRef.current) {
      eraseAtClient(e)
      return
    }
    const d = dragRef.current
    if (!d) return
    const dx = e.clientX - d.startX
    const dy = e.clientY - d.startY
    if (!d.moved && (Math.abs(dx) > 3 || Math.abs(dy) > 3)) d.moved = true
    if (d.moved) {
      setViewport((v) => ({
        ...v,
        panX: d.startPanX + dx,
        panY: d.startPanY + dy,
      }))
    }
  }
  const onMouseUp = (e: React.MouseEvent<HTMLCanvasElement>) => {
    if (e.button === 2 || erasingRef.current) {
      setErasing(false)
      return
    }
    const d = dragRef.current
    dragRef.current = null
    if (!d || d.moved) return
    // Treated as click (no drag motion)
    const canvas = canvasRef.current
    if (!canvas) return
    const rect = canvas.getBoundingClientRect()
    const mx = e.clientX - rect.left
    const my = e.clientY - rect.top

    if (!resp) {
      // Input phase: add point. Use fixed [0,1] world view (empty ref points)
      // so the same screen position always maps to the same world coord.
      const w = screenToWorld(canvas, [], viewport, mx, my)
      setInputPoints((pts) => [...pts, w])
      return
    }
    // Replay phase, in final state: try solo replay on the clicked point.
    // Transform ref is `[]` to match drawScene's fixed [0,1] view.
    if (step >= resp.events.length && !solo) {
      const idx = findClickedPointId(
        canvas,
        [],
        inputPoints,
        viewport,
        mx,
        my,
      )
      if (idx !== null) startSoloReplay(idx)
    }
  }
  const onMouseLeave = () => {
    dragRef.current = null
    setErasing(false)
  }

  function findClickedPointId(
    canvas: HTMLCanvasElement,
    transformRef: Point[],
    dataPoints: Point[],
    v: Viewport,
    mx: number,
    my: number,
  ): number | null {
    const t = makeTransform(canvas, transformRef, v)
    let bestI = -1
    let bestD = 12 // px tolerance
    for (let i = 0; i < dataPoints.length; i++) {
      const [x, y] = dataPoints[i]
      const sx = t.tx(x), sy = t.ty(y)
      const d = Math.hypot(sx - mx, sy - my)
      if (d < bestD) {
        bestD = d
        bestI = i
      }
    }
    return bestI >= 0 ? bestI : null
  }

  const onContextMenu = (e: React.MouseEvent<HTMLCanvasElement>) => {
    e.preventDefault()
    if (resp) return // only erase during input phase
    const canvas = canvasRef.current
    if (!canvas) return
    const rect = canvas.getBoundingClientRect()
    const mx = e.clientX - rect.left
    const my = e.clientY - rect.top
    // Input phase uses fixed [0,1] world view → pass [] as transform ref
    const idx = findClickedPointId(canvas, [], inputPoints, viewport, mx, my)
    if (idx !== null) {
      setInputPoints((pts) => pts.filter((_, i) => i !== idx))
    }
  }

  function startSoloReplay(p: number) {
    if (!resp) return
    const events = resp.events
    const beginIdx = events.findIndex(
      (e) => e.type === 'begin_insert' && e.vertex_id === p,
    )
    if (beginIdx < 0) return
    let endIdx = beginIdx + 1
    while (
      endIdx < events.length &&
      events[endIdx].point_index === p
    ) {
      endIdx++
    }

    // Walk this point's cascade and gather every input vertex coord touched
    // (kite vertices + face-corner vertices); use that to compute a focus
    // bbox for the spotlight + auto-zoom.
    const xs: number[] = []
    const ys: number[] = []
    const addPt = (id: number) => {
      if (id < resp.input_points.length) {
        xs.push(resp.input_points[id][0])
        ys.push(resp.input_points[id][1])
      }
    }
    for (let i = beginIdx; i < endIdx; i++) {
      const ev = events[i]
      if (ev.type === 'split3') {
        ev.old_face.vertices.forEach(addPt)
        for (const f of ev.new_faces) f.vertices.forEach(addPt)
      } else if (ev.type === 'flip' || ev.type === 'hull_cleanup_flip') {
        for (const f of ev.new_faces) f.vertices.forEach(addPt)
        ev.old_diagonal.forEach(addPt)
        ev.new_diagonal.forEach(addPt)
      } else if (ev.type === 'incircle_test') {
        addPt(ev.kite_vertices.a)
        addPt(ev.kite_vertices.b)
        addPt(ev.kite_vertices.p)
        addPt(ev.kite_vertices.d)
      }
    }
    addPt(p)

    let bboxWorld: {
      xmin: number; xmax: number; ymin: number; ymax: number
    } | null = null
    let zoom = viewport.zoom
    let panX = viewport.panX
    let panY = viewport.panY

    if (xs.length > 0) {
      let xmin = Math.min(...xs), xmax = Math.max(...xs)
      let ymin = Math.min(...ys), ymax = Math.max(...ys)
      const padX = Math.max((xmax - xmin) * 0.18, 0.03)
      const padY = Math.max((ymax - ymin) * 0.18, 0.03)
      xmin -= padX; xmax += padX
      ymin -= padY; ymax += padY
      bboxWorld = { xmin, xmax, ymin, ymax }

      const canvas = canvasRef.current
      if (canvas) {
        const dx = xmax - xmin
        const dy = ymax - ymin
        const W = canvas.width - 2 * PAD
        const H = canvas.height - 2 * PAD
        const baseScale = Math.min(W, H)
        // Aim for the spotlight bbox to fill ~75% of canvas.
        const targetFraction = 0.75
        const z = Math.min(
          (targetFraction * canvas.width) / (baseScale * dx),
          (targetFraction * canvas.height) / (baseScale * dy),
        )
        zoom = Math.max(1, Math.min(30, z))
        const s = baseScale * zoom
        const cxw = (xmin + xmax) / 2
        const cyw = (ymin + ymax) / 2
        panX = -(cxw - 0.5) * s
        panY = +(cyw - 0.5) * s
      }
    }

    setSolo({ point: p, beginStep: beginIdx, endStep: endIdx, bboxWorld })
    setLevel(1)
    setStep(beginIdx)
    setViewport({ zoom, panX, panY })
    setPlaying(true)
  }

  function exitSolo() {
    if (!solo) return
    setSolo(null)
    setPlaying(false)
    if (resp) setStep(resp.events.length)
  }

  // --- spacebar play/pause + Esc exits solo ---
  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      const t = e.target as HTMLElement | null
      const inFormControl =
        t &&
        (t.tagName === 'INPUT' ||
          t.tagName === 'SELECT' ||
          t.tagName === 'TEXTAREA' ||
          t.tagName === 'BUTTON')
      if (e.code === 'Escape' && solo) {
        e.preventDefault()
        exitSolo()
        return
      }
      if (e.code === 'Space' && !inFormControl) {
        if (!resp) return
        e.preventDefault()
        // inline togglePlay logic to avoid stale closures
        if (level === 4) {
          setStep(resp.events.length)
          setPlaying(false)
          return
        }
        if (playingRef.current) {
          setPlaying(false)
        } else {
          if (step >= resp.events.length) setStep(0)
          setPlaying(true)
        }
        return
      }
      if (!resp || inFormControl) return
      if (e.code === 'ArrowLeft') {
        e.preventDefault()
        setPlaying(false)
        setStep((s) => Math.max(0, s - 1))
      } else if (e.code === 'ArrowRight') {
        e.preventDefault()
        setPlaying(false)
        setStep((s) => Math.min(resp.events.length, s + 1))
      } else if (e.code === 'Home') {
        e.preventDefault()
        setPlaying(false)
        setStep(0)
      } else if (e.code === 'End') {
        e.preventDefault()
        setPlaying(false)
        setStep(resp.events.length)
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
    // re-bind whenever the values inlined above change
  }, [resp, step, level, solo])

  const totalSteps = resp?.events.length ?? 0
  const currentEvent: TraceEvent | null =
    resp && step > 0 ? resp.events[step - 1] : null

  // Manual user actions auto-pause playback
  const setStepUser = (s: number) => {
    setPlaying(false)
    setStep(s)
  }
  const togglePlay = () => {
    // L4: just snap to end; no playback semantics
    if (level === 4) {
      if (resp) setStep(resp.events.length)
      setPlaying(false)
      return
    }
    if (playing) {
      setPlaying(false)
    } else {
      if (totalSteps > 0 && step >= totalSteps) setStep(0)
      setPlaying(true)
    }
  }
  const handleLevelChange = (newLevel: Level) => {
    setLevel(newLevel)
    setPlaying(false)
    if (newLevel === 4 && resp) {
      setStep(resp.events.length)
    }
  }

  return (
    <div className="app">
      <header className="app-header">
        <div className="app-header-left">
          <span className="app-title">Delaunay Triangulation Illustrator</span>
          <StatusBadge
            playing={playing}
            solo={solo}
            hasResp={!!resp}
            atEnd={!!resp && step >= resp.events.length}
            inputCount={inputPoints.length}
          />
        </div>
        <span className="app-meta">CSE 555 · 2026</span>
      </header>

      <section className="controls">
        <label>
          kind
          <select
            value={kind}
            onChange={(e) => setKind(e.target.value as GeneratorKind)}
            disabled={playing || busy}
          >
            <option value="uniform">uniform</option>
            <option value="clustered">clustered</option>
            <option value="grid">grid</option>
            <option value="near-collinear">near-collinear</option>
          </select>
        </label>
        <label>
          count
          <input
            type="number"
            min={1}
            max={500}
            value={countInput}
            onChange={(e) => setCountInput(e.target.value)}
            disabled={playing || busy}
          />
        </label>

        <button
          onClick={generateRandom}
          disabled={busy || playing}
          title="🎲 generate a random point set"
        >
          🎲 random
        </button>
        <button
          onClick={clearAll}
          disabled={playing || (inputPoints.length === 0 && !resp)}
        >
          clear
        </button>
        <button
          onClick={() => setShowGrid((v) => !v)}
          title="toggle background grid"
        >
          {showGrid ? 'grid: on' : 'grid: off'}
        </button>

        <button
          className="primary spaced"
          onClick={runTriangulate}
          disabled={busy || playing || inputPoints.length < 3}
          title="run RIC on the current points"
        >
          {busy ? 'running…' : 'triangulate'}
        </button>
        <button
          onClick={() => setViewport(DEFAULT_VIEWPORT)}
          title="reset zoom + pan"
        >
          reset view
        </button>

        {!resp && inputPoints.length > 0 && (
          <span className="msg">left = add · right = erase</span>
        )}
        {resp && step >= (resp?.events.length ?? 0) && !solo && (
          <span className="msg">click a point to solo-replay its insertion</span>
        )}
        {solo && (
          <button onClick={exitSolo} className="exit-solo">
            exit solo (esc)
          </button>
        )}

        <ExportMenu
          onJson={exportJson}
          onPng={exportPng}
          disabled={playing || (inputPoints.length === 0 && !resp)}
        />
      </section>

      {error && <pre className="error">{error}</pre>}

      <section className="layout" ref={layoutRef}>
        <div>
          <canvas
            ref={canvasRef}
            className={
              resp
                ? undefined
                : erasing
                  ? 'canvas-erase'
                  : 'canvas-input'
            }
            width={canvasW}
            height={canvasH}
            onMouseDown={onMouseDown}
            onMouseMove={onMouseMove}
            onMouseUp={onMouseUp}
            onMouseLeave={onMouseLeave}
            onContextMenu={onContextMenu}
            style={{
              border: '1px solid #444',
              background: '#fff',
              cursor: 'grab',
              touchAction: 'none',
            }}
          />
          {resp && (
            <div
              className="scrubber"
              ref={scrubberRef}
              style={{ width: canvasW }}
            >
              <input
                type="range"
                min={0}
                max={totalSteps}
                value={step}
                onChange={(e) => setStepUser(parseInt(e.target.value, 10))}
                style={
                  {
                    width: '100%',
                    '--val': totalSteps > 0 ? step / totalSteps : 0,
                  } as React.CSSProperties
                }
              />
              <div className="scrubber-readout">
                <span className="step-counter">
                  step {step} / {totalSteps}
                </span>
                <span className="event-type">
                  {currentEvent ? `← ${currentEvent.type}` : '(initial)'}
                </span>
                <div
                  className="level-control"
                  title="playback detail / speed level"
                >
                  <div className="level-slider">
                    <input
                      type="range"
                      min={1}
                      max={4}
                      step={1}
                      value={level}
                      list="level-ticks"
                      onChange={(e) =>
                        handleLevelChange(
                          parseInt(e.target.value, 10) as Level,
                        )
                      }
                    />
                    <datalist id="level-ticks">
                      <option value="1" label="L1" />
                      <option value="2" label="L2" />
                      <option value="3" label="L3" />
                      <option value="4" label="L4" />
                    </datalist>
                    <div className="level-ticks-labels">
                      {([1, 2, 3, 4] as Level[]).map((l) => (
                        <span
                          key={l}
                          className={l === level ? 'active' : ''}
                          onClick={() => handleLevelChange(l)}
                        >
                          L{l}
                        </span>
                      ))}
                    </div>
                  </div>
                  <span className="level-label">{LEVEL_LABELS[level]}</span>
                </div>
                <button
                  onClick={togglePlay}
                  disabled={totalSteps === 0}
                  title={
                    level === 4
                      ? 'jump to final'
                      : playing
                        ? 'pause'
                        : 'play'
                  }
                >
                  {level === 4 ? '⏭⏭' : playing ? '⏸' : '⏵'}
                </button>
                <button onClick={() => setStepUser(0)} disabled={step === 0}>
                  ⏮
                </button>
                <button
                  onClick={() => setStepUser(Math.max(0, step - 1))}
                  disabled={step === 0}
                >
                  ◀
                </button>
                <button
                  onClick={() => setStepUser(Math.min(totalSteps, step + 1))}
                  disabled={step >= totalSteps}
                >
                  ▶
                </button>
                <button
                  onClick={() => setStepUser(totalSteps)}
                  disabled={step >= totalSteps}
                >
                  ⏭
                </button>
              </div>
            </div>
          )}
        </div>
        <aside className="side-stack">
          <div className="side-panel">
            <button
              className={`panel-tab ${showReport ? 'open' : ''}`}
              onClick={() => setShowReport((v) => !v)}
              title="toggle validation panel"
            >
              validation
            </button>
            {showReport && (
              <div className="report">
                {report && resp ? (
                  <Report report={report} resp={resp} />
                ) : (
                  <div style={{ color: '#888' }}>(no triangulation yet)</div>
                )}
              </div>
            )}
          </div>
          <div className="side-panel">
            <button
              className={`panel-tab ${showLog ? 'open' : ''}`}
              onClick={() => setShowLog((v) => !v)}
              title="toggle event log"
            >
              log
            </button>
            {showLog && (
              <div className="log">
                {resp ? (
                  <EventLog
                    events={resp.events}
                    step={step}
                    onJump={(s) => setStepUser(s)}
                  />
                ) : (
                  <div style={{ color: '#888' }}>(no triangulation yet)</div>
                )}
              </div>
            )}
          </div>
        </aside>
      </section>
    </div>
  )
}

function Report({
  report,
  resp,
}: {
  report: ValidationReport
  resp: TriangulateTraceResponse
}) {
  return (
    <div>
      <h3>
        validation:{' '}
        <span style={{ color: report.ok ? 'green' : 'crimson' }}>
          {report.ok ? 'OK' : 'FAIL'}
        </span>
      </h3>
      <ul>
        <li>n_input: {report.summary.n_input}</li>
        <li>n_events: {report.summary.n_events}</li>
        <li>final_triangles: {resp.final_triangles.length}</li>
        <li>super_vertex_ids: [{resp.super_vertex_ids.join(', ')}]</li>
      </ul>
      <h4>event counts</h4>
      <ul>
        {Object.entries(report.summary.eventCounts).map(([k, v]) => (
          <li key={k}>
            {k}: {v}
          </li>
        ))}
      </ul>
      {report.issues.length > 0 && (
        <>
          <h4>issues</h4>
          <ul>
            {report.issues.slice(0, 30).map((iss, i) => (
              <li
                key={i}
                style={{ color: iss.severity === 'error' ? 'crimson' : '#a60' }}
              >
                [{iss.severity}] {iss.message}
              </li>
            ))}
          </ul>
          {report.issues.length > 30 && (
            <p>… ({report.issues.length - 30} more)</p>
          )}
        </>
      )}
    </div>
  )
}

function ExportMenu({
  onJson,
  onPng,
  disabled,
}: {
  onJson: () => void
  onPng: () => void
  disabled: boolean
}) {
  const [open, setOpen] = useState(false)
  const ref = useRef<HTMLDivElement | null>(null)
  useEffect(() => {
    if (!open) return
    function onDoc(e: MouseEvent) {
      if (!ref.current?.contains(e.target as Node)) setOpen(false)
    }
    function onKey(e: KeyboardEvent) {
      if (e.code === 'Escape') setOpen(false)
    }
    window.addEventListener('mousedown', onDoc)
    window.addEventListener('keydown', onKey)
    return () => {
      window.removeEventListener('mousedown', onDoc)
      window.removeEventListener('keydown', onKey)
    }
  }, [open])
  return (
    <div className="export-menu" ref={ref}>
      <button
        onClick={() => setOpen((v) => !v)}
        disabled={disabled}
        title="export current state"
      >
        export ▾
      </button>
      {open && (
        <div className="export-menu-pop" role="menu">
          <button
            role="menuitem"
            onClick={() => {
              onJson()
              setOpen(false)
            }}
          >
            JSON · point set
          </button>
          <button
            role="menuitem"
            onClick={() => {
              onPng()
              setOpen(false)
            }}
          >
            PNG · canvas snapshot
          </button>
        </div>
      )}
    </div>
  )
}

function StatusBadge({
  playing,
  solo,
  hasResp,
  atEnd,
  inputCount,
}: {
  playing: boolean
  solo: { point: number } | null
  hasResp: boolean
  atEnd: boolean
  inputCount: number
}) {
  let label: string
  let tone: 'idle' | 'active' | 'solo' | 'done'
  if (solo) {
    label = `solo · p=${solo.point}`
    tone = 'solo'
  } else if (playing) {
    label = 'playing'
    tone = 'active'
  } else if (!hasResp) {
    label = inputCount === 0 ? 'awaiting input' : `${inputCount} pts ready`
    tone = 'idle'
  } else if (atEnd) {
    label = 'final'
    tone = 'done'
  } else {
    label = 'paused'
    tone = 'idle'
  }
  return (
    <span className={`status-badge tone-${tone}`}>
      <span className="status-dot" />
      {label}
    </span>
  )
}

function EventLog({
  events,
  step,
  onJump,
}: {
  events: TraceEvent[]
  step: number
  onJump: (s: number) => void
}) {
  const activeRef = useRef<HTMLLIElement | null>(null)
  const activeIdx = step - 1 // events[k] applied means step = k+1

  useEffect(() => {
    activeRef.current?.scrollIntoView({ block: 'nearest' })
  }, [activeIdx])

  return (
    <div>
      <h4 style={{ margin: '0 0 6px' }}>events ({events.length})</h4>
      <ol className="log-list">
        {events.map((ev, i) => {
          const isActive = i === activeIdx
          return (
            <li
              key={i}
              ref={isActive ? activeRef : undefined}
              className={isActive ? 'active' : ''}
              onClick={() => onJump(i + 1)}
            >
              <span className="log-step">{ev.step}</span>
              <span className="log-type">{ev.type}</span>
              <span className="log-pi">
                {ev.point_index !== null ? `p=${ev.point_index}` : ''}
              </span>
            </li>
          )
        })}
      </ol>
    </div>
  )
}

// --- transform helpers ---

function computeBase(canvas: HTMLCanvasElement, points: Point[]) {
  const W = canvas.width - 2 * PAD
  const H = canvas.height - 2 * PAD
  // Default world view = unit square centred at origin when no points yet
  if (points.length === 0) {
    return {
      baseScale: Math.min(W, H),
      wcx: 0.5,
      wcy: 0.5,
    }
  }
  let xmin = Infinity, ymin = Infinity, xmax = -Infinity, ymax = -Infinity
  for (const [x, y] of points) {
    if (x < xmin) xmin = x
    if (x > xmax) xmax = x
    if (y < ymin) ymin = y
    if (y > ymax) ymax = y
  }
  const xrange = xmax - xmin
  const yrange = ymax - ymin
  let baseScale: number
  if (xrange > 0 && yrange > 0) baseScale = Math.min(W / xrange, H / yrange)
  else if (xrange > 0) baseScale = W / xrange
  else if (yrange > 0) baseScale = H / yrange
  else baseScale = Math.min(W, H)
  return {
    baseScale,
    wcx: (xmin + xmax) / 2,
    wcy: (ymin + ymax) / 2,
  }
}

function screenToWorld(
  canvas: HTMLCanvasElement,
  points: Point[],
  v: Viewport,
  mx: number,
  my: number,
): Point {
  const b = computeBase(canvas, points)
  const s = b.baseScale * v.zoom
  return [
    b.wcx + (mx - canvas.width / 2 - v.panX) / s,
    b.wcy - (my - canvas.height / 2 - v.panY) / s,
  ]
}

interface Transform {
  s: number
  tx: (x: number) => number
  ty: (y: number) => number
}

function makeTransform(
  canvas: HTMLCanvasElement,
  points: Point[],
  v: Viewport,
): Transform {
  const b = computeBase(canvas, points)
  const s = b.baseScale * v.zoom
  const cx = canvas.width / 2 + v.panX
  const cy = canvas.height / 2 + v.panY
  return {
    s,
    tx: (x: number) => cx + (x - b.wcx) * s,
    ty: (y: number) => cy - (y - b.wcy) * s,
  }
}

function zoomAtCursor(
  v: Viewport,
  canvas: HTMLCanvasElement,
  points: Point[],
  mx: number,
  my: number,
  factor: number,
): Viewport {
  const b = computeBase(canvas, points)
  const sBefore = b.baseScale * v.zoom
  const cxBefore = canvas.width / 2 + v.panX
  const cyBefore = canvas.height / 2 + v.panY
  // World coord at cursor before zoom
  const wx = b.wcx + (mx - cxBefore) / sBefore
  const wy = b.wcy - (my - cyBefore) / sBefore
  const newZoom = Math.max(0.05, Math.min(100, v.zoom * factor))
  const sAfter = b.baseScale * newZoom
  // Solve for new pan such that (wx, wy) still maps to (mx, my)
  const panX = mx - canvas.width / 2 - (wx - b.wcx) * sAfter
  const panY = my - canvas.height / 2 + (wy - b.wcy) * sAfter
  return { zoom: newZoom, panX, panY }
}

// --- drawing ---

function drawScene(
  canvas: HTMLCanvasElement,
  points: Point[],
  superVertices: [Point, Point, Point],
  faces: Map<number, Triangle>,
  status: Map<number, FaceStatus>,
  insertedPoints: Set<number>,
  currentEvent: TraceEvent | null,
  phase: number,
  viewport: Viewport,
  level: Level,
  showGrid: boolean,
  solo: {
    bboxWorld: { xmin: number; xmax: number; ymin: number; ymax: number } | null
  } | null,
  ghostFaces: Map<number, Triangle> | undefined,
) {
  const ctx = canvas.getContext('2d')
  if (!ctx) return
  ctx.clearRect(0, 0, canvas.width, canvas.height)

  // Always use fixed [0,1] world view (no auto bbox-fit). Keeps point
  // positions stable across input → triangulate transitions, and matches
  // the world coords manual clicks were captured in.
  const base = computeBase(canvas, [])
  const sScale = base.baseScale * viewport.zoom
  const cx = canvas.width / 2 + viewport.panX
  const cy = canvas.height / 2 + viewport.panY
  const tx = (x: number) => cx + (x - base.wcx) * sScale
  const ty = (y: number) => cy - (y - base.wcy) * sScale
  const s = sScale

  // Grid is drawn regardless of whether any points exist
  if (showGrid) drawGrid(ctx, canvas, base, viewport, tx, ty)

  if (points.length === 0) return

  const n = points.length
  const coordOf = (id: number): Point =>
    id < n ? points[id] : superVertices[id - n]

  // 1. Face fills (status colors). Warm-leaning, low-saturation tints so
  // the canvas stays calm.
  if (level <= 2) {
    const STATUS_FILL: Record<FaceStatus, string> = {
      pending: 'rgba(184, 112, 61, 0.14)', // warm copper / amber
      passed: 'rgba(93, 126, 62, 0.13)', // sage green
      failed: 'rgba(160, 64, 48, 0.16)', // earthy rust
    }
    for (const [id, [a, b, c]] of faces) {
      const st = status.get(id)
      if (!st) continue
      if (level === 2 && st === 'pending') continue
      const pa = coordOf(a), pb = coordOf(b), pc = coordOf(c)
      ctx.fillStyle = STATUS_FILL[st]
      ctx.beginPath()
      ctx.moveTo(tx(pa[0]), ty(pa[1]))
      ctx.lineTo(tx(pb[0]), ty(pb[1]))
      ctx.lineTo(tx(pc[0]), ty(pc[1]))
      ctx.closePath()
      ctx.fill()
    }
  }

  // 2. Mesh edges — split into real-real (solid black) and super (dashed gray)
  const edges = new Set<string>()
  const ek = (a: number, b: number) => `${Math.min(a, b)}-${Math.max(a, b)}`
  for (const [, [a, b, c]] of faces) {
    edges.add(ek(a, b))
    edges.add(ek(b, c))
    edges.add(ek(c, a))
  }
  const realPath = new Path2D()
  const superPath = new Path2D()
  for (const e of edges) {
    const [u, v] = e.split('-').map(Number)
    const pu = coordOf(u), pv = coordOf(v)
    const path = u >= n || v >= n ? superPath : realPath
    path.moveTo(tx(pu[0]), ty(pu[1]))
    path.lineTo(tx(pv[0]), ty(pv[1]))
  }
  ctx.strokeStyle = '#1d1916'
  ctx.lineWidth = 1
  ctx.setLineDash([])
  ctx.stroke(realPath)
  ctx.strokeStyle = '#a8a294'
  ctx.lineWidth = 1
  ctx.setLineDash([4, 3])
  ctx.stroke(superPath)
  ctx.setLineDash([])

  // strip_ghosts fade: render the just-removed faces' edges with falling alpha
  if (
    ghostFaces &&
    currentEvent?.type === 'strip_ghosts' &&
    phase < 1
  ) {
    const ghostAlpha = 1 - phase
    const ghostEdges = new Set<string>()
    for (const [, [a, b, c]] of ghostFaces) {
      ghostEdges.add(ek(a, b))
      ghostEdges.add(ek(b, c))
      ghostEdges.add(ek(c, a))
    }
    ctx.save()
    ctx.globalAlpha = ghostAlpha
    ctx.strokeStyle = '#a8a294'
    ctx.lineWidth = 1
    ctx.setLineDash([4, 3])
    ctx.beginPath()
    for (const e of ghostEdges) {
      const [u, v] = e.split('-').map(Number)
      const pu = coordOf(u), pv = coordOf(v)
      ctx.moveTo(tx(pu[0]), ty(pu[1]))
      ctx.lineTo(tx(pv[0]), ty(pv[1]))
    }
    ctx.stroke()
    ctx.restore()
  }

  // 3. Input points (skip currentP — drawn separately)
  const currentP =
    currentEvent && currentEvent.point_index !== null
      ? currentEvent.point_index
      : null

  // Inserted = warm charcoal; not-yet-inserted (still in some bucket) = warm beige
  const COLOR_INSERTED = '#1d1916'
  const COLOR_PENDING = '#bdb19c'
  for (let i = 0; i < points.length; i++) {
    if (i === currentP) continue
    const [x, y] = points[i]
    ctx.fillStyle = insertedPoints.has(i) ? COLOR_INSERTED : COLOR_PENDING
    ctx.beginPath()
    ctx.arc(tx(x), ty(y), 2.5, 0, Math.PI * 2)
    ctx.fill()
  }

  // 4. Current p — warm coral, distinguishable from accent and edges
  if (currentP !== null && currentP < n) {
    const [px, py] = points[currentP]
    ctx.fillStyle = '#d97757'
    ctx.strokeStyle = '#7a3a25'
    ctx.lineWidth = 1
    ctx.beginPath()
    ctx.arc(tx(px), ty(py), 5, 0, Math.PI * 2)
    ctx.fill()
    ctx.stroke()
  }

  // 5. Per-event overlay (rings, circle, etc.) — L1 / L2 only
  if (currentEvent && level <= 2) {
    drawEventOverlay(ctx, currentEvent, coordOf, tx, ty, s, phase, level)
  }

  // 6. Solo replay grey-out: dim everything outside the cascade bbox
  if (solo && solo.bboxWorld) {
    const { xmin, xmax, ymin, ymax } = solo.bboxWorld
    const sx1 = tx(xmin)
    const sx2 = tx(xmax)
    const sy1 = ty(ymax) // world ymax → top of canvas (y flipped)
    const sy2 = ty(ymin)
    const rx = Math.min(sx1, sx2)
    const ry = Math.min(sy1, sy2)
    const rw = Math.abs(sx2 - sx1)
    const rh = Math.abs(sy2 - sy1)

    ctx.save()
    ctx.fillStyle = 'rgba(248, 248, 248, 0.78)'
    ctx.beginPath()
    ctx.rect(0, 0, canvas.width, canvas.height)
    ctx.rect(rx, ry, rw, rh)
    ctx.fill('evenodd')
    ctx.strokeStyle = '#aaa'
    ctx.lineWidth = 1
    ctx.setLineDash([4, 3])
    ctx.strokeRect(rx, ry, rw, rh)
    ctx.setLineDash([])
    ctx.restore()
  }
}

function drawEventOverlay(
  ctx: CanvasRenderingContext2D,
  ev: TraceEvent,
  coordOf: (id: number) => Point,
  tx: (x: number) => number,
  ty: (y: number) => number,
  s: number,
  phase: number,
  level: Level,
) {
  const HL = '#a04030' // generic highlight — warm rust (matches accent)
  const TEST = '#b8703d' // edge under test — copper / amber
  const PASS = '#5d7e3e' // passed in-circle — sage green
  const FAIL = '#8b2520' // failed in-circle — deep wine

  ctx.setLineDash([])

  switch (ev.type) {
    case 'begin_insert': {
      const [x, y] = ev.xy
      const cx = tx(x), cy = ty(y)

      ctx.globalAlpha = 0.85
      ctx.strokeStyle = HL
      ctx.lineWidth = 2
      ctx.beginPath()
      ctx.arc(cx, cy, 8, 0, Math.PI * 2)
      ctx.stroke()

      if (phase < 0.6) {
        const t = phase / 0.6
        ctx.globalAlpha = 1 - t
        ctx.lineWidth = 2
        ctx.beginPath()
        ctx.arc(cx, cy, 8 + 14 * t, 0, Math.PI * 2)
        ctx.stroke()
      }

      ctx.globalAlpha = 1
      break
    }
    case 'split3': {
      const v = ev.new_faces[0].vertices[2]
      const vp = coordOf(v)
      const vx = tx(vp[0]), vy = ty(vp[1])
      const [a, b, c] = ev.old_face.vertices

      const spokeT = Math.min(1, phase / 0.7)
      ctx.strokeStyle = HL
      ctx.lineWidth = 2
      ctx.beginPath()
      for (const id of [a, b, c]) {
        const pt = coordOf(id)
        const ex = tx(pt[0]), ey = ty(pt[1])
        ctx.moveTo(vx, vy)
        ctx.lineTo(vx + (ex - vx) * spokeT, vy + (ey - vy) * spokeT)
      }
      ctx.stroke()
      break
    }
    case 'incircle_test': {
      const { a, b, p, d } = ev.kite_vertices
      const pa = coordOf(a), pb = coordOf(b)
      const pp = coordOf(p), pd = coordOf(d)
      const c = ev.circle

      const pulseEnd = 0.5
      const edgeAlpha = phase < pulseEnd
        ? 0.3 + 0.7 * Math.abs(Math.cos((phase / pulseEnd) * Math.PI * 2))
        : 1
      ctx.globalAlpha = edgeAlpha
      ctx.strokeStyle = TEST
      ctx.lineWidth = 2.5
      ctx.beginPath()
      ctx.moveTo(tx(pa[0]), ty(pa[1]))
      ctx.lineTo(tx(pb[0]), ty(pb[1]))
      ctx.stroke()

      // Circle + kite-vertex rings: L1 only (L2 keeps just the edge pulse)
      if (level === 1) {
        const fadeAlpha = Math.max(0, Math.min(1, (phase - 0.5) * 2))
        if (fadeAlpha > 0) {
          const cColor = ev.passed ? PASS : FAIL
          ctx.globalAlpha = fadeAlpha

          ctx.strokeStyle = cColor
          ctx.lineWidth = 1.2
          ctx.beginPath()
          ctx.arc(tx(c.cx), ty(c.cy), c.r * s, 0, Math.PI * 2)
          ctx.stroke()

          ctx.lineWidth = 2
          for (const pt of [pa, pb, pp]) {
            ctx.beginPath()
            ctx.arc(tx(pt[0]), ty(pt[1]), 6, 0, Math.PI * 2)
            ctx.stroke()
          }

          ctx.strokeStyle = HL
          ctx.lineWidth = 2.5
          ctx.beginPath()
          ctx.arc(tx(pd[0]), ty(pd[1]), 7, 0, Math.PI * 2)
          ctx.stroke()
        }
      }

      ctx.globalAlpha = 1
      break
    }
    case 'rebucket_after_split':
    case 'rebucket_after_flip': {
      // Only L1 shows the rebucket movement overlay
      if (level !== 1) break
      if (ev.moved.length === 0) break

      // Phase 0..0.5: all moved points get a "moving" yellow ring
      // Phase 0.5..1.0: each point gets a colour keyed to its destination face
      const yellowAlpha = Math.max(0, Math.min(1, 1 - (phase - 0.45) / 0.25))
      const destAlpha = Math.max(0, Math.min(1, (phase - 0.45) / 0.25))

      for (const m of ev.moved) {
        const pt = coordOf(m.vertex_id)
        const sx = tx(pt[0]), sy = ty(pt[1])

        if (yellowAlpha > 0) {
          ctx.globalAlpha = yellowAlpha
          ctx.strokeStyle = '#ffaa00'
          ctx.lineWidth = 2.5
          ctx.beginPath()
          ctx.arc(sx, sy, 8, 0, Math.PI * 2)
          ctx.stroke()
        }
        if (destAlpha > 0) {
          ctx.globalAlpha = destAlpha
          ctx.strokeStyle = colorForFace(m.to_face_id)
          ctx.lineWidth = 2.5
          ctx.beginPath()
          ctx.arc(sx, sy, 8, 0, Math.PI * 2)
          ctx.stroke()
          // Small inner dot in the same color so the grouping reads even if
          // the ring is partially clipped by neighbour overlays.
          ctx.fillStyle = colorForFace(m.to_face_id)
          ctx.beginPath()
          ctx.arc(sx, sy, 1.5, 0, Math.PI * 2)
          ctx.fill()
        }
      }
      ctx.globalAlpha = 1
      break
    }
    case 'flip':
    case 'hull_cleanup_flip': {
      const [oa, ob] = ev.old_diagonal
      const [np, nd] = ev.new_diagonal
      const poa = coordOf(oa), pob = coordOf(ob)
      const pnp = coordOf(np), pnd = coordOf(nd)

      const oldAlpha = Math.max(0, 1 - phase / 0.6)
      if (oldAlpha > 0) {
        ctx.globalAlpha = oldAlpha
        ctx.strokeStyle = TEST
        ctx.lineWidth = 2.5
        ctx.beginPath()
        ctx.moveTo(tx(poa[0]), ty(poa[1]))
        ctx.lineTo(tx(pob[0]), ty(pob[1]))
        ctx.stroke()
      }

      const newAlpha = Math.max(0, Math.min(1, (phase - 0.4) / 0.6))
      if (newAlpha > 0) {
        ctx.globalAlpha = newAlpha
        ctx.strokeStyle = HL
        ctx.lineWidth = 3
        ctx.beginPath()
        ctx.moveTo(tx(pnp[0]), ty(pnp[1]))
        ctx.lineTo(tx(pnd[0]), ty(pnd[1]))
        ctx.stroke()
      }

      ctx.globalAlpha = 1
      break
    }
  }
}
