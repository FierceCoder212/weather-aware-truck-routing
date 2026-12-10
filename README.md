# Weather-Aware Truck Routing

[![CI](../../actions/workflows/ci.yml/badge.svg)](../../actions/workflows/ci.yml)

A React + Django web app that helps a truck driver choose the safest route, weighing **forecast weather at the truck's ETA**, **load weight** and **travel time**.

> **Live demo:** https://weather-aware-truck-routing-flame-xi.vercel.app · **Walkthrough:** _add Loom link here_

![Map with three routes, risk-coloured checkpoints and the corridor heatmap](docs/screenshot.png)

## What it does

1. The user enters origin/destination (autocomplete or `lat, lon`), departure time, load weight, checkpoint spacing (10 / 25 / 50 mi) and whether to include HOS breaks.
2. The backend generates **3 route options** (OSRM), builds a **truck timeline** for each one, places checkpoints along it, and fetches the **hourly forecast at the moment the truck reaches each checkpoint** (Open-Meteo).
3. Each checkpoint is classified with the provided **risk table + load rules**, routes are scored and the **best route is recommended**, with an explanation of why.
4. The map shows every route coloured by risk, every checkpoint (click for ETA, weather and the rule that fired), HOS stops, a **corridor weather heatmap with a 0–48 h slider** (play button, hover readout, Risk / Wind / Rain / Snow), and a truck marker showing where the selected route's truck is at the slider time.

### Beyond the brief (and why)

Each addition extends a stated requirement rather than adding unrelated features:

| Addition | Why |
|---|---|
| **Departure window** | "Recommend the best route, balancing weather risk and travel time": when *every* route is risky now, waiting can be the safest option. The plan is re-scored for departures +0…+24 h (every 2 h) using forecasts already fetched, so it costs **no extra API calls**. A later start is only suggested if it cuts No Travel, Severe or High miles, and can be applied with one click. |
| **Risk timeline under the slider** | Ties the 0–48 h slider to the selected route: what the truck drives through at each hour, with HOS stops as hatched gaps and an arrival marker. |
| **⚡ Worst weather now** | Calm days make the risk rules hard to evaluate. This preset scans live forecasts for ~60 US freight hubs, finds the worst conditions in the next 36 h and builds a trip through them. Real data only; nothing is simulated. |
| **Shareable links** | Every plan is encoded in the URL (`?o=…&d=…&t=…`), so a reviewer can open exactly the same trip. |
| **Truck-realistic ETAs** | 65 mph speed cap and HOS breaks, because the weather is sampled at *the truck's* ETA, not a car's. |

## Architecture

```
frontend/  React 19 + TypeScript + Vite + Leaflet (react-leaflet)
backend/   Django 5 + DRF, stateless (no models)
  planner/services/
    routing.py        OSRM client + via-waypoint fallback to guarantee 3 distinct routes
    timeline.py       truck speed cap + FMCSA hours-of-service → ETA along the route
    checkpoints.py    checkpoint placement and per-checkpoint risk at ETA
    weather.py        Open-Meteo client: batching, 0.1° snapping, caching, time sampling
    risk.py           risk table + load rules (single source of truth, also sent to UI)
    recommendation.py scoring, lexicographic ranking, human-readable reasons
    heatmap.py        corridor grid in Web Mercator + 49 hourly frames
    departure.py      departure-window advisor (re-scores later start times)
    hotspots.py       "worst weather now" demo trip from live forecasts
    planner.py        orchestration and response shaping
```

One `POST /api/plan` returns routes, checkpoints, scores, the recommendation and the heatmap. **All slider and heatmap interaction happens on the client, with no extra network requests**, which keeps it smooth.

Third-party services are all free and need no keys: **OSRM** (routing), **Open-Meteo** (hourly forecast), **Photon/OSM** (geocoding, with Open-Meteo geocoding as automatic fallback), **Esri Light Gray** (basemap).

## Logic in detail

### Risk classification (`risk.py`)

