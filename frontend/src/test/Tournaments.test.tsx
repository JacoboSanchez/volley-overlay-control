import { describe, it, expect, vi, beforeEach } from 'vitest';
import { act, fireEvent, screen, waitFor, within } from '@testing-library/react';
import type { ReactElement } from 'react';
import { calendarDay, findCalendarDay, renderWithI18n } from './helpers';

vi.mock('../api/tournaments', () => ({
  TOURNAMENT_MATCH_CHUNK: 100,
  listTournaments: vi.fn(),
  getTournament: vi.fn(),
  createTournament: vi.fn(),
  updateTournament: vi.fn(),
  deleteTournament: vi.fn(),
  regenerateTournamentLink: vi.fn(),
  addTournamentMatches: vi.fn(),
  removeTournamentMatches: vi.fn(),
  setTournamentMatchPhase: vi.fn(),
}));

vi.mock('../api/reports', () => ({
  listReports: vi.fn(),
  listReportDays: vi.fn(),
  listReportFacets: vi.fn(),
}));
vi.mock('../utils/clipboard', () => ({ writeToClipboard: vi.fn() }));

import * as api from '../api/tournaments';
import { ApiError } from '../api/http';
import * as reportsApi from '../api/reports';
import type { OverlayPayload } from '../api/overlays';
import AddToTournamentDialog from '../components/AddToTournamentDialog';
import { ToastProvider } from '../components/Toast';
import AddMatchesDialog from '../components/tournaments/AddMatchesDialog';
import TournamentsPanel from '../pages/TournamentsPanel';
import TournamentView from '../pages/TournamentView';
import { writeToClipboard } from '../utils/clipboard';

const tournament = (over: Partial<api.Tournament> = {}): api.Tournament => ({
  id: 1,
  name: 'Winter Cup',
  share_token: 'tok',
  share_url: 'https://x/event/tok',
  match_count: 2,
  auto_add_oids: [],
  phases: [],
  created_at: 1,
  ...over,
});

const detail = (over: Partial<api.TournamentDetail> = {}): api.TournamentDetail => ({
  ...tournament(),
  matches: [
    {
      match_id: 'm1',
      oid: 'court1',
      ended_at: 2000,
      duration_s: 600,
      winning_team: 1,
      team_1_name: 'Wolves',
      team_2_name: 'Hawks',
      phase_id: null,
    },
    {
      match_id: 'm2',
      oid: 'court2',
      ended_at: 1000,
      duration_s: 1200,
      winning_team: 2,
      team_1_name: 'Herons',
      team_2_name: 'Owls',
      phase_id: 7,
    },
  ],
  ...over,
});

const ph = (
  id: number,
  name: string,
  over: Partial<api.TournamentPhase> = {},
): api.TournamentPhase => ({
  id,
  name,
  is_group: false,
  decides_winner: false,
  auto_add_target: false,
  ...over,
});

const overlays = [{ oid: 'court1', description: null }] as unknown as OverlayPayload[];

/** With a toast region, so the confirmations a mutation shows can be read. */
const renderWithToasts = (ui: ReactElement) => renderWithI18n(<ToastProvider>{ui}</ToastProvider>);

beforeEach(() => {
  vi.clearAllMocks();
});

describe('AddToTournamentDialog', () => {
  it('adds the selection to an existing tournament', async () => {
    vi.mocked(api.listTournaments).mockResolvedValue([tournament()]);
    vi.mocked(api.addTournamentMatches).mockResolvedValue(2);
    const onAdded = vi.fn();
    renderWithI18n(
      <AddToTournamentDialog
        open
        matchIds={['m1', 'm2']}
        oid="court1"
        onClose={() => {}}
        onAdded={onAdded}
      />,
    );
    // The first existing tournament is preselected.
    await waitFor(() => expect(screen.getByRole('radio', { name: /Winter Cup/ })).toBeChecked());
    fireEvent.click(screen.getByRole('button', { name: 'Add' }));
    await waitFor(() => expect(onAdded).toHaveBeenCalledWith('Winter Cup', 2));
    expect(api.addTournamentMatches).toHaveBeenCalledWith(1, ['m1', 'm2'], null);
  });

  it('creates a new tournament, optionally following the scoreboard', async () => {
    vi.mocked(api.listTournaments).mockResolvedValue([]);
    vi.mocked(api.createTournament).mockResolvedValue(detail({ name: 'Spring', match_count: 1 }));
    const onAdded = vi.fn();
    renderWithI18n(
      <AddToTournamentDialog
        open
        matchIds={['m1']}
        oid="court1"
        onClose={() => {}}
        onAdded={onAdded}
      />,
    );
    const submit = await screen.findByRole('button', { name: 'Create and add' });
    expect(submit).toHaveAttribute('aria-disabled', 'true'); // no name yet
    fireEvent.change(screen.getByTestId('tournament-name-input'), {
      target: { value: ' Spring ' },
    });
    fireEvent.click(screen.getByRole('checkbox'));
    fireEvent.click(submit);
    await waitFor(() => expect(onAdded).toHaveBeenCalledWith('Spring', 1));
    expect(api.createTournament).toHaveBeenCalledWith({
      name: 'Spring',
      match_ids: ['m1'],
      auto_add_oids: ['court1'],
    });
  });

  it('files the selection under a phase of the chosen tournament', async () => {
    vi.mocked(api.listTournaments).mockResolvedValue([
      tournament({ phases: [ph(7, 'Semi'), ph(8, 'Final')] }),
      tournament({ id: 2, name: 'Friendlies' }),
    ]);
    vi.mocked(api.addTournamentMatches).mockResolvedValue(1);
    renderWithI18n(
      <AddToTournamentDialog
        open
        matchIds={['m1']}
        oid="court1"
        onClose={() => {}}
        onAdded={() => {}}
      />,
    );
    fireEvent.change(await screen.findByTestId('add-tournament-phase'), {
      target: { value: '8' },
    });
    // A tournament without phases offers no phase, and forgets the other's.
    fireEvent.click(screen.getByRole('radio', { name: /Friendlies/ }));
    expect(screen.queryByTestId('add-tournament-phase')).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole('radio', { name: /Winter Cup/ }));
    expect(screen.getByTestId('add-tournament-phase')).toHaveValue('8');
    fireEvent.click(screen.getByRole('button', { name: 'Add' }));
    await waitFor(() => expect(api.addTournamentMatches).toHaveBeenCalledWith(1, ['m1'], 8));
  });

  it('shows an error and stays open when the add fails', async () => {
    vi.mocked(api.listTournaments).mockResolvedValue([tournament()]);
    vi.mocked(api.addTournamentMatches).mockRejectedValue(new Error('boom'));
    const onAdded = vi.fn();
    renderWithI18n(
      <AddToTournamentDialog
        open
        matchIds={['m1']}
        oid="court1"
        onClose={() => {}}
        onAdded={onAdded}
      />,
    );
    fireEvent.click(await screen.findByRole('button', { name: 'Add' }));
    expect(await screen.findByText('Could not add the matches.')).toBeInTheDocument();
    expect(onAdded).not.toHaveBeenCalled();
  });

  it('reports a failed list load as an error and retries it', async () => {
    vi.mocked(api.listTournaments).mockRejectedValueOnce(new Error('boom'));
    renderWithI18n(
      <AddToTournamentDialog
        open
        matchIds={['m1']}
        oid="court1"
        onClose={() => {}}
        onAdded={() => {}}
      />,
    );
    expect(await screen.findByText(/Could not load events/)).toBeInTheDocument();
    // Not presented as "you have no tournaments": nothing can be created yet.
    expect(screen.queryByTestId('tournament-name-input')).not.toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Create and add' })).toHaveAttribute(
      'aria-disabled',
      'true',
    );

    vi.mocked(api.listTournaments).mockResolvedValue([tournament()]);
    fireEvent.click(screen.getByRole('button', { name: 'Try again' }));
    expect(await screen.findByRole('radio', { name: /Winter Cup/ })).toBeChecked();
    expect(
      screen.getByRole('radiogroup', { name: /Add 1 match.* to an event/ }),
    ).toBeInTheDocument();
  });

  it('sends more than 100 matches in chunks, and a retry never creates a second tournament', async () => {
    const ids = Array.from({ length: 130 }, (_, i) => `m${i}`);
    vi.mocked(api.listTournaments).mockResolvedValue([]);
    vi.mocked(api.createTournament).mockResolvedValue(
      detail({ id: 9, name: 'Spring Open', match_count: 100 }),
    );
    vi.mocked(api.addTournamentMatches).mockRejectedValueOnce(new Error('boom'));
    const onAdded = vi.fn();
    const onPartial = vi.fn();
    renderWithI18n(
      <AddToTournamentDialog
        open
        matchIds={ids}
        oid=""
        onClose={() => {}}
        onAdded={onAdded}
        onPartial={onPartial}
      />,
    );
    fireEvent.change(await screen.findByTestId('tournament-name-input'), {
      target: { value: 'Spring Open' },
    });
    fireEvent.click(screen.getByRole('button', { name: 'Create and add' }));

    expect(
      await screen.findByText(/Spring Open was created, but some matches/),
    ).toBeInTheDocument();
    expect(api.createTournament).toHaveBeenCalledWith({
      name: 'Spring Open',
      match_ids: ids.slice(0, 100),
    });
    expect(api.addTournamentMatches).toHaveBeenCalledWith(9, ids.slice(100));
    expect(onPartial).toHaveBeenCalled();
    expect(onAdded).not.toHaveBeenCalled();
    // The created tournament is now the selected target…
    expect(screen.getByRole('radio', { name: /Spring Open/ })).toBeChecked();

    // …so retrying adds to it rather than creating a duplicate.
    vi.mocked(api.addTournamentMatches).mockResolvedValue(30);
    fireEvent.click(screen.getByRole('button', { name: 'Add' }));
    await waitFor(() => expect(onAdded).toHaveBeenCalledWith('Spring Open', 30));
    expect(api.createTournament).toHaveBeenCalledTimes(1);
    expect(api.addTournamentMatches).toHaveBeenLastCalledWith(9, ids, null);
  });
});

