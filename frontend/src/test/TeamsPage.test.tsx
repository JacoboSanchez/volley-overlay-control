import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, fireEvent, waitFor, within } from '@testing-library/react';
import TeamsPage from '../pages/TeamsPage';

vi.mock('../api/http', () => ({
  ApiError: class ApiError extends Error {
    detail = '';
  },
}));
vi.mock('../api/icons', () => ({
  // Icon library (rendered by IconLibrarySection / the fieldset picker).
  listIcons: vi.fn().mockResolvedValue({
    globals: [],
    mine: [],
    quota: { used: 0, limit: 50 },
  }),
  uploadMyIcon: vi.fn(),
  renameMyIcon: vi.fn(),
  getMyIconUsage: vi.fn(),
  deleteMyIcon: vi.fn(),
  importIconsFromMyTeams: vi.fn(),
}));
vi.mock('../api/teams', () => ({
  getMyGroups: vi.fn(),
  getTeamCatalog: vi.fn(),
  createMyGroup: vi.fn(),
  renameMyGroup: vi.fn(),
  deleteMyGroup: vi.fn(),
  addTeamsToMyGroup: vi.fn(),
  removeTeamFromMyGroup: vi.fn(),
  createMyTeam: vi.fn(),
  updateMyTeam: vi.fn(),
  deleteMyTeam: vi.fn(),
}));

vi.mock('../api/rosters', () => ({ getMyRosters: vi.fn().mockResolvedValue([]) }));

import * as api from '../api/teams';

const team = (id: number, name: string, is_global = true): api.TeamOut => ({
  id,
  name,
  icon: null,
  color: '#123456',
  text_color: '#ffffff',
  is_global,
});

const groups = (): api.GroupDetail[] => [
  {
    id: null,
    name: 'All teams',
    kind: 'all',
    is_private: false,
    teams: [team(1, 'Breogán'), team(2, 'Estudiantes')],
    removable_ids: [],
  },
  {
    id: 5,
    name: 'My league',
    kind: 'private',
    is_private: true,
    teams: [team(1, 'Breogán')],
    removable_ids: [1],
  },
];

function cardFor(name: string): HTMLElement {
  return screen.getByText(name).closest('.acc-tcard') as HTMLElement;
}

describe('TeamsPage (groups)', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(api.getMyGroups).mockResolvedValue(groups());
    // The page reads the universe from /teams/catalog?scope=all, not from the
    // capped roster nested in /my/groups.
    vi.mocked(api.getTeamCatalog).mockResolvedValue([team(1, 'Breogán'), team(2, 'Estudiantes')]);
    vi.mocked(api.createMyGroup).mockResolvedValue({
      id: 9,
      name: 'New',
      kind: 'private',
      is_private: true,
      teams: [],
      removable_ids: [],
    });
    vi.mocked(api.addTeamsToMyGroup).mockResolvedValue({ added: 1 });
    vi.mocked(api.removeTeamFromMyGroup).mockResolvedValue({ ok: true, removed: true });
    vi.mocked(api.createMyTeam).mockResolvedValue(team(9, 'Lugo', false));
  });

  it('lists the All group (read-only) and the private group', async () => {
    render(<TeamsPage />);
    await waitFor(() => expect(screen.getByText('All teams')).toBeInTheDocument());
    // All teams offers "View" (read-only); the private group offers "Manage".
    expect(within(cardFor('All teams')).getByRole('button', { name: 'View' })).toBeInTheDocument();
    expect(
      within(cardFor('My league')).getByRole('button', { name: 'Manage' }),
    ).toBeInTheDocument();
  });

  it('takes the universe from the catalog, not the capped /my/groups roster', async () => {
    // /my/groups caps its nested "All teams" roster (it pages groups, so it
    // cannot page a nested team list). A team past that cap must still show in
    // the All card and still be offerable when editing a group — otherwise a
    // large catalog silently loses custom teams from this page.
    vi.mocked(api.getTeamCatalog).mockResolvedValue([
      team(1, 'Breogán'),
      team(2, 'Estudiantes'),
      team(3, 'Beyond The Cap', false),
    ]);

    render(<TeamsPage />);
    await waitFor(() => expect(screen.getByText('All teams')).toBeInTheDocument());

    expect(api.getTeamCatalog).toHaveBeenCalledWith('all');

    // Present even though /my/groups never returned it.
    fireEvent.click(within(cardFor('All teams')).getByRole('button', { name: 'View' }));
    await waitFor(() =>
      expect(within(cardFor('All teams')).getByText('Beyond The Cap')).toBeInTheDocument(),
    );
  });

  it('creates a private group', async () => {
    render(<TeamsPage />);
    await waitFor(() => expect(screen.getByText('All teams')).toBeInTheDocument());
    fireEvent.change(screen.getByLabelText('Group name'), { target: { value: 'Liga Gallega' } });
    fireEvent.click(screen.getByRole('button', { name: 'Create group' }));
    await waitFor(() => expect(api.createMyGroup).toHaveBeenCalledWith('Liga Gallega'));
  });

  it('adds an addable team to a private group', async () => {
    render(<TeamsPage />);
    await waitFor(() => expect(screen.getByText('My league')).toBeInTheDocument());
    const card = cardFor('My league');
    fireEvent.click(within(card).getByRole('button', { name: 'Manage' }));
    fireEvent.click(within(card).getByRole('button', { name: 'Add teams' }));
    // Estudiantes is the only addable team (Breogán is already a member).
    fireEvent.click(within(card).getByLabelText('Select Estudiantes'));
    fireEvent.click(within(card).getByRole('button', { name: 'Add selected (1)' }));
    await waitFor(() => expect(api.addTeamsToMyGroup).toHaveBeenCalledWith(5, [2]));
  });

  it('removes the user-added member of a group', async () => {
    render(<TeamsPage />);
    await waitFor(() => expect(screen.getByText('My league')).toBeInTheDocument());
    const card = cardFor('My league');
    fireEvent.click(within(card).getByRole('button', { name: 'Manage' }));
    fireEvent.click(within(card).getByRole('button', { name: 'Remove Breogán' }));
    await waitFor(() => expect(api.removeTeamFromMyGroup).toHaveBeenCalledWith(5, 1));
  });

  it('creates a custom team', async () => {
    render(<TeamsPage />);
    await waitFor(() => expect(screen.getByText('Create a custom team')).toBeInTheDocument());
    const section = screen.getByText('Create a custom team').closest('div')!;
    fireEvent.change(
      within(section).getByLabelText('Name', { selector: 'input' }) as HTMLInputElement,
      {
        target: { value: 'Lugo CV' },
      },
    );
    fireEvent.click(within(section).getByRole('button', { name: 'Add team' }));
    await waitFor(() =>
      expect(api.createMyTeam).toHaveBeenCalledWith(expect.objectContaining({ name: 'Lugo CV' })),
    );
  });
});
