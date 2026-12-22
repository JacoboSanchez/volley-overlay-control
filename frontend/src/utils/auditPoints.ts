import { POINT_TYPES, type AuditRecord } from '../api/board';
import type { TeamPlayer } from '../hooks/useBoardRosters';
import type { Translate } from '../i18n';

/** The players each team can record points for. */
export interface Squads {
  1: TeamPlayer[];
  2: TeamPlayer[];
}

export function isPoint(record: AuditRecord): boolean {
  const { team, undo } = record.params ?? {};
  return record.action === 'add_point' && undo !== true && (team === 1 || team === 2);
}

/** Whether a point misses a player that one of the teams could give it. */
export function missesPlayer(record: AuditRecord, squads: Squads): boolean {
  if (!isPoint(record)) return false;
  const params = record.params as Record<string, unknown>;
  if (params.player) return false;
  if (!params.point_type) return squads[1].length > 0 || squads[2].length > 0;
  const own = params.point_type !== 'opp_error';
  return squads[(params.team === 1) === own ? 1 : 2].length > 0;
}

export function safeNumber(value: unknown, fallback: string | number = '?'): string | number {
  if (typeof value === 'number') return value;
  if (typeof value === 'string' && value.trim() !== '') return value;
  return fallback;
}

/** How a point was won and the player saved with it, or nothing. The type goes
 *  first: for an opponent error it is a player of the other team. */
export function tagLabel(params: Record<string, unknown>, t: Translate): string {
  const player = params.player as { number?: unknown; name?: unknown } | undefined;
  const type = POINT_TYPES.find((pt) => pt === params.point_type);
  const who = typeof player?.name === 'string' ? `${safeNumber(player.number)} ${player.name}` : '';
  const how = type ? t(`pointType.${type}`) : '';
  return [how, who].filter(Boolean).join(': ');
}

/** The score a point left, or `null` for a record without one. */
export function runningScore(record: AuditRecord): string | null {
  const result = record.result as Record<string, unknown> | undefined;
  if (!result) return null;
  const t1 = (result.team_1 as Record<string, unknown> | undefined)?.score;
  const t2 = (result.team_2 as Record<string, unknown> | undefined)?.score;
  if (typeof t1 === 'number' && typeof t2 === 'number') {
    return `${t1}–${t2}`;
  }
  return null;
}