describe('TournamentsPanel', () => {
  it('lists tournaments with their share link, and shows the empty state', async () => {
    vi.mocked(api.listTournaments).mockResolvedValue([tournament({ phases: [ph(7, 'Final')] })]);
    const onOpen = vi.fn();
    const { unmount } = renderWithI18n(<TournamentsPanel overlays={overlays} onOpen={onOpen} />);
    expect(await screen.findByText('Winter Cup')).toBeInTheDocument();
    expect(screen.getByText('1 phase(s)')).toBeInTheDocument();
    expect(screen.getByDisplayValue('https://x/event/tok')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Open Winter Cup' }));
    expect(onOpen).toHaveBeenCalledWith(1);
    unmount();

    vi.mocked(api.listTournaments).mockResolvedValue([]);
    renderWithI18n(<TournamentsPanel overlays={overlays} onOpen={onOpen} />);
    expect(await screen.findByText(/No events yet/)).toBeInTheDocument();
  });

  it('asks only for a name and opens the new tournament', async () => {
    vi.mocked(api.listTournaments).mockResolvedValue([]);
    vi.mocked(api.createTournament).mockResolvedValue(detail({ id: 5, matches: [] }));
    const onOpen = vi.fn();
    renderWithI18n(<TournamentsPanel overlays={overlays} onOpen={onOpen} />);
    fireEvent.click(await screen.findByRole('button', { name: 'New event' }));
    const dialog = screen.getByRole('dialog', { name: 'New event' });
    const create = within(dialog).getByRole('button', { name: 'Create event' });
    expect(create).toHaveAttribute('aria-disabled', 'true'); // no name yet
    // Phases are set up afterwards: no format to choose here.
    expect(within(dialog).queryByRole('radio')).not.toBeInTheDocument();
    fireEvent.change(within(dialog).getByTestId('tournament-name-input'), {
      target: { value: ' Winter Cup ' },
    });
    fireEvent.click(create);
    await waitFor(() => expect(onOpen).toHaveBeenCalledWith(5));
    expect(api.createTournament).toHaveBeenCalledWith({ name: 'Winter Cup' });
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });

  it('follows the ticked scoreboards', async () => {
    vi.mocked(api.listTournaments).mockResolvedValue([]);
    vi.mocked(api.createTournament).mockResolvedValue(detail({ id: 6, matches: [] }));
    renderWithI18n(<TournamentsPanel overlays={overlays} onOpen={() => {}} />);
    fireEvent.click(await screen.findByRole('button', { name: 'New event' }));
    fireEvent.change(screen.getByTestId('tournament-name-input'), { target: { value: 'Cup' } });
    fireEvent.click(screen.getByRole('checkbox', { name: 'court1' }));
    fireEvent.click(screen.getByRole('button', { name: 'Create event' }));
    await waitFor(() =>
      expect(api.createTournament).toHaveBeenCalledWith({ name: 'Cup', auto_add_oids: ['court1'] }),
    );
  });

  it('says why a new tournament was rejected, and starts blank when reopened', async () => {
    vi.mocked(api.listTournaments).mockResolvedValue([]);
    vi.mocked(api.createTournament).mockRejectedValueOnce(
      new ApiError(409, 'Conflict', 'Event limit reached (50).'),
    );
    renderWithI18n(<TournamentsPanel overlays={overlays} onOpen={() => {}} />);
    fireEvent.click(await screen.findByRole('button', { name: 'New event' }));
    fireEvent.change(screen.getByTestId('tournament-name-input'), { target: { value: 'Cup' } });
    fireEvent.click(screen.getByRole('checkbox', { name: 'court1' }));
    fireEvent.click(screen.getByRole('button', { name: 'Create event' }));
    expect(await screen.findByText('Event limit reached (50).')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: 'Cancel' }));
    fireEvent.click(screen.getByRole('button', { name: 'New event' }));
    expect(screen.getByTestId('tournament-name-input')).toHaveValue('');
    expect(screen.getByRole('checkbox', { name: 'court1' })).not.toBeChecked();
    expect(screen.queryByText('Event limit reached (50).')).not.toBeInTheDocument();
  });

  it('offers Try again when the list cannot be loaded', async () => {
    vi.mocked(api.listTournaments).mockRejectedValueOnce(new Error('offline'));
    renderWithI18n(<TournamentsPanel overlays={overlays} onOpen={() => {}} />);
    expect(await screen.findByText('Could not load events.')).toBeInTheDocument();
    vi.mocked(api.listTournaments).mockResolvedValue([tournament()]);
    fireEvent.click(screen.getByRole('button', { name: 'Try again' }));
    expect(await screen.findByText('Winter Cup')).toBeInTheDocument();
    expect(screen.queryByText('Could not load events.')).not.toBeInTheDocument();
  });

  it('keeps the dialog and what was typed when the save fails', async () => {
    vi.mocked(api.listTournaments).mockResolvedValue([]);
    vi.mocked(api.createTournament).mockRejectedValueOnce(new Error('boom'));
    renderWithI18n(<TournamentsPanel overlays={overlays} onOpen={() => {}} />);
    fireEvent.click(await screen.findByRole('button', { name: 'New event' }));
    fireEvent.change(screen.getByTestId('tournament-name-input'), { target: { value: 'Liga' } });
    fireEvent.click(screen.getByRole('button', { name: 'Create event' }));
    expect(await screen.findByText('Could not save the event.')).toBeInTheDocument();
    expect(screen.getByTestId('tournament-name-input')).toHaveValue('Liga');
  });
});

