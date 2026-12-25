/** Archived match reports — ``/api/v1/matches/*``. */

import { dayRuns, runBounds } from '../utils/days';
import type { VideoTiming } from '../utils/videoTiming';
import { request } from './http';
import type { components } from './schema';

export interface MatchSummary {
  match_id: string;
  oid: string;
  started_at?: number | null;
  ended_at: number | null;
  duration_s: number | null;
  winning_team: number | null;
  team_1_sets?: number | null;
  team_2_sets?: number | null;
  team_1_name?: string | null;
  team_2_name?: string | null;
  mode?: string | null;
  /** Public link to the match video. */
  video_url?: string | null;
  /** Tournaments this match belongs to (only on the account reports list). */
  tournaments?: { id: number; name: string }[];
  /** The match's phase within a tournament (only on a tournament's match list). */
  phase_id?: number | null;
}

export type MatchSort = 'ended' | 'duration';
export type SortDirection = 'asc' | 'desc';

export interface ReportListParams {
  oid?: string;
  mode?: string;
  /** Local ``YYYY-MM-DD`` days to keep; none means every day. */
  days?: readonly string[];
  sort?: MatchSort;
  direction?: SortDirection;
  limit?: number;
  offset?: number;
  /** Leave out the matches already in this tournament (the "add matches" picker). */
  notInTournament?: number | null;
  /** Only the matches of this tournament. */
  tournamentId?: number | null;
  /** Only the matches that are in no tournament at all. */
  noTournament?: boolean;
  /** Either team's name contains this, whatever the case. */
  team?: string;
}

/** The filters that decide which days have a match (everything but the days). */
export type ReportDaysParams = Pick<
  ReportListParams,
  'oid' | 'mode' | 'notInTournament' | 'tournamentId' | 'noTournament' | 'team'
>;

/** What the caller's archived matches offer to filter by. */
export interface ReportFacets {
  /** The match types that occur, e.g. ``['indoor', 'beach']``. */
  modes: string[];
  /** Team names, for suggestions. */
  teams: string[];
}

export interface ReportListResponse {
  count: number;
  matches: MatchSummary[];
  limit: number;
  offset: number;
  sort: MatchSort;
  direction: SortDirection;
}

function query(params: ReportListParams, includePage: boolean): string {
  const q = new URLSearchParams();
  if (params.oid) q.set('oid', params.oid);
  if (params.mode) q.set('mode', params.mode);
  if (params.notInTournament) q.set('not_in_tournament', String(params.notInTournament));
  if (params.tournamentId) q.set('tournament_id', String(params.tournamentId));
  if (params.noTournament) q.set('no_tournament', 'true');
  if (params.team?.trim()) q.set('team', params.team.trim());
  if (includePage) {
    // One ``ended_in`` per run of consecutive days; the server ORs them.
    for (const run of dayRuns(params.days ?? [])) q.append('ended_in', runBounds(run).join(','));
    q.set('sort', params.sort ?? 'ended');
    q.set('direction', params.direction ?? 'desc');
    q.set('limit', String(params.limit ?? 20));
    q.set('offset', String(params.offset ?? 0));
  }
  return q.toString();
}

export function listReports(params: ReportListParams = {}): Promise<ReportListResponse> {
  return request('GET', `/matches?${query(params, true)}`);
}

export function listReportDays(params: ReportDaysParams = {}): Promise<{ days: string[] }> {
  const q = new URLSearchParams(query(params, false));
  const timezone = Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC';
  q.set('tz', timezone);
  return request('GET', `/matches/days?${q.toString()}`);
}

export function listReportFacets(oid?: string): Promise<ReportFacets> {
  return request('GET', `/matches/facets${oid ? `?oid=${encodeURIComponent(oid)}` : ''}`);
}

/** Move a match in time, so that it starts at *startedAt* (unix seconds). */
export function setMatchDate(matchId: string, startedAt: number): Promise<void> {
  return request('PUT', `/matches/${encodeURIComponent(matchId)}/date`, { started_at: startedAt });
}

/** A match's video, and what the form that edits it needs. */
export type MatchVideoInfo = Omit<components['schemas']['MatchVideoResponse'], 'match'> & {
  match: MatchSummary;
};

export function getMatchVideo(matchId: string): Promise<MatchVideoInfo> {
  return request('GET', `/matches/${encodeURIComponent(matchId)}/video`);
}

/** Change the public video link shown in a match report; ``null`` removes it.
 *  *timing* makes each point open the video at its moment, ``null`` turns that
 *  off, and ``undefined`` leaves it as it is while the link stays the same. */
export function setMatchVideo(
  matchId: string,
  videoUrl: string | null,
  timing?: VideoTiming | null,
): Promise<void> {
  return request('PATCH', `/matches/${encodeURIComponent(matchId)}`, {
    video_url: videoUrl,
    ...(timing !== undefined && { video_timing: timing }),
  });
}

export function deleteMatch(matchId: string): Promise<void> {
  return request('DELETE', `/matches/${encodeURIComponent(matchId)}`);
}

/** Server-side cap on one bulk-delete request (``BulkDeleteMatchesRequest``
 *  in ``app/api/routes/matches.py``). Selections survive paging, so an
 *  operator can easily exceed it. */
export const BULK_DELETE_CHUNK = 100;

/**
 * Delete every id, in chunks the API will accept. Sent sequentially so a
 * large selection does not fan out into parallel writes; the totals are
 * summed across chunks. A failing chunk rejects, and the ids already
 * deleted by earlier chunks stay deleted — callers should refresh.
 */
export async function deleteMatches(
  matchIds: string[],
): Promise<{ requested: number; deleted: number }> {
  const totals = { requested: 0, deleted: 0 };
  for (let i = 0; i < matchIds.length; i += BULK_DELETE_CHUNK) {
    const chunk = matchIds.slice(i, i + BULK_DELETE_CHUNK);
    const res = await request<{ requested: number; deleted: number }>(
      'POST',
      '/matches/bulk-delete',
      { match_ids: chunk },
    );
    totals.requested += res.requested;
    totals.deleted += res.deleted;
  }
  return totals;
}
