import { describe, it, expect, vi, beforeEach } from 'vitest';

vi.mock('../api/http', () => ({ request: vi.fn(async () => ({})) }));

import { request } from '../api/http';
import { listReportDays, listReportFacets, listReports } from '../api/reports';

const sec = (y: number, m: number, d: number) => new Date(y, m - 1, d).getTime() / 1000;
const sent = () => {
  const [, path] = vi.mocked(request).mock.calls.at(-1) as [string, string];
  const [route, query = ''] = path.split('?');
  return { route, q: new URLSearchParams(query) };
};

describe('reports API queries', () => {
  beforeEach(() => vi.mocked(request).mockClear());

  it('sends one ended_in range per run of consecutive local days', async () => {
    await listReports({
      oid: 'court1',
      days: ['2026-03-20', '2026-03-12', '2026-03-13', '2026-03-14'],
    });
    const { route, q } = sent();
    expect(route).toBe('/matches');
    expect(q.getAll('ended_in')).toEqual([
      `${sec(2026, 3, 12)},${sec(2026, 3, 15)}`,
      `${sec(2026, 3, 20)},${sec(2026, 3, 21)}`,
    ]);
    expect(q.has('ended_from')).toBe(false);
    expect(q.get('oid')).toBe('court1');
  });

  it('sends no day range without days', async () => {
    await listReports({ days: [] });
    expect(sent().q.has('ended_in')).toBe(false);
  });

  it('sends the event, no-event and team filters', async () => {
    await listReports({ tournamentId: 7, team: '  Ridge ' });
    expect(Object.fromEntries(sent().q)).toMatchObject({ tournament_id: '7', team: 'Ridge' });
    expect(sent().q.has('no_tournament')).toBe(false);

    await listReports({ noTournament: true, notInTournament: 3 });
    expect(Object.fromEntries(sent().q)).toMatchObject({
      no_tournament: 'true',
      not_in_tournament: '3',
    });
    expect(sent().q.has('team')).toBe(false);
  });

  it('asks for the days with the same filters, the viewer zone, and no paging', async () => {
    await listReportDays({ oid: 'court1', mode: 'beach', tournamentId: 7, team: 'Ridge' });
    const { route, q } = sent();
    expect(route).toBe('/matches/days');
    expect(Object.fromEntries(q)).toEqual({
      oid: 'court1',
      mode: 'beach',
      tournament_id: '7',
      team: 'Ridge',
      tz: Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC',
    });
  });

  it('asks for the facets of one scoreboard, or of all', async () => {
    await listReportFacets('court 1');
    expect(vi.mocked(request).mock.calls.at(-1)).toEqual(['GET', '/matches/facets?oid=court%201']);
    await listReportFacets();
    expect(vi.mocked(request).mock.calls.at(-1)).toEqual(['GET', '/matches/facets']);
  });
});