describe('TournamentView', () => {
  const cup = () =>
    detail({
      phases: [ph(7, 'Groups', { is_group: true }), ph(8, 'Final', { decides_winner: true })],
    });

  async function openView(d: api.TournamentDetail) {
    vi.mocked(api.getTournament).mockResolvedValue(d);
    vi.mocked(reportsApi.listReports).mockResolvedValue({
      count: 0,
      matches: [],
      limit: 20,
      offset: 0,
      sort: 'ended',
      direction: 'desc',
    });
    vi.mocked(reportsApi.listReportDays).mockResolvedValue({ days: [] });
    vi.mocked(reportsApi.listReportFacets).mockResolvedValue({ modes: [], teams: [] });
    const onExit = vi.fn();
    renderWithToasts(<TournamentView id={1} overlays={overlays} onExit={onExit} />);
    const heading = await screen.findByRole('heading', { name: d.name });
    // The view focuses its heading in an effect, which can run just after the
    // heading shows: wait, or it takes the focus from what a test does next.
    await waitFor(() => expect(heading).toHaveFocus());
    return onExit;
  }

  const openTab = (name: RegExp | string) => fireEvent.click(screen.getByRole('tab', { name }));

  it('shows the title, a summary line and the breadcrumb back', async () => {
    const onExit = await openView(detail({ auto_add_oids: ['court1'] }));
    expect(screen.getByRole('heading', { name: 'Winter Cup' })).toHaveFocus();
    expect(
      screen.getByText(/2 match\(es\) · 2 scoreboard\(s\) · .* · adds automatically from court1/),
    ).toBeInTheDocument();
    expect(screen.getByRole('tab', { name: 'Matches (2)' })).toHaveAttribute(
      'aria-selected',
      'true',
    );
    expect(screen.getByRole('tab', { name: 'Phases (0)' })).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Open shared page' })).toHaveAttribute(
      'href',
      'https://x/event/tok',
    );

    fireEvent.click(screen.getByRole('button', { name: 'Copy share link' }));
    expect(await screen.findByText('Share link copied')).toBeInTheDocument();
    expect(writeToClipboard).toHaveBeenCalledWith('https://x/event/tok');

    const crumbs = screen.getByRole('navigation', { name: 'Breadcrumb' });
    fireEvent.click(within(crumbs).getByRole('button', { name: 'Events' }));
    expect(onExit).toHaveBeenLastCalledWith('tournaments');
    fireEvent.click(within(crumbs).getByRole('button', { name: 'Reports' }));
    expect(onExit).toHaveBeenLastCalledWith('reports');
  });

  it('guides an empty tournament to its first matches', async () => {
    await openView(
      detail({
        matches: [],
        match_count: 0,
        auto_add_oids: ['court1'],
        phases: [ph(7, 'Groups', { auto_add_target: true }), ph(8, 'Final')],
      }),
    );
    expect(screen.getByRole('heading', { name: 'No matches yet' })).toBeInTheDocument();
    expect(
      screen.getByText(/every match that finishes on court1 is added too, filed under Groups/),
    ).toBeInTheDocument();
    expect(screen.getByText(/Ready: Groups, Final\./)).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Add matches' }));
    expect(
      await screen.findByRole('dialog', { name: 'Add matches to Winter Cup' }),
    ).toBeInTheDocument();
  });

  it('groups the matches by phase, latest phase first, unfiled ones on top', async () => {
    await openView(cup());
    expect(screen.getAllByRole('heading', { level: 3 }).map((h) => h.textContent)).toEqual([
      'No phase yet',
      'Final',
      'Groups',
    ]);
    expect(screen.getByText('Needs a phase')).toBeInTheDocument();
    expect(screen.getByText('Decides the winner')).toBeInTheDocument();
    expect(screen.getByText('Standings')).toBeInTheDocument();
    // m1 has no phase, m2 is in Groups, and Final is still empty.
    expect(
      within(screen.getByRole('table', { name: 'No phase yet' })).getByText('Wolves'),
    ).toBeInTheDocument();
    expect(
      within(screen.getByRole('table', { name: 'Groups' })).getByText('Herons'),
    ).toBeInTheDocument();
    expect(screen.queryByRole('table', { name: 'Final' })).not.toBeInTheDocument();
  });

  it('lists a tournament without phases as one plain table', async () => {
    await openView(detail({ matches: detail().matches.map((m) => ({ ...m, phase_id: null })) }));
    expect(screen.queryByRole('heading', { level: 3 })).not.toBeInTheDocument();
    expect(screen.getAllByRole('checkbox', { name: /^Select match/ })).toHaveLength(2);
    fireEvent.click(screen.getByRole('checkbox', { name: 'Select all' }));
    const bar = screen.getByRole('region', { name: 'Actions for the selected matches' });
    expect(within(bar).getByText('2 selected')).toBeInTheDocument();
    // Nothing to move to.
    expect(within(bar).queryByRole('button', { name: 'Move' })).not.toBeInTheDocument();
  });

  it('moves the selected matches to a phase', async () => {
    await openView(cup());
    vi.mocked(api.setTournamentMatchPhase).mockResolvedValue(1);
    fireEvent.click(screen.getByRole('checkbox', { name: 'Select all in No phase yet' }));
    fireEvent.change(screen.getByTestId('tournament-move-target'), { target: { value: '8' } });
    vi.mocked(api.getTournament).mockResolvedValue(
      detail({
        ...cup(),
        matches: cup().matches.map((m) => (m.match_id === 'm1' ? { ...m, phase_id: 8 } : m)),
      }),
    );
    fireEvent.click(screen.getByRole('button', { name: 'Move' }));
    await waitFor(() => expect(api.setTournamentMatchPhase).toHaveBeenCalledWith(1, ['m1'], 8));
    expect(await screen.findByText('1 match(es) moved to Final')).toBeInTheDocument();
    expect(await screen.findByRole('table', { name: 'Final' })).toBeInTheDocument();
    // The selection is spent, and focus stays in the tab.
    expect(screen.queryByRole('region', { name: /selected matches/ })).not.toBeInTheDocument();
    expect(screen.getAllByRole('button', { name: 'Add matches' })[0]).toHaveFocus();
  });

  it('removes the selected matches after confirming', async () => {
    await openView(cup());
    const confirm = vi.spyOn(window, 'confirm').mockReturnValue(false);
    fireEvent.click(
      within(screen.getByRole('table', { name: 'Groups' })).getByRole('checkbox', {
        name: /^Select match/,
      }),
    );
    fireEvent.click(screen.getByRole('button', { name: 'Remove from event' }));
    await waitFor(() => expect(confirm).toHaveBeenCalled());
    expect(api.removeTournamentMatches).not.toHaveBeenCalled();

    confirm.mockReturnValue(true);
    vi.mocked(api.removeTournamentMatches).mockResolvedValue(1);
    vi.mocked(api.getTournament).mockResolvedValue(
      detail({ ...cup(), matches: cup().matches.slice(0, 1) }),
    );
    fireEvent.click(screen.getByRole('button', { name: 'Remove from event' }));
    await waitFor(() => expect(api.removeTournamentMatches).toHaveBeenCalledWith(1, ['m2']));
    expect(await screen.findByText('1 match(es) removed from the event')).toBeInTheDocument();
    await waitFor(() =>
      expect(screen.queryByRole('table', { name: 'Groups' })).not.toBeInTheDocument(),
    );
    confirm.mockRestore();
  });

  it('re-reads the tournament when a bulk change fails part-way', async () => {
    await openView(cup());
    vi.mocked(api.setTournamentMatchPhase).mockRejectedValue(new Error('boom'));
    fireEvent.click(screen.getByRole('checkbox', { name: 'Select all in Groups' }));
    vi.mocked(api.getTournament).mockClear();
    fireEvent.click(screen.getByRole('button', { name: 'Move' }));
    expect(await screen.findByText('Could not save the event.')).toBeInTheDocument();
    expect(api.getTournament).toHaveBeenCalledTimes(1);
    // What was selected is still selected, to try again.
    expect(screen.getByText('1 selected')).toBeInTheDocument();
  });

  it('has one way into adding matches, with the phase chosen in the picker', async () => {
    await openView(cup());
    expect(screen.getAllByRole('button', { name: /Add matches/ })).toHaveLength(1);
    fireEvent.click(screen.getByRole('button', { name: 'Add matches' }));
    const dialog = await screen.findByRole('dialog', { name: 'Add matches to Winter Cup' });
    expect(within(dialog).getByTestId('picker-phase')).toHaveValue('');
    fireEvent.click(within(dialog).getByRole('button', { name: 'Cancel' }));
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });

  it('adds, types and reorders phases', async () => {
    await openView(cup());
    openTab(/Phases/);
    vi.mocked(api.updateTournament).mockResolvedValue(tournament());

    fireEvent.change(screen.getByTestId('tournament-phase-input'), {
      target: { value: ' Third place ' },
    });
    fireEvent.click(screen.getByRole('button', { name: 'Add phase' }));
    await waitFor(() =>
      expect(api.updateTournament).toHaveBeenLastCalledWith(1, {
        phases: [...cup().phases, { name: 'Third place' }],
      }),
    );
    await waitFor(() => expect(screen.getByTestId('tournament-phase-input')).toHaveValue(''));

    fireEvent.change(screen.getByRole('combobox', { name: 'Type of Final' }), {
      target: { value: 'group' },
    });
    await waitFor(() =>
      expect(api.updateTournament).toHaveBeenLastCalledWith(1, {
        phases: [
          ph(7, 'Groups', { is_group: true }),
          ph(8, 'Final', { is_group: true, decides_winner: true }),
        ],
      }),
    );

    const up = screen.getByRole('button', { name: 'Move Final up' });
    await waitFor(() => expect(up).toHaveAttribute('aria-disabled', 'false'));
    fireEvent.click(up);
    await waitFor(() =>
      expect(api.updateTournament).toHaveBeenLastCalledWith(1, {
        phases: [cup().phases[1], cup().phases[0]],
      }),
    );
    // The ends cannot move further.
    expect(screen.getByRole('button', { name: 'Move Groups up' })).toHaveAttribute(
      'aria-disabled',
      'true',
    );
    expect(screen.getByRole('button', { name: 'Move Final down' })).toHaveAttribute(
      'aria-disabled',
      'true',
    );
  });

  it('renames a phase; a blank or rejected rename snaps back', async () => {
    await openView(cup());
    openTab(/Phases/);
    const name = () => screen.getAllByRole('textbox', { name: 'Phase name' })[1]!;
    fireEvent.change(name(), { target: { value: '   ' } });
    fireEvent.blur(name());
    expect(name()).toHaveValue('Final');
    expect(api.updateTournament).not.toHaveBeenCalled();

    vi.mocked(api.updateTournament).mockRejectedValueOnce(new Error('dup'));
    fireEvent.change(name(), { target: { value: 'Groups' } });
    fireEvent.blur(name());
    await waitFor(() => expect(name()).toHaveValue('Final'));

    vi.mocked(api.updateTournament).mockResolvedValue(tournament());
    fireEvent.change(name(), { target: { value: 'Grand final' } });
    fireEvent.keyDown(name(), { key: 'Enter' });
    fireEvent.blur(name());
    await waitFor(() =>
      expect(api.updateTournament).toHaveBeenLastCalledWith(1, {
        phases: [cup().phases[0], { ...cup().phases[1], name: 'Grand final' }],
      }),
    );
  });

  it('offers common phase sets while the tournament has no phases', async () => {
    await openView(detail());
    openTab(/Phases/);
    vi.mocked(api.updateTournament).mockResolvedValue(tournament());
    const presets = screen.getByRole('group', { name: 'Or start from a common set' });
    expect(
      within(presets).getByRole('button', { name: 'Semi-finals · Final' }),
    ).toBeInTheDocument();
    expect(
      within(presets).getByRole('button', { name: 'Regular season (standings)' }),
    ).toBeInTheDocument();
    fireEvent.click(
      within(presets).getByRole('button', {
        name: 'Group stage (standings) · Semi-finals · Final',
      }),
    );
    await waitFor(() =>
      expect(api.updateTournament).toHaveBeenCalledWith(1, {
        phases: [
          { name: 'Group stage', is_group: true, auto_add_target: true },
          { name: 'Semi-finals', auto_add_target: false },
          { name: 'Final', decides_winner: true, auto_add_target: false },
        ],
      }),
    );
  });

  it('hides the phase sets once there are phases', async () => {
    await openView(cup());
    openTab(/Phases/);
    expect(screen.queryByRole('group', { name: 'Or start from a common set' })).toBeNull();
  });

  it('shows the reason the server gave for a rejected change', async () => {
    await openView(cup());
    openTab(/Phases/);
    vi.mocked(api.updateTournament).mockRejectedValueOnce(
      new ApiError(400, 'Bad Request', 'Phase names must be different.'),
    );
    fireEvent.change(screen.getByTestId('tournament-phase-input'), { target: { value: 'final' } });
    fireEvent.click(screen.getByRole('button', { name: 'Add phase' }));
    expect(await screen.findByText('Phase names must be different.')).toBeInTheDocument();
    expect(screen.queryByText('Could not save the event.')).not.toBeInTheDocument();
  });

  it('keeps the typed phase name when adding it is rejected', async () => {
    await openView(cup());
    openTab(/Phases/);
    vi.mocked(api.updateTournament).mockRejectedValueOnce(new Error('dup'));
    fireEvent.change(screen.getByTestId('tournament-phase-input'), { target: { value: 'final' } });
    fireEvent.click(screen.getByRole('button', { name: 'Add phase' }));
    expect(await screen.findByText('Could not save the event.')).toBeInTheDocument();
    expect(screen.getByTestId('tournament-phase-input')).toHaveValue('final');
  });

  it('asks before removing a phase that holds matches, and keeps focus nearby', async () => {
    await openView(cup());
    openTab(/Phases/);
    vi.mocked(api.updateTournament).mockResolvedValue(tournament());
    const confirm = vi.spyOn(window, 'confirm').mockReturnValue(false);

    fireEvent.click(screen.getByRole('button', { name: 'Remove Groups' }));
    await waitFor(() => expect(confirm).toHaveBeenCalledTimes(1));
    expect(api.updateTournament).not.toHaveBeenCalled();

    // An empty phase goes without a question.
    vi.mocked(api.getTournament).mockResolvedValue(detail({ phases: [cup().phases[0]!] }));
    fireEvent.click(screen.getByRole('button', { name: 'Remove Final' }));
    await waitFor(() =>
      expect(api.updateTournament).toHaveBeenLastCalledWith(1, { phases: [cup().phases[0]] }),
    );
    expect(confirm).toHaveBeenCalledTimes(1);
    await waitFor(() => expect(screen.getByTestId('tournament-phase-input')).toHaveFocus());
    confirm.mockRestore();
  });

  it('chooses who wins with one control, and outlines the shared page', async () => {
    await openView(cup());
    openTab(/Phases/);
    vi.mocked(api.updateTournament).mockResolvedValue(tournament());
    const winner = screen.getByTestId('tournament-winner');
    expect(winner).toHaveValue('8');
    expect(
      within(winner)
        .getAllByRole('option')
        .map((o) => o.textContent),
    ).toEqual(['Nobody — do not show a winner', 'The leader of Groups', 'The winner of Final']);
    expect(
      screen.getByText(/names the winner of the latest Final match as Champion/),
    ).toBeInTheDocument();
    // Top to bottom: the winner card, then the phases last-first.
    expect(
      within(screen.getByRole('heading', { name: 'On the shared page' }).parentElement!)
        .getAllByRole('listitem')
        .map((li) => li.textContent),
    ).toEqual([
      'ChampionAppears once Final has a match.',
      'FinalMatches',
      'GroupsStandings, then matches',
    ]);

    // Choosing another phase moves the single flag in one save.
    fireEvent.change(winner, { target: { value: '7' } });
    await waitFor(() =>
      expect(api.updateTournament).toHaveBeenLastCalledWith(1, {
        phases: [ph(7, 'Groups', { is_group: true, decides_winner: true }), ph(8, 'Final')],
      }),
    );
    await waitFor(() => expect(winner).toHaveAttribute('aria-disabled', 'false'));
    fireEvent.change(winner, { target: { value: '' } });
    await waitFor(() =>
      expect(api.updateTournament).toHaveBeenLastCalledWith(1, {
        phases: [ph(7, 'Groups', { is_group: true }), ph(8, 'Final')],
      }),
    );
  });

  it('names a deciding group stage the Leader', async () => {
    await openView(detail({ phases: [ph(7, 'Season', { is_group: true, decides_winner: true })] }));
    openTab(/Phases/);
    expect(screen.getByText(/on top of the Season standings as Leader/)).toBeInTheDocument();
    expect(screen.getByText('Leader')).toBeInTheDocument();
  });

  it('sets the scoreboards to follow and the phase their matches arrive in', async () => {
    await openView(cup());
    openTab('Sharing and settings');
    vi.mocked(api.updateTournament).mockResolvedValue(tournament());
    vi.mocked(api.getTournament).mockResolvedValue(detail({ ...cup(), auto_add_oids: ['court1'] }));
    fireEvent.click(screen.getByRole('checkbox', { name: 'court1' }));
    await waitFor(() =>
      expect(api.updateTournament).toHaveBeenLastCalledWith(1, { auto_add_oids: ['court1'] }),
    );
    await waitFor(() => expect(screen.getByRole('checkbox', { name: 'court1' })).toBeChecked());

    const target = screen.getByTestId('tournament-auto-phase');
    expect(target).toHaveValue('');
    await waitFor(() => expect(target).toHaveAttribute('aria-disabled', 'false'));
    fireEvent.change(target, { target: { value: '8' } });
    await waitFor(() =>
      expect(api.updateTournament).toHaveBeenLastCalledWith(1, {
        phases: [
          { ...cup().phases[0], auto_add_target: false },
          { ...cup().phases[1], auto_add_target: true },
        ],
      }),
    );
    await waitFor(() => expect(target).toHaveAttribute('aria-disabled', 'false'));
    fireEvent.change(target, { target: { value: '' } });
    await waitFor(() =>
      expect(api.updateTournament).toHaveBeenLastCalledWith(1, {
        phases: cup().phases.map((p) => ({ ...p, auto_add_target: false })),
      }),
    );
  });

  it('offers no arrival phase to a tournament without phases', async () => {
    await openView(detail());
    openTab('Sharing and settings');
    expect(screen.queryByTestId('tournament-auto-phase')).not.toBeInTheDocument();
  });

  it('renames, regenerates the link and deletes', async () => {
    const onExit = await openView(detail());
    openTab('Sharing and settings');
    const save = screen.getByRole('button', { name: 'Save name' });
    expect(save).toHaveAttribute('aria-disabled', 'true'); // unchanged
    vi.mocked(api.updateTournament).mockResolvedValue(tournament({ name: 'Summer Cup' }));
    vi.mocked(api.getTournament).mockResolvedValue(detail({ name: 'Summer Cup' }));
    fireEvent.change(screen.getByRole('textbox', { name: 'Event name' }), {
      target: { value: ' Summer Cup ' },
    });
    fireEvent.click(save);
    expect(await screen.findByRole('heading', { name: 'Summer Cup' })).toBeInTheDocument();
    expect(api.updateTournament).toHaveBeenCalledWith(1, { name: 'Summer Cup' });

    const confirm = vi.spyOn(window, 'confirm').mockReturnValue(true);
    vi.mocked(api.regenerateTournamentLink).mockResolvedValue(tournament());
    vi.mocked(api.getTournament).mockResolvedValue(
      detail({ name: 'Summer Cup', share_url: 'https://x/event/new' }),
    );
    fireEvent.click(screen.getByRole('button', { name: 'Regenerate link' }));
    expect(await screen.findByDisplayValue('https://x/event/new')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Open shared page' })).toHaveAttribute(
      'href',
      'https://x/event/new',
    );

    vi.mocked(api.deleteTournament).mockResolvedValue(undefined);
    fireEvent.click(screen.getByRole('button', { name: 'Delete event' }));
    await waitFor(() => expect(api.deleteTournament).toHaveBeenCalledWith(1));
    await waitFor(() => expect(onExit).toHaveBeenCalledWith('tournaments'));
    confirm.mockRestore();
  });

  it('recovers from a failed load with Try again', async () => {
    vi.mocked(api.getTournament).mockRejectedValueOnce(new Error('boom'));
    const onExit = vi.fn();
    renderWithI18n(<TournamentView id={1} overlays={overlays} onExit={onExit} />);
    expect(await screen.findByText(/Could not load events/)).toBeInTheDocument();
    // The way back is there even with nothing loaded.
    fireEvent.click(screen.getByRole('button', { name: 'Events' }));
    expect(onExit).toHaveBeenCalledWith('tournaments');

    vi.mocked(api.getTournament).mockResolvedValue(detail());
    fireEvent.click(screen.getByRole('button', { name: 'Try again' }));
    expect(await screen.findByRole('heading', { name: 'Winter Cup' })).toBeInTheDocument();
    expect(screen.queryByText(/Could not load events/)).not.toBeInTheDocument();
  });

  it('keeps keyboard focus on a control while its save is in flight', async () => {
    await openView(cup());
    openTab('Sharing and settings');
    let finish: (v: api.Tournament) => void = () => {};
    vi.mocked(api.updateTournament).mockReturnValue(
      new Promise<api.Tournament>((resolve) => {
        finish = resolve;
      }),
    );
    const follow = screen.getByRole('checkbox', { name: 'court1' });
    follow.focus();
    fireEvent.click(follow);
    // aria-disabled, not disabled: a disabled control would drop the focus.
    await waitFor(() => expect(follow).toHaveAttribute('aria-disabled', 'true'));
    expect(follow).not.toBeDisabled();
    expect(follow).toHaveFocus();
    // A second action during the save is ignored.
    fireEvent.change(screen.getByTestId('tournament-auto-phase'), { target: { value: '8' } });
    expect(api.updateTournament).toHaveBeenCalledTimes(1);
    finish(tournament());
    await waitFor(() => expect(follow).toHaveAttribute('aria-disabled', 'false'));
  });

  it('never saves the phase list from a view it could not refresh', async () => {
    await openView(cup());
    openTab(/Phases/);
    // The add goes through, but the re-read after it fails.
    const withThird = [...cup().phases, ph(9, 'Third place')];
    vi.mocked(api.updateTournament).mockResolvedValue(tournament({ phases: withThird }));
    vi.mocked(api.getTournament).mockRejectedValue(new Error('offline'));
    fireEvent.change(screen.getByTestId('tournament-phase-input'), {
      target: { value: 'Third place' },
    });
    fireEvent.click(screen.getByRole('button', { name: 'Add phase' }));
    expect(await screen.findByText('Could not load events.')).toBeInTheDocument();
    // The server's answer is on screen all the same.
    expect(screen.getByRole('combobox', { name: 'Type of Third place' })).toBeInTheDocument();

    // Still stale: a change is refused (and the re-read tried again) …
    vi.mocked(api.updateTournament).mockClear();
    fireEvent.change(screen.getByRole('combobox', { name: 'Type of Final' }), {
      target: { value: 'group' },
    });
    expect(
      await screen.findByText('This event could not be refreshed. Try again before changing it.'),
    ).toBeInTheDocument();
    expect(api.updateTournament).not.toHaveBeenCalled();

    // … until one succeeds; the list sent then holds every phase.
    vi.mocked(api.getTournament).mockResolvedValue(detail({ ...cup(), phases: withThird }));
    fireEvent.click(screen.getByRole('button', { name: 'Try again' }));
    await waitFor(() =>
      expect(screen.queryByText('Could not load events.')).not.toBeInTheDocument(),
    );
    fireEvent.change(screen.getByRole('combobox', { name: 'Type of Final' }), {
      target: { value: 'group' },
    });
    await waitFor(() =>
      expect(api.updateTournament).toHaveBeenLastCalledWith(1, {
        phases: withThird.map((p) => (p.id === 8 ? { ...p, is_group: true } : p)),
      }),
    );
  });

  it('moves focus to "Add matches" when the last matches are removed', async () => {
    await openView(detail({ matches: detail().matches.map((m) => ({ ...m, phase_id: null })) }));
    const confirm = vi.spyOn(window, 'confirm').mockReturnValue(true);
    vi.mocked(api.removeTournamentMatches).mockResolvedValue(2);
    vi.mocked(api.getTournament).mockResolvedValue(detail({ matches: [], match_count: 0 }));
    fireEvent.click(screen.getByRole('checkbox', { name: 'Select all' }));
    fireEvent.click(screen.getByRole('button', { name: 'Remove from event' }));
    expect(await screen.findByRole('heading', { name: 'No matches yet' })).toBeInTheDocument();
    await waitFor(() => expect(screen.getByRole('button', { name: 'Add matches' })).toHaveFocus());
    confirm.mockRestore();
  });

  it('keeps focus in the phases card after a common set is applied', async () => {
    await openView(detail());
    openTab(/Phases/);
    vi.mocked(api.updateTournament).mockResolvedValue(tournament({ phases: cup().phases }));
    vi.mocked(api.getTournament).mockResolvedValue(cup());
    const group = screen.getByRole('group', { name: 'Or start from a common set' });
    const preset = within(group).getAllByRole('button')[0]!;
    preset.focus();
    fireEvent.click(preset);
    await waitFor(() => expect(screen.queryByRole('group')).not.toBeInTheDocument());
    await waitFor(() => expect(screen.getByTestId('tournament-phase-input')).toHaveFocus());
  });

  it('says once that a phase has no matches', async () => {
    await openView(cup());
    expect(screen.getAllByText('No matches yet.')).toHaveLength(1);
    expect(screen.getByText('0 match(es)')).toBeInTheDocument();
  });
});

