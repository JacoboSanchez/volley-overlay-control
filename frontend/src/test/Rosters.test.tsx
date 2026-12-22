import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import type { TeamOut } from '../api/teams';
import { MemoryRouter } from 'react-router';
import RostersSection from '../components/rosters/RostersSection';
import { parsePlayers } from '../components/rosters/rosterUtils';
import { ConfirmProvider } from '../components/ConfirmProvider';

vi.mock('../api/rosters', () => ({
  getMyRosters: vi.fn(),
  createRoster: vi.fn(),
  updateRoster: vi.fn(),
  deleteRoster: vi.fn(),
}));

import * as api from '../api/rosters';

const team = (id: number, name: string, is_global = true): TeamOut => ({
  id,
  name,
  icon: null,
  color: null,
  text_color: null,
  is_global,
});
const TEAMS = [team(1, 'Wolves'), team(2, 'Mine', false)];

const roster = (over: Partial<api.Roster> = {}): api.Roster => ({
  id: 10,
  team_id: 1,
  team_name: 'Wolves',
  category: 'U16',
  enabled: true,
  players: [{ id: 100, number: 7, name: 'Marta', position: 'setter', available: true }],
  ...over,
});

function show(teams = TEAMS) {
  return render(
    <MemoryRouter>
      <ConfirmProvider>
        <RostersSection teams={teams} />
      </ConfirmProvider>
    </MemoryRouter>,
  );
}

async function openEditor() {
  fireEvent.click(await screen.findByRole('button', { name: 'Edit' }));
  return within(screen.getByTestId('roster-editor'));
}

describe('parsePlayers', () => {
  it('reads number and name in the usual shapes', () => {
    const { players, rejected } = parsePlayers(
      '7 Marta  Ruiz\r\n#10. Zoe\n\n3;Ana\n12\tEva Díaz-Rey\n0 Libe',
      [],
    );
    expect(players.map((p) => [p.number, p.name])).toEqual([
      ['7', 'Marta Ruiz'],
      ['10', 'Zoe'],
      ['3', 'Ana'],
      ['12', 'Eva Díaz-Rey'],
      ['0', 'Libe'],
    ]);
    expect(rejected).toEqual([]);
  });

  it('returns the lines it cannot use', () => {
    const { players, rejected } = parsePlayers(
      'Marta\n7\n123 Ana\n5 Zoe\n8 Eva\n8 Iria\n9 Uxía',
      [5],
      1,
    );
    expect(players.map((p) => p.name)).toEqual(['Eva']);
    expect(rejected).toEqual(['Marta', '7', '123 Ana', '5 Zoe', '8 Iria', '9 Uxía']);
  });
});

