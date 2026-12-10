import type { Heatmap, HeatMetric, Thresholds } from '../api/types'
import { LEVEL_COLORS, metricScorer } from './risk'

/** Target width of the rendered canvas; Leaflet stretches it over the grid bounds. */
const TARGET_PX = 720
const MAX_SCALE = 24

// 256-entry colour ramp over the 0–4 risk scale, built once.
const LUT = buildLut()

function hexToRgb(hex: string): [number, number, number] {
  const n = parseInt(hex.slice(1), 16)
  return [(n >> 16) & 255, (n >> 8) & 255, n & 255]
}

function buildLut(): Uint8ClampedArray {
  const stops = LEVEL_COLORS.map(hexToRgb)
  const lut = new Uint8ClampedArray(256 * 4)
  for (let i = 0; i < 256; i++) {
    const score = (i / 255) * 4
    const k = Math.min(3, Math.floor(score))
    const t = score - k
    const [a, b] = [stops[k], stops[k + 1]]
    lut[i * 4] = a[0] + (b[0] - a[0]) * t
    lut[i * 4 + 1] = a[1] + (b[1] - a[1]) * t
    lut[i * 4 + 2] = a[2] + (b[2] - a[2]) * t
    // Calm weather stays faint so hazards stand out; opacity ramps up to Moderate.
    lut[i * 4 + 3] = 255 * Math.min(1, 0.22 + 0.78 * Math.min(1, score))
  }
  return lut
}

/**
 * Renders one moment of the heatmap into `canvas`.
 *
 * 1. Temporal: values are linearly interpolated between the two surrounding forecast hours.
 * 2. Spatial: the coarse grid is upscaled with bilinear interpolation that ignores
 *    cells outside the corridor and fades opacity by how much of the kernel is
 *    covered, giving soft corridor edges instead of blocky squares.
 */
export function renderHeatmap(
  canvas: HTMLCanvasElement,
  heatmap: Heatmap,
  metric: HeatMetric,
  hour: number,
  thresholds: Thresholds,
): void {
  const { cols, rows, cells } = heatmap
  const frames = heatmap.values[metric]
  const h0 = Math.max(0, Math.min(frames.length - 1, Math.floor(hour)))
  const h1 = Math.min(frames.length - 1, h0 + 1)
  const ft = hour - h0
  const score = metricScorer(metric, thresholds)

  // Dense field of risk-scale scores for this moment; NaN = no data.
  const field = new Float32Array(cols * rows).fill(NaN)
  for (let c = 0; c < cells.length; c++) {
    const a = frames[h0][c]
    const b = frames[h1][c]
    if (a === null || b === null) continue
    field[cells[c]] = score(a + (b - a) * ft)
  }

  const scale = Math.max(2, Math.min(MAX_SCALE, Math.round(TARGET_PX / cols)))
  const width = cols * scale
  const height = rows * scale
  if (canvas.width !== width) canvas.width = width
  if (canvas.height !== height) canvas.height = height
  const ctx = canvas.getContext('2d')
  if (!ctx) return
  const raw = rawCanvas(width, height)
  const image = raw.ctx.createImageData(width, height)
  const out = image.data

  for (let y = 0; y < height; y++) {
    const gy = (y + 0.5) / scale - 0.5
    const r0 = Math.floor(gy)
    const ty = gy - r0
    for (let x = 0; x < width; x++) {
      const gx = (x + 0.5) / scale - 0.5
      const c0 = Math.floor(gx)
      const tx = gx - c0
      let sum = 0
      let weight = 0
      for (let dy = 0; dy <= 1; dy++) {
        const r = r0 + dy
        if (r < 0 || r >= rows) continue
        const wy = dy ? ty : 1 - ty
        for (let dx = 0; dx <= 1; dx++) {
          const c = c0 + dx
          if (c < 0 || c >= cols) continue
          const v = field[r * cols + c]
          if (Number.isNaN(v)) continue
          const w = wy * (dx ? tx : 1 - tx)
          sum += v * w
          weight += w
        }
      }
      if (weight < 0.05) continue
      const lut = Math.round((Math.min(4, Math.max(0, sum / weight)) / 4) * 255) * 4
      const o = (y * width + x) * 4
      out[o] = LUT[lut]
      out[o + 1] = LUT[lut + 1]
      out[o + 2] = LUT[lut + 2]
      out[o + 3] = LUT[lut + 3] * Math.min(1, weight * 1.6)
    }
  }
  // A light blur hides the remaining cell structure and softens the corridor edge.
  raw.ctx.putImageData(image, 0, 0)
  ctx.clearRect(0, 0, width, height)
  ctx.filter = `blur(${(scale * 0.45).toFixed(1)}px)`
  ctx.drawImage(raw.canvas, 0, 0)
  ctx.filter = 'none'
}

let scratch: { canvas: HTMLCanvasElement; ctx: CanvasRenderingContext2D } | null = null

/** Reused offscreen canvas holding the unblurred frame. */
function rawCanvas(width: number, height: number) {
  if (!scratch) {
    const canvas = document.createElement('canvas')
    scratch = { canvas, ctx: canvas.getContext('2d')! }
  }
  if (scratch.canvas.width !== width) scratch.canvas.width = width
  if (scratch.canvas.height !== height) scratch.canvas.height = height
  return scratch
}

/** Value of the metric at a cell for the tooltip / probe (time-interpolated). */
export function cellValue(heatmap: Heatmap, metric: HeatMetric, hour: number, cellIndex: number): number | null {
  const frames = heatmap.values[metric]
  const h0 = Math.max(0, Math.min(frames.length - 1, Math.floor(hour)))
  const h1 = Math.min(frames.length - 1, h0 + 1)
  const a = frames[h0][cellIndex]
  const b = frames[h1][cellIndex]
  if (a === null || b === null) return null
  return a + (b - a) * (hour - h0)
}