describe('AddMatchesDialog', () => {
  const row = (id: string, over: Partial<reportsApi.MatchSummary> = {}) =>
    ({
      match_id: id,
      oid: 'court1',
      ended_at: 2000,
      duration_s: 600,
      winning_team: 1,
      team_1_name: `${id} home`,
      team_2_name: `${id} away`,
      tournaments: [],
      ...over,
    }) as reportsApi.MatchSummary;
  const page = (matches: reportsApi.MatchSummary[], count = matches.length) => ({
    count,
    matches,
    limit: 20,
    offset: 0,
    sort: 'ended' as const,
    direction: 'desc' as const,
  });
  const cup = detail({ phases: [ph(7, 'Groups'), ph(8, 'Final')] });

  function openPicker(props: Partial<Parameters<typeof AddMatchesDialog>[0]> = {}) {
    const onAdded = vi.fn();
    const onClose = vi.fn();
    renderWithI18n(
      <AddMatchesDialog
        open
        tournament={cup}
        overlays={overlays}
        onClose={onClose}
        onAdded={onAdded}
        {...props}
      />,
    );
    return { onAdded, onClose };
  }

  beforeEach(() => {
    vi.mocked(reportsApi.listReports).mockResolvedValue(page([row('a'), row('b')]));
    vi.mocked(reportsApi.listReportDays).mockResolvedValue({ days: ['2026-12-13'] });
    vi.mocked(reportsApi.listReportFacets).mockResolvedValue({ modes: [], teams: [] });
  });

  const calendar = () => screen.getByRole('button', { name: /^Days:/ });
  /** Wait for the list to be asked for *partial*, among whatever else. */
  const expectLastList = (partial: Partial<reportsApi.ReportListParams>) =>
    waitFor(() =>
      expect(reportsApi.listReports).toHaveBeenLastCalledWith(expect.objectContaining(partial)),
    );

  it('lists matches from every scoreboard, leaving out the ones already in', async () => {
    openPicker();
    expect(await screen.findByText('a home')).toBeInTheDocument();
    expect(reportsApi.listReports).toHaveBeenLastCalledWith({
      days: [],
      limit: 20,
      offset: 0,
      notInTournament: 1,
    });
    expect(reportsApi.listReportDays).toHaveBeenLastCalledWith({ notInTournament: 1 });
    expect(screen.getByRole('button', { name: 'Add 0 match(es)' })).toHaveAttribute(
      'aria-disabled',
      'true',
    );
  });

  it('narrows by scoreboard and day', async () => {
    openPicker();
    await screen.findByText('a home');
    fireEvent.change(screen.getByTestId('picker-scoreboard'), { target: { value: 'court1' } });
    await expectLastList({ oid: 'court1', days: [] });
    expect(reportsApi.listReportFacets).toHaveBeenLastCalledWith('court1');
    await waitFor(() =>
      expect(reportsApi.listReportDays).toHaveBeenLastCalledWith({
        oid: 'court1',
        notInTournament: 1,
      }),
    );
    // The day filter is a calendar that marks the days with matches.
    fireEvent.click(calendar());
    const thirteenth = await findCalendarDay(13);
    await waitFor(() => expect(thirteenth).toHaveClass('has-match'));
    expect(calendarDay(14)).not.toHaveClass('has-match');
    fireEvent.click(thirteenth);
    await expectLastList({ oid: 'court1', days: ['2026-12-13'], offset: 0 });
    // A second day makes it the range between them; Ctrl-click adds one more.
    fireEvent.click(calendarDay(15));
    fireEvent.click(calendarDay(20), { ctrlKey: true });
    await expectLastList({ days: ['2026-12-13', '2026-12-14', '2026-12-15', '2026-12-20'] });
    // Each run of days is a chip that can be taken away on its own.
    fireEvent.click(screen.getByRole('button', { name: /^Remove filter: .*13.*15/ }));
    await expectLastList({ days: ['2026-12-20'] });
  });

  it('narrows by team and by type, the type only among the types there are', async () => {
    vi.mocked(reportsApi.listReportFacets).mockResolvedValue({
      modes: ['indoor', 'beach'],
      teams: ['Harbor Herons'],
    });
    openPicker();
    await screen.findByText('a home');
    const type = await screen.findByTestId('picker-mode');
    expect([...type.querySelectorAll('option')].map((o) => o.value)).toEqual([
      '',
      'indoor',
      'beach',
    ]);
    fireEvent.click(screen.getAllByRole('checkbox', { name: /^Select match/ })[0]!);
    fireEvent.change(type, { target: { value: 'beach' } });
    await expectLastList({ mode: 'beach', notInTournament: 1 });
    await waitFor(() =>
      expect(reportsApi.listReportDays).toHaveBeenLastCalledWith({
        mode: 'beach',
        notInTournament: 1,
      }),
    );
    // A filter change starts the selection afresh.
    expect(screen.getByRole('button', { name: 'Add 0 match(es)' })).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText('Team'), { target: { value: 'Harbor' } });
    await expectLastList({ mode: 'beach', team: 'Harbor' });
    expect(screen.getByRole('button', { name: 'Remove filter: Team: Harbor' })).toBeInTheDocument();
  });

  it('keeps the type across a scoreboard switch until that scoreboard is known to lack it', async () => {
    let answer: ((facets: reportsApi.ReportFacets) => void) | undefined;
    vi.mocked(reportsApi.listReportFacets).mockImplementation((oid) =>
      oid
        ? new Promise((resolve) => {
            answer = resolve;
          })
        : Promise.resolve({ modes: ['indoor', 'beach'], teams: [] }),
    );
    vi.mocked(reportsApi.listReports).mockImplementation(async (params = {}) =>
      page(params.offset ? [row('c')] : [row('a'), row('b')], 21),
    );
    openPicker();
    await screen.findByText('a home');
    fireEvent.change(await screen.findByTestId('picker-mode'), { target: { value: 'beach' } });
    await expectLastList({ mode: 'beach' });

    fireEvent.change(screen.getByTestId('picker-scoreboard'), { target: { value: 'court1' } });
    await expectLastList({ oid: 'court1', mode: 'beach' });
    await waitFor(() => expect(answer).toBeDefined());
    // Under the type that is still on screen as a chip: a second page, and a
    // match ticked on it.
    expect(screen.getByRole('button', { name: 'Remove filter: Type: Beach' })).toBeInTheDocument();
    fireEvent.click(await screen.findByRole('button', { name: 'Next' }));
    fireEvent.click(await screen.findByRole('checkbox', { name: /^Select match: c home/ }));
    expect(screen.getByRole('button', { name: 'Add 1 match(es)' })).toBeInTheDocument();

    // The scoreboard turns out to have no beach match: the filter goes, and
    // with it the page and the selection made under it.
    await act(async () => {
      answer?.({ modes: ['indoor'], teams: [] });
    });
    await waitFor(() =>
      expect(vi.mocked(reportsApi.listReports).mock.calls.at(-1)?.[0]).not.toHaveProperty('mode'),
    );
    await expectLastList({ oid: 'court1', offset: 0 });
    expect(reportsApi.listReportDays).toHaveBeenLastCalledWith({
      oid: 'court1',
      notInTournament: 1,
    });
    expect(screen.queryByRole('button', { name: /^Remove filter:/ })).not.toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Add 0 match(es)' })).toBeInTheDocument();
  });

  it('names the scoreboard of each match as the dropdown does', async () => {
    openPicker({
      overlays: [{ ...overlays[0]!, oid: 'court1', description: 'Centre court' }],
    });
    await screen.findByText('a home');
    expect(screen.getAllByText('court1 — Centre court', { selector: '.acc-pill' })).toHaveLength(2);
  });

  it('adds the picked matches, filed under the chosen phase', async () => {
    vi.mocked(api.addTournamentMatches).mockResolvedValue(2);
    const { onAdded } = openPicker();
    await screen.findByText('a home');
    expect(screen.getByTestId('picker-phase')).toHaveValue('');
    fireEvent.click(screen.getByRole('checkbox', { name: 'Select all on this page' }));
    fireEvent.change(screen.getByTestId('picker-phase'), { target: { value: '8' } });
    fireEvent.click(screen.getByRole('button', { name: 'Add 2 match(es)' }));
    await waitFor(() => expect(onAdded).toHaveBeenCalledWith(2));
    expect(api.addTournamentMatches).toHaveBeenCalledWith(1, ['a', 'b'], 8);
  });

  it('keeps the selection across pages', async () => {
    vi.mocked(reportsApi.listReports).mockImplementation(async (params = {}) =>
      page(params.offset ? [row('c')] : [row('a'), row('b')], 21),
    );
    vi.mocked(api.addTournamentMatches).mockResolvedValue(2);
    openPicker();
    await screen.findByText('a home');
    fireEvent.click(screen.getAllByRole('checkbox', { name: /^Select match/ })[0]!);
    expect(screen.getByText('Page 1 of 2')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Next' }));
    await screen.findByText('c home');
    fireEvent.click(screen.getByRole('checkbox', { name: /^Select match/ }));
    fireEvent.click(screen.getByRole('button', { name: 'Add 2 match(es)' }));
    await waitFor(() => expect(api.addTournamentMatches).toHaveBeenCalledWith(1, ['a', 'c'], null));
  });

  it('can show the matches already in, without letting them be picked again', async () => {
    openPicker();
    await screen.findByText('a home');
    vi.mocked(reportsApi.listReports).mockResolvedValue(
      page([row('a', { tournaments: [{ id: 1, name: 'Winter Cup' }] }), row('b')]),
    );
    const showing = screen.getByTestId('picker-show');
    expect(showing).toHaveValue('this');
    fireEvent.change(showing, { target: { value: 'all' } });
    expect(await screen.findByText('Already added')).toBeInTheDocument();
    const all = vi.mocked(reportsApi.listReports).mock.calls.at(-1)?.[0];
    expect(all).not.toHaveProperty('notInTournament');
    expect(all).not.toHaveProperty('noTournament');
    // The Event column says where each match already is.
    expect(screen.getByRole('columnheader', { name: 'Event' })).toBeInTheDocument();
    expect(screen.getByText('Winter Cup', { selector: '.acc-tpill' })).toBeInTheDocument();
    const boxes = screen.getAllByRole('checkbox', { name: /^Select match/ });
    expect(boxes[0]).toBeDisabled();
    // "Select all" takes only the ones that can still be added.
    fireEvent.click(screen.getByRole('checkbox', { name: 'Select all on this page' }));
    expect(screen.getByRole('button', { name: 'Add 1 match(es)' })).toBeEnabled();
  });

  it('can list only the matches that are in no event at all', async () => {
    openPicker();
    await screen.findByText('a home');
    fireEvent.change(screen.getByTestId('picker-show'), { target: { value: 'any' } });
    await expectLastList({ noTournament: true });
    expect(vi.mocked(reportsApi.listReports).mock.calls.at(-1)?.[0]).not.toHaveProperty(
      'notInTournament',
    );
    await waitFor(() =>
      expect(reportsApi.listReportDays).toHaveBeenLastCalledWith({ noTournament: true }),
    );
  });

  it('says when there is nothing to add, and reports a failed add', async () => {
    vi.mocked(reportsApi.listReports).mockResolvedValue(page([]));
    const { unmount } = renderWithI18n(
      <AddMatchesDialog
        open
        tournament={cup}
        overlays={overlays}
        onClose={() => {}}
        onAdded={() => {}}
      />,
    );
    expect(await screen.findByText('There are no finished matches to add.')).toBeInTheDocument();
    unmount();

    vi.mocked(reportsApi.listReports).mockResolvedValue(page([row('a')]));
    vi.mocked(api.addTournamentMatches).mockRejectedValue(new Error('boom'));
    const { onAdded } = openPicker();
    fireEvent.click(await screen.findByRole('checkbox', { name: /^Select match/ }));
    fireEvent.click(screen.getByRole('button', { name: 'Add 1 match(es)' }));
    expect(await screen.findByText('Could not add the matches.')).toBeInTheDocument();
    expect(onAdded).not.toHaveBeenCalled();
  });

  it('offers Try again when the list cannot be loaded', async () => {
    vi.mocked(reportsApi.listReports).mockRejectedValueOnce(new Error('boom'));
    openPicker();
    expect(await screen.findByText(/Could not load match reports/)).toBeInTheDocument();
    vi.mocked(reportsApi.listReports).mockResolvedValue(page([row('a')]));
    fireEvent.click(screen.getByRole('button', { name: 'Try again' }));
    expect(await screen.findByText('a home')).toBeInTheDocument();
  });

  it('closes only the calendar on Escape, and keeps focus on its button', async () => {
    const { onClose } = openPicker();
    await screen.findByText('a home');
    const trigger = calendar();
    fireEvent.click(trigger);
    const thirteenth = await findCalendarDay(13);
    thirteenth.focus();
    fireEvent.keyDown(thirteenth, { key: 'Escape' });
    expect(screen.queryByRole('dialog', { name: 'Filter by day' })).not.toBeInTheDocument();
    expect(onClose).not.toHaveBeenCalled();
    expect(trigger).toHaveFocus();
    // With the calendar closed, Escape is the dialog's again.
    fireEvent.keyDown(trigger, { key: 'Escape' });
    expect(onClose).toHaveBeenCalledTimes(1);
  });

  it('keeps the calendar open and focused while days are chosen, then closes onto its button', async () => {
    openPicker();
    await screen.findByText('a home');
    fireEvent.click(calendar());
    const thirteenth = await findCalendarDay(13);
    thirteenth.focus();
    fireEvent.click(thirteenth);
    // Still open, so a second day can make it a range.
    expect(calendarDay(13)).toHaveFocus();
    fireEvent.click(screen.getByRole('button', { name: 'Done' }));
    expect(calendar()).toHaveFocus();
    expect(calendar()).toHaveTextContent(/13/);
  });

  it('shows the month of the chosen scoreboard and starts its selection afresh', async () => {
    vi.mocked(reportsApi.listReportDays).mockImplementation(async (params = {}) => ({
      days: params.oid ? ['2026-10-03'] : ['2026-12-13'],
    }));
    openPicker();
    await screen.findByText('a home');
    fireEvent.click(calendar());
    expect(await screen.findByText(/December 2026/i)).toBeInTheDocument();
    fireEvent.click(calendar());

    fireEvent.click(screen.getAllByRole('checkbox', { name: /^Select match/ })[0]!);
    expect(screen.getByRole('button', { name: 'Add 1 match(es)' })).toBeInTheDocument();
    fireEvent.change(screen.getByTestId('picker-scoreboard'), { target: { value: 'court1' } });
    // Rows that are no longer listed are not added behind the user's back.
    expect(await screen.findByRole('button', { name: 'Add 0 match(es)' })).toBeInTheDocument();
    await waitFor(() =>
      expect(reportsApi.listReportDays).toHaveBeenLastCalledWith({
        oid: 'court1',
        notInTournament: 1,
      }),
    );
    fireEvent.click(calendar());
    expect(await screen.findByText(/October 2026/i)).toBeInTheDocument();
    await waitFor(() => expect(calendarDay(3)).toHaveClass('has-match'));
  });

  it('names each row checkbox after its match', async () => {
    openPicker();
    await screen.findByText('a home');
    expect(
      screen.getByRole('checkbox', { name: /^Select match: a home – a away, / }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole('checkbox', { name: /^Select match: b home – b away, / }),
    ).toBeInTheDocument();
  });
});
