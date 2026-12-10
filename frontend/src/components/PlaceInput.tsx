import { useEffect, useId, useState } from 'react'
import { geocode } from '../api/client'
import type { Place } from '../api/types'

const DEBOUNCE_MS = 250
const COORDS = /^\s*(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)\s*$/

interface Props {
  label: string
  value: Place | null
  onChange: (place: Place | null) => void
  placeholder?: string
}

/** Autocomplete backed by /api/geocode. Also accepts raw "lat, lon". */
export function PlaceInput({ label, value, onChange, placeholder }: Props) {
  const id = useId()
  const [text, setText] = useState(value?.label ?? '')
  const [query, setQuery] = useState('') // only what the user typed triggers a search
  const [results, setResults] = useState<Place[]>([])
  const [open, setOpen] = useState(false)
  const [active, setActive] = useState(0)
  const [loading, setLoading] = useState(false)

  // Reflect external changes (swap, presets) in the text box.
  const [shown, setShown] = useState(value)
  if (value !== shown) {
    setShown(value)
    if (value) setText(value.label)
  }

  useEffect(() => {
    if (query.length < 2 || COORDS.test(query)) return
    const controller = new AbortController()
    const timer = setTimeout(() => {
      setLoading(true)
      geocode(query, controller.signal)
        .then((r) => {
          setResults(r)
          setActive(0)
        })
        .catch((e) => e.name !== 'AbortError' && setResults([]))
        .finally(() => setLoading(false))
    }, DEBOUNCE_MS)
    return () => {
      clearTimeout(timer)
      controller.abort()
    }
  }, [query])

  const onType = (next: string) => {
    setText(next)
    setOpen(true)
    if (value) onChange(null)
    const trimmed = next.trim()
    const coords = trimmed.match(COORDS)
    if (coords) setResults([{ label: trimmed, lat: Number(coords[1]), lon: Number(coords[2]) }])
    else if (trimmed.length < 2) setResults([])
    setQuery(trimmed)
  }

  const choose = (place: Place) => {
    onChange(place)
    setOpen(false)
  }

  const onKeyDown = (e: React.KeyboardEvent) => {
    if (!open || results.length === 0) return
    if (e.key === 'ArrowDown') setActive((a) => (a + 1) % results.length)
    else if (e.key === 'ArrowUp') setActive((a) => (a - 1 + results.length) % results.length)
    else if (e.key === 'Enter') choose(results[active])
    else if (e.key === 'Escape') setOpen(false)
    else return
    e.preventDefault()
  }

  return (
    <div className="field place-input">
      <label htmlFor={id}>{label}</label>
      <input
        id={id}
        value={text}
        placeholder={placeholder}
        autoComplete="off"
        role="combobox"
        aria-expanded={open && results.length > 0}
        aria-controls={`${id}-list`}
        onChange={(e) => onType(e.target.value)}
        onFocus={() => setOpen(true)}
        onBlur={() => setTimeout(() => setOpen(false), 150)}
        onKeyDown={onKeyDown}
        className={value ? 'resolved' : ''}
      />
      {loading && <span className="input-spinner" aria-hidden />}
      {open && results.length > 0 && (
        <ul className="suggestions" id={`${id}-list`} role="listbox">
          {results.map((place, i) => (
            <li
              key={`${place.lat},${place.lon},${i}`}
              role="option"
              aria-selected={i === active}
              className={i === active ? 'active' : ''}
              onMouseDown={(e) => {
                e.preventDefault()
                choose(place)
              }}
              onMouseEnter={() => setActive(i)}
            >
              {place.label}
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}
