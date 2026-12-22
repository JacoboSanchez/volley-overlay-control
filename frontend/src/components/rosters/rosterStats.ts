import type { RosterStats, RosterStatsMatch } from '../../api/rosters';

/** What a player, or a whole team, did in one match or in several. */
export interface Tally {
  kill: number;
  ace: number;
  block: number;
  error: number;
}

export interface StatsRow extends Tally {
  /** `null` = what nobody was given. */
  playerId: number | null;
  /** The matches with anything recorded for them. */
  matches: number;
}

export interface StatsFilter {
  tournamentId: number | null;
  /** Days as a date input gives them (`YYYY-MM-DD`), or empty. */
  from: string;
  to: string;
}

const EMPTY: Tally = { kill: 0, ace: 0, block: 0, error: 0 };

export const points = (x: Tally): number => x.kill + x.ace + x.block;
export const balance = (x: Tally): number => points(x) - x.error;

export function sum(tallies: Tally[]): Tally {
  return tallies.reduce(
    (a, b) => ({
      kill: a.kill + b.kill,
      ace: a.ace + b.ace,
      block: a.block + b.block,
      error: a.error + b.error,
    }),
    EMPTY,
  );
}

/** The matches of a filter, by the reader's own days. */
export function filterMatches(matches: RosterStatsMatch[], f: StatsFilter): RosterStatsMatch[] {
  const from = f.from ? new Date(`${f.from}T00:00:00`).getTime() : -Infinity;
  const to = f.to ? new Date(`${f.to}T23:59:59.999`).getTime() : Infinity;
  return matches.filter((m) => {
    if (f.tournamentId !== null && !m.tournament_ids.includes(f.tournamentId)) return false;
    if (!f.from && !f.to) return true;
    const at = (m.ended_at ?? NaN) * 1000;
    return at >= from && at <= to;
  });
}

/** One row per player with anything recorded, and one for nobody's. */
export function playerRows(matches: RosterStatsMatch[]): StatsRow[] {
  const rows = new Map<number | null, StatsRow>();
  for (const match of matches) {
    for (const { player_id: playerId, ...line } of match.lines) {
      const row = rows.get(playerId) ?? { ...EMPTY, playerId, matches: 0 };
      rows.set(playerId, { ...row, ...sum([row, line]), matches: row.matches + 1 });
    }
  }
  return [...rows.values()];
}

/** What a player did in a match, or the whole team without one. */
export function matchTally(match: RosterStatsMatch, playerId: number | null): Tally {
  return sum(match.lines.filter((l) => playerId === null || l.player_id === playerId));
}

export function playerName(stats: RosterStats, id: number): string {
  const player = stats.players.find((p) => p.id === id);
  return player ? `${player.number} ${player.name}` : '';
}

export const signed = (n: number): string => (n > 0 ? `+${n}` : n < 0 ? `\u2212${-n}` : '0');
