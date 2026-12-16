import type { TournamentDetail } from '../../api/tournaments';
import type { ToastRunner } from '../../hooks/useToastAction';

/** What every tab of the tournament view works with. */
export interface TournamentTabProps {
  detail: TournamentDetail;
  /** A mutation is in flight: controls are ``aria-disabled`` (not
   *  ``disabled``, which would drop keyboard focus to the top of the page). */
  busy: boolean;
  /** Run one mutation behind the view's shared in-flight guard and error
   *  toast; resolves to whether it went through. */
  run: ToastRunner['run'];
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
