import type { LatLngTuple } from 'leaflet'
import type { Checkpoint, GeometryVertex, RiskLevel } from '../api/types'

const LAT = 0
const LON = 1
const MILE = 2
const ELAPSED = 3

/** Last index i with geometry[i][key] <= value (binary search; arrays are monotonic). */
function search(geometry: GeometryVertex[], key: number, value: number): number {
  let lo = 0
  let hi = geometry.length - 1
  while (lo < hi) {
    const mid = (lo + hi + 1) >> 1
    if (geometry[mid][key] <= value) lo = mid
    else hi = mid - 1
  }
  return lo
}

function interpolateAt(geometry: GeometryVertex[], key: number, value: number): GeometryVertex {
  const last = geometry[geometry.length - 1]
  if (value <= geometry[0][key]) return geometry[0]
  if (value >= last[key]) return last
  const i = search(geometry, key, value)
  const a = geometry[i]
  const b = geometry[i + 1]
  const span = b[key] - a[key]
  const t = span > 0 ? (value - a[key]) / span : 0
  return a.map((v, k) => v + (b[k] - v) * t) as GeometryVertex
}

export interface TruckPosition {
  point: LatLngTuple
  mile: number
  stopped: boolean
  arrived: boolean
}

/** Where the truck is `elapsedS` seconds after departure (stops are zero-length spans). */
export function truckAt(geometry: GeometryVertex[], elapsedS: number): TruckPosition {
  const v = interpolateAt(geometry, ELAPSED, elapsedS)
  const i = search(geometry, ELAPSED, elapsedS)
  const next = geometry[Math.min(i + 1, geometry.length - 1)]
  const stopped = next !== geometry[i] && next[MILE] === geometry[i][MILE] && next[ELAPSED] > elapsedS
  const arrived = elapsedS >= geometry[geometry.length - 1][ELAPSED]
  return { point: [v[LAT], v[LON]], mile: v[MILE], stopped, arrived }
}

/** Sub-polyline between two mileposts. */
function slice(geometry: GeometryVertex[], fromMile: number, toMile: number): LatLngTuple[] {
  const start = interpolateAt(geometry, MILE, fromMile)
  const end = interpolateAt(geometry, MILE, toMile)
  const inner = geometry.filter((v) => v[MILE] > fromMile && v[MILE] < toMile)
  return [start, ...inner, end].map((v) => [v[LAT], v[LON]])
}

export interface RiskSegment {
  level: RiskLevel | null
  points: LatLngTuple[]
}

/**
 * Splits a route into runs of equal risk. Each checkpoint owns the road halfway
 * to its neighbours, matching how the backend attributes miles to risk levels.
 */
export function riskSegments(geometry: GeometryVertex[], checkpoints: Checkpoint[]): RiskSegment[] {
  const segments: RiskSegment[] = []
  const totalMiles = geometry[geometry.length - 1][MILE]
  let runStart = 0
  checkpoints.forEach((cp, i) => {
    const next = checkpoints[i + 1]
    if (next && next.level === cp.level) return
    const runEnd = next ? (cp.mile + next.mile) / 2 : totalMiles
    segments.push({ level: cp.level, points: slice(geometry, runStart, runEnd) })
    runStart = runEnd
  })
  return segments
}

export function routeLatLngs(geometry: GeometryVertex[]): LatLngTuple[] {
  return geometry.map((v) => [v[LAT], v[LON]])
}
