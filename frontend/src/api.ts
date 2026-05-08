import type {
  GeneratePointsRequest,
  GeneratePointsResponse,
  TriangulateFinalOnlyResponse,
  TriangulateRequest,
  TriangulateTraceResponse,
} from './types'

const BASE = '/api'

async function postJson<TReq, TResp>(path: string, body: TReq): Promise<TResp> {
  const res = await fetch(`${BASE}${path}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
  if (!res.ok) {
    const text = await res.text()
    throw new Error(`POST ${path} → ${res.status}: ${text}`)
  }
  return res.json()
}

async function getJson<TResp>(path: string): Promise<TResp> {
  const res = await fetch(`${BASE}${path}`)
  if (!res.ok) {
    const text = await res.text()
    throw new Error(`GET ${path} → ${res.status}: ${text}`)
  }
  return res.json()
}

export function health(): Promise<{ status: string }> {
  return getJson('/health')
}

export function generatePoints(
  req: GeneratePointsRequest,
): Promise<GeneratePointsResponse> {
  return postJson('/generate-points', req)
}

export function triangulate(
  req: TriangulateRequest & { trace: true },
): Promise<TriangulateTraceResponse>
export function triangulate(
  req: TriangulateRequest & { trace: false },
): Promise<TriangulateFinalOnlyResponse>
export function triangulate(
  req: TriangulateRequest,
): Promise<TriangulateTraceResponse | TriangulateFinalOnlyResponse> {
  return postJson('/triangulate', req)
}
