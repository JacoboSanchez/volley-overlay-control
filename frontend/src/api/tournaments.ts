/** Tournaments — shareable collections of match reports (``/api/v1/tournaments/*``). */

import { request } from './http';
import type { MatchSummary } from './reports';

/** A named stage of a tournament (Semi-final, Final, …). */
export interface TournamentPhase {
  id: number;
  name: string;
  /** Group stage: the public page shows a standings table for it. */
  is_group: boolean;
  /** This phase decides the tournament winner — at most one per tournament. */
  decides_winner: boolean;
}

/** One entry of the list sent to save phases. Omitted flags keep an existing
 *  phase's value (and are false for a new one). */
export interface TournamentPhaseInput {
  id?: number;
  name: string;
  is_group?: boolean;
  decides_winner?: boolean;
}

export interface Tournament {
  id: number;
  name: string;
  share_token: string;
  /** Public page; permanent until the owner regenerates it. */
  share_url: string;
  match_count: number;
  /** Overlays whose finished matches join the tournament automatically. */
  auto_add_oids: string[];
  /** Ordered phases matches can be filed under. */
  phases: TournamentPhase[];
  /** The phase automatically added matches are filed under, if any. */
  auto_add_phase_id: number | null;
  created_at: number | null;
}

export interface TournamentDetail extends Tournament {
  matches: MatchSummary[];
}

export interface TournamentMatchesResult {
  requested: number;
  changed: number;
  match_count: number;
}

/** Server-side cap on ``match_ids`` per request (``app/api/routes/tournaments.py``). */
export const TOURNAMENT_MATCH_CHUNK = 100;

export function listTournaments(): Promise<Tournament[]> {
  return request('GET', '/tournaments');
}

export function getTournament(id: number): Promise<TournamentDetail> {
  return request('GET', `/tournaments/${id}`);
}

export function createTournament(body: {
  name: string;
  match_ids?: string[];
  auto_add_oids?: string[];
  /** Phases to start with, in playing order. */
  phases?: TournamentPhaseInput[];
  /** Index into ``phases`` of the one automatically added matches are filed under. */
  auto_add_phase_index?: number;
}): Promise<TournamentDetail> {
  return request('POST', '/tournaments', body);
}

export function updateTournament(
  id: number,
  body: {
    name?: string;
    auto_add_oids?: string[];
    /** The complete ordered list: omit ``id`` to create, leave a phase out to delete it. */
    phases?: TournamentPhaseInput[];
    /** ``null`` clears it: automatically added matches then arrive unfiled. */
    auto_add_phase_id?: number | null;
  },
): Promise<Tournament> {
  return request('PATCH', `/tournaments/${id}`, body);
}

export function deleteTournament(id: number): Promise<void> {
  return request('DELETE', `/tournaments/${id}`);
}

export function regenerateTournamentLink(id: number): Promise<Tournament> {
  return request('POST', `/tournaments/${id}/regenerate-token`);
}

/** Send *matchIds* to one of the bulk match endpoints in chunks the API
 *  accepts, sequentially; returns how many rows changed in total. A failing
 *  chunk rejects, and earlier chunks stay applied — callers should refresh. */
async function inChunks(
  path: string,
  matchIds: string[],
  extra: Record<string, unknown> = {},
): Promise<number> {
  let changed = 0;
  for (let i = 0; i < matchIds.length; i += TOURNAMENT_MATCH_CHUNK) {
    const res = await request<TournamentMatchesResult>('POST', path, {
      match_ids: matchIds.slice(i, i + TOURNAMENT_MATCH_CHUNK),
      ...extra,
    });
    changed += res.changed;
  }
  return changed;
}

/** Add every id; returns how many were newly added. With *phaseId* the newly
 *  added matches are filed under that phase (ones already in keep theirs). */
export function addTournamentMatches(
  id: number,
  matchIds: string[],
  phaseId: number | null = null,
): Promise<number> {
  return inChunks(
    `/tournaments/${id}/matches`,
    matchIds,
    phaseId === null ? {} : { phase_id: phaseId },
  );
}

/** Take matches out of the tournament; returns how many were removed. */
export function removeTournamentMatches(id: number, matchIds: string[]): Promise<number> {
  return inChunks(`/tournaments/${id}/matches/remove`, matchIds);
}

/** File member matches under a phase; ``null`` clears it. */
export function setTournamentMatchPhase(
  id: number,
  matchIds: string[],
  phaseId: number | null,
): Promise<number> {
  return inChunks(`/tournaments/${id}/matches/phase`, matchIds, { phase_id: phaseId });
}
