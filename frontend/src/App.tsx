import { useCallback, useEffect, useRef, useState } from 'react'
import { findHotspotTrip, planTrip } from './api/client'
import type { Checkpoint, HeatMetric, HotspotTrip, PlanRequest, PlanResponse } from './api/types'
import { Logo } from './components/icons'
import { MapView } from './components/MapView'
import { Results } from './components/Results'
import { TimeControls } from './components/TimeControls'
import { TripForm } from './components/TripForm'
import { formatDateTime } from './lib/format'
import { levelLabel } from './lib/risk'
import { fromSearch, toSearch } from './lib/shareUrl'

/** Form values pushed in from outside (shared link, hotspot, suggestion); `version` remounts the form. */
interface Seed {
  version: number
  request: PlanRequest | null
}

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
  const [seed, setSeed] = useState<Seed>(() => ({ version: 0, request: fromSearch(window.location.search) }))
  const [hotspot, setHotspot] = useState<HotspotTrip['hotspot'] | null>(null)
  const [hotspotLoading, setHotspotLoading] = useState(false)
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
      window.history.replaceState(null, '', toSearch(request))
    } catch (e) {
      if ((e as Error).name !== 'AbortError') setError((e as Error).message)
    } finally {
      if (inFlight.current === controller) setLoading(false)
    }
  }, [])

  // A shared link plans immediately.
  const initialRequest = useRef(seed.request)
  useEffect(() => {
    if (initialRequest.current) submit(initialRequest.current)
  }, [submit])

  const replan = useCallback(
    (request: PlanRequest) => {
      setSeed((s) => ({ version: s.version + 1, request }))
      submit(request)
    },
    [submit],
  )

  const onSubmitForm = useCallback(
    (request: PlanRequest) => {
      setHotspot(null)
      submit(request)
    },
    [submit],
  )

  const onHotspot = useCallback(
    async (current: Pick<PlanRequest, 'load_lb' | 'interval_mi' | 'hos'>) => {
      setHotspotLoading(true)
      setError(null)
      try {
        const trip = await findHotspotTrip()
        setHotspot(trip.hotspot)
        replan({ ...current, origin: trip.origin, destination: trip.destination, departure: trip.departure })
      } catch (e) {
        setError((e as Error).message)
      } finally {
        setHotspotLoading(false)
      }
    },
    [replan],
  )

  const applyDeparture = useCallback(
    (departure: string) => {
      if (!plan) return
      const { origin, destination, load_lb, interval_mi, hos } = plan.request
      replan({ origin, destination, departure, load_lb, interval_mi: interval_mi as PlanRequest['interval_mi'], hos })
    },
    [plan, replan],
  )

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

  const selected = plan?.routes.find((r) => r.id === selectedId) ?? null

  return (
    <div className="app">
      <aside className="sidebar">
        <header className="brand">
          <Logo />
          <div>
            <h1>Weather-Aware Truck Routing</h1>
            <p>Three routes, scored by forecast weather at the truck's ETA.</p>
          </div>
        </header>
        <TripForm
          key={seed.version}
          initial={seed.request}
          loading={loading}
          hotspotLoading={hotspotLoading}
          onSubmit={onSubmitForm}
          onHotspot={onHotspot}
        />
        {hotspot && (
          <div className="hotspot-note">
            <strong>Live forecast hotspot:</strong> {hotspot.label} around {formatDateTime(hotspot.time)}:{' '}
            {levelLabel(hotspot.level)} (wind {Math.round(hotspot.wind_mph)} mph, rain {hotspot.rain_in.toFixed(2)},
            snow {hotspot.snow_in.toFixed(2)} in/hr). The trip below is routed through it.
          </div>
        )}
        {error && (
          <div className="error" role="alert">
            {error}
          </div>
        )}
        {plan ? (
          <Results
            plan={plan}
            selectedId={selectedId}
            onSelect={select}
            onFocusCheckpoint={focusCheckpoint}
            onApplyDeparture={applyDeparture}
            loading={loading}
          />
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
            route={selected}
          />
        )}
        {loading && <LoadingOverlay />}
      </main>
    </div>
  )
}

function LoadingOverlay() {
  const [seconds, setSeconds] = useState(0)
  useEffect(() => {
    const timer = setInterval(() => setSeconds((s) => s + 1), 1000)
    return () => clearInterval(timer)
  }, [])
  return (
    <div className="loading-overlay" role="status">
      <div className="spinner" />
      <span>Generating routes and sampling forecasts at every checkpoint ETA…</span>
      <span className="muted">{seconds}s · long trips with 10-mile spacing take longer</span>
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
      <p>
        Tip: <strong>⚡ Worst weather now</strong> picks a real trip through the stormiest forecast to see the risk
        rules in action.
      </p>
    </div>
  )
}
