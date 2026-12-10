import { useCallback, useRef, useState } from 'react'
import { planTrip } from './api/client'
import type { Checkpoint, HeatMetric, PlanRequest, PlanResponse } from './api/types'
import { MapView } from './components/MapView'
import { Results } from './components/Results'
import { TimeControls } from './components/TimeControls'
import { TripForm } from './components/TripForm'

export default function App() {
  const [plan, setPlan] = useState<PlanResponse | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [focus, setFocus] = useState<Checkpoint | null>(null)
  const [hour, setHour] = useState(0)
  const [playing, setPlaying] = useState(false)
  const [heatVisible, setHeatVisible] = useState(true)
  const [heatMetric, setHeatMetric] = useState<HeatMetric>('risk')
  const inFlight = useRef<AbortController | null>(null)

  const submit = useCallback(async (request: PlanRequest) => {
    inFlight.current?.abort()
    const controller = new AbortController()
    inFlight.current = controller
    setLoading(true)
    setError(null)
    try {
      const result = await planTrip(request, controller.signal)
      setPlan(result)
      setSelectedId(result.recommendation.route_id)
      setFocus(null)
      setHour(0)
      setPlaying(false)
    } catch (e) {
      if ((e as Error).name !== 'AbortError') setError((e as Error).message)
    } finally {
      if (inFlight.current === controller) setLoading(false)
    }
  }, [])

  const select = useCallback((id: string) => {
    setSelectedId(id)
    setFocus(null)
  }, [])

  const focusCheckpoint = useCallback((cp: Checkpoint) => {
    setFocus(cp)
    setPlaying(false)
    // Jump the forecast to when the truck reaches this checkpoint (if within the slider range).
    setHour(Math.min(48, Math.round((cp.elapsed_s / 3600) * 4) / 4))
  }, [])

  const selected = plan?.routes.find((r) => r.id === selectedId)

  return (
    <div className="app">
      <aside className="sidebar">
        <header className="brand">
          <div className="logo" aria-hidden>
            ⛅
          </div>
          <div>
            <h1>Weather-Aware Truck Routing</h1>
            <p>Three routes, scored by forecast weather at the truck's ETA.</p>
          </div>
        </header>
        <TripForm loading={loading} onSubmit={submit} />
        {error && (
          <div className="error" role="alert">
            {error}
          </div>
        )}
        {plan ? (
          <Results plan={plan} selectedId={selectedId} onSelect={select} onFocusCheckpoint={focusCheckpoint} />
        ) : (
          !loading && <EmptyState />
        )}
      </aside>

      <main className="map-area">
        <MapView
          plan={plan}
          selectedId={selectedId}
          onSelect={select}
          hour={hour}
          heatVisible={heatVisible}
          heatMetric={heatMetric}
          heatOpacity={0.8}
          focus={focus}
        />
        {plan && (
          <TimeControls
            departure={plan.request.departure}
            hour={hour}
            onHour={setHour}
            playing={playing}
            onPlaying={setPlaying}
            metric={heatMetric}
            onMetric={setHeatMetric}
            heatVisible={heatVisible}
            onHeatVisible={setHeatVisible}
            thresholds={plan.thresholds}
            arrivalHour={(selected?.elapsed_s ?? 0) / 3600}
          />
        )}
        {loading && (
          <div className="loading-overlay" role="status">
            <div className="spinner" />
            <span>Routing and fetching forecasts along each route…</span>
          </div>
        )}
      </main>
    </div>
  )
}

function EmptyState() {
  return (
    <div className="empty">
      <h3>How it works</h3>
      <ol>
        <li>Up to three route options are generated with OSRM.</li>
        <li>Checkpoints are placed every 10, 25 or 50 miles and timed with truck speeds and HOS breaks.</li>
        <li>Each checkpoint is scored with the hourly forecast at its ETA, adjusted for load weight.</li>
        <li>Routes are ranked: fewest Severe miles → fewest High miles → lowest average risk → fastest.</li>
      </ol>
    </div>
  )
}
