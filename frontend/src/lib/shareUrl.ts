import type { PlanRequest } from '../api/types'
import { nextQuarterHour } from './format'

/** Encodes a trip in the query string so a plan can be shared as a link. */
export function toSearch(req: PlanRequest): string {
  const params = new URLSearchParams({
    o: `${req.origin.lat.toFixed(5)},${req.origin.lon.toFixed(5)}`,
    ol: req.origin.label,
    d: `${req.destination.lat.toFixed(5)},${req.destination.lon.toFixed(5)}`,
    dl: req.destination.label,
    t: req.departure,
    w: String(req.load_lb),
    i: String(req.interval_mi),
    hos: req.hos ? '1' : '0',
  })
  return `?${params}`
}

function parseLatLon(value: string | null): { lat: number; lon: number } | null {
  const [lat, lon] = (value ?? '').split(',').map(Number)
  return Number.isFinite(lat) && Number.isFinite(lon) ? { lat, lon } : null
}

/** Inverse of toSearch. A departure that is already in the past becomes "now". */
export function fromSearch(search: string): PlanRequest | null {
  const params = new URLSearchParams(search)
  const origin = parseLatLon(params.get('o'))
  const destination = parseLatLon(params.get('d'))
  if (!origin || !destination) return null

  const departure = new Date(params.get('t') ?? '')
  const interval = Number(params.get('i'))
  return {
    origin: { ...origin, label: params.get('ol') ?? '' },
    destination: { ...destination, label: params.get('dl') ?? '' },
    departure: (Number.isNaN(departure.getTime()) || departure < new Date()
      ? nextQuarterHour()
      : departure
    ).toISOString(),
    load_lb: Number(params.get('w')) || 42000,
    interval_mi: interval === 10 || interval === 50 ? interval : 25,
    hos: params.get('hos') !== '0',
  }
}
