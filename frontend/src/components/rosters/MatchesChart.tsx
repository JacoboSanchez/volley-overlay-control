import { useEffect, useRef, useState } from 'react';
import type { RosterStatsMatch } from '../../api/rosters';
import { useI18n } from '../../i18n';
import { matchTally, points } from './rosterStats';

/** More bars than this are too thin to tell apart. */
export const MAX_BARS = 30;
const KINDS = ['kill', 'ace', 'block'] as const;
const HEIGHT = 200;
const LEFT = 30;
const PAD = 8;

/**
 * Points of each match, oldest first, stacked by how they were scored, with
 * the errors under the axis. The table of matches below has the same numbers.
 */
export default function MatchesChart({
  matches,
  playerId,
  label,
}: {
  /** Newest first, as the server sends them. */
  matches: RosterStatsMatch[];
  playerId: number | null;
  label: string;
}) {
  const { t, lang } = useI18n();
  const scroller = useRef<HTMLDivElement>(null);
  // The latest matches are at the end.
  useEffect(() => {
    if (scroller.current) scroller.current.scrollLeft = scroller.current.scrollWidth;
  }, []);
  const [active, setActive] = useState<number | null>(null);
  const shown = matches.slice(0, MAX_BARS).reverse();
  const bars = shown.map((match) => ({ match, tally: matchTally(match, playerId) }));
  const up = Math.max(1, ...bars.map((b) => points(b.tally)));
  const down = Math.max(0, ...bars.map((b) => b.tally.error));
  const step = niceStep(up);
  const scale = (HEIGHT - 2 * PAD) / (up + down);
  const zero = PAD + up * scale;
  // A few matches get wider bars; many still fit without scrolling much.
  const slot = bars.length > 15 ? 24 : 32;
  const bar = slot - 12;
  const width = LEFT + bars.length * slot;
  const ticks = Array.from({ length: Math.floor(up / step) + 1 }, (_, i) => i * step);
  if (down >= step) ticks.unshift(-Math.floor(down / step) * step);
  const current = active === null ? undefined : bars[active];

  return (
    <figure className="acc-rchart">
      <ul className="acc-rchart-legend">
        {[...KINDS, 'error' as const].map((kind) => (
          <li key={kind}>
            <span className={`acc-rchart-key is-${kind}`} aria-hidden="true" />
            {t(`acc.rstats.${kind}`)}
          </li>
        ))}
      </ul>
      <div className="acc-rchart-scroll" ref={scroller}>
        <svg
          viewBox={`0 0 ${width} ${HEIGHT}`}
          width={width}
          height={HEIGHT}
          role="img"
          aria-label={label}
          // A finger leaves as soon as it is lifted: keep what it tapped.
          onPointerLeave={(e) => {
            if (e.pointerType !== 'touch') setActive(null);
          }}
        >
          {ticks.map((n) => (
            <g key={n}>
              <line
                className={n === 0 ? 'acc-rchart-axis' : 'acc-rchart-grid'}
                x1={LEFT}
                x2={width}
                y1={zero - n * scale}
                y2={zero - n * scale}
              />
              <text className="acc-rchart-tick" x={LEFT - 6} y={zero - n * scale + 4}>
                {Math.abs(n)}
              </text>
            </g>
          ))}
          {bars.map(({ match, tally }, i) => {
            const x = LEFT + i * slot;
            let y = zero;
            return (
              <g key={`${match.match_id}:${match.team}`} data-testid="stats-bar">
                {KINDS.filter((kind) => tally[kind] > 0).map((kind) => {
                  const h = tally[kind] * scale;
                  y -= h;
                  return (
                    <rect
                      key={kind}
                      className={`is-${kind}`}
                      x={x + (slot - bar) / 2}
                      y={y + 1}
                      width={bar}
                      height={Math.max(1, h - 2)}
                      rx={2}
                    />
                  );
                })}
                {tally.error > 0 && (
                  <rect
                    className="is-error"
                    x={x + (slot - bar) / 2}
                    y={zero + 1}
                    width={bar}
                    height={Math.max(1, tally.error * scale - 1)}
                    rx={2}
                  />
                )}
                <rect
                  className={`acc-rchart-hit${active === i ? ' is-active' : ''}`}
                  x={x}
                  y={0}
                  width={slot}
                  height={HEIGHT}
                  onPointerEnter={() => setActive(i)}
                  onPointerDown={() => setActive(i)}
                />
              </g>
            );
          })}
        </svg>
      </div>
      <figcaption className="acc-muted">
        {current ? (
          <>
            {matchDay(current.match, lang)} ·{' '}
            {current.match.rival_name || t('acc.rstats.rivalUnnamed')} · {t('acc.rstats.points')}{' '}
            {points(current.tally)} (
            {KINDS.map((kind) => `${t(`acc.rstats.${kind}`)} ${current.tally[kind]}`).join(' · ')})
            · {t('acc.rstats.error')} {current.tally.error}
          </>
        ) : matches.length > MAX_BARS ? (
          t('acc.rstats.chartLatest', { n: MAX_BARS })
        ) : (
          t('acc.rstats.chartHint')
        )}
      </figcaption>
    </figure>
  );
}

export function matchDay(match: RosterStatsMatch, lang: string): string {
  return match.ended_at ? new Date(match.ended_at * 1000).toLocaleDateString(lang) : '—';
}

/** A round distance between grid lines, for about four of them. */
function niceStep(max: number): number {
  const rough = max / 4;
  const size = 10 ** Math.floor(Math.log10(Math.max(1, rough)));
  return [1, 2, 5, 10].map((n) => n * size).find((n) => n >= rough) ?? 1;
}
