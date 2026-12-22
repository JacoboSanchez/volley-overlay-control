import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, within } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router';
import RosterStatsPage from '../pages/RosterStatsPage';
import { filterMatches } from '../components/rosters/rosterStats';

vi.mock('../api/rosters', () => ({ getRosterStats: vi.fn() }));

import * as api from '../api/rosters';

const at = (day: number) => new Date(2026, 2, day, 12).getTime() / 1000;
const line = (player_id: number | null, kill = 0, ace = 0, block = 0, error = 0) => ({
  player_id,
  kill,
  ace,
  block,
  error,
});
const match = (over: Partial<api.RosterStatsMatch>): api.RosterStatsMatch => ({
  match_id: 'm1',
  team: 1,
  ended_at: at(1),
  rival_name: 'Hawks',
  won: true,
  sets_won: 3,
  sets_lost: 1,
  tournament_ids: [],
  untyped: 0,
  lines: [],
  ...over,
});
const STATS: api.RosterStats = {
  team_name: 'Wolves',
  category: 'U16',
  players: [
    { id: 1, number: 7, name: 'Emma', in_roster: true },
    { id: 2, number: 9, name: 'Olivia', in_roster: false },
  ],
  matches: [
    match({
      match_id: 'm2',
      ended_at: at(8),
      rival_name: null,
      won: false,
      sets_won: 0,
      sets_lost: 3,
      tournament_ids: [5],
      untyped: 2,
      lines: [line(1, 1, 0, 0, 4)],
    }),
    match({ lines: [line(1, 3, 1), line(2, 6, 0, 1, 1), line(null, 2)] }),
  ],
  omitted: 0,
  tournaments: [{ id: 5, name: 'Winter Cup' }],
};

const show = () =>
  render(
    <MemoryRouter initialEntries={['/teams/rosters/10']}>
      <Routes>
        <Route path="/teams/rosters/:rosterId" element={<RosterStatsPage />} />
      </Routes>
    </MemoryRouter>,
  );
const texts = (testId: string) =>
  within(screen.getByTestId(testId))
    .getAllByRole('row')
    .slice(1)
    .map((row) => [...row.children].map((c) => c.textContent));

describe('RosterStatsPage', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(api.getRosterStats).mockResolvedValue(STATS);
  });

  it('adds up what each player did', async () => {
    show();
    await screen.findByRole('heading', { name: 'Statistics: Wolves · U16' });
    expect(api.getRosterStats).toHaveBeenCalledWith(10);
    expect(screen.getByRole('status')).toHaveTextContent('Matches: 2 · won 1 · lost 1');
    expect(texts('roster-stats')).toEqual([
      ['9 OliviaLeft the roster', '1', '7', '7.0', '6', '0', '1', '1', '+6'],
      ['7 Emma', '2', '5', '2.5', '4', '1', '0', '4', '+1'],
      ['Unassigned', '1', '2', '2.0', '2', '0', '0', '0', '+2'],
      ['Total', '2', '14', '7.0', '12', '1', '1', '5', '+9'],
    ]);
    expect(screen.getByText(/not included: 2/)).toBeInTheDocument();
  });

  it('sorts by any column, both ways', async () => {
    show();
    const header = await screen.findByRole('button', { name: /^Errors/ });
    const first = () => texts('roster-stats')[0]?.[0];
    fireEvent.click(header);
    expect(first()).toBe('7 Emma');
    fireEvent.click(header);
    expect(first()).toContain('Olivia');
    expect(header.closest('th')).toHaveAttribute('aria-sort', 'ascending');
  });

  it('shows one player match by match, and back to the team', async () => {
    show();
    const emma = await screen.findByRole('button', { name: '7 Emma' });
    fireEvent.click(emma);
    expect(emma).toHaveAttribute('aria-pressed', 'true');
    expect(screen.getByLabelText('Show')).toHaveValue('1');
    const rows = texts('roster-stats-matches');
    expect(rows[0]?.[0]).toContain('Unnamed rival');
    expect(rows[0]?.slice(1)).toEqual(['Lost 0–3', '1', '1', '0', '0', '4', '−3']);
    expect(rows[1]?.slice(2)).toEqual(['4', '3', '1', '0', '0', '+4']);
    // Oldest first in the chart.
    fireEvent.pointerEnter(
      screen.getAllByTestId('stats-bar')[0]?.querySelector('.acc-rchart-hit') as Element,
    );
    expect(screen.getByRole('figure')).toHaveTextContent('Hawks · Points 4');
    fireEvent.click(emma);
    expect(texts('roster-stats-matches')[1]?.[2]).toBe('13');
  });

  it('filters by event', async () => {
    show();
    fireEvent.click(await screen.findByRole('button', { name: '9 Olivia' }));
    fireEvent.change(screen.getByLabelText('Event'), { target: { value: '5' } });
    expect(texts('roster-stats').map((r) => r[0])).toEqual(['7 Emma', 'Total']);
    // Olivia has nothing here, so the whole team shows.
    expect(screen.getByLabelText('Show')).toHaveValue('');
    fireEvent.change(screen.getByLabelText('To'), { target: { value: '2026-03-01' } });
    expect(screen.getByText('No matches with these filters.')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Clear filters' }));
    expect(texts('roster-stats')).toHaveLength(4);
  });

  it('includes both days of a range', () => {
    const got = (from: string, to: string) =>
      filterMatches(STATS.matches, { tournamentId: null, from, to }).map((m) => m.match_id);
    expect(got('2026-03-01', '2026-03-08')).toEqual(['m2', 'm1']);
    expect(got('2026-03-02', '')).toEqual(['m2']);
    expect(got('', '2026-03-07')).toEqual(['m1']);
  });

  it('says so when the roster has no matches, or on failure', async () => {
    vi.mocked(api.getRosterStats).mockRejectedValueOnce(new Error('x'));
    vi.mocked(api.getRosterStats).mockResolvedValueOnce({ ...STATS, matches: [] });
    show();
    fireEvent.click(await screen.findByRole('button', { name: /try again/i }));
    expect(await screen.findByText(/no finished matches yet/)).toBeInTheDocument();
  });
});
