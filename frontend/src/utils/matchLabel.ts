import type { MatchSummary } from '../api/reports';

/** "Wolves – Hawks, 13/12/2026, 18:30": what tells one match from another
 *  when only its name is read out (a row's checkbox, for one). */
export function matchLabel(
  m: MatchSummary,
  t: (key: string, params?: Record<string, string | number>) => string,
): string {
  const teams = `${m.team_1_name || t('acc.reports.team', { n: 1 })} – ${
    m.team_2_name || t('acc.reports.team', { n: 2 })
  }`;
  return m.ended_at ? `${teams}, ${new Date(m.ended_at * 1000).toLocaleString()}` : teams;
}
