import { describe, it, expect, vi, beforeEach } from 'vitest';
import { act, screen, fireEvent, waitFor } from '@testing-library/react';
import { calendarDay, findCalendarDay, renderWithI18n } from './helpers';
import ReportsPage from '../pages/ReportsPage';

vi.mock('../api/http', () => ({
  ApiError: class ApiError extends Error {
    detail = '';
  },
}));
vi.mock('../api/overlays', () => ({
  getOverlays: vi.fn(),
}));
vi.mock('../utils/openPage', () => ({ openPage: vi.fn() }));
vi.mock('../api/reports', () => ({
  listReports: vi.fn(),
  listReportDays: vi.fn(),
  listReportFacets: vi.fn(),
  deleteMatch: vi.fn(),
  deleteMatches: vi.fn(),
  setMatchVideo: vi.fn(),
  setMatchDate: vi.fn(),
  getMatchVideo: vi.fn(() => new Promise(() => {})),
}));

vi.mock('../api/tournaments', () => ({
  TOURNAMENT_MATCH_CHUNK: 100,
  listTournaments: vi.fn(),
  getTournament: vi.fn(),
  addTournamentMatches: vi.fn(),
  createTournament: vi.fn(),
}));

import * as overlaysApi from '../api/overlays';
import * as tournamentsApi from '../api/tournaments';
import * as reportsApi from '../api/reports';
import { openPage } from '../utils/openPage';

const overlay = (oid: string) =>
  ({ oid, description: null }) as unknown as overlaysApi.OverlayPayload;
const match = (id: string, ended: number, dur: number) =>
  ({
    match_id: id,
    oid: 'o1',
    ended_at: ended,
    duration_s: dur,
    winning_team: 1,
    team_1_sets: 3,
    team_2_sets: 1,
    team_1_name: 'A',
    team_2_name: 'B',
  }) as reportsApi.MatchSummary;

let reportRows: reportsApi.MatchSummary[] = [];

/** What the list, and the calendar's days, were last asked for. */
const lastList = () => vi.mocked(reportsApi.listReports).mock.calls.at(-1)?.[0];
const lastDays = () => vi.mocked(reportsApi.listReportDays).mock.calls.at(-1)?.[0];

const renderedRows = (rows: number) =>
  waitFor(() => expect(screen.getAllByText(/min/).length).toBe(rows));

/** Render the page and wait for its first list: *rows* matches on screen. */
async function renderLoaded(rows = 2) {
  const view = renderWithI18n(<ReportsPage />);
  await renderedRows(rows);
  return view;
}

