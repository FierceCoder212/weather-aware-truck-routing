/** Inline SVG icons (strings are used inside Leaflet divIcons). */

export const TRUCK_SVG = `<svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true">
  <path d="M2 6.5h11v9H2zM13 9.5h4.2l3.3 3.4v2.6H13z" fill="#073b4c"/>
  <circle cx="6" cy="17" r="2" fill="#12a4a0" stroke="#fff" stroke-width="1"/>
  <circle cx="17" cy="17" r="2" fill="#12a4a0" stroke="#fff" stroke-width="1"/>
</svg>`

export function Logo() {
  return (
    <svg viewBox="0 0 32 32" width="38" height="38" aria-hidden="true">
      <rect width="32" height="32" rx="8" fill="rgba(255,255,255,0.12)" />
      <path d="M21.5 9.5a4 4 0 0 0-7.6 1.2A3 3 0 0 0 11 13.6h11a2.1 2.1 0 0 0-.5-4.1z" fill="#cfe9f0" />
      <path
        d="M6 22h20M8 22v-6h10v6M18 18h4l3 2.6V22"
        stroke="#fff"
        strokeWidth="1.8"
        fill="none"
        strokeLinejoin="round"
      />
      <circle cx="11.5" cy="23" r="1.8" fill="#12a4a0" />
      <circle cx="21.5" cy="23" r="1.8" fill="#12a4a0" />
    </svg>
  )
}