| Condition | Low | Moderate | High | Severe | No Travel |
|---|---|---|---|---|---|
| Wind (mph) | < 25 | 25 – < 35 | 35 – < 45 | 45 – < 55 | **≥ 55** |
| Rain (in/hr) | < 0.10 | 0.10 – < 0.25 | 0.25 – < 0.50 | 0.50 – 1.00 | **> 1.00** |
| Snow (in/hr) | < 0.5 | 0.5 – < 1.0 | 1.0 – < 2.0 | 2.0 – 3.0 | **> 3.0** |

* The brief's bands share endpoints (e.g. 0.10–0.25 and 0.25–0.50), so **lower bounds are inclusive**. The No Travel edges follow the table literally: `≥ 55` for wind, `>` for rain and snow.
* Load rules are applied on top: 45–54 mph with a load **> 30,000 lb → No Travel**, and 35–44 mph with a load **> 40,000 lb → Severe**. Wind ≥ 55 mph is No Travel for any load.
* A checkpoint's level is the **worst** of its factors, and the factors that set it are reported (e.g. "Load rule: 35–44 mph wind with load > 40,000 lb → Severe").
* Wind is the sustained 10 m wind, as the table specifies. Gusts are shown for context but not scored.

### Checkpoints and ETA (`timeline.py`, `checkpoints.py`)

* Checkpoints are placed at 0, *d*, 2*d*, … miles plus the destination. Each checkpoint **owns the road halfway to its neighbours**, so per-level mileage always adds up to the route length.
* OSRM's per-segment durations are for cars, so each segment takes at least `length / 65 mph` (a **truck speed cap**).
* With **HOS** enabled (the default), ETAs include a 30 min break after 8 h of driving and a 10 h rest after 11 h (simplified FMCSA property-carrying rules). This matters: on a 2-day trip, weather at the far end is sampled ~10 h later than a naive ETA would.
* **Forecast sampling at the ETA:** wind is interpolated linearly between hourly values. Rain and snow are hourly accumulations, so the bucket covering the hour the truck is driving through is used.

### Recommendation (`recommendation.py`)

Routes are ranked lexicographically, in the brief's order:

0. Routes with any **No Travel** miles rank last (an undrivable route is never "best"). If every route has them, the UI says to consider delaying departure.
1. Fewest **Severe** miles
2. Fewest **High** miles
3. Lowest **average risk** (distance-weighted, Low = 0 … No Travel = 4)
4. Shortest **travel time** (including HOS stops)

Miles are compared to the whole mile and average risk to 0.01, so differences far below the checkpoint spacing can't override the next criterion. The UI explains the decisive criterion against each other route, e.g. *"fewer Severe miles than Route B (0 vs 45 mi)"*.

### Three routes (`routing.py`)

OSRM's public `alternatives` often returns only 1–2 routes. Any missing options are generated by routing through a **via point offset sideways** from the midpoint (±12 %, ±22 %, ±35 % of the straight-line distance). A candidate is kept only if it is ≤ 1.6× the fastest duration and **shares < 80 % of its length** with routes already chosen. These routes are tagged `via` in the UI.

### Heatmap (`heatmap.py`, `heatmapRaster.ts`)

* The grid is **square in Web Mercator**, so one canvas pixel per cell maps exactly onto the map. Only cells within a corridor around the routes (30–80 km, scaled to trip length) are forecast, and the cell size grows until the corridor fits **≤ 180 cells**. That bounds API usage for any trip length.
* The backend sends 49 hourly frames (departure + 0…48 h) of risk, wind, rain and snow per cell. The risk frames use the same rules and load weight as the checkpoints.
* The client renders each frame by interpolating between the two surrounding hours (so the slider moves in 15-minute steps and "play" animates smoothly), upscaling with NaN-aware bilinear interpolation, and applying a light blur. The result is drawn on a `<canvas>` that Leaflet stretches over the grid bounds, so no images are encoded. Redraws are throttled with `requestAnimationFrame`. Measured at ~16 ms per frame in headless Chrome.
* Wind, rain and snow are coloured on the same 0–4 scale through their thresholds, so one legend serves every metric.

