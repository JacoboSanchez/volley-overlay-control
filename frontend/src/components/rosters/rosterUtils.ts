import type { PlayerPosition, Roster, RosterPlayer, RosterPlayerInput } from '../../api/rosters';

/** Mirrors ``MAX_PLAYERS_PER_ROSTER`` in ``app/api/schemas.py``. */
export const MAX_PLAYERS = 60;
export const NAME_MAX = 80;
export const CATEGORY_MAX = 60;

export const POSITIONS: PlayerPosition[] = ['setter', 'outside', 'opposite', 'middle', 'libero'];

export function rosterLabel(roster: { team_name: string; category: string }): string {
  return roster.category ? `${roster.team_name} · ${roster.category}` : roster.team_name;
}

/** One editable row. `key` is the React key; `id` is set for saved players and
 *  must travel back, since recorded points refer to it. */
export interface PlayerDraft {
  key: number;
  id?: number;
  number: string;
  name: string;
  position: PlayerPosition | '';
  available: boolean;
}

let nextKey = 1;

export function newDraft(number = '', name = ''): PlayerDraft {
  return { key: nextKey++, number, name, position: '', available: true };
}

export function toDraft(p: RosterPlayer): PlayerDraft {
  return { ...newDraft(String(p.number), p.name), ...draftExtras(p) };
}

function draftExtras(p: RosterPlayer): Pick<PlayerDraft, 'id' | 'position' | 'available'> {
  return { id: p.id, position: p.position ?? '', available: p.available };
}

export function toInput(d: PlayerDraft): RosterPlayerInput {
  return {
    ...(d.id !== undefined ? { id: d.id } : {}),
    number: Number(d.number),
    name: d.name.trim(),
    position: d.position || null,
    available: d.available,
  };
}

/** A row nobody typed in. Ignored on save rather than reported. */
export function isBlank(d: PlayerDraft): boolean {
  return d.id === undefined && !d.number.trim() && !d.name.trim();
}

export function isComplete(d: PlayerDraft): boolean {
  return /^\d{1,2}$/.test(d.number.trim()) && d.name.trim() !== '';
}

/** The first number used by two rows, or `null`. */
export function repeatedNumber(drafts: PlayerDraft[]): number | null {
  const seen = new Set<number>();
  for (const d of drafts) {
    const n = Number(d.number);
    if (seen.has(n)) return n;
    seen.add(n);
  }
  return null;
}

/**
 * Read a pasted list, one player per line with the number first
 * ("7 Marta Ruiz", "#7. Marta", "7;Marta"). Lines without a number, or whose
 * number is in `taken` or earlier in the list, come back in `rejected`, and so
 * do those past `room` players.
 */
export function parsePlayers(
  text: string,
  taken: Iterable<number>,
  room = MAX_PLAYERS,
): { players: PlayerDraft[]; rejected: string[] } {
  const used = new Set(taken);
  const players: PlayerDraft[] = [];
  const rejected: string[] = [];
  for (const line of text.split(/\r?\n/)) {
    if (!line.trim()) continue;
    const match = /^\s*#?\s*(\d{1,2})(?!\d)[\s.,;:)|-]*(.*\S)/.exec(line);
    const number = Number(match?.[1]);
    const name = match?.[2]?.replace(/\s+/g, ' ').slice(0, NAME_MAX);
    if (!match || !name || used.has(number) || players.length >= room) {
      rejected.push(line);
      continue;
    }
    used.add(number);
    players.push(newDraft(String(number), name));
  }
  return { players, rejected };
}

/** Whether another roster of the same team already has this category. */
export function categoryTaken(
  rosters: Roster[],
  teamId: number | null,
  category: string,
  exceptId?: number,
): boolean {
  const norm = (v: string) => v.trim().replace(/\s+/g, ' ').toLowerCase();
  return (
    teamId !== null &&
    rosters.some(
      (r) => r.id !== exceptId && r.team_id === teamId && norm(r.category) === norm(category),
    )
  );
}
