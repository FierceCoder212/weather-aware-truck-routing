import L from 'leaflet'
import { memo, useEffect, useMemo } from 'react'
import { CircleMarker, MapContainer, Marker, Pane, Polyline, Popup, TileLayer, Tooltip, useMap } from 'react-leaflet'
import type { Checkpoint, HeatMetric, PlanResponse, Route } from '../api/types'
import { formatDateTime, formatDuration, formatMiles } from '../lib/format'
import { riskSegments, routeLatLngs, truckAt } from '../lib/geometry'
import { levelColor, levelLabel } from '../lib/risk'
import { HeatmapLayer } from './HeatmapLayer'
import { TRUCK_SVG } from './icons'

const US_CENTER: L.LatLngTuple = [39.5, -98.35]
const canvasRenderer = L.canvas({ padding: 0.5 })

interface Props {
  plan: PlanResponse | null
  selectedId: string | null
  onSelect: (id: string) => void
  hour: number
  heatVisible: boolean
  heatMetric: HeatMetric
  heatOpacity: number
  focus: Checkpoint | null
}

export function MapView({ plan, selectedId, onSelect, hour, heatVisible, heatMetric, heatOpacity, focus }: Props) {
  const routes = plan?.routes ?? []
  const selected = routes.find((r) => r.id === selectedId) ?? null
  // Draw the selected route last so it sits on top.
  const ordered = [...routes].sort((a, b) => Number(a.id === selectedId) - Number(b.id === selectedId))

  return (
    <>
      <MapContainer center={US_CENTER} zoom={4} maxZoom={16} className="map" preferCanvas zoomControl={false}>
        <TileLayer
          url="https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Base/MapServer/tile/{z}/{y}/{x}"
          attribution='Tiles &copy; Esri, HERE, Garmin, &copy; OpenStreetMap contributors · Routing: OSRM · Weather: <a href="https://open-meteo.com/">Open-Meteo</a>'
          maxZoom={16}
        />
        <Pane name="labels" style={{ zIndex: 380, pointerEvents: 'none' }}>
          <TileLayer
            url="https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Reference/MapServer/tile/{z}/{y}/{x}"
            maxZoom={16}
          />
        </Pane>
        <Pane name="heatmap" style={{ zIndex: 350 }} />
        <ZoomControl />
        {plan && <FitBounds plan={plan} />}
        {plan && heatVisible && (
          <HeatmapLayer
            heatmap={plan.heatmap}
            thresholds={plan.thresholds}
            metric={heatMetric}
            hour={hour}
            opacity={heatOpacity}
          />
        )}
        {ordered.map((route) => (
          <RouteLayer
            key={route.id}
            route={route}
            selected={route.id === selectedId}
            recommended={route.id === plan?.recommendation.route_id}
            onSelect={onSelect}
          />
        ))}
        {plan && <Endpoints plan={plan} />}
        {selected && <TruckMarker route={selected} hour={hour} />}
        <FocusCheckpoint checkpoint={focus} />
      </MapContainer>
      {plan && <MapKey />}
    </>
  )
}

/** Explains the map's symbols; route and checkpoint colours share the risk legend. */
function MapKey() {
  return (
    <div className="map-key" aria-label="Map key">
      <div>
        <i className="key-line" /> Route, coloured by checkpoint risk
      </div>
      <div>
        <i className="key-dot" /> Checkpoint (click for weather)
      </div>
      <div>
        <i className="key-stop" /> HOS break / rest
      </div>
      <div>
        <i className="key-end origin" /> Origin <i className="key-end destination" /> Destination
      </div>
      <div>
        <span className="key-truck" dangerouslySetInnerHTML={{ __html: TRUCK_SVG }} /> Truck at slider time
      </div>
    </div>
  )
}

function ZoomControl() {
  const map = useMap()
  useEffect(() => {
    const control = L.control.zoom({ position: 'topright' }).addTo(map)
    return () => {
      control.remove()
    }
  }, [map])
  return null
}

function FitBounds({ plan }: { plan: PlanResponse }) {
  const map = useMap()
  useEffect(() => {
    const bounds = L.latLngBounds(plan.routes.flatMap((r) => routeLatLngs(r.geometry)))
    map.fitBounds(bounds, { padding: [40, 40], paddingBottomRight: [40, 140] })
  }, [map, plan])
  return null
}

function FocusCheckpoint({ checkpoint }: { checkpoint: Checkpoint | null }) {
  const map = useMap()
  useEffect(() => {
    if (checkpoint) map.flyTo([checkpoint.lat, checkpoint.lon], Math.max(map.getZoom(), 8), { duration: 0.6 })
  }, [map, checkpoint])
  return checkpoint ? (
    <CircleMarker
      center={[checkpoint.lat, checkpoint.lon]}
      radius={14}
      pathOptions={{ color: '#111827', weight: 2, fill: false, dashArray: '4 3' }}
      interactive={false}
    />
  ) : null
}

