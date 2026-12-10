import { describe, expect, it } from 'vitest'
import type { PlanRequest } from '../api/types'
import { fromSearch, toSearch } from './shareUrl'

const future = new Date(Date.now() + 6 * 3600_000).toISOString()
const request: PlanRequest = {
  origin: { label: 'Chicago, IL', lat: 41.8781, lon: -87.6298 },
  destination: { label: 'Denver, CO', lat: 39.7392, lon: -104.9903 },
  departure: future,
  load_lb: 45000,
  interval_mi: 10,
  hos: false,
}

describe('share links', () => {
  it('round-trips a trip request', () => {
    expect(fromSearch(toSearch(request))).toEqual(request)
  })

  it('moves a past departure to the next quarter hour', () => {
    const past = fromSearch(toSearch({ ...request, departure: '2020-01-01T00:00:00Z' }))!
    expect(new Date(past.departure).getTime()).toBeGreaterThan(Date.now())
  })

  it('ignores links without coordinates', () => {
    expect(fromSearch('?foo=bar')).toBeNull()
  })
})
