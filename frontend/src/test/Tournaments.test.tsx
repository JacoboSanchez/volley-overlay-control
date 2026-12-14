import { describe, it, expect, vi, beforeEach } from 'vitest';
import { fireEvent, screen, waitFor, within } from '@testing-library/react';
import { renderWithI18n } from './helpers';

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

import * as api from '../api/tournaments';
import type { OverlayPayload } from '../api/overlays';
import AddToTournamentDialog from '../components/AddToTournamentDialog';
import TournamentsPanel from '../pages/TournamentsPanel';

const tournament = (over: Partial<api.Tournament> = {}): api.Tournament => ({
  id: 1,
  name: 'Winter Cup',
  share_token: 'tok',
  share_url: 'https://x/tournament/tok',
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

const overlays = [{ oid: 'court1', description: null }] as unknown as OverlayPayload[];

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
    expect(api.addTournamentMatches).toHaveBeenCalledWith(1, ['m1', 'm2']);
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
    expect(submit).toBeDisabled(); // no name yet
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
});

describe('TournamentsPanel', () => {
  it('lists tournaments with their share link, and shows the empty state', async () => {
    vi.mocked(api.listTournaments).mockResolvedValue([tournament()]);
    const { unmount } = renderWithI18n(
      <TournamentsPanel overlays={overlays} onAddMatches={() => {}} />,
    );
    expect(await screen.findByText('Winter Cup')).toBeInTheDocument();
    expect(screen.getByDisplayValue('https://x/tournament/tok')).toBeInTheDocument();
    unmount();

    vi.mocked(api.listTournaments).mockResolvedValue([]);
    renderWithI18n(<TournamentsPanel overlays={overlays} onAddMatches={() => {}} />);
    expect(await screen.findByText(/No tournaments yet/)).toBeInTheDocument();
  });

  it('creates a tournament and opens it', async () => {
    vi.mocked(api.listTournaments).mockResolvedValue([]);
    vi.mocked(api.createTournament).mockResolvedValue(detail({ id: 5, matches: [] }));
    vi.mocked(api.getTournament).mockResolvedValue(detail({ id: 5, matches: [] }));
    renderWithI18n(<TournamentsPanel overlays={overlays} onAddMatches={() => {}} />);
    await screen.findByText(/No tournaments yet/);
    fireEvent.change(screen.getByRole('textbox', { name: 'Tournament name' }), {
      target: { value: 'Winter Cup' },
    });
    fireEvent.click(screen.getByRole('button', { name: 'Create tournament' }));
    expect(await screen.findByText('Share link')).toBeInTheDocument();
    expect(api.createTournament).toHaveBeenCalledWith({ name: 'Winter Cup' });
    expect(api.getTournament).toHaveBeenCalledWith(5);
  });

  async function openDetail(d: api.TournamentDetail) {
    vi.mocked(api.listTournaments).mockResolvedValue([tournament()]);
    vi.mocked(api.getTournament).mockResolvedValue(d);
    const onAddMatches = vi.fn();
    renderWithI18n(<TournamentsPanel overlays={overlays} onAddMatches={onAddMatches} />);
    fireEvent.click(await screen.findByRole('button', { name: 'Manage' }));
    await screen.findByText('Share link');
    return onAddMatches;
  }

  it('toggles auto-add, removes a match and hands off to the reports tab', async () => {
    const onAddMatches = await openDetail(detail());
    vi.mocked(api.updateTournament).mockResolvedValue(tournament({ auto_add_oids: ['court1'] }));
    fireEvent.click(screen.getByRole('checkbox', { name: 'court1' }));
    await waitFor(() =>
      expect(api.updateTournament).toHaveBeenCalledWith(1, { auto_add_oids: ['court1'] }),
    );
    await waitFor(() => expect(screen.getByRole('checkbox', { name: 'court1' })).toBeChecked());

    vi.mocked(api.removeTournamentMatches).mockResolvedValue({
      requested: 1,
      changed: 1,
      match_count: 1,
    });
    fireEvent.click(screen.getAllByRole('button', { name: 'Remove' })[0]!);
    await waitFor(() => expect(api.removeTournamentMatches).toHaveBeenCalledWith(1, ['m1']));

    fireEvent.click(screen.getByRole('button', { name: 'Add matches…' }));
    expect(onAddMatches).toHaveBeenCalled();
  });

  it('adds a phase, files a match under it and filters by phase', async () => {
    const withPhase = detail({ phases: [{ id: 7, name: 'Final' }] });
    await openDetail(withPhase);

    // Filter: only the match filed under "Final" stays.
    fireEvent.change(screen.getByTestId('tournament-phase-filter'), { target: { value: '7' } });
    expect(screen.queryByText('Wolves')).not.toBeInTheDocument();
    expect(screen.getByText('Herons')).toBeInTheDocument();
    fireEvent.change(screen.getByTestId('tournament-phase-filter'), { target: { value: '' } });

    // File the unassigned match under the phase from its row.
    vi.mocked(api.setTournamentMatchPhase).mockResolvedValue({
      requested: 1,
      changed: 1,
      match_count: 2,
    });
    const row = screen.getByText('Wolves').closest('tr')!;
    fireEvent.change(within(row).getByRole('combobox'), { target: { value: '7' } });
    await waitFor(() => expect(api.setTournamentMatchPhase).toHaveBeenCalledWith(1, ['m1'], 7));

    // Add a second phase: the whole ordered list is sent.
    vi.mocked(api.updateTournament).mockResolvedValue(tournament());
    fireEvent.change(screen.getByTestId('tournament-phase-input'), {
      target: { value: 'Semi-final' },
    });
    fireEvent.click(screen.getByRole('button', { name: 'Add phase' }));
    await waitFor(() =>
      expect(api.updateTournament).toHaveBeenCalledWith(1, {
        phases: [{ id: 7, name: 'Final' }, { name: 'Semi-final' }],
      }),
    );
  });
});