const RouteLayer = memo(function RouteLayer({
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
  const line = useMemo(() => routeLatLngs(route.geometry), [route])
  const segments = useMemo(() => riskSegments(route.geometry, route.checkpoints), [route])
  const labelAt = line[Math.floor(line.length * (0.35 + 0.1 * (route.id.charCodeAt(0) - 97)))]
  const select = { click: () => onSelect(route.id) }

  return (
    <>
      <Polyline
        positions={line}
        renderer={canvasRenderer}
        pathOptions={{
          color: selected ? '#0f172a' : '#ffffff',
          weight: selected ? 10 : 7,
          opacity: selected ? 0.9 : 0.85,
        }}
        eventHandlers={select}
      />
      {segments.map((seg, i) => (
        <Polyline
          key={i}
          positions={seg.points}
          renderer={canvasRenderer}
          pathOptions={{ color: levelColor(seg.level), weight: selected ? 6 : 3.5, opacity: selected ? 1 : 0.75 }}
          eventHandlers={select}
        />
      ))}
      {route.checkpoints.map((cp) => (
        <CheckpointMarker key={cp.index} checkpoint={cp} route={route} selected={selected} onSelect={onSelect} />
      ))}
      {selected &&
        route.stops.map((stop, i) => (
          <CircleMarker
            key={`stop-${i}`}
            center={[stop.lat, stop.lon]}
            radius={6}
            renderer={canvasRenderer}
            pathOptions={{ color: '#0f172a', weight: 2, fillColor: '#ffffff', fillOpacity: 1 }}
          >
            <Tooltip>
              {stop.kind === 'rest' ? '10 h rest (HOS)' : '30 min break (HOS)'} · mile {Math.round(stop.mile)} ·{' '}
              {formatDateTime(stop.start)}
            </Tooltip>
          </CircleMarker>
        ))}
      {labelAt && (
        <Marker
          position={labelAt}
          icon={routeBadge(route, selected, recommended)}
          eventHandlers={select}
          zIndexOffset={selected ? 1000 : 0}
        >
          <Tooltip direction="top" offset={[0, -14]}>
            {route.name}: {formatMiles(route.distance_mi)} · {formatDuration(route.elapsed_s)} ·{' '}
            {levelLabel(route.score.max_level)} max risk
          </Tooltip>
        </Marker>
      )}
    </>
  )
})

function routeBadge(route: Route, selected: boolean, recommended: boolean): L.DivIcon {
  const letter = route.id.toUpperCase()
  const star = recommended ? '<span class="badge-star">★</span>' : ''
  return L.divIcon({
    className: '',
    html: `<div class="route-badge${selected ? ' selected' : ''}">${letter}${star}</div>`,
    iconSize: [28, 28],
    iconAnchor: [14, 14],
  })
}

const CheckpointMarker = memo(function CheckpointMarker({
  checkpoint: cp,
  route,
  selected,
  onSelect,
}: {
  checkpoint: Checkpoint
  route: Route
  selected: boolean
  onSelect: (id: string) => void
}) {
  return (
    <CircleMarker
      center={[cp.lat, cp.lon]}
      radius={selected ? 5.5 : 3}
      renderer={canvasRenderer}
      pathOptions={{
        color: '#ffffff',
        weight: selected ? 1.5 : 1,
        fillColor: levelColor(cp.level),
        fillOpacity: selected ? 1 : 0.8,
      }}
      eventHandlers={{ click: () => onSelect(route.id) }}
    >
      <Popup>
        <CheckpointDetails checkpoint={cp} routeName={route.name} />
      </Popup>
    </CircleMarker>
  )
})

export function CheckpointDetails({ checkpoint: cp, routeName }: { checkpoint: Checkpoint; routeName: string }) {
  const w = cp.weather
  return (
    <div className="cp-popup">
      <div className="cp-popup-head">
        <span className="level-chip" style={{ background: levelColor(cp.level) }}>
          {levelLabel(cp.level)}
        </span>
        <strong>
          {routeName} · mile {Math.round(cp.mile)}
        </strong>
      </div>
      <div className="cp-popup-eta">ETA {formatDateTime(cp.eta)}</div>
      {w && (
        <table>
          <tbody>
            <tr>
              <th>Wind</th>
              <td>
                {w.wind_mph.toFixed(0)} mph{w.gust_mph !== null && ` (gusts ${w.gust_mph.toFixed(0)})`}
              </td>
            </tr>
            <tr>
              <th>Rain</th>
              <td>{w.rain_in.toFixed(2)} in/hr</td>
            </tr>
            <tr>
              <th>Snow</th>
              <td>{w.snow_in.toFixed(2)} in/hr</td>
            </tr>
          </tbody>
        </table>
      )}
      {cp.reasons.length > 0 && (
        <ul className="cp-reasons">
          {cp.reasons.map((r) => (
            <li key={r}>{r}</li>
          ))}
        </ul>
      )}
    </div>
  )
}

function Endpoints({ plan }: { plan: PlanResponse }) {
  const { origin, destination } = plan.request
  return (
    <>
      {[
        { place: origin, cls: 'origin' },
        { place: destination, cls: 'destination' },
      ].map(({ place, cls }) => (
        <Marker
          key={cls}
          position={[place.lat, place.lon]}
          icon={L.divIcon({
            className: '',
            html: `<div class="endpoint ${cls}"></div>`,
            iconSize: [18, 18],
            iconAnchor: [9, 9],
          })}
          zIndexOffset={2000}
        >
          <Tooltip direction="top" offset={[0, -10]}>
            {place.label || `${place.lat.toFixed(3)}, ${place.lon.toFixed(3)}`}
          </Tooltip>
        </Marker>
      ))}
    </>
  )
}

const truckIcon = L.divIcon({
  className: '',
  html: `<div class="truck-marker">${TRUCK_SVG}</div>`,
  iconSize: [30, 30],
  iconAnchor: [15, 15],
})

function TruckMarker({ route, hour }: { route: Route; hour: number }) {
  const pos = truckAt(route.geometry, hour * 3600)
  const status = pos.arrived ? 'arrived' : pos.stopped ? 'on HOS stop' : 'driving'
  return (
    <Marker position={pos.point} icon={truckIcon} zIndexOffset={3000} interactive>
      <Tooltip direction="top" offset={[0, -14]}>
        {route.name} at +{hour.toFixed(1)} h · mile {Math.round(pos.mile)} · {status}
      </Tooltip>
    </Marker>
  )
}
