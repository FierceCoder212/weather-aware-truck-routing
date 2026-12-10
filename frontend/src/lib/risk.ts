import type { Band, HeatMetric, RiskLevel, Thresholds } from '../api/types'

export const LEVEL_LABELS = ['Low', 'Moderate', 'High', 'Severe', 'No Travel'] as const
export const LEVEL_KEYS = ['low', 'moderate', 'high', 'severe', 'no_travel'] as const

/** One hue per risk level, ordered from safe to forbidden. */
export const LEVEL_COLORS: readonly string[] = ['#2f9e5b', '#d9a521', '#ef7a1a', '#d63a2f', '#7b2cbf']
export const UNKNOWN_COLOR = '#9aa3ad'

export function levelColor(level: RiskLevel | null): string {
  return level === null ? UNKNOWN_COLOR : LEVEL_COLORS[level]
}

export function levelLabel(level: RiskLevel | null): string {
  return level === null ? 'Unknown' : LEVEL_LABELS[level]
}

/**
 * Maps a raw weather value onto the continuous 0–4 risk scale using the same
 * thresholds as the backend, so every heatmap metric shares one colour ramp:
 * 0 → 0, Moderate bound → 1, High → 2, Severe → 3, No Travel → 4.
 */
export function bandScore(value: number, band: Band): number {
  const stops = [0, ...band.bounds]
  if (value >= stops[4]) return 4
  for (let i = 1; i < stops.length; i++) {
    if (value < stops[i]) return i - 1 + (value - stops[i - 1]) / (stops[i] - stops[i - 1])
  }
  return 4
}

export function metricScorer(metric: HeatMetric, thresholds: Thresholds): (v: number) => number {
  if (metric === 'risk') return (v) => v
  const band = thresholds[metric]
  return (v) => bandScore(v, band)
}

export const METRIC_INFO: Record<HeatMetric, { label: string; unit: string; digits: number }> = {
  risk: { label: 'Risk', unit: '', digits: 0 },
  wind: { label: 'Wind', unit: 'mph', digits: 0 },
  rain: { label: 'Rain', unit: 'in/hr', digits: 2 },
  snow: { label: 'Snow', unit: 'in/hr', digits: 2 },
}
