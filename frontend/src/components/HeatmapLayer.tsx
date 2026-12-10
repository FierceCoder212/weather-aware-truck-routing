import L from 'leaflet'
import { useEffect, useMemo, useRef } from 'react'
import { useMap } from 'react-leaflet'
import type { Heatmap, HeatMetric, RiskLevel, Thresholds } from '../api/types'
import { cellValue, renderHeatmap } from '../lib/heatmapRaster'
import { levelLabel } from '../lib/risk'

/**
 * Leaflet's ImageOverlay already handles positioning, zoom animation and stretching
 * an element over geographic bounds; we hand it a <canvas> instead of an <img> so
 * frames can be redrawn in place without encoding images.
 */
class CanvasOverlay extends L.ImageOverlay {
  private readonly canvas: HTMLCanvasElement

  constructor(canvas: HTMLCanvasElement, bounds: L.LatLngBoundsExpression, options?: L.ImageOverlayOptions) {
    super('', bounds, options)
    this.canvas = canvas
  }

  _initImage(): void {
    const self = this as unknown as { _image: HTMLElement; _zoomAnimated: boolean; _updateOpacity(): void }
    self._image = this.canvas
    this.canvas.classList.add('leaflet-image-layer', 'heatmap-canvas')
    if (self._zoomAnimated) this.canvas.classList.add('leaflet-zoom-animated')
    self._updateOpacity()
  }
}

interface Props {
  heatmap: Heatmap
  thresholds: Thresholds
  metric: HeatMetric
  hour: number
  opacity: number
}

export function HeatmapLayer({ heatmap, thresholds, metric, hour, opacity }: Props) {
  const map = useMap()
  const canvas = useMemo(() => document.createElement('canvas'), [])
  const overlayRef = useRef<CanvasOverlay | null>(null)
  const frame = useRef(0)

  useEffect(() => {
    const overlay = new CanvasOverlay(canvas, heatmap.bounds, { opacity, interactive: false, pane: 'heatmap' })
    overlay.addTo(map)
    overlayRef.current = overlay
    return () => {
      overlay.remove()
      overlayRef.current = null
    }
    // Opacity is applied separately below; recreate only when the grid changes.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [map, canvas, heatmap])

  useEffect(() => {
    overlayRef.current?.setOpacity(opacity)
  }, [opacity])

  // Coalesce rapid slider/metric changes into one paint per animation frame.
  useEffect(() => {
    cancelAnimationFrame(frame.current)
    frame.current = requestAnimationFrame(() => renderHeatmap(canvas, heatmap, metric, hour, thresholds))
    return () => cancelAnimationFrame(frame.current)
  }, [canvas, heatmap, metric, hour, thresholds])

  useHoverProbe(heatmap, hour)
  return null
}

/** Floating readout of all metrics under the cursor for the current hour. */
function useHoverProbe(heatmap: Heatmap, hour: number) {
  const map = useMap()
  const hourRef = useRef(hour)
  useEffect(() => {
    hourRef.current = hour
  }, [hour])

  useEffect(() => {
    const [[south, west], [north, east]] = heatmap.bounds
    const mercY = (lat: number) => Math.log(Math.tan(Math.PI / 4 + (lat * Math.PI) / 360))
    const top = mercY(north)
    const cellW = (east - west) / heatmap.cols
    const cellH = (top - mercY(south)) / heatmap.rows
    const cellByFlat = new Map(heatmap.cells.map((flat, i) => [flat, i]))
    const tooltip = L.tooltip({ direction: 'top', offset: [0, -8], className: 'probe-tooltip', opacity: 1 })

    const onMove = (e: L.LeafletMouseEvent) => {
      const col = Math.floor((e.latlng.lng - west) / cellW)
      const row = Math.floor((top - mercY(e.latlng.lat)) / cellH)
      const cell = col >= 0 && col < heatmap.cols ? cellByFlat.get(row * heatmap.cols + col) : undefined
      if (cell === undefined) {
        tooltip.remove()
        return
      }
      const value = (metric: HeatMetric) => cellValue(heatmap, metric, hourRef.current, cell)
      const risk = value('risk')
      const wind = value('wind')
      if (risk === null || wind === null) {
        tooltip.remove()
        return
      }
      tooltip
        .setLatLng(e.latlng)
        .setContent(
          `<strong>${levelLabel(Math.round(risk) as RiskLevel)}</strong> · wind ${wind.toFixed(0)} mph` +
            `<br/>rain ${(value('rain') ?? 0).toFixed(2)} · snow ${(value('snow') ?? 0).toFixed(2)} in/hr`,
        )
      if (!map.hasLayer(tooltip)) tooltip.addTo(map)
    }
    const onOut = () => tooltip.remove()

    map.on('mousemove', onMove)
    map.on('mouseout', onOut)
    return () => {
      map.off('mousemove', onMove)
      map.off('mouseout', onOut)
      tooltip.remove()
    }
  }, [map, heatmap])
}