describe('RostersSection', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(api.getMyRosters).mockResolvedValue([roster()]);
  });

  it('creates a roster for a global team and opens it', async () => {
    vi.mocked(api.getMyRosters).mockResolvedValueOnce([]);
    vi.mocked(api.createRoster).mockResolvedValue(roster({ players: [] }));
    show();
    fireEvent.click(await screen.findByRole('button', { name: 'New roster' }));
    const select = screen.getByLabelText('Team');
    expect(within(select).getByRole('group', { name: 'Global teams' })).toHaveTextContent('Wolves');
    expect(within(select).getByRole('group', { name: 'Your teams' })).toHaveTextContent('Mine');
    fireEvent.change(select, { target: { value: '1' } });
    fireEvent.change(screen.getByLabelText('Category (optional)'), { target: { value: 'U16' } });
    fireEvent.click(screen.getByRole('button', { name: 'Create roster' }));
    expect(await screen.findByTestId('roster-editor')).toBeInTheDocument();
    expect(api.createRoster).toHaveBeenCalledWith(1, 'U16');
  });

  it('refuses a second roster with the same team and category', async () => {
    show();
    fireEvent.click(await screen.findByRole('button', { name: 'New roster' }));
    fireEvent.change(screen.getByLabelText('Team'), { target: { value: '1' } });
    fireEvent.change(screen.getByLabelText('Category (optional)'), { target: { value: ' u16' } });
    expect(screen.getByRole('alert')).toHaveTextContent('already has a roster');
    expect(screen.getByRole('button', { name: 'Create roster' })).toBeDisabled();
  });

  it('adds pasted players and keeps the ids of saved ones on every save', async () => {
    const zoe = { id: 101, number: 9, name: 'Zoe', position: null, available: true };
    vi.mocked(api.updateRoster).mockResolvedValue(roster({ players: [...roster().players, zoe] }));
    show();
    const editor = await openEditor();
    fireEvent.click(editor.getByRole('button', { name: 'Paste a list' }));
    const box = editor.getByLabelText(/One player per line/);
    fireEvent.change(box, { target: { value: '9 Zoe\n7 Repeated' } });
    fireEvent.click(editor.getByRole('button', { name: 'Add to the roster' }));
    // The clash stays in the box to be corrected.
    expect(box).toHaveValue('7 Repeated');
    expect(editor.getByRole('alert')).toHaveTextContent('Lines not added: 1');

    fireEvent.click(editor.getByRole('button', { name: 'Save' }));
    await waitFor(() => expect(api.updateRoster).toHaveBeenCalledTimes(1));
    const marta = { id: 100, number: 7, name: 'Marta', position: 'setter', available: true };
    const { id: _, ...newZoe } = zoe;
    expect(vi.mocked(api.updateRoster).mock.calls[0]).toEqual([
      10,
      { category: 'U16', enabled: true, players: [marta, newZoe] },
    ]);

    // The second save must edit Zoe, not create her again.
    await waitFor(() => expect(editor.getByRole('button', { name: 'Save' })).toBeEnabled());
    fireEvent.click(editor.getByRole('button', { name: 'Save' }));
    await waitFor(() => expect(api.updateRoster).toHaveBeenCalledTimes(2));
    expect(vi.mocked(api.updateRoster).mock.calls[1]?.[1].players).toEqual([marta, zoe]);
  });

  it('blocks saving a repeated number or a player without a name', async () => {
    show();
    const editor = await openEditor();
    fireEvent.click(editor.getByRole('button', { name: 'Add player' }));
    // An untouched row is ignored.
    expect(editor.getByRole('button', { name: 'Save' })).toBeEnabled();
    fireEvent.change(editor.getByLabelText('Number – player 2'), { target: { value: '7' } });
    expect(editor.getByRole('alert')).toHaveTextContent('Every player needs');
    fireEvent.change(editor.getByLabelText('Name – player 2'), { target: { value: 'Eva' } });
    expect(editor.getByRole('alert')).toHaveTextContent('Number 7 is used more than once');
    expect(editor.getByRole('button', { name: 'Save' })).toBeDisabled();
  });

  it('flags a roster whose team was deleted and moves it to another', async () => {
    vi.mocked(api.getMyRosters).mockResolvedValue([roster({ team_id: null })]);
    vi.mocked(api.updateRoster).mockResolvedValue(roster({ team_id: 2, team_name: 'Mine' }));
    show();
    expect(await screen.findByText('Team deleted')).toBeInTheDocument();
    const editor = await openEditor();
    fireEvent.change(editor.getByLabelText('Team'), { target: { value: '2' } });
    fireEvent.click(editor.getByRole('button', { name: 'Save' }));
    expect(await screen.findByText('Mine · U16')).toBeInTheDocument();
    expect(vi.mocked(api.updateRoster).mock.calls[0]?.[1].team_id).toBe(2);
    expect(screen.queryByText('Team deleted')).not.toBeInTheDocument();
  });

  it('keeps unsaved players when the team is deleted meanwhile', async () => {
    const view = show();
    const editor = await openEditor();
    fireEvent.click(editor.getByRole('button', { name: 'Add player' }));
    fireEvent.change(editor.getByLabelText('Name – player 2'), { target: { value: 'Eva' } });
    vi.mocked(api.getMyRosters).mockResolvedValue([roster({ team_id: null })]);
    view.rerender(
      <MemoryRouter>
        <ConfirmProvider>
          <RostersSection teams={[TEAMS[1]!]} />
        </ConfirmProvider>
      </MemoryRouter>,
    );
    expect(await screen.findByText('Team deleted')).toBeInTheDocument();
    expect(editor.getByLabelText('Name – Eva')).toHaveValue('Eva');
    expect(editor.getByLabelText('Team')).toHaveValue('');
  });

  it('locks the editor while saving', async () => {
    let finish: (r: api.Roster) => void = () => {};
    vi.mocked(api.updateRoster).mockReturnValue(new Promise((resolve) => (finish = resolve)));
    show();
    const editor = await openEditor();
    fireEvent.click(editor.getByRole('button', { name: 'Save' }));
    await waitFor(() => expect(editor.getByLabelText('Name – Marta')).toBeDisabled());
    expect(screen.getByRole('button', { name: 'Close' })).toBeDisabled();
    finish(roster());
    await waitFor(() => expect(editor.getByLabelText('Name – Marta')).toBeEnabled());
    expect(screen.getByRole('button', { name: 'Close' })).toBeEnabled();
  });

  it('searches a long team list without losing the chosen team', async () => {
    show(Array.from({ length: 12 }, (_, i) => team(i + 1, `Team ${i + 1}`)));
    fireEvent.click(await screen.findByRole('button', { name: 'New roster' }));
    const select = screen.getByLabelText('Team');
    fireEvent.change(select, { target: { value: '3' } });
    fireEvent.change(screen.getByLabelText('Search teams'), { target: { value: '12' } });
    expect(
      within(select)
        .getAllByRole('option')
        .map((o) => o.textContent),
    ).toEqual(['Choose a team…', 'Team 12', 'Team 3']);
    expect(select).toHaveValue('3');
  });

  it('asks before deleting', async () => {
    vi.mocked(api.deleteRoster).mockResolvedValue({ ok: true });
    show();
    const editor = await openEditor();
    fireEvent.click(editor.getByRole('button', { name: 'Delete' }));
    const dialog = within(await screen.findByRole('dialog'));
    expect(api.deleteRoster).not.toHaveBeenCalled();
    fireEvent.click(dialog.getByRole('button', { name: 'Delete' }));
    await waitFor(() => expect(api.deleteRoster).toHaveBeenCalledWith(10));
  });
});
