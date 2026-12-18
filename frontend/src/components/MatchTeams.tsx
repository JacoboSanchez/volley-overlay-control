import type { OverlayPayload } from '../api/overlays';
import type { MatchSummary } from '../api/reports';
import { useI18n } from '../i18n';
import { overlayLabel } from '../utils/overlayLabel';

/** "Team 1  3–1  Team 2", with the winner's name highlighted. Falls back to
 *  "Team 1" / "Team 2" when a match was archived without custom names. */
export default function MatchTeams({ m }: { m: MatchSummary }) {
  const { t } = useI18n();
  const n1 = m.team_1_name || t('acc.reports.team', { n: 1 });
  const n2 = m.team_2_name || t('acc.reports.team', { n: 2 });
  const s1 = m.team_1_sets ?? 0;
  const s2 = m.team_2_sets ?? 0;
  return (
    <span className="acc-match-teams">
      <span className={`acc-match-name${m.winning_team === 1 ? ' is-winner' : ''}`}>{n1}</span>
      <span className="acc-match-score">
        {s1}
        <span className="acc-match-dash">–</span>
        {s2}
      </span>
      <span className={`acc-match-name${m.winning_team === 2 ? ' is-winner' : ''}`}>{n2}</span>
    </span>
  );
}

/** When the match ended, in the reader's locale ("—" when unknown). */
export function MatchEnded({ m }: { m: MatchSummary }) {
  return <>{m.ended_at ? new Date(m.ended_at * 1000).toLocaleString() : '—'}</>;
}

/** How long the match lasted, in whole minutes ("—" when unknown). */
export function MatchDuration({ m }: { m: MatchSummary }) {
  const { t } = useI18n();
  return <>{m.duration_s ? t('acc.reports.minutes', { n: Math.round(m.duration_s / 60) }) : '—'}</>;
}

/** The scoreboard a match was played on, named as the Scoreboard filter
 *  names it (its bare id once the scoreboard itself is gone). */
export function MatchScoreboard({
  m,
  overlays,
}: {
  m: MatchSummary;
  overlays: readonly OverlayPayload[];
}) {
  const overlay = overlays.find((o) => o.oid === m.oid);
  const label = overlay ? overlayLabel(overlay) : m.oid;
  // One line, cut with an ellipsis: the full name stays in the tooltip.
  return (
    <span className="acc-pill acc-board-pill" title={label}>
      {label}
    </span>
  );
}

/** The table cell naming the events a match is in. A match in none leaves
 *  no empty padded block in the stacked phone layout. */
export function MatchEventsCell({
  m,
  className = '',
}: {
  m: MatchSummary;
  className?: string | undefined;
}) {
  const { t } = useI18n();
  const events = m.tournaments ?? [];
  const classes = [className, events.length ? '' : 'acc-td-empty'].filter(Boolean).join(' ');
  return (
    <td
      className={classes || undefined}
      data-label={events.length ? t('acc.tournaments.col') : undefined}
    >
      {events.map((x) => (
        <span key={x.id} className="acc-pill is-on acc-tpill">
          {x.name}
        </span>
      ))}
    </td>
  );
}
