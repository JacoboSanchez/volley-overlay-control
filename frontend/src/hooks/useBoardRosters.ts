import { useCallback, useEffect, useRef, useState } from 'react';
import { getBoardRosters, type BoardRoster, type GameState } from '../api/board';

export interface TeamPlayer {
  id: number;
  number: number;
  name: string;
}

export interface BoardPlayers {
  /** The available players of each team's roster; empty without a roster. */
  1: TeamPlayer[];
  2: TeamPlayer[];
  /** The board has a roster whose players are not known yet. */
  loading: boolean;
  /** Read them again, e.g. after the server did not know one of them. */
  reload: () => void;
}

const RETRY_MS = 5000;
const NONE: TeamPlayer[] = [];
const UNKNOWN: { 1: TeamPlayer[]; 2: TeamPlayer[]; known: boolean } = {
  1: NONE,
  2: NONE,
  known: false,
};

function available(roster: BoardRoster | null | undefined): TeamPlayer[] {
  return roster ? roster.players.filter((p) => p.available) : NONE;
}

/**
 * The players a point can be recorded for. Asks the server only while the
 * board has a roster, so boards without one cost nothing.
 *
 * The state tells when another roster was chosen, but not when the owner
 * edits the one in use, so the list is also read when the page comes back
 * to the foreground.
 */
export function useBoardRosters(oid: string | null, state: GameState | null): BoardPlayers {
  const id1 = state?.team_1.roster_id ?? null;
  const id2 = state?.team_2.roster_id ?? null;
  const active = !!oid && (id1 !== null || id2 !== null);
  const [players, setPlayers] = useState(UNKNOWN);
  const requestRef = useRef(0);
  const retryRef = useRef<number | undefined>(undefined);

  const reload = useCallback(() => {
    const request = ++requestRef.current;
    window.clearTimeout(retryRef.current);
    if (!active || !oid) {
      setPlayers(UNKNOWN);
      return;
    }
    getBoardRosters(oid)
      .then((r) => {
        if (request !== requestRef.current) return;
        setPlayers({ 1: available(r.team_1), 2: available(r.team_2), known: true });
      })
      .catch((e: unknown) => {
        console.warn('Could not load the board rosters:', e);
        if (request !== requestRef.current) return;
        // Without players the board stops asking for them, so keep trying.
        retryRef.current = window.setTimeout(reload, RETRY_MS);
      });
  }, [active, oid]);

  useEffect(() => {
    // Another roster or board: never offer the previous one's players.
    setPlayers(UNKNOWN);
    reload();
  }, [reload, id1, id2]);

  useEffect(
    () => () => {
      requestRef.current += 1;
      window.clearTimeout(retryRef.current);
    },
    [oid],
  );

  useEffect(() => {
    if (!active) return undefined;
    const onVisible = () => {
      if (document.visibilityState === 'visible') reload();
    };
    document.addEventListener('visibilitychange', onVisible);
    return () => document.removeEventListener('visibilitychange', onVisible);
  }, [active, reload]);

  return { 1: players[1], 2: players[2], loading: active && !players.known, reload };
}
