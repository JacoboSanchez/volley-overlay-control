import type { Tournament, TournamentDetail, updateTournament } from '../../api/tournaments';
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
  /** Save a change to the tournament itself, show the server's answer at
   *  once and re-read. Call inside ``run``. */
  update: (body: Parameters<typeof updateTournament>[1]) => Promise<void>;
  /** Show a tournament the server just answered with (matches are kept). */
  apply: (saved: Tournament) => void;
}
