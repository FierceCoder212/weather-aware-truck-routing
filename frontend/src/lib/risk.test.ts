import { describe, expect, it } from 'vitest'
import type { Band } from '../api/types'
import { bandScore } from './risk'

const wind: Band = { unit: 'mph', bounds: [25, 35, 45, 55], no_travel_inclusive: true }

describe('bandScore', () => {
  it('maps thresholds onto whole risk levels', () => {
    expect(bandScore(0, wind)).toBe(0)
    expect(bandScore(25, wind)).toBe(1)
    expect(bandScore(35, wind)).toBe(2)
    expect(bandScore(45, wind)).toBe(3)
    expect(bandScore(55, wind)).toBe(4)
  })

  it('interpolates inside a band and clamps above No Travel', () => {
    expect(bandScore(30, wind)).toBeCloseTo(1.5)
    expect(bandScore(12.5, wind)).toBeCloseTo(0.5)
    expect(bandScore(90, wind)).toBe(4)
  })
})
