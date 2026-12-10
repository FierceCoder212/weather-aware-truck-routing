import { useState } from 'react'
import type { Place, PlanRequest } from '../api/types'
import { localZone, nextQuarterHour, toLocalInputValue } from '../lib/format'
import { PlaceInput } from './PlaceInput'

const PRESETS: { name: string; origin: Place; destination: Place }[] = [
  {
    name: 'Chicago → Denver',
    origin: { label: 'Chicago, Illinois, United States', lat: 41.8781, lon: -87.6298 },
    destination: { label: 'Denver, Colorado, United States', lat: 39.7392, lon: -104.9903 },
  },
  {
    name: 'Seattle → Salt Lake City',
    origin: { label: 'Seattle, Washington, United States', lat: 47.6062, lon: -122.3321 },
    destination: { label: 'Salt Lake City, Utah, United States', lat: 40.7608, lon: -111.891 },
  },
  {
    name: 'Dallas → Atlanta',
    origin: { label: 'Dallas, Texas, United States', lat: 32.7767, lon: -96.797 },
    destination: { label: 'Atlanta, Georgia, United States', lat: 33.749, lon: -84.388 },
  },
  {
    name: 'Minneapolis → Kansas City',
    origin: { label: 'Minneapolis, Minnesota, United States', lat: 44.9778, lon: -93.265 },
    destination: { label: 'Kansas City, Missouri, United States', lat: 39.0997, lon: -94.5786 },
  },
]

const INTERVALS = [10, 25, 50] as const

interface Props {
  /** Values to start from (shared link, applied suggestion, hotspot). Remount to reapply. */
  initial: PlanRequest | null
  loading: boolean
  hotspotLoading: boolean
  onSubmit: (request: PlanRequest) => void
  onHotspot: (current: Pick<PlanRequest, 'load_lb' | 'interval_mi' | 'hos'>) => void
}

export function TripForm({ initial, loading, hotspotLoading, onSubmit, onHotspot }: Props) {
  const [origin, setOrigin] = useState<Place | null>(initial?.origin ?? PRESETS[0].origin)
  const [destination, setDestination] = useState<Place | null>(initial?.destination ?? PRESETS[0].destination)
  const [departure, setDeparture] = useState(() =>
    toLocalInputValue(initial ? new Date(initial.departure) : nextQuarterHour()),
  )
  const [loadLb, setLoadLb] = useState(initial?.load_lb ?? 42000)
  const [intervalMi, setIntervalMi] = useState<(typeof INTERVALS)[number]>(initial?.interval_mi ?? 25)
  const [hos, setHos] = useState(initial?.hos ?? true)

  const [now] = useState(() => new Date())
  const maxDeparture = new Date(now.getTime() + 10 * 24 * 3600 * 1000)
  const canSubmit = origin && destination && departure && loadLb >= 0 && !loading

  const submit = (e: React.FormEvent) => {
    e.preventDefault()
    if (!origin || !destination) return
    onSubmit({
      origin,
      destination,
      departure: new Date(departure).toISOString(),
      load_lb: loadLb,
      interval_mi: intervalMi,
      hos,
    })
  }

  return (
    <form className="trip-form" onSubmit={submit}>
      <div className="presets" aria-label="Example trips">
        {PRESETS.map((p) => (
          <button
            type="button"
            key={p.name}
            className="chip"
            onClick={() => {
              setOrigin(p.origin)
              setDestination(p.destination)
            }}
          >
            {p.name}
          </button>
        ))}
        <button
          type="button"
          className="chip storm"
          disabled={hotspotLoading || loading}
          title="Finds a real trip through the worst forecast weather among major US freight hubs"
          onClick={() => onHotspot({ load_lb: loadLb, interval_mi: intervalMi, hos })}
        >
          {hotspotLoading ? 'Searching forecasts…' : '⚡ Worst weather now'}
        </button>
      </div>

      <div className="od-fields">
        <PlaceInput label="Origin" value={origin} onChange={setOrigin} placeholder="City, address or lat, lon" />
        <button
          type="button"
          className="swap"
          title="Swap origin and destination"
          aria-label="Swap origin and destination"
          onClick={() => {
            setOrigin(destination)
            setDestination(origin)
          }}
        >
          ⇅
        </button>
        <PlaceInput
          label="Destination"
          value={destination}
          onChange={setDestination}
          placeholder="City, address or lat, lon"
        />
      </div>

      <div className="row">
        <div className="field">
          <label htmlFor="departure">Departure ({localZone()})</label>
          <input
            id="departure"
            type="datetime-local"
            value={departure}
            min={toLocalInputValue(now)}
            max={toLocalInputValue(maxDeparture)}
            onChange={(e) => setDeparture(e.target.value)}
            required
          />
        </div>
        <div className="field">
          <label htmlFor="load">Load weight (lb)</label>
          <input
            id="load"
            type="number"
            min={0}
            max={120000}
            step={500}
            value={loadLb}
            onChange={(e) => setLoadLb(Number(e.target.value))}
            required
          />
        </div>
      </div>

      <div className="row">
        <div className="field">
          <span className="label">Checkpoint every</span>
          <div className="segmented" role="radiogroup" aria-label="Checkpoint interval">
            {INTERVALS.map((mi) => (
              <button
                type="button"
                key={mi}
                role="radio"
                aria-checked={intervalMi === mi}
                className={intervalMi === mi ? 'on' : ''}
                onClick={() => setIntervalMi(mi)}
              >
                {mi} mi
              </button>
            ))}
          </div>
        </div>
        <label className="toggle" title="30 min break after 8 h driving, 10 h rest after 11 h">
          <input type="checkbox" checked={hos} onChange={(e) => setHos(e.target.checked)} />
          <span>HOS breaks in ETAs</span>
        </label>
      </div>

      <button type="submit" className="primary" disabled={!canSubmit}>
        {loading ? 'Planning…' : 'Plan routes'}
      </button>
    </form>
  )
}
