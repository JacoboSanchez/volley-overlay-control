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

const ph = (
  id: number,
  name: string,
  over: Partial<api.TournamentPhase> = {},
): api.TournamentPhase => ({ id, name, is_group: false, decides_winner: false, ...over });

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
    expect(await screen.findByText(/Could not load tournaments/)).toBeInTheDocument();
    // Not presented as "you have no tournaments": nothing can be created yet.
    expect(screen.queryByTestId('tournament-name-input')).not.toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Create and add' })).toBeDisabled();

    vi.mocked(api.listTournaments).mockResolvedValue([tournament()]);
    fireEvent.click(screen.getByRole('button', { name: 'Try again' }));
    expect(await screen.findByRole('radio', { name: /Winter Cup/ })).toBeChecked();
    expect(
      screen.getByRole('radiogroup', { name: /Add 1 match.* to a tournament/ }),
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
    expect(api.addTournamentMatches).toHaveBeenLastCalledWith(9, ids);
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
    const withPhase = detail({ phases: [ph(7, 'Final')] });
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
        phases: [ph(7, 'Final'), { name: 'Semi-final' }],
      }),
    );
  });

  it('says so when a phase filter matches nothing, and falls back when that phase goes', async () => {
    await openDetail(
      detail({
        phases: [ph(7, 'Final'), ph(8, 'Semi')],
      }),
    );
    fireEvent.change(screen.getByTestId('tournament-phase-filter'), { target: { value: '8' } });
    expect(screen.getByText('No matches in this phase.')).toBeInTheDocument();
    expect(screen.queryByText('No matches yet.')).not.toBeInTheDocument();

    // Removing the filtered phase re-reads the tournament; the filter resets to all.
    vi.mocked(api.updateTournament).mockResolvedValue(tournament());
    vi.mocked(api.getTournament).mockResolvedValue(detail({ phases: [ph(7, 'Final')] }));
    fireEvent.click(screen.getAllByRole('button', { name: 'Remove phase' })[1]!);
    await waitFor(() =>
      expect(api.updateTournament).toHaveBeenCalledWith(1, { phases: [ph(7, 'Final')] }),
    );
    expect(await screen.findByText('Wolves')).toBeInTheDocument();
    expect(screen.getByTestId('tournament-phase-filter')).toHaveValue('');
  });

  it('renames and reorders phases; a blank or rejected rename snaps back', async () => {
    await openDetail(
      detail({
        phases: [ph(7, 'Final'), ph(8, 'Semi')],
      }),
    );
    const input = () => screen.getAllByRole('textbox', { name: 'Phase name' })[0]!;

    // Blank: nothing is sent and the saved name returns.
    fireEvent.change(input(), { target: { value: '   ' } });
    fireEvent.blur(input());
    expect(input()).toHaveValue('Final');
    expect(api.updateTournament).not.toHaveBeenCalled();

    // Rejected by the server (e.g. a duplicate name): snaps back too.
    vi.mocked(api.updateTournament).mockRejectedValueOnce(new Error('dup'));
    fireEvent.change(input(), { target: { value: 'Semi' } });
    fireEvent.blur(input());
    await waitFor(() => expect(api.updateTournament).toHaveBeenCalledTimes(1));
    await waitFor(() => expect(input()).toHaveValue('Final'));

    // Accepted: the whole ordered list goes out with the new name.
    vi.mocked(api.updateTournament).mockResolvedValue(tournament());
    fireEvent.change(input(), { target: { value: 'Grand final' } });
    fireEvent.blur(input());
    await waitFor(() =>
      expect(api.updateTournament).toHaveBeenLastCalledWith(1, {
        phases: [ph(7, 'Grand final'), ph(8, 'Semi')],
      }),
    );

    await waitFor(() =>
      expect(screen.getAllByRole('button', { name: 'Move down' })[0]).toBeEnabled(),
    );
    fireEvent.click(screen.getAllByRole('button', { name: 'Move down' })[0]!);
    await waitFor(() =>
      expect(api.updateTournament).toHaveBeenLastCalledWith(1, {
        phases: [ph(8, 'Semi'), ph(7, 'Final')],
      }),
    );
  });

  it('keeps the typed phase name when adding it is rejected', async () => {
    await openDetail(detail({ phases: [ph(7, 'Final')] }));
    vi.mocked(api.updateTournament).mockRejectedValueOnce(new Error('dup'));
    fireEvent.change(screen.getByTestId('tournament-phase-input'), { target: { value: 'final' } });
    fireEvent.click(screen.getByRole('button', { name: 'Add phase' }));
    await waitFor(() => expect(api.updateTournament).toHaveBeenCalled());
    await waitFor(() => expect(screen.getByRole('button', { name: 'Add phase' })).toBeEnabled());
    expect(screen.getByTestId('tournament-phase-input')).toHaveValue('final');
  });

  it('renames, regenerates the link and deletes', async () => {
    await openDetail(detail());
    fireEvent.click(screen.getByRole('button', { name: 'Rename' }));
    vi.mocked(api.updateTournament).mockResolvedValue(tournament({ name: 'Summer Cup' }));
    fireEvent.change(screen.getByRole('textbox', { name: 'Tournament name' }), {
      target: { value: 'Summer Cup' },
    });
    fireEvent.click(screen.getByRole('button', { name: 'Save' }));
    expect(await screen.findByRole('heading', { name: 'Summer Cup' })).toBeInTheDocument();
    expect(api.updateTournament).toHaveBeenCalledWith(1, { name: 'Summer Cup' });

    vi.spyOn(window, 'confirm').mockReturnValue(true);
    vi.mocked(api.regenerateTournamentLink).mockResolvedValue(
      tournament({ share_token: 'new', share_url: 'https://x/tournament/new' }),
    );
    fireEvent.click(screen.getByRole('button', { name: 'Regenerate link' }));
    expect(await screen.findByDisplayValue('https://x/tournament/new')).toBeInTheDocument();

    vi.mocked(api.deleteTournament).mockResolvedValue(undefined);
    vi.mocked(api.listTournaments).mockResolvedValue([]);
    fireEvent.click(screen.getByRole('button', { name: 'Delete tournament' }));
    await waitFor(() => expect(api.deleteTournament).toHaveBeenCalledWith(1));
    expect(await screen.findByText(/No tournaments yet/)).toBeInTheDocument();
  });

  it('recovers from a failed load with Try again', async () => {
    vi.mocked(api.listTournaments).mockResolvedValue([tournament()]);
    vi.mocked(api.getTournament).mockRejectedValueOnce(new Error('boom'));
    renderWithI18n(<TournamentsPanel overlays={overlays} onAddMatches={() => {}} />);
    fireEvent.click(await screen.findByRole('button', { name: 'Manage' }));
    expect(await screen.findByText(/Could not load tournaments/)).toBeInTheDocument();

    vi.mocked(api.getTournament).mockResolvedValue(detail());
    fireEvent.click(screen.getByRole('button', { name: 'Try again' }));
    expect(await screen.findByText('Share link')).toBeInTheDocument();
    expect(screen.queryByText(/Could not load tournaments/)).not.toBeInTheDocument();
  });

  it('keeps keyboard focus while saving and after a row disappears', async () => {
    await openDetail(detail({ phases: [ph(7, 'Final')] }));

    // A control stays focusable (aria-disabled, not disabled) while a save is in flight.
    let finish: (v: api.Tournament) => void = () => {};
    vi.mocked(api.updateTournament).mockReturnValue(
      new Promise<api.Tournament>((resolve) => {
        finish = resolve;
      }),
    );
    const follow = screen.getByRole('checkbox', { name: 'court1' });
    follow.focus();
    fireEvent.click(follow);
    await waitFor(() => expect(follow).toHaveAttribute('aria-disabled', 'true'));
    expect(follow).not.toBeDisabled();
    expect(follow).toHaveFocus();
    // …and a second action during the save is ignored.
    fireEvent.click(screen.getAllByRole('button', { name: 'Remove' })[0]!);
    expect(api.removeTournamentMatches).not.toHaveBeenCalled();
    finish(tournament({ auto_add_oids: ['court1'] }));
    await waitFor(() => expect(follow).toHaveAttribute('aria-disabled', 'false'));

    // Removing a match unmounts its row: focus lands on the section heading.
    vi.mocked(api.removeTournamentMatches).mockResolvedValue({
      requested: 1,
      changed: 1,
      match_count: 1,
    });
    vi.mocked(api.getTournament).mockResolvedValue(
      detail({ phases: [ph(7, 'Final')], matches: detail().matches.slice(1) }),
    );
    const remove = screen.getAllByRole('button', { name: 'Remove' })[0]!;
    remove.focus();
    fireEvent.click(remove);
    await waitFor(() =>
      expect(screen.getByRole('heading', { name: /Matches in this tournament/ })).toHaveFocus(),
    );

    // Removing a phase: focus moves to the new-phase field.
    vi.mocked(api.updateTournament).mockResolvedValue(tournament());
    vi.mocked(api.getTournament).mockResolvedValue(detail({ matches: [] }));
    fireEvent.click(screen.getByRole('button', { name: 'Remove phase' }));
    await waitFor(() => expect(screen.getByTestId('tournament-phase-input')).toHaveFocus());
  });

  it('marks a group stage and moves the single winner-deciding phase', async () => {
    await openDetail(
      detail({ phases: [ph(7, 'Groups'), ph(8, 'Final', { decides_winner: true })] }),
    );
    vi.mocked(api.updateTournament).mockResolvedValue(tournament());
    const group = screen.getAllByRole('checkbox', { name: 'Group stage' });
    const decides = screen.getAllByRole('radio', { name: 'Decides the winner' });
    expect(group[0]).not.toBeChecked();
    expect(decides[1]).toBeChecked();
    expect(screen.getByRole('radio', { name: 'No phase decides the winner' })).not.toBeChecked();

    fireEvent.click(group[0]!);
    await waitFor(() =>
      expect(api.updateTournament).toHaveBeenLastCalledWith(1, {
        phases: [ph(7, 'Groups', { is_group: true }), ph(8, 'Final', { decides_winner: true })],
      }),
    );

    // Choosing another phase clears the previous one in the same save.
    await waitFor(() => expect(decides[0]).toHaveAttribute('aria-disabled', 'false'));
    fireEvent.click(screen.getAllByRole('radio', { name: 'Decides the winner' })[0]!);
    await waitFor(() =>
      expect(api.updateTournament).toHaveBeenLastCalledWith(1, {
        phases: [ph(7, 'Groups', { decides_winner: true }), ph(8, 'Final')],
      }),
    );

    await waitFor(() =>
      expect(screen.getByRole('radio', { name: 'No phase decides the winner' })).toHaveAttribute(
        'aria-disabled',
        'false',
      ),
    );
    fireEvent.click(screen.getByRole('radio', { name: 'No phase decides the winner' }));
    await waitFor(() =>
      expect(api.updateTournament).toHaveBeenLastCalledWith(1, {
        phases: [ph(7, 'Groups'), ph(8, 'Final')],
      }),
    );
  });
});