### Performance notes

* All checkpoint and heatmap forecasts are fetched in **one batched pass**: points are deduplicated after snapping to 0.1°, sent 100 locations per request, and the requests run in parallel. Results are cached for 30 min, so re-planning with a different load weight or interval costs no weather calls.
* Display geometry is simplified (Ramer–Douglas–Peucker, ~40 m). Routes and markers are drawn on a shared canvas renderer, and route layers are memoised so slider updates only touch the heatmap and the truck marker.
* A typical 1,000-mile plan takes ~5 s cold (dominated by OSRM) and returns ~250 KB.

## Running locally

Prerequisites: Python 3.12+, Node 20+.

```bash
# Backend (http://127.0.0.1:8000)
cd backend
python -m venv .venv
.venv/Scripts/activate        # Windows; on macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
python manage.py runserver

# Frontend dev server with hot reload (http://localhost:5173, proxies /api to :8000)
cd frontend
npm install
npm run dev
```

Alternatively, run `npm run build` in `frontend/`. Django then serves the built app at http://127.0.0.1:8000.

### Tests

```bash
cd backend && python manage.py test planner   # 43 tests: rules, HOS, sampling, ranking, advisor, grid, API
cd frontend && npm run lint && npm run format:check && npm test && npm run build   # lint, format, 9 unit tests, type-check
```

GitHub Actions runs both suites on every push (`.github/workflows/ci.yml`).

## Deployment

### Vercel (hosted demo)

`vercel.json` builds the React app as static files and runs Django as a Python serverless function (`api/index.py`), on the same domain.

1. Import the GitHub repo at vercel.com → **Add New… → Project** (framework preset: *Other*; leave the build settings as they are, since `vercel.json` sets them).
2. Optional environment variable: `DJANGO_SECRET_KEY`. Debug turns off automatically on Vercel, and `*.vercel.app` is already an allowed host.
3. Deploy. Every push to `main` redeploys.

### Docker (any container host)

The root `Dockerfile` builds the React app and serves it from Django (gunicorn + WhiteNoise) as one service:

```bash
docker build -t truck-routing . && docker run -p 8000:8000 -e DJANGO_ALLOWED_HOSTS=* truck-routing
```

`render.yaml` deploys the same image on Render. Environment variables are listed in `.env.example`, and all are optional.

## API

`POST /api/plan`

```json
{
  "origin": { "label": "Chicago, IL", "lat": 41.8781, "lon": -87.6298 },
  "destination": { "label": "Denver, CO", "lat": 39.7392, "lon": -104.9903 },
  "departure": "2026-12-11T14:00:00Z",
  "load_lb": 42000,
  "interval_mi": 25,
  "hos": true
}
```

Returns `routes[]` (geometry as `[lat, lon, mile, elapsed_s]` with HOS stops inserted, checkpoints, stops, score, rank), `recommendation`, `heatmap` and `thresholds`. Validation errors return 400; upstream failures return 502 with a readable `detail`.

`GET /api/geocode?q=omaha` returns place suggestions. `GET /api/hotspot` returns a live "worst weather" demo trip. `GET /api/health` returns the service status.

The plan response also includes `departure_advisor` (scores for departures +0…+24 h and an optional `suggestion`).

## Assumptions and limitations

* OSRM's public server uses a **car profile**. Truck behaviour is approximated with the speed cap and HOS rules, and there are no truck-specific restrictions (bridge heights, hazmat). A self-hosted OSRM/Valhalla truck profile can be configured through `OSRM_BASE_URL`.
* Departure must be within 10 days (the forecast horizon is 16 days). Points without forecast coverage are marked **Unknown** and reported separately, never counted as Low.
* The public Open-Meteo and OSRM endpoints are rate limited and intended for non-commercial use. Production use would need paid or self-hosted endpoints, configurable via environment variables.
* The cache is in-process (`LocMemCache`). With multiple instances, switch to Redis.
* On serverless hosting the in-process cache lives only as long as a warm function instance, so repeat plans are fastest within a few minutes of each other.
