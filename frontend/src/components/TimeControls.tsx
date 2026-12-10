import { useEffect, useRef } from 'react'
import type { HeatMetric, Route, Thresholds } from '../api/types'
import { formatDateTime } from '../lib/format'
import { LEVEL_COLORS, LEVEL_LABELS, METRIC_INFO } from '../lib/risk'
import { RiskTimeline } from './RiskTimeline'

const MAX_HOUR = 48
const STEP = 0.25
const PLAY_HOURS_PER_SECOND = 4

interface Props {
  departure: string
  hour: number
  onHour: (hour: number) => void
  playing: boolean
  onPlaying: (playing: boolean) => void
  metric: HeatMetric
  onMetric: (metric: HeatMetric) => void
  heatVisible: boolean
  onHeatVisible: (visible: boolean) => void
  thresholds: Thresholds
  route: Route | null // selected route, drawn as a risk timeline under the slider
}

export function TimeControls(props: Props) {
  const { departure, hour, onHour, playing, onPlaying, metric, onMetric, heatVisible, onHeatVisible } = props
  const at = new Date(new Date(departure).getTime() + hour * 3600_000)
  const arrivalHour = props.route ? props.route.elapsed_s / 3600 : null
  usePlayback(playing, hour, onHour, onPlaying)

  return (
    <div className="time-controls">
      <div className="time-row">
        <button
          className="play"
          onClick={() => {
            if (!playing && hour >= MAX_HOUR) onHour(0)
            onPlaying(!playing)
          }}
          aria-label={playing ? 'Pause' : 'Play forecast'}
        >
          {playing ? '❚❚' : '▶'}
        </button>
        <div className="slider-wrap">
          {props.route && <RiskTimeline route={props.route} departure={departure} maxHour={MAX_HOUR} />}
          <input
            type="range"
            min={0}
            max={MAX_HOUR}
            step={STEP}
            value={hour}
            onChange={(e) => {
              onPlaying(false)
              onHour(Number(e.target.value))
            }}
            aria-label="Forecast hour after departure"
          />
          <div className="ticks" aria-hidden>
            {[0, 12, 24, 36, 48].map((h) => (
              <span key={h} style={{ left: `${(h / MAX_HOUR) * 100}%` }}>
                +{h}h
              </span>
            ))}
            {arrivalHour !== null && arrivalHour <= MAX_HOUR && (
              <i
                className="arrival-mark"
                style={{ left: `${(arrivalHour / MAX_HOUR) * 100}%` }}
                title="Arrival (selected route)"
              />
            )}
          </div>
        </div>
        <div className="time-label">
          <strong>+{hour.toFixed(hour % 1 ? 2 : 0)} h</strong>
          <span>{formatDateTime(at)}</span>
        </div>
      </div>

      <div className="heat-row">
        <label className="toggle small">
          <input type="checkbox" checked={heatVisible} onChange={(e) => onHeatVisible(e.target.checked)} />
          <span>Heatmap</span>
        </label>
        <div className="segmented small" role="radiogroup" aria-label="Heatmap metric">
          {(Object.keys(METRIC_INFO) as HeatMetric[]).map((m) => (
            <button
              key={m}
              role="radio"
              aria-checked={metric === m}
              className={metric === m ? 'on' : ''}
              onClick={() => {
                onMetric(m)
                onHeatVisible(true)
              }}
            >
              {METRIC_INFO[m].label}
            </button>
          ))}
        </div>
        <Legend metric={metric} thresholds={props.thresholds} />
      </div>
    </div>
  )
}

function Legend({ metric, thresholds }: { metric: HeatMetric; thresholds: Thresholds }) {
  const info = METRIC_INFO[metric]
  const bounds = metric === 'risk' ? null : thresholds[metric].bounds
  return (
    <div className="legend" aria-label="Legend">
      <div className="legend-ramp" style={{ background: `linear-gradient(90deg, ${LEVEL_COLORS.join(', ')})` }} />
      <div className="legend-labels">
        {bounds
          ? ['0', ...bounds.map((b) => b.toFixed(info.digits))].map((b, i) => <span key={i}>{b}</span>)
          : LEVEL_LABELS.map((l) => <span key={l}>{l}</span>)}
      </div>
      {bounds && <div className="legend-unit">{info.unit}</div>}
    </div>
  )
}

/** Advances the slider on animation frames while playing, then stops at +48 h. */
function usePlayback(playing: boolean, hour: number, onHour: (h: number) => void, onPlaying: (p: boolean) => void) {
  const hourRef = useRef(hour)
  useEffect(() => {
    hourRef.current = hour
  }, [hour])
  useEffect(() => {
    if (!playing) return
    let last = performance.now()
    let raf = requestAnimationFrame(function tick(now) {
      const next = Math.min(MAX_HOUR, hourRef.current + ((now - last) / 1000) * PLAY_HOURS_PER_SECOND)
      last = now
      onHour(next)
      if (next >= MAX_HOUR) onPlaying(false)
      else raf = requestAnimationFrame(tick)
    })
    return () => cancelAnimationFrame(raf)
  }, [playing, onHour, onPlaying])
}
