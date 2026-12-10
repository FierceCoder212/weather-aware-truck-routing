/** Shapes returned by the Django API (see backend/planner/services/planner.py). */

export type RiskLevel = 0 | 1 | 2 | 3 | 4 // Low, Moderate, High, Severe, No Travel
export type LevelKey = 'low' | 'moderate' | 'high' | 'severe' | 'no_travel'
export type HeatMetric = 'risk' | 'wind' | 'rain' | 'snow'

export interface Place {
  label: string
  lat: number
  lon: number
}

export interface Band {
  unit: string
  bounds: [number, number, number, number] // lower bounds of Moderate, High, Severe, No Travel
  no_travel_inclusive: boolean
}

export interface Thresholds {
  wind: Band
  rain: Band
  snow: Band
  load_rules: { no_travel_over_lb: number; severe_over_lb: number }
  levels: { value: RiskLevel; key: LevelKey; label: string }[]
}

export interface CheckpointWeather {
  wind_mph: number
  gust_mph: number | null
  rain_in: number
  snow_in: number
}

export interface Checkpoint {
  index: number
  mile: number
  lat: number
  lon: number
  eta: string
  elapsed_s: number
  segment_mi: number
  level: RiskLevel | null
  reasons: string[]
  weather: CheckpointWeather | null
}

export interface Stop {
  kind: 'break' | 'rest'
  lat: number
  lon: number
  mile: number
  start: string
  duration_s: number
}

/** [lat, lon, mile, elapsed seconds since departure] */
export type GeometryVertex = [number, number, number, number]

export interface Route {
  id: string
  name: string
  source: 'osrm-alternative' | 'via-waypoint'
  distance_mi: number
  driving_s: number
  elapsed_s: number
  arrival: string
  geometry: GeometryVertex[]
  stops: Stop[]
  checkpoints: Checkpoint[]
  rank: number
  score: {
    miles_by_level: Record<LevelKey | 'unknown', number>
    avg_risk: number
    max_level: RiskLevel | null
  }
}

export interface Heatmap {
  bounds: [[number, number], [number, number]]
  cols: number
  rows: number
  corridor_km: number
  cells: number[] // flat index row * cols + col, row 0 = north
  times: string[] // one per forecast hour, 0..48 after departure
  values: Record<HeatMetric, (number | null)[][]> // [hour][cell]
}

export interface DepartureOption {
  offset_h: number
  departure: string
  route_id: string
  arrival: string
  miles_by_level: Record<LevelKey | 'unknown', number>
  avg_risk: number
  max_level: RiskLevel | null
}

export interface DepartureAdvisor {
  step_hours: number
  options: DepartureOption[] // offset 0 = the requested departure
  suggestion: DepartureOption | null // later departure with less exposure, if any
}

export interface HotspotTrip {
  origin: Place
  destination: Place
  departure: string
  hotspot: {
    label: string
    time: string
    level: RiskLevel
    wind_mph: number
    rain_in: number
    snow_in: number
  }
}

export interface PlanResponse {
  request: {
    origin: Place
    destination: Place
    departure: string
    load_lb: number
    interval_mi: number
    hos: boolean
  }
  thresholds: Thresholds
  routes: Route[]
  recommendation: { route_id: string; reasons: string[] }
  departure_advisor: DepartureAdvisor
  heatmap: Heatmap
}

export interface PlanRequest {
  origin: Place
  destination: Place
  departure: string
  load_lb: number
  interval_mi: 10 | 25 | 50
  hos: boolean
}
