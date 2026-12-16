import type { MatchSummary } from '../api/reports';
import { useI18n } from '../i18n';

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
