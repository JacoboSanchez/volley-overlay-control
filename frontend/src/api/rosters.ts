/** The caller's player rosters — ``/api/v1/my/rosters``. */

import { getAllPages, request } from './http';
import type { components } from './schema';

type Schemas = components['schemas'];

export type Roster = Schemas['RosterOut'];
export type RosterPlayer = Schemas['RosterPlayerOut'];
export type RosterPlayerInput = Schemas['RosterPlayerIn'];
export type RosterUpdate = Schemas['RosterUpdateRequest'];
export type RosterStats = Schemas['RosterStatsOut'];
export type RosterStatsMatch = Schemas['RosterStatsMatchOut'];
export type PlayerPosition = NonNullable<RosterPlayer['position']>;

export function getMyRosters(): Promise<Roster[]> {
  return getAllPages<Roster[], Roster>('/my/rosters', (rows) => rows);
}

export function createRoster(teamId: number, category: string): Promise<Roster> {
  return request<Roster>('POST', '/my/rosters', { team_id: teamId, category });
}

/** Only the fields given change; `players` replaces the whole list. */
export function updateRoster(rosterId: number, fields: RosterUpdate): Promise<Roster> {
  return request<Roster>('PATCH', `/my/rosters/${rosterId}`, fields);
}

/** The matches the roster was used in, with what each player did. */
export function getRosterStats(rosterId: number): Promise<RosterStats> {
  return request<RosterStats>('GET', `/my/rosters/${rosterId}/stats`);
}

export function deleteRoster(rosterId: number): Promise<{ ok: boolean }> {
  return request('DELETE', `/my/rosters/${rosterId}`);
}
