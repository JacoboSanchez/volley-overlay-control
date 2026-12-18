import { describe, it, expect, vi, beforeEach } from 'vitest';
import { act, screen, fireEvent, waitFor } from '@testing-library/react';
import { renderWithI18n } from './helpers';
import ReportsPage from '../pages/ReportsPage';

vi.mock('../api/http', () => ({
  ApiError: class ApiError extends Error {
    detail = '';
  },
}));
vi.mock('../api/overlays', () => ({
  getOverlays: vi.fn(),
}));
vi.mock('../api/reports', () => ({
  listReports: vi.fn(),
  listReportDays: vi.fn(),
  listReportFacets: vi.fn(),
  deleteMatch: vi.fn(),
  deleteMatches: vi.fn(),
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
    renderWithI18n(<ReportsPage />);
    await waitFor(() => expect(screen.getAllByText(/min/).length).toBe(2));
    const durations = screen.getAllByText(/min/).map((el) => el.textContent);
    expect(durations).toEqual(['10 min', '20 min']);
  });

  it('toggles to sort by duration when the Duration header is clicked', async () => {
    renderWithI18n(<ReportsPage />);
    await waitFor(() => expect(screen.getAllByText(/min/).length).toBe(2));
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
    renderWithI18n(<ReportsPage />);
    await waitFor(() => expect(screen.getAllByText(/min/).length).toBe(2));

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
    renderWithI18n(<ReportsPage />);
    await waitFor(() => expect(screen.getAllByText(/min/).length).toBe(2));
    // First row is the newest match (m1) under the default sort.
    fireEvent.click(screen.getAllByRole('button', { name: 'Delete report' })[0]!);
    await waitFor(() => expect(reportsApi.deleteMatches).toHaveBeenCalledWith(['m1']));
    confirmSpy.mockRestore();
  });

  it('bulk-deletes the selected reports', async () => {
    const confirmSpy = vi.spyOn(window, 'confirm').mockReturnValue(true);
    renderWithI18n(<ReportsPage />);
    await waitFor(() => expect(screen.getAllByText(/min/).length).toBe(2));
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
    renderWithI18n(<ReportsPage />);
    await waitFor(() => expect(screen.getAllByText(/min/).length).toBe(2));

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
    renderWithI18n(<ReportsPage />);
    await waitFor(() => expect(screen.getAllByText(/min/).length).toBe(2));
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

  it('has no type filter while the matches are all of one type', async () => {
    vi.mocked(reportsApi.listReportFacets).mockResolvedValue({ modes: ['indoor'], teams: [] });
    renderWithI18n(<ReportsPage />);
    await waitFor(() => expect(screen.getAllByText(/min/).length).toBe(2));
    await waitFor(() => expect(reportsApi.listReportFacets).toHaveBeenCalledWith('o1'));
    expect(screen.queryByTestId('reports-mode-filter')).toBeNull();
    expect(screen.queryByLabelText('Type')).toBeNull();
  });

  it('keeps the chosen days when the type changes, and sends both', async () => {
    vi.mocked(reportsApi.listReportFacets).mockResolvedValue({
      modes: ['indoor', 'beach'],
      teams: [],
    });
    vi.mocked(reportsApi.listReportDays).mockResolvedValue({ days: ['2026-03-12'] });
    renderWithI18n(<ReportsPage />);
    await waitFor(() => expect(screen.getAllByText(/min/).length).toBe(2));
    fireEvent.click(screen.getByRole('button', { name: /^Days:/ }));
    fireEvent.click(await screen.findByRole('button', { name: '12' }));
    fireEvent.click(screen.getByRole('button', { name: '14' }));
    fireEvent.click(screen.getByRole('button', { name: '20' }), { ctrlKey: true });
    const days = ['2026-03-12', '2026-03-13', '2026-03-14', '2026-03-20'];
    await waitFor(() =>
      expect(vi.mocked(reportsApi.listReports).mock.calls.at(-1)?.[0]).toMatchObject({ days }),
    );
    // One chip per run of consecutive days.
    expect(screen.getAllByRole('button', { name: /^Remove filter:/ })).toHaveLength(2);

    fireEvent.change(await screen.findByTestId('reports-mode-filter'), {
      target: { value: 'beach' },
    });
    await waitFor(() =>
      expect(vi.mocked(reportsApi.listReports).mock.calls.at(-1)?.[0]).toMatchObject({
        days,
        mode: 'beach',
      }),
    );
    // The calendar dots follow the type; the days themselves are not a filter of theirs.
    expect(vi.mocked(reportsApi.listReportDays).mock.calls.at(-1)?.[0]).toEqual({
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
      renderWithI18n(<ReportsPage />);
      await waitFor(() => expect(screen.getAllByText(/min/).length).toBe(2));
      const last = () => vi.mocked(reportsApi.listReports).mock.calls.at(-1)?.[0];
      const lastDays = () => vi.mocked(reportsApi.listReportDays).mock.calls.at(-1)?.[0];

      const event = screen.getByLabelText('Event');
      await waitFor(() => expect(event.querySelectorAll('option')).toHaveLength(3));
      fireEvent.change(event, { target: { value: '7' } });
      await waitFor(() => expect(last()).toMatchObject({ tournamentId: 7 }));
      expect(lastDays()).toMatchObject({ tournamentId: 7 });
      expect(screen.getByRole('button', { name: 'Remove filter: Event: Spring Cup' })).toBeTruthy();

      fireEvent.change(event, { target: { value: 'none' } });
      await waitFor(() => expect(last()).toMatchObject({ noTournament: true }));
      expect(last()).not.toHaveProperty('tournamentId');

      // Typing a team asks once the typing pauses, not per keystroke.
      const team = screen.getByLabelText('Team');
      const before = vi.mocked(reportsApi.listReports).mock.calls.length;
      fireEvent.change(team, { target: { value: 'Rid' } });
      fireEvent.change(team, { target: { value: 'Ridge ' } });
      expect(vi.mocked(reportsApi.listReports).mock.calls.length).toBe(before);
      await act(async () => {
        await vi.advanceTimersByTimeAsync(400);
      });
      await waitFor(() => expect(last()).toMatchObject({ team: 'Ridge', noTournament: true }));
      expect(vi.mocked(reportsApi.listReports).mock.calls.length).toBe(before + 1);
      expect(lastDays()).toMatchObject({ team: 'Ridge', noTournament: true });
      // The box keeps what was typed, trailing space included.
      expect(team).toHaveValue('Ridge ');
      expect(document.querySelectorAll('datalist option')).toHaveLength(2);

      // "Clear filters" drops them all and stays focusable.
      const clear = screen.getByRole('button', { name: 'Clear filters' });
      fireEvent.click(clear);
      await waitFor(() => expect(last()).not.toHaveProperty('team'));
      expect(last()).not.toHaveProperty('noTournament');
      expect(team).toHaveValue('');
      expect(clear).toHaveAttribute('aria-disabled', 'true');
      expect(screen.queryByRole('button', { name: /^Remove filter:/ })).toBeNull();
    } finally {
      vi.useRealTimers();
    }
  });

  it('turns the event filter into a search box past fifteen events', async () => {
    vi.mocked(tournamentsApi.listTournaments).mockResolvedValue(
      Array.from(
        { length: 16 },
        (_, i) => ({ id: i + 1, name: `Cup ${i + 1}` }) as tournamentsApi.Tournament,
      ),
    );
    renderWithI18n(<ReportsPage />);
    await waitFor(() => expect(screen.getAllByText(/min/).length).toBe(2));
    const last = () => vi.mocked(reportsApi.listReports).mock.calls.at(-1)?.[0];
    const event = await screen.findByRole('combobox', { name: 'Event' });
    await waitFor(() => expect(event.tagName).toBe('INPUT'));
    const box = screen.getByLabelText('Event');
    const before = vi.mocked(reportsApi.listReports).mock.calls.length;
    // Half a name is not a choice yet.
    fireEvent.change(box, { target: { value: 'Cup 1' } });
    await waitFor(() => expect(last()).toMatchObject({ tournamentId: 1 }));
    fireEvent.change(box, { target: { value: 'Cup 12' } });
    await waitFor(() => expect(last()).toMatchObject({ tournamentId: 12 }));
    fireEvent.change(box, { target: { value: 'Cup 12x' } });
    expect(last()).toMatchObject({ tournamentId: 12 });
    fireEvent.change(box, { target: { value: 'not in an event' } });
    await waitFor(() => expect(last()).toMatchObject({ noTournament: true }));
    fireEvent.change(box, { target: { value: '' } });
    await waitFor(() => expect(last()).not.toHaveProperty('noTournament'));
    expect(vi.mocked(reportsApi.listReports).mock.calls.length).toBeGreaterThan(before);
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
    renderWithI18n(<ReportsPage />);
    await waitFor(() => expect(screen.getAllByText(/min/).length).toBe(20)); // PAGE_SIZE
    fireEvent.click(screen.getByRole('button', { name: 'Next' }));
    await waitFor(() => expect(screen.getAllByText(/min/).length).toBe(5)); // remainder
  });

  it('select-all-on-page picks every report on the current page', async () => {
    const confirmSpy = vi.spyOn(window, 'confirm').mockReturnValue(true);
    renderWithI18n(<ReportsPage />);
    await waitFor(() => expect(screen.getAllByText(/min/).length).toBe(2));
    fireEvent.click(screen.getByLabelText('Select all on this page'));
    fireEvent.click(screen.getByRole('button', { name: /Delete selected \(2\)/ }));
    await waitFor(() => expect(reportsApi.deleteMatches).toHaveBeenCalledTimes(1));
    expect(vi.mocked(reportsApi.deleteMatches).mock.calls[0]?.[0]).toHaveLength(2);
    confirmSpy.mockRestore();
  });

  it('refreshes the calendar days after a deletion', async () => {
    const confirmSpy = vi.spyOn(window, 'confirm').mockReturnValue(true);
    renderWithI18n(<ReportsPage />);
    await waitFor(() => expect(screen.getAllByText(/min/).length).toBe(2));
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

    renderWithI18n(<ReportsPage />);
    await waitFor(() => expect(screen.getAllByText(/min/).length).toBe(2));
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
    renderWithI18n(<ReportsPage />);
    await waitFor(() => expect(screen.getAllByText(/min/).length).toBe(20)); // PAGE_SIZE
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
    const lastList = () => vi.mocked(reportsApi.listReports).mock.calls.at(-1)?.[0];

    it('is the default with several scoreboards: no oid is sent and a Scoreboard column shows', async () => {
      vi.mocked(overlaysApi.getOverlays).mockResolvedValue([overlay('o1'), overlay('o2')]);
      renderWithI18n(<ReportsPage />);
      await waitFor(() => expect(screen.getAllByText(/min/).length).toBe(2));

      const select = screen.getByLabelText('Scoreboard') as HTMLSelectElement;
      expect(select.selectedOptions[0]?.textContent).toBe('All scoreboards');
      expect(lastList()?.oid).toBeUndefined();
      expect(vi.mocked(reportsApi.listReportDays).mock.calls.at(-1)?.[0]?.oid).toBeUndefined();
      expect(vi.mocked(reportsApi.listReportFacets).mock.calls.at(-1)?.[0]).toBeUndefined();
      expect(screen.getByRole('columnheader', { name: 'Scoreboard' })).toBeInTheDocument();
      expect(screen.getAllByText('o1', { selector: '.acc-pill' })).toHaveLength(2);
    });

    it('sends the oid and drops the column once one scoreboard is picked', async () => {
      vi.mocked(overlaysApi.getOverlays).mockResolvedValue([overlay('o1'), overlay('o2')]);
      renderWithI18n(<ReportsPage />);
      await waitFor(() => expect(screen.getAllByText(/min/).length).toBe(2));

      fireEvent.change(screen.getByLabelText('Scoreboard'), { target: { value: 'o2' } });
      await waitFor(() => expect(lastList()?.oid).toBe('o2'));
      await waitFor(() =>
        expect(screen.queryByRole('columnheader', { name: 'Scoreboard' })).not.toBeInTheDocument(),
      );
      expect(vi.mocked(reportsApi.listReportDays).mock.calls.at(-1)?.[0]?.oid).toBe('o2');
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
      renderWithI18n(<ReportsPage />);
      await waitFor(() => expect(screen.getAllByText(/min/).length).toBe(2));
      expect(screen.queryByRole('option', { name: 'All scoreboards' })).not.toBeInTheDocument();
      expect(lastList()?.oid).toBe('o1');
      expect(screen.queryByRole('columnheader', { name: 'Scoreboard' })).not.toBeInTheDocument();
    });

    it('keeps the scoreboard when the filters are cleared', async () => {
      vi.mocked(overlaysApi.getOverlays).mockResolvedValue([overlay('o1'), overlay('o2')]);
      renderWithI18n(<ReportsPage />);
      await waitFor(() => expect(screen.getAllByText(/min/).length).toBe(2));
      fireEvent.change(screen.getByLabelText('Scoreboard'), { target: { value: 'o2' } });
      fireEvent.change(screen.getByLabelText('Event'), { target: { value: 'none' } });
      await waitFor(() => expect(lastList()?.noTournament).toBe(true));
      fireEvent.click(screen.getByRole('button', { name: 'Clear filters' }));
      await waitFor(() => expect(lastList()?.noTournament).toBeUndefined());
      expect(lastList()?.oid).toBe('o2');
    });
  });
});
