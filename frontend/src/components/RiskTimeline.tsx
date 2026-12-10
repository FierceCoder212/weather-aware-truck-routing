import { memo } from 'react'
import type { Route } from '../api/types'
import { formatDateTime } from '../lib/format'
import { levelColor, levelLabel } from '../lib/risk'

interface Props {
  route: Route
  departure: string
  maxHour: number
}

interface Span {
  start: number // hours after departure
  end: number
  color: string
  title: string
  kind: 'risk' | 'stop'
}

/**
 * The selected route's risk laid out on the slider's time axis: what the truck
 * will be driving through at each hour, with HOS stops shown as gaps.
 * Each checkpoint covers the time halfway to its neighbours, as on the map.
 */
function buildSpans(route: Route, departure: string, maxHour: number): Span[] {
  const cps = route.checkpoints
  const hours = cps.map((cp) => cp.elapsed_s / 3600)
  const spans: Span[] = cps.map((cp, i) => ({
    start: i === 0 ? 0 : (hours[i - 1] + hours[i]) / 2,
    end: i === cps.length - 1 ? hours[i] : (hours[i] + hours[i + 1]) / 2,
    color: levelColor(cp.level),
    title: `Mile ${Math.round(cp.mile)} · ${levelLabel(cp.level)} · ${formatDateTime(cp.eta)}`,
    kind: 'risk',
  }))
  const t0 = new Date(departure).getTime()
  for (const stop of route.stops) {
    const start = (new Date(stop.start).getTime() - t0) / 3_600_000
    spans.push({
      start,
      end: start + stop.duration_s / 3600,
      color: '',
      title: `${stop.kind === 'rest' ? '10 h rest' : '30 min break'} at mile ${Math.round(stop.mile)}`,
      kind: 'stop',
    })
  }
  return spans.filter((s) => s.start < maxHour && s.end > s.start)
}

export const RiskTimeline = memo(function RiskTimeline({ route, departure, maxHour }: Props) {
  const spans = buildSpans(route, departure, maxHour)
  const pct = (h: number) => `${(Math.min(h, maxHour) / maxHour) * 100}%`
  return (
    <div className="risk-timeline" aria-label={`${route.name} risk over time`}>
      {spans.map((s, i) => (
        <span
          key={i}
          className={s.kind === 'stop' ? 'tl-stop' : 'tl-risk'}
          style={{
            left: pct(s.start),
            width: `calc(${pct(s.end)} - ${pct(s.start)})`,
            background: s.color || undefined,
          }}
          title={s.title}
        />
      ))}
    </div>
  )
})
