import type { DepartureAdvisor as Advisor, DepartureOption } from '../api/types'
import { formatDateTime } from '../lib/format'
import { levelColor, levelLabel } from '../lib/risk'

interface Props {
  advisor: Advisor
  onApply: (departureIso: string) => void
  disabled: boolean
}

const exposureParts = (o: DepartureOption) =>
  [
    ['No Travel', o.miles_by_level.no_travel],
    ['Severe', o.miles_by_level.severe],
    ['High', o.miles_by_level.high],
  ] as const

/** "Departure window": best-route exposure if the truck leaves 0–24 h later. */
export function DepartureAdvisor({ advisor, onApply, disabled }: Props) {
  const now = advisor.options[0]
  const best = advisor.suggestion
  const calmNow = exposureParts(now).every(([, mi]) => mi < 0.5)

  return (
    <div className="advisor">
      <div className="advisor-head">
        <h3>Departure window</h3>
        <span className="muted">best route if you leave later</span>
      </div>

      <div className="advisor-strip" role="list">
        {advisor.options.map((o) => (
          <div
            key={o.offset_h}
            role="listitem"
            className={`advisor-cell${o.offset_h === 0 ? ' now' : ''}${best?.offset_h === o.offset_h ? ' best' : ''}`}
            style={{ background: levelColor(o.max_level) }}
            title={
              `+${o.offset_h} h · ${formatDateTime(o.departure)} · Route ${o.route_id.toUpperCase()}\n` +
              `Worst: ${levelLabel(o.max_level)} · ` +
              exposureParts(o)
                .map(([name, mi]) => `${name} ${Math.round(mi)} mi`)
                .join(', ')
            }
          />
        ))}
      </div>
      <div className="advisor-axis" aria-hidden>
        <span>now</span>
        <span>+{advisor.options.at(-1)!.offset_h / 2} h</span>
        <span>+{advisor.options.at(-1)!.offset_h} h</span>
      </div>

      {best ? (
        <div className="advisor-suggestion">
          <p>
            Leaving <strong>{best.offset_h} h later</strong> ({formatDateTime(best.departure)}) on{' '}
            <strong>Route {best.route_id.toUpperCase()}</strong> reduces exposure:
          </p>
          <ul>
            {exposureParts(now)
              .map(([name, mi], i) => [name, mi, exposureParts(best)[i][1]] as const)
              .filter(([, before, after]) => Math.round(before) !== Math.round(after))
              .map(([name, before, after]) => (
                <li key={name}>
                  {name} miles {Math.round(before)} → <strong>{Math.round(after)}</strong>
                </li>
              ))}
          </ul>
          <button className="secondary" onClick={() => onApply(best.departure)} disabled={disabled}>
            Re-plan with this departure
          </button>
        </div>
      ) : (
        <p className="advisor-note">
          {calmNow
            ? 'Leaving at the chosen time is already the safest option in the next 24 h.'
            : 'No departure in the next 24 h reduces Severe or High exposure.'}
        </p>
      )}
    </div>
  )
}
