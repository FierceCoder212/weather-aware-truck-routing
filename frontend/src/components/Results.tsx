import { memo, useState } from 'react'
import type { Checkpoint, PlanResponse, Route } from '../api/types'
import { formatDateTime, formatDuration, formatMiles } from '../lib/format'
import { DepartureAdvisor } from './DepartureAdvisor'
import { LEVEL_COLORS, LEVEL_KEYS, LEVEL_LABELS, UNKNOWN_COLOR, levelColor, levelLabel } from '../lib/risk'

interface Props {
  plan: PlanResponse
  selectedId: string | null
  onSelect: (id: string) => void
  onFocusCheckpoint: (cp: Checkpoint) => void
  onApplyDeparture: (departureIso: string) => void
  loading: boolean
}

export const Results = memo(function Results({
  plan,
  selectedId,
  onSelect,
  onFocusCheckpoint,
  onApplyDeparture,
  loading,
}: Props) {
  const recommended = plan.routes.find((r) => r.id === plan.recommendation.route_id)!
  const selected = plan.routes.find((r) => r.id === selectedId) ?? recommended
  const byRank = [...plan.routes].sort((a, b) => a.rank - b.rank)

  return (
    <section className="results">
      <div className="recommendation">
        <div className="eyebrow">Recommended</div>
        <h2>
          {recommended.name} <span className="muted">· {formatDuration(recommended.elapsed_s)}</span>
        </h2>
        <ul>
          {plan.recommendation.reasons.map((r) => (
            <li key={r}>{r}</li>
          ))}
        </ul>
      </div>

      <DepartureAdvisor advisor={plan.departure_advisor} onApply={onApplyDeparture} disabled={loading} />

      <div className="route-cards">
        {byRank.map((route) => (
          <RouteCard
            key={route.id}
            route={route}
            selected={route.id === selected.id}
            recommended={route.id === recommended.id}
            onSelect={onSelect}
          />
        ))}
      </div>

      <CheckpointList route={selected} onFocus={onFocusCheckpoint} />
    </section>
  )
})

function RouteCard({
  route,
  selected,
  recommended,
  onSelect,
}: {
  route: Route
  selected: boolean
  recommended: boolean
  onSelect: (id: string) => void
}) {
  const miles = route.score.miles_by_level
  const restS = route.elapsed_s - route.driving_s
  return (
    <button
      className={`route-card${selected ? ' selected' : ''}`}
      onClick={() => onSelect(route.id)}
      aria-pressed={selected}
    >
      <div className="route-card-head">
        <span className="route-letter">{route.id.toUpperCase()}</span>
        <strong>{route.name}</strong>
        <span className="rank">#{route.rank}</span>
        {recommended && <span className="pill good">Best</span>}
        {route.source === 'via-waypoint' && (
          <span className="pill" title="OSRM returned fewer than 3 alternatives; this one was generated via a waypoint">
            via
          </span>
        )}
      </div>
      <div className="stats">
        <Stat label="Distance" value={formatMiles(route.distance_mi)} />
        <Stat
          label="Trip time"
          value={formatDuration(route.elapsed_s)}
          hint={restS > 0 ? `incl. ${formatDuration(restS)} HOS stops` : undefined}
        />
        <Stat label="Arrive" value={formatDateTime(route.arrival)} />
      </div>
      <RiskBar miles={miles} total={route.distance_mi} />
      <div className="risk-facts">
        <span>
          Severe <b>{Math.round(miles.severe)}</b> mi
        </span>
        <span>
          High <b>{Math.round(miles.high)}</b> mi
        </span>
        <span>
          Avg risk <b>{route.score.avg_risk.toFixed(2)}</b>
        </span>
        {miles.no_travel > 0 && (
          <span className="danger">
            No Travel <b>{Math.round(miles.no_travel)}</b> mi
          </span>
        )}
      </div>
    </button>
  )
}

function Stat({ label, value, hint }: { label: string; value: string; hint?: string }) {
  return (
    <div className="stat" title={hint}>
      <span className="stat-label">{label}</span>
      <span className="stat-value">{value}</span>
      {hint && <span className="stat-hint">{hint}</span>}
    </div>
  )
}

function RiskBar({ miles, total }: { miles: Route['score']['miles_by_level']; total: number }) {
  const parts = [
    ...LEVEL_KEYS.map((key, i) => ({ key, label: LEVEL_LABELS[i], color: LEVEL_COLORS[i], value: miles[key] })),
    { key: 'unknown', label: 'Unknown', color: UNKNOWN_COLOR, value: miles.unknown },
  ].filter((p) => p.value > 0)
  return (
    <div
      className="risk-bar"
      role="img"
      aria-label={parts.map((p) => `${p.label} ${Math.round(p.value)} miles`).join(', ')}
    >
      {parts.map((p) => (
        <span
          key={p.key}
          style={{ width: `${(p.value / total) * 100}%`, background: p.color }}
          title={`${p.label}: ${Math.round(p.value)} mi`}
        />
      ))}
    </div>
  )
}

function CheckpointList({ route, onFocus }: { route: Route; onFocus: (cp: Checkpoint) => void }) {
  const [riskyOnly, setRiskyOnly] = useState(false)
  const risky = route.checkpoints.filter((cp) => cp.level === null || cp.level >= 1)
  const rows = riskyOnly ? risky : route.checkpoints
  return (
    <div className="checkpoints">
      <div className="checkpoints-head">
        <h3>
          {route.name} checkpoints <span className="muted">({route.checkpoints.length})</span>
        </h3>
        <label className="toggle small">
          <input type="checkbox" checked={riskyOnly} onChange={(e) => setRiskyOnly(e.target.checked)} />
          <span>Moderate+ only ({risky.length})</span>
        </label>
      </div>
      <div className="cp-table" role="table">
        <div className="cp-row cp-header" role="row">
          <span>Mile</span>
          <span>ETA</span>
          <span>Risk</span>
          <span>Wind</span>
          <span>Rain</span>
          <span>Snow</span>
        </div>
        {rows.length === 0 && <div className="cp-empty">No checkpoints above Low on this route.</div>}
        {rows.map((cp) => (
          <button
            key={cp.index}
            className={`cp-row${cp.level !== null && cp.level >= 2 ? ' hot' : ''}`}
            role="row"
            onClick={() => onFocus(cp)}
            title={cp.reasons.join('\n')}
          >
            <span>{Math.round(cp.mile)}</span>
            <span>{formatDateTime(cp.eta)}</span>
            <span>
              <i className="dot" style={{ background: levelColor(cp.level) }} />
              {levelLabel(cp.level)}
            </span>
            <span>{cp.weather ? cp.weather.wind_mph.toFixed(0) : '–'}</span>
            <span>{cp.weather ? cp.weather.rain_in.toFixed(2) : '–'}</span>
            <span>{cp.weather ? cp.weather.snow_in.toFixed(2) : '–'}</span>
          </button>
        ))}
      </div>
    </div>
  )
}
