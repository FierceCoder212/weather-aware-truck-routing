import { describe, expect, it } from 'vitest'
import type { Checkpoint, GeometryVertex } from '../api/types'
import { riskSegments, truckAt } from './geometry'

// 100 miles north at 50 mph, with a 30 min stop at mile 50 (vertices duplicated in place).
const geometry: GeometryVertex[] = [
  [30, -95, 0, 0],
  [30.5, -95, 50, 3600],
  [30.5, -95, 50, 5400],
  [31, -95, 100, 9000],
]

const cp = (mile: number, level: Checkpoint['level']): Checkpoint => ({
  index: mile,
  mile,
  lat: 0,
  lon: 0,
  eta: '',
  elapsed_s: 0,
  segment_mi: 0,
  level,
  reasons: [],
  weather: null,
})

describe('truckAt', () => {
  it('interpolates position while driving', () => {
    const pos = truckAt(geometry, 1800)
    expect(pos.mile).toBeCloseTo(25)
    expect(pos.point[0]).toBeCloseTo(30.25)
    expect(pos.stopped).toBe(false)
  })

  it('holds position during a stop', () => {
    const pos = truckAt(geometry, 4500)
    expect(pos.mile).toBe(50)
    expect(pos.stopped).toBe(true)
  })

  it('reports arrival after the last vertex', () => {
    expect(truckAt(geometry, 99999).arrived).toBe(true)
  })
})

describe('riskSegments', () => {
  it('merges equal neighbours and splits halfway between checkpoints', () => {
    const segments = riskSegments(geometry, [cp(0, 0), cp(25, 0), cp(50, 3), cp(75, 3), cp(100, 0)])
    expect(segments.map((s) => s.level)).toEqual([0, 3, 0])
    // Severe run spans miles 37.5 → 87.5, i.e. latitude 30.375 → 30.875.
    expect(segments[1].points[0][0]).toBeCloseTo(30.375)
    expect(segments[1].points.at(-1)![0]).toBeCloseTo(30.875)
  })
})
