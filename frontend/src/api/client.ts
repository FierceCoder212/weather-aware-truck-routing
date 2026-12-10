import type { HotspotTrip, Place, PlanRequest, PlanResponse } from './types'

const API_BASE = import.meta.env.VITE_API_BASE ?? ''

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: { 'Content-Type': 'application/json', ...init?.headers },
  })
  const body = await response.json().catch(() => null)
  if (!response.ok) throw new Error(errorMessage(body) ?? `Request failed (${response.status})`)
  return body as T
}

/** Flattens DRF validation errors ({"field": ["msg"]}) or {"detail": "msg"} into one line. */
function errorMessage(body: unknown): string | null {
  if (!body || typeof body !== 'object') return null
  if ('detail' in body && typeof body.detail === 'string') return body.detail
  const messages = Object.entries(body as Record<string, unknown>).flatMap(([field, value]) => {
    const list = Array.isArray(value) ? value : [value]
    return list.map((m) =>
      field === 'non_field_errors' ? String(m) : `${field}: ${typeof m === 'string' ? m : JSON.stringify(m)}`,
    )
  })
  return messages.length ? messages.join(' ') : null
}

export function geocode(query: string, signal?: AbortSignal): Promise<Place[]> {
  return request<{ results: Place[] }>(`/api/geocode?q=${encodeURIComponent(query)}`, { signal }).then((r) => r.results)
}

export function planTrip(body: PlanRequest, signal?: AbortSignal): Promise<PlanResponse> {
  return request<PlanResponse>('/api/plan', { method: 'POST', body: JSON.stringify(body), signal })
}

export function findHotspotTrip(): Promise<HotspotTrip> {
  return request<HotspotTrip>('/api/hotspot')
}