describe('ReportsPage', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(overlaysApi.getOverlays).mockResolvedValue([overlay('o1')]);
    // m1: newer (ended 2000), shorter (10 min); m2: older (1000), longer (20 min).
    reportRows = [match('m1', 2000, 600), match('m2', 1000, 1200)];
    vi.mocked(reportsApi.listReports).mockImplementation(async (params = {}) => {
      let rows = [...reportRows];
      if (params.mode) rows = rows.filter((row) => row.mode === params.mode);
      const key = params.sort === 'duration' ? 'duration_s' : 'ended_at';
      const sign = params.direction === 'asc' ? 1 : -1;
      rows.sort((a, b) => sign * ((a[key] ?? 0) - (b[key] ?? 0)));
      const offset = params.offset ?? 0;
      const limit = params.limit ?? 20;
      return {
        count: rows.length,
        matches: rows.slice(offset, offset + limit),
        limit,
        offset,
        sort: params.sort ?? 'ended',
        direction: params.direction ?? 'desc',
      };
    });
    vi.mocked(reportsApi.listReportDays).mockResolvedValue({ days: ['1970-01-01'] });
    vi.mocked(reportsApi.listReportFacets).mockResolvedValue({ modes: [], teams: [] });
    vi.mocked(tournamentsApi.listTournaments).mockResolvedValue([]);
    vi.mocked(reportsApi.deleteMatches).mockImplementation(async (ids) => ({
      requested: ids.length,
      deleted: ids.length,
    }));
  });

  it('sorts by date descending by default (newest first)', async () => {
    await renderLoaded();
    const durations = screen.getAllByText(/min/).map((el) => el.textContent);
    expect(durations).toEqual(['10 min', '20 min']);
  });

  it('toggles to sort by duration when the Duration header is clicked', async () => {
    await renderLoaded();
    fireEvent.click(screen.getByRole('button', { name: /Duration/ }));
    await waitFor(() => {
      const durations = screen.getAllByText(/min/).map((el) => el.textContent);
      expect(durations).toEqual(['20 min', '10 min']); // longest first
    });
  });

  it('ignores a stale report response that resolves after a newer one', async () => {
    // Filtering/sorting/paging are server-side now, so switching one starts a
    // request while the previous is still open. The slower earlier response
    // must not repopulate the table the operator has already moved past.
    vi.mocked(overlaysApi.getOverlays).mockResolvedValue([
      overlay('o1'),
      overlay('o2'),
      overlay('o3'),
    ]);
    await renderLoaded();

    // From here on every request hangs until the test answers it.
    const pending: Array<(rows: reportsApi.MatchSummary[]) => void> = [];
    vi.mocked(reportsApi.listReports).mockImplementation(
      (params = {}) =>
        new Promise((resolve) => {
          pending.push((rows) =>
            resolve({
              count: rows.length,
              matches: rows,
              limit: 20,
              offset: 0,
              sort: params.sort ?? 'ended',
              direction: params.direction ?? 'desc',
            }),
          );
        }),
    );

    // The scoreboard picker stays usable while the table loads, so two
    // switches in a row leave two requests open.
    const picker = screen.getByLabelText('Scoreboard');
    fireEvent.change(picker, { target: { value: 'o2' } });
    await waitFor(() => expect(pending.length).toBe(1));
    fireEvent.change(picker, { target: { value: 'o3' } });
    await waitFor(() => expect(pending.length).toBe(2));

    // Newest request answers first…
    pending[1]!([match('new', 3000, 900)]);
    await waitFor(() => expect(screen.getByText('15 min')).toBeInTheDocument());
    // …then the superseded one finally lands.
    pending[0]!([match('stale', 1000, 1200)]);

    await waitFor(() => expect(screen.getAllByText(/min/).length).toBe(1));
    expect(screen.getByText('15 min')).toBeInTheDocument();
    expect(screen.queryByText('20 min')).toBeNull();
  });

  it('deletes a single report after confirmation', async () => {
    const confirmSpy = vi.spyOn(window, 'confirm').mockReturnValue(true);
    await renderLoaded();
    // First row is the newest match (m1) under the default sort.
    fireEvent.click(screen.getAllByRole('button', { name: 'Delete report' })[0]!);
    await waitFor(() => expect(reportsApi.deleteMatches).toHaveBeenCalledWith(['m1']));
    confirmSpy.mockRestore();
  });

  it('bulk-deletes the selected reports', async () => {
    const confirmSpy = vi.spyOn(window, 'confirm').mockReturnValue(true);
    await renderLoaded();
    fireEvent.click(screen.getAllByLabelText(/^Select match/)[0]!); // selects m1
    fireEvent.click(screen.getByRole('button', { name: /Delete selected \(1\)/ }));
    await waitFor(() => expect(reportsApi.deleteMatches).toHaveBeenCalledWith(['m1']));
    expect(reportsApi.deleteMatches).toHaveBeenCalledTimes(1);
    confirmSpy.mockRestore();
  });

  it('clears selected ids after a partially failed bulk delete', async () => {
    const confirmSpy = vi.spyOn(window, 'confirm').mockReturnValue(true);
    vi.mocked(reportsApi.deleteMatches).mockRejectedValueOnce(
      new Error('a later chunk failed after earlier chunks committed'),
    );
    await renderLoaded();

    fireEvent.click(screen.getAllByLabelText(/^Select match/)[0]!);
    fireEvent.click(screen.getByRole('button', { name: /Delete selected \(1\)/ }));

    await waitFor(() => expect(reportsApi.deleteMatches).toHaveBeenCalledWith(['m1']));
    await waitFor(() =>
      expect(screen.queryByRole('button', { name: /Delete selected/ })).toBeNull(),
    );
    confirmSpy.mockRestore();
  });

  it('filters reports by match type', async () => {
    reportRows = [
      { ...match('m1', 2000, 600), mode: 'beach' },
      { ...match('m2', 1000, 1200), mode: 'table_tennis' },
    ];
    vi.mocked(reportsApi.listReportFacets).mockResolvedValue({
      modes: ['beach', 'table_tennis'],
      teams: [],
    });
    await renderLoaded();
    const type = await screen.findByTestId('reports-mode-filter');
    // Only the types the scoreboard's matches have are offered.
    expect([...type.querySelectorAll('option')].map((o) => o.textContent)).toEqual([
      'All types',
      'Beach',
      'Table tennis',
    ]);
    fireEvent.change(type, { target: { value: 'beach' } });
    await waitFor(() => expect(screen.getAllByText(/min/).length).toBe(1));
    // The remaining row is the beach match (10 min).
    expect(screen.getByText('10 min')).toBeInTheDocument();
    // The active filter is a chip, and removing it brings the rest back.
    fireEvent.click(screen.getByRole('button', { name: 'Remove filter: Type: Beach' }));
    await waitFor(() => expect(screen.getAllByText(/min/).length).toBe(2));
  });

  it('keeps the chosen days when the type changes, and sends both', async () => {
    vi.mocked(reportsApi.listReportFacets).mockResolvedValue({
      modes: ['indoor', 'beach'],
      teams: [],
    });
    vi.mocked(reportsApi.listReportDays).mockResolvedValue({ days: ['2026-03-12'] });
    await renderLoaded();
    fireEvent.click(screen.getByRole('button', { name: /^Days:/ }));
    fireEvent.click(await findCalendarDay(12));
    fireEvent.click(calendarDay(14));
    fireEvent.click(calendarDay(20), { ctrlKey: true });
    const days = ['2026-03-12', '2026-03-13', '2026-03-14', '2026-03-20'];
    await waitFor(() => expect(lastList()).toMatchObject({ days }));
    // One chip per run of consecutive days.
    expect(screen.getAllByRole('button', { name: /^Remove filter:/ })).toHaveLength(2);

    fireEvent.change(await screen.findByTestId('reports-mode-filter'), {
      target: { value: 'beach' },
    });
    await waitFor(() =>
      expect(lastList()).toMatchObject({
        days,
        mode: 'beach',
      }),
    );
    // The calendar dots follow the type; the days themselves are not a filter of theirs.
    expect(lastDays()).toEqual({
      oid: 'o1',
      mode: 'beach',
    });
  });

  it('filters by event, by "not in an event", and by team', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    try {
      vi.mocked(tournamentsApi.listTournaments).mockResolvedValue([
        { id: 7, name: 'Spring Cup' } as tournamentsApi.Tournament,
      ]);
      vi.mocked(reportsApi.listReportFacets).mockResolvedValue({
        modes: [],
        teams: ['Harbor Herons', 'Ridge Aces'],
      });
      await renderLoaded();

      const event = screen.getByLabelText('Event');
      await waitFor(() => expect(event.querySelectorAll('option')).toHaveLength(3));
      fireEvent.change(event, { target: { value: '7' } });
      await waitFor(() => expect(lastList()).toMatchObject({ tournamentId: 7 }));
      expect(lastDays()).toMatchObject({ tournamentId: 7 });
      expect(screen.getByRole('button', { name: 'Remove filter: Event: Spring Cup' })).toBeTruthy();

      fireEvent.change(event, { target: { value: 'none' } });
      await waitFor(() => expect(lastList()).toMatchObject({ noTournament: true }));
      expect(lastList()).not.toHaveProperty('tournamentId');

      // Typing a team asks once the typing pauses, not per keystroke.
      const team = screen.getByLabelText('Team');
      const before = vi.mocked(reportsApi.listReports).mock.calls.length;
      fireEvent.change(team, { target: { value: 'Rid' } });
      fireEvent.change(team, { target: { value: 'Ridge ' } });
      expect(vi.mocked(reportsApi.listReports).mock.calls.length).toBe(before);
      await act(async () => {
        await vi.advanceTimersByTimeAsync(400);
      });
      await waitFor(() => expect(lastList()).toMatchObject({ team: 'Ridge', noTournament: true }));
      expect(vi.mocked(reportsApi.listReports).mock.calls.length).toBe(before + 1);
      expect(lastDays()).toMatchObject({ team: 'Ridge', noTournament: true });
      // The box keeps what was typed, trailing space included.
      expect(team).toHaveValue('Ridge ');
      expect(document.querySelectorAll('datalist option')).toHaveLength(2);

      // "Clear filters" drops them all and stays focusable.
      const clear = screen.getByRole('button', { name: 'Clear filters' });
      fireEvent.click(clear);
      await waitFor(() => expect(lastList()).not.toHaveProperty('team'));
      expect(lastList()).not.toHaveProperty('noTournament');
      expect(team).toHaveValue('');
      expect(clear).toHaveAttribute('aria-disabled', 'true');
      expect(screen.queryByRole('button', { name: /^Remove filter:/ })).toBeNull();
    } finally {
      vi.useRealTimers();
    }
  });

  it('drops an event filter once the events are known not to hold it — even when none are left', async () => {
    const cup = { id: 7, name: 'Spring Cup' } as tournamentsApi.Tournament;
    vi.mocked(tournamentsApi.listTournaments).mockResolvedValue([cup]);
    reportRows = Array.from({ length: 25 }, (_, i) => match(`m${i}`, 1000 + i, 600));
    await renderLoaded(20);
    const event = screen.getByLabelText('Event');
    await waitFor(() => expect(event.querySelectorAll('option')).toHaveLength(3));
    fireEvent.change(event, { target: { value: '7' } });
    await waitFor(() => expect(lastList()).toMatchObject({ tournamentId: 7 }));
    fireEvent.click(screen.getByRole('button', { name: 'Next' }));
    await waitFor(() => expect(lastList()).toMatchObject({ tournamentId: 7, offset: 20 }));
    fireEvent.click(screen.getAllByLabelText(/^Select match/)[0]!);
    expect(screen.getByRole('button', { name: /Delete selected \(1\)/ })).toBeInTheDocument();

    // The event is deleted in the Events tab — it was the only one.
    vi.mocked(tournamentsApi.listTournaments).mockResolvedValue([]);
    fireEvent.click(screen.getByRole('tab', { name: 'Events' }));
    await screen.findByText(/No events yet/);
    fireEvent.click(screen.getByRole('tab', { name: 'All reports' }));

    // The list is no longer filtered by it, from its first page, with
    // nothing left ticked from the list that was filtered.
    await waitFor(() => expect(lastList()).not.toHaveProperty('tournamentId'));
    expect(lastList()).toMatchObject({ offset: 0 });
    expect(lastDays()).not.toHaveProperty('tournamentId');
    await waitFor(() =>
      expect(screen.queryByRole('button', { name: /^Remove filter:/ })).toBeNull(),
    );
    expect(screen.queryByRole('button', { name: /Delete selected/ })).toBeNull();
  });

  it('keeps an event filter while the events could not be read', async () => {
    const cup = { id: 7, name: 'Spring Cup' } as tournamentsApi.Tournament;
    vi.mocked(tournamentsApi.listTournaments).mockResolvedValue([cup]);
    await renderLoaded();
    const event = screen.getByLabelText('Event');
    await waitFor(() => expect(event.querySelectorAll('option')).toHaveLength(3));
    fireEvent.change(event, { target: { value: '7' } });
    await waitFor(() => expect(lastList()).toMatchObject({ tournamentId: 7 }));

    vi.mocked(tournamentsApi.listTournaments).mockRejectedValue(new Error('offline'));
    fireEvent.click(screen.getByRole('tab', { name: 'Events' }));
    fireEvent.click(await screen.findByRole('tab', { name: 'All reports' }));
    await renderedRows(2);
    expect(lastList()).toMatchObject({ tournamentId: 7 });
  });

  it('keeps the type across a scoreboard switch, and drops it only where there is no such match', async () => {
    vi.mocked(overlaysApi.getOverlays).mockResolvedValue([
      overlay('o1'),
      overlay('o2'),
      overlay('o3'),
    ]);
    // o3 is the one scoreboard without a beach match.
    let answerO3: ((facets: reportsApi.ReportFacets) => void) | undefined;
    vi.mocked(reportsApi.listReportFacets).mockImplementation((oid) =>
      oid === 'o3'
        ? new Promise((resolve) => {
            answerO3 = resolve;
          })
        : Promise.resolve({ modes: ['indoor', 'beach'], teams: [] }),
    );
    reportRows = [
      { ...match('m1', 2000, 600), mode: 'beach' },
      { ...match('m2', 1000, 1200), mode: 'beach' },
    ];
    await renderLoaded();
    fireEvent.change(await screen.findByTestId('reports-mode-filter'), {
      target: { value: 'beach' },
    });
    await waitFor(() => expect(lastList()).toMatchObject({ mode: 'beach' }));

    // Another scoreboard with beach matches: the type is never let go of,
    // not even while its facets are on their way.
    fireEvent.change(screen.getByLabelText('Scoreboard'), { target: { value: 'o2' } });
    await waitFor(() => expect(lastList()).toMatchObject({ oid: 'o2', mode: 'beach' }));
    await waitFor(() => expect(reportsApi.listReportFacets).toHaveBeenLastCalledWith('o2'));
    await screen.findByTestId('reports-mode-filter');
    expect(
      vi.mocked(reportsApi.listReports).mock.calls.filter(([p]) => p?.oid === 'o2' && !p.mode),
    ).toHaveLength(0);
    expect(screen.getByRole('button', { name: 'Remove filter: Type: Beach' })).toBeInTheDocument();

    // One without: still filtered while its facets load…
    fireEvent.change(screen.getByLabelText('Scoreboard'), { target: { value: 'o3' } });
    await waitFor(() => expect(lastList()).toMatchObject({ oid: 'o3', mode: 'beach' }));
    await waitFor(() => expect(answerO3).toBeDefined());
    fireEvent.click(screen.getAllByLabelText(/^Select match/)[0]!);
    // …and not once they say so: the list starts over with nothing ticked.
    await act(async () => {
      answerO3?.({ modes: ['indoor'], teams: [] });
    });
    await waitFor(() => expect(lastList()).not.toHaveProperty('mode'));
    expect(lastList()).toMatchObject({ oid: 'o3', offset: 0 });
    expect(lastDays()).toEqual({ oid: 'o3' });
    expect(screen.queryByRole('button', { name: /^Remove filter:/ })).toBeNull();
    expect(screen.queryByRole('button', { name: /Delete selected/ })).toBeNull();
  });

  it('opens the calendar on the month of the filters now on screen, never the ones before', async () => {
    vi.mocked(overlaysApi.getOverlays).mockResolvedValue([overlay('o1'), overlay('o2')]);
    let answerO2: ((res: { days: string[] }) => void) | undefined;
    vi.mocked(reportsApi.listReportDays).mockImplementation((params = {}) =>
      params.oid === 'o2'
        ? new Promise((resolve) => {
            answerO2 = resolve;
          })
        : Promise.resolve({ days: ['2026-12-13'] }),
    );
    await renderLoaded();
    const calendar = () => screen.getByRole('button', { name: /^Days:/ });
    fireEvent.click(calendar());
    expect(await screen.findByText(/December 2026/i)).toBeInTheDocument();
    await waitFor(() => expect(calendarDay(13)).toHaveClass('has-match'));
    fireEvent.click(calendar());

    fireEvent.change(screen.getByLabelText('Scoreboard'), { target: { value: 'o2' } });
    await waitFor(() => expect(answerO2).toBeDefined());
    // Its days are still on their way: the other scoreboard's are not shown.
    fireEvent.click(calendar());
    expect(document.querySelectorAll('.acc-cal-cell.has-match')).toHaveLength(0);
    await act(async () => {
      answerO2?.({ days: ['2026-10-03'] });
    });
    expect(await screen.findByText(/October 2026/i)).toBeInTheDocument();
    expect(calendarDay(3)).toHaveClass('has-match');
  });

  it('keeps the pager, and the focus on it, while the next page loads', async () => {
    reportRows = Array.from({ length: 45 }, (_, i) => match(`m${i}`, 1000 + i, 600));
    await renderLoaded(20);
    let answer: (() => void) | undefined;
    const real = vi.mocked(reportsApi.listReports).getMockImplementation()!;
    vi.mocked(reportsApi.listReports).mockImplementation(
      (params) =>
        new Promise((resolve) => {
          answer = () => resolve(real(params));
        }),
    );
    const next = screen.getByRole('button', { name: 'Next' });
    next.focus();
    fireEvent.click(next);
    await waitFor(() => expect(answer).toBeDefined());
    expect(screen.getByText('Loading…')).toBeInTheDocument();
    expect(next).toBeInTheDocument();
    expect(next).toHaveFocus();
    await act(async () => {
      answer?.();
    });
    await renderedRows(20);
    expect(screen.getByText('Page 2 of 3')).toBeInTheDocument();
    expect(next).toHaveFocus();
  });

  it('tells a screen reader how many matches the filters left', async () => {
    await renderLoaded();
    expect(screen.getByRole('status')).toHaveTextContent('Showing 2 of 2 matches');
  });

  it('shows no filters for a scoreboard without any match', async () => {
    reportRows = [];
    renderWithI18n(<ReportsPage />);
    expect(await screen.findByText(/No archived matches for this scoreboard yet/)).toBeTruthy();
    expect(screen.queryByRole('button', { name: /^Days:/ })).toBeNull();
    expect(screen.queryByLabelText('Team')).toBeNull();
    expect(screen.getByLabelText('Scoreboard')).toBeInTheDocument();
  });

  it('paginates when there are more than one page of matches', async () => {
    const many = Array.from({ length: 25 }, (_, i) => match(`m${i}`, 1000 + i, 600));
    reportRows = many;
    await renderLoaded(20);
    fireEvent.click(screen.getByRole('button', { name: 'Next' }));
    await waitFor(() => expect(screen.getAllByText(/min/).length).toBe(5)); // remainder
  });

  it('select-all-on-page picks every report on the current page', async () => {
    const confirmSpy = vi.spyOn(window, 'confirm').mockReturnValue(true);
    await renderLoaded();
    fireEvent.click(screen.getByLabelText('Select all on this page'));
    fireEvent.click(screen.getByRole('button', { name: /Delete selected \(2\)/ }));
    await waitFor(() => expect(reportsApi.deleteMatches).toHaveBeenCalledTimes(1));
    expect(vi.mocked(reportsApi.deleteMatches).mock.calls[0]?.[0]).toHaveLength(2);
    confirmSpy.mockRestore();
  });

  it('refreshes the calendar days after a deletion', async () => {
    const confirmSpy = vi.spyOn(window, 'confirm').mockReturnValue(true);
    await renderLoaded();
    const before = vi.mocked(reportsApi.listReportDays).mock.calls.length;

    fireEvent.click(screen.getByLabelText('Select all on this page'));
    fireEvent.click(screen.getByRole('button', { name: /Delete selected \(2\)/ }));

    // Deleting the last report of a day must drop its dot; neither oid nor
    // mode changed, so the day query only reruns if the delete asks it to.
    await waitFor(() =>
      expect(vi.mocked(reportsApi.listReportDays).mock.calls.length).toBeGreaterThan(before),
    );
    confirmSpy.mockRestore();
  });

  it('does not refresh an obsolete overlay after an in-flight deletion', async () => {
    const confirmSpy = vi.spyOn(window, 'confirm').mockReturnValue(true);
    vi.mocked(overlaysApi.getOverlays).mockResolvedValue([overlay('o1'), overlay('o2')]);
    let finishDelete: ((result: { requested: number; deleted: number }) => void) | undefined;
    vi.mocked(reportsApi.deleteMatches).mockImplementation(
      () =>
        new Promise((resolve) => {
          finishDelete = resolve;
        }),
    );

    await renderLoaded();
    fireEvent.click(screen.getAllByRole('button', { name: 'Delete report' })[0]!);
    await waitFor(() => expect(reportsApi.deleteMatches).toHaveBeenCalledTimes(1));

    fireEvent.change(screen.getByLabelText('Scoreboard'), { target: { value: 'o2' } });
    await waitFor(() =>
      expect(
        vi.mocked(reportsApi.listReports).mock.calls.some(([params]) => params?.oid === 'o2'),
      ).toBe(true),
    );

    await act(async () => {
      finishDelete?.({ requested: 1, deleted: 1 });
    });
    await waitFor(() =>
      expect(screen.getAllByRole('button', { name: 'Delete report' })[0]).toBeEnabled(),
    );

    // The o2 effects already refreshed the active table/calendar. The old
    // deletion callback must not start newer requests for the scope it began
    // in (all scoreboards: no ``oid``) and win the sequence guards merely
    // because it completed later.
    expect(
      vi.mocked(reportsApi.listReports).mock.calls.filter(([params]) => !params?.oid),
    ).toHaveLength(1);
    expect(
      vi.mocked(reportsApi.listReportDays).mock.calls.filter(([params]) => !params?.oid),
    ).toHaveLength(1);
    confirmSpy.mockRestore();
  });

  it('select-all-on-page only selects the visible page, not every page', async () => {
    const confirmSpy = vi.spyOn(window, 'confirm').mockReturnValue(true);
    const many = Array.from({ length: 25 }, (_, i) => match(`m${i}`, 1000 + i, 600));
    reportRows = many;
    await renderLoaded(20);
    fireEvent.click(screen.getByLabelText('Select all on this page'));
    // Only the 20 rows on this page are selected, not all 25.
    fireEvent.click(screen.getByRole('button', { name: /Delete selected \(20\)/ }));
    await waitFor(() => expect(reportsApi.deleteMatches).toHaveBeenCalledTimes(1));
    expect(vi.mocked(reportsApi.deleteMatches).mock.calls[0]?.[0]).toHaveLength(20);
    confirmSpy.mockRestore();
  });

  it('adds the selected matches to a tournament and shows membership', async () => {
    reportRows = [
      { ...match('m1', 2000, 600), tournaments: [{ id: 3, name: 'Autumn League' }] },
      match('m2', 1000, 1200),
    ];
    vi.mocked(tournamentsApi.listTournaments).mockResolvedValue([
      {
        id: 3,
        name: 'Autumn League',
        share_token: 't',
        share_url: 'https://x/event/t',
        match_count: 1,
        auto_add_oids: [],
        phases: [],
        created_at: 1,
      },
    ]);
    vi.mocked(tournamentsApi.addTournamentMatches).mockResolvedValue(1);
    renderWithI18n(<ReportsPage />);
    // The membership pill for m1 comes from the list response.
    expect(
      await screen.findByText('Autumn League', { selector: '.acc-tpill' }),
    ).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Add to event…' })).not.toBeInTheDocument();

    fireEvent.click(screen.getAllByRole('checkbox', { name: /^Select match/ })[1]!);
    fireEvent.click(screen.getByRole('button', { name: 'Add to event…' }));
    fireEvent.click(await screen.findByRole('button', { name: 'Add' }));
    await waitFor(() =>
      expect(tournamentsApi.addTournamentMatches).toHaveBeenCalledWith(3, ['m2'], null),
    );
    // Selection is cleared once the matches were added.
    await waitFor(() =>
      expect(screen.queryByRole('button', { name: 'Add to event…' })).not.toBeInTheDocument(),
    );
  });

  it('switches to the Tournaments tab', async () => {
    vi.mocked(tournamentsApi.listTournaments).mockResolvedValue([]);
    renderWithI18n(<ReportsPage />);
    fireEvent.click(await screen.findByRole('tab', { name: 'Events' }));
    expect(await screen.findByText(/No events yet/)).toBeInTheDocument();
    expect(screen.getByRole('tab', { name: 'Events' })).toHaveAttribute('aria-selected', 'true');
  });

  it('hands the whole page to an opened tournament, and takes it back', async () => {
    const cup = {
      id: 3,
      name: 'Autumn League',
      share_token: 't',
      share_url: 'https://x/event/t',
      match_count: 0,
      auto_add_oids: [],
      phases: [],
      created_at: 1,
    };
    vi.mocked(tournamentsApi.listTournaments).mockResolvedValue([cup]);
    vi.mocked(tournamentsApi.getTournament).mockResolvedValue({ ...cup, matches: [] });
    renderWithI18n(<ReportsPage />);
    fireEvent.click(await screen.findByRole('tab', { name: 'Events' }));
    fireEvent.click(await screen.findByRole('button', { name: 'Open Autumn League' }));

    // The tournament's own title and tabs replace the Reports ones.
    expect(await screen.findByRole('heading', { name: 'Autumn League' })).toBeInTheDocument();
    expect(screen.queryByRole('heading', { name: 'Match reports' })).not.toBeInTheDocument();
    expect(screen.queryByRole('tab', { name: 'All reports' })).not.toBeInTheDocument();
    expect(screen.getByRole('tab', { name: 'Matches (0)' })).toBeInTheDocument();

    // "Tournaments" in the breadcrumb returns to the list, focus on its tab.
    fireEvent.click(screen.getByRole('button', { name: 'Events' }));
    const tab = await screen.findByRole('tab', { name: 'Events' });
    expect(tab).toHaveAttribute('aria-selected', 'true');
    await waitFor(() => expect(tab).toHaveFocus());
    expect(await screen.findByRole('button', { name: 'Open Autumn League' })).toBeInTheDocument();

    // "Reports" goes all the way back to the report list.
    fireEvent.click(screen.getByRole('button', { name: 'Open Autumn League' }));
    await screen.findByRole('heading', { name: 'Autumn League' });
    const before = vi.mocked(reportsApi.listReports).mock.calls.length;
    fireEvent.click(screen.getByRole('button', { name: 'Reports' }));
    expect(await screen.findByRole('tab', { name: 'All reports' })).toHaveAttribute(
      'aria-selected',
      'true',
    );
    await waitFor(() =>
      expect(vi.mocked(reportsApi.listReports).mock.calls.length).toBeGreaterThan(before),
    );
  });

  it('re-reads the report list when coming back from the Tournaments tab', async () => {
    vi.mocked(tournamentsApi.listTournaments).mockResolvedValue([]);
    renderWithI18n(<ReportsPage />);
    fireEvent.click(await screen.findByRole('tab', { name: 'Events' }));
    await screen.findByText(/No events yet/);
    const before = vi.mocked(reportsApi.listReports).mock.calls.length;
    fireEvent.click(screen.getByRole('tab', { name: 'All reports' }));
    await waitFor(() =>
      expect(vi.mocked(reportsApi.listReports).mock.calls.length).toBeGreaterThan(before),
    );
  });

  it('exposes the tabs to assistive tech and moves between them with the arrow keys', async () => {
    vi.mocked(tournamentsApi.listTournaments).mockResolvedValue([]);
    renderWithI18n(<ReportsPage />);
    const all = await screen.findByRole('tab', { name: 'All reports' });
    const tournaments = screen.getByRole('tab', { name: 'Events' });
    expect(screen.getByRole('tablist', { name: 'Match reports' })).toBeInTheDocument();
    expect(screen.getByRole('tabpanel', { name: 'All reports' })).toBeInTheDocument();
    // Roving tabindex: only the selected tab is in the Tab order.
    expect(all).toHaveAttribute('tabindex', '0');
    expect(tournaments).toHaveAttribute('tabindex', '-1');

    fireEvent.keyDown(all, { key: 'ArrowRight' });
    expect(tournaments).toHaveAttribute('aria-selected', 'true');
    expect(tournaments).toHaveFocus();
    expect(screen.getByRole('tabpanel', { name: 'Events' })).toBeInTheDocument();

    fireEvent.keyDown(tournaments, { key: 'Home' });
    expect(all).toHaveAttribute('aria-selected', 'true');
    expect(all).toHaveFocus();
  });

  it('marks the empty Tournament cell so the phone layout can drop it', async () => {
    reportRows = [
      { ...match('m1', 2000, 600), tournaments: [{ id: 3, name: 'Autumn League' }] },
      match('m2', 1000, 600),
    ];
    renderWithI18n(<ReportsPage />);
    const pill = await screen.findByText('Autumn League');
    expect(pill.closest('td')).not.toHaveClass('acc-td-empty');
    expect(document.querySelectorAll('td.acc-td-empty')).toHaveLength(1);
  });

  describe('All scoreboards', () => {
    it('is the default with several scoreboards: no oid is sent and a Scoreboard column shows', async () => {
      vi.mocked(overlaysApi.getOverlays).mockResolvedValue([overlay('o1'), overlay('o2')]);
      await renderLoaded();

      const select = screen.getByLabelText('Scoreboard') as HTMLSelectElement;
      expect(select.selectedOptions[0]?.textContent).toBe('All scoreboards');
      expect(lastList()?.oid).toBeUndefined();
      expect(lastDays()?.oid).toBeUndefined();
      expect(vi.mocked(reportsApi.listReportFacets).mock.calls.at(-1)?.[0]).toBeUndefined();
      expect(screen.getByRole('columnheader', { name: 'Scoreboard' })).toBeInTheDocument();
      // Named as the dropdown names them: the id, and the description if any.
      expect(screen.getAllByText('o1', { selector: '.acc-pill' })).toHaveLength(2);
    });

    it('names each scoreboard in the column as the dropdown does', async () => {
      vi.mocked(overlaysApi.getOverlays).mockResolvedValue([
        { oid: 'o1', description: 'Centre court' } as unknown as overlaysApi.OverlayPayload,
        overlay('o2'),
      ]);
      reportRows = [match('m1', 2000, 600), { ...match('m2', 1000, 1200), oid: 'gone' }];
      await renderLoaded();
      expect(screen.getByText('o1 — Centre court', { selector: '.acc-pill' })).toBeInTheDocument();
      // A match of a scoreboard that no longer exists keeps its bare id.
      expect(screen.getByText('gone', { selector: '.acc-pill' })).toBeInTheDocument();
    });

    it('sends the oid and drops the column once one scoreboard is picked', async () => {
      vi.mocked(overlaysApi.getOverlays).mockResolvedValue([overlay('o1'), overlay('o2')]);
      await renderLoaded();

      fireEvent.change(screen.getByLabelText('Scoreboard'), { target: { value: 'o2' } });
      await waitFor(() => expect(lastList()?.oid).toBe('o2'));
      await waitFor(() =>
        expect(screen.queryByRole('columnheader', { name: 'Scoreboard' })).not.toBeInTheDocument(),
      );
      expect(lastDays()?.oid).toBe('o2');
      expect(vi.mocked(reportsApi.listReportFacets).mock.calls.at(-1)?.[0]).toBe('o2');

      // And back to every scoreboard.
      fireEvent.change(screen.getByLabelText('Scoreboard'), { target: { value: '' } });
      await waitFor(() => expect(lastList()?.oid).toBeUndefined());
      expect(await screen.findByRole('columnheader', { name: 'Scoreboard' })).toBeInTheDocument();
    });

    it('lets a ?oid= deep link choose the scoreboard instead', async () => {
      vi.mocked(overlaysApi.getOverlays).mockResolvedValue([overlay('o1'), overlay('o2')]);
      window.history.replaceState(null, '', '/reports?oid=o2');
      try {
        renderWithI18n(<ReportsPage />);
        await waitFor(() => expect(lastList()?.oid).toBe('o2'));
        expect((screen.getByLabelText('Scoreboard') as HTMLSelectElement).value).toBe('o2');
        expect(
          vi.mocked(reportsApi.listReports).mock.calls.every(([params]) => params?.oid === 'o2'),
        ).toBe(true);
      } finally {
        window.history.replaceState(null, '', '/');
      }
    });

    it('is not offered with a single scoreboard', async () => {
      await renderLoaded();
      expect(screen.queryByRole('option', { name: 'All scoreboards' })).not.toBeInTheDocument();
      expect(lastList()?.oid).toBe('o1');
      expect(screen.queryByRole('columnheader', { name: 'Scoreboard' })).not.toBeInTheDocument();
    });

    it('keeps the scoreboard when the filters are cleared', async () => {
      vi.mocked(overlaysApi.getOverlays).mockResolvedValue([overlay('o1'), overlay('o2')]);
      await renderLoaded();
      fireEvent.change(screen.getByLabelText('Scoreboard'), { target: { value: 'o2' } });
      fireEvent.change(screen.getByLabelText('Event'), { target: { value: 'none' } });
      await waitFor(() => expect(lastList()?.noTournament).toBe(true));
      fireEvent.click(screen.getByRole('button', { name: 'Clear filters' }));
      await waitFor(() => expect(lastList()?.noTournament).toBeUndefined());
      expect(lastList()?.oid).toBe('o2');
    });
  });

  it('adds, shows and removes the video link of a match', async () => {
    vi.mocked(reportsApi.setMatchVideo).mockResolvedValue(undefined);
    await renderLoaded();
    expect(screen.queryByRole('link', { name: 'Watch video' })).toBeNull();

    fireEvent.click(screen.getAllByRole('button', { name: 'Add video' })[0]!);
    const input = screen.getByLabelText('Video link');
    fireEvent.change(input, { target: { value: 'nope' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save' }));
    expect(screen.getByRole('alert')).toBeInTheDocument();
    expect(reportsApi.setMatchVideo).not.toHaveBeenCalled();

    fireEvent.change(input, { target: { value: 'https://video.example/a' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save' }));
    const link = await screen.findByRole('link', { name: 'Watch video' });
    expect(link).toHaveAttribute('href', 'https://video.example/a');
    expect(reportsApi.setMatchVideo).toHaveBeenCalledWith(
      'm1',
      'https://video.example/a',
      undefined,
    );
    expect(screen.queryByRole('dialog')).toBeNull();

    fireEvent.click(screen.getByRole('button', { name: 'Edit video' }));
    fireEvent.click(screen.getByRole('button', { name: 'Remove' }));
    await waitFor(() =>
      expect(reportsApi.setMatchVideo).toHaveBeenLastCalledWith('m1', null, undefined),
    );
    await waitFor(() => expect(screen.queryByRole('link', { name: 'Watch video' })).toBeNull());
  });

  it('changes the date of a match and reads the list again', async () => {
    await renderLoaded();
    fireEvent.click(screen.getAllByRole('checkbox', { name: /^Select match/ })[0]!);
    expect(screen.getAllByRole('checkbox', { checked: true })).toHaveLength(1);
    let finish = () => {};
    vi.mocked(reportsApi.setMatchDate).mockReturnValue(
      new Promise((resolve) => (finish = resolve)),
    );
    fireEvent.click(screen.getAllByRole('button', { name: 'Change date' })[0]!);
    fireEvent.change(screen.getByLabelText('Match start'), {
      target: { value: '2024-03-09T18:30' },
    });
    fireEvent.click(screen.getByRole('button', { name: 'Save' }));
    // The list changes while it saves, and must not change back.
    fireEvent.click(screen.getByRole('button', { name: /^Duration/ }));
    await waitFor(() => expect(lastList()?.sort).toBe('duration'));
    const lists = vi.mocked(reportsApi.listReports).mock.calls.length;
    finish();
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull());
    expect(reportsApi.setMatchDate).toHaveBeenCalledExactlyOnceWith(
      'm1',
      new Date(2024, 2, 9, 18, 30).getTime() / 1000,
    );
    await waitFor(() =>
      expect(vi.mocked(reportsApi.listReports).mock.calls.length).toBeGreaterThan(lists),
    );
    expect(lastList()?.sort).toBe('duration');
    expect(screen.queryAllByRole('checkbox', { checked: true })).toHaveLength(0);
  });

  it.each([
    ['video', '/match/m9/report?lang=es', '/match/m9/report?lang=es'],
    ['date', '/match/m9/report?lang=es', '/match/m9/report?lang=es'],
    ['video', 'https://evil.example/match/m9/report', null],
    ['video', '/match/m9/reports-elsewhere', null],
  ])('opens the %s of a report and goes back to it: %s', async (what, back, expected) => {
    window.history.replaceState(
      null,
      '',
      `/reports?${new URLSearchParams({ [what]: 'm9', return: back })}`,
    );
    vi.mocked(reportsApi.getMatchVideo).mockResolvedValue({
      match: {
        match_id: 'm9',
        oid: 'o1',
        ended_at: null,
        duration_s: null,
        winning_team: 1,
        team_1_name: 'Otters',
      },
      video_url: null,
      video_timing: null,
      last_format: null,
      player_default: 'on',
      moments: [],
      check: null,
    });
    try {
      await renderLoaded();
      expect(await screen.findByText(/^Otters – /)).toBeInTheDocument();
      fireEvent.click(screen.getByRole('button', { name: 'Cancel' }));
      expect(screen.queryByRole('dialog')).toBeNull();
      if (expected) expect(openPage).toHaveBeenCalledWith(expected);
      else expect(openPage).not.toHaveBeenCalled();
    } finally {
      window.history.replaceState(null, '', '/');
      vi.mocked(openPage).mockClear();
      vi.mocked(reportsApi.getMatchVideo).mockReturnValue(new Promise(() => {}));
    }
  });

  it('keeps the video dialog open when saving fails', async () => {
    vi.mocked(reportsApi.setMatchVideo).mockRejectedValue(new Error('offline'));
    await renderLoaded();
    fireEvent.click(screen.getAllByRole('button', { name: 'Add video' })[0]!);
    fireEvent.change(screen.getByLabelText('Video link'), {
      target: { value: 'https://video.example/a' },
    });
    fireEvent.click(screen.getByRole('button', { name: 'Save' }));
    expect(await screen.findByText('Could not save the video link.')).toBeInTheDocument();
  });
});
