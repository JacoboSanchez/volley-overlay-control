import type { TournamentDetail } from '../../api/tournaments';

/** Run one mutation behind the tournament view's shared in-flight guard and
 *  error toast; resolves to whether it went through. */
export type RunAction = (action: () => Promise<void>) => Promise<boolean>;

/** What every tab of the tournament view works with. */
export interface TournamentTabProps {
  detail: TournamentDetail;
  /** A mutation is in flight: controls are ``aria-disabled`` (not
   *  ``disabled``, which would drop keyboard focus to the top of the page). */
  busy: boolean;
  run: RunAction;
  /** Re-read the tournament from the server. */
  reload: () => Promise<void>;
}

/** How many of the tournament's matches are filed under each phase. */
export function matchCountByPhase(detail: TournamentDetail): Map<number, number> {
  const counts = new Map<number, number>();
  for (const m of detail.matches) {
    if (m.phase_id != null) counts.set(m.phase_id, (counts.get(m.phase_id) ?? 0) + 1);
  }
  return counts;
}
