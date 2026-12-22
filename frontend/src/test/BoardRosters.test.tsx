import { describe, it, expect, vi, beforeEach } from 'vitest';
import { cleanup, act, renderHook, screen, waitFor } from '@testing-library/react';
import { useBoardRosters } from '../hooks/useBoardRosters';
import { useRosterChoice, type LinkedRosters } from '../components/config/useRosterChoice';
import StatsSection from '../components/config/StatsSection';
import * as boardApi from '../api/board';
import type { BoardRosters, GameState } from '../api/board';
import { renderWithI18n } from './helpers';

vi.mock('../api/board', () => ({ getBoardRosters: vi.fn() }));

const SENIOR = { id: 1, team_name: 'Home', category: 'Senior' };
const CADET = { id: 2, team_name: 'Home', category: 'Cadet' };
const RIVAL = { id: 3, team_name: 'Rival', category: '' };

function state(one: number | null, two: number | null = null): GameState {
  return { team_1: { roster_id: one }, team_2: { roster_id: two } } as unknown as GameState;
}

function rosters(name: string): BoardRosters {
  const player = { id: 5, number: 7, name, position: null, available: true };
  return {
    options: [],
    team_1: { ...SENIOR, players: [player, { ...player, id: 6, number: 8, available: false }] },
    team_2: null,
  } as unknown as BoardRosters;
}

describe('useBoardRosters', () => {
  beforeEach(() => vi.mocked(boardApi.getBoardRosters).mockReset());

  it('asks nothing while the board has no roster', () => {
    const { result } = renderHook(() => useBoardRosters('b', state(null)));
    expect(boardApi.getBoardRosters).not.toHaveBeenCalled();
    expect(result.current[1]).toEqual([]);
  });

  it('offers the available players, and drops them with the roster', async () => {
    vi.mocked(boardApi.getBoardRosters).mockResolvedValue(rosters('Marta'));
    const { result, rerender } = renderHook(({ s }) => useBoardRosters('b', s), {
      initialProps: { s: state(1) },
    });
    await waitFor(() => expect(result.current[1].map((p) => p.number)).toEqual([7]));
    expect(result.current[2]).toEqual([]);

    // A point pushes a new state: the same roster is not asked for again.
    rerender({ s: state(1) });
    expect(boardApi.getBoardRosters).toHaveBeenCalledTimes(1);

    rerender({ s: state(null) });
    expect(result.current[1]).toEqual([]);
  });

  it('ignores a slow answer about the previous roster', async () => {
    let answerFirst: (r: BoardRosters) => void = () => {};
    vi.mocked(boardApi.getBoardRosters)
      .mockReturnValueOnce(new Promise((resolve) => (answerFirst = resolve)))
      .mockResolvedValueOnce(rosters('New'));
    const { result, rerender } = renderHook(({ s }) => useBoardRosters('b', s), {
      initialProps: { s: state(1) },
    });
    rerender({ s: state(2) });
    await waitFor(() => expect(result.current[1][0]?.name).toBe('New'));
    await act(async () => answerFirst(rosters('Old')));
    expect(result.current[1][0]?.name).toBe('New');
  });
});

describe('useBoardRosters without a connection', () => {
  it('tries again after a failed request', async () => {
    vi.useFakeTimers();
    vi.spyOn(console, 'warn').mockImplementation(() => {});
    try {
      vi.mocked(boardApi.getBoardRosters)
        .mockRejectedValueOnce(new Error('offline'))
        .mockResolvedValueOnce(rosters('Marta'));
      const { result } = renderHook(() => useBoardRosters('b', state(1)));
      await act(async () => vi.advanceTimersByTimeAsync(5000));
      expect(result.current[1][0]?.name).toBe('Marta');
    } finally {
      vi.useRealTimers();
    }
  });
});

describe('useRosterChoice', () => {
  const none: LinkedRosters = { 1: null, 2: null };
  const saved = { 'Team 1 Name': 'Home', 'Team 2 Name': 'Other' };

  function choice(model: Record<string, unknown>, options = [SENIOR, CADET, RIVAL], linked = none) {
    return renderHook(({ m }) => useRosterChoice(m, saved, options, linked), {
      initialProps: { m: model },
    });
  }

  it('never picks a roster for a team that was already there', () => {
    const { result } = choice(saved, [SENIOR]);
    expect(result.current.options[1]).toEqual([SENIOR]);
    expect(result.current.chosen[1]).toBeNull();
    expect(result.current.isDirty).toBe(false);
  });

  it('picks the only roster of a newly chosen team, and lets it be removed', () => {
    const { result } = choice({ ...saved, 'Team 2 Name': 'Rival' });
    expect(result.current.chosen[2]).toBe(3);
    expect(result.current.isDirty).toBe(true);
    act(() => result.current.choose(2, null));
    expect(result.current.chosen[2]).toBeNull();
    expect(result.current.isDirty).toBe(false);
  });

  it('asks for the category when the team has several', () => {
    const { result } = choice({ ...saved, 'Team 2 Name': 'Home' });
    expect(result.current.options[2]).toEqual([SENIOR, CADET]);
    expect(result.current.chosen[2]).toBeNull();
  });

  it('drops the roster with its team, and brings it back with it', () => {
    const { result, rerender } = choice(saved, undefined, { 1: CADET, 2: null });
    expect(result.current.chosen[1]).toBe(2);
    rerender({ m: { ...saved, 'Team 1 Name': 'Nobody' } });
    expect(result.current.options[1]).toEqual([]);
    expect(result.current.chosen[1]).toBeNull();
    rerender({ m: saved });
    expect(result.current.chosen[1]).toBe(2);
    expect(result.current.isDirty).toBe(false);
  });

  it('keeps showing the roster in use after its team was renamed', () => {
    const renamed = { ...SENIOR, team_name: 'Renamed' };
    const { result } = choice(saved, [], { 1: renamed, 2: null });
    expect(result.current.options[1]).toEqual([renamed]);
  });
});

describe('StatsSection', () => {
  const settings = { trackPointTypes: false, extendedErrorTracking: false, trackPlayers: true };

  it('says nothing about players without a roster', () => {
    renderWithI18n(<StatsSection settings={settings} setSetting={vi.fn()} />);
    expect(screen.queryByLabelText('Record the player')).toBeNull();
    expect(screen.queryByRole('link')).toBeNull();
    expect(screen.getByLabelText('Track point types')).not.toBeChecked();
  });

  it('needs the point type while players are recorded', () => {
    renderWithI18n(<StatsSection settings={settings} setSetting={vi.fn()} hasPlayers />);
    expect(screen.getByLabelText('Record the player')).toBeChecked();
    expect(screen.getByLabelText('Track point types')).toBeChecked();
    expect(screen.getByLabelText('Track point types')).toBeDisabled();
  });

  it('leads to the analyst screen of this board', () => {
    window.history.replaceState(null, '', '/board?c=tok');
    renderWithI18n(<StatsSection settings={settings} setSetting={vi.fn()} hasPlayers />);
    expect(screen.getByRole('link', { name: 'Open the analyst screen' })).toHaveAttribute(
      'href',
      `${window.location.origin}/board?c=tok&view=analyst`,
    );
    cleanup();
    // The board may come from the picker, with nothing in the address.
    window.history.replaceState(null, '', '/board');
    renderWithI18n(<StatsSection settings={settings} setSetting={vi.fn()} hasPlayers oid="b1" />);
    expect(screen.getByRole('link')).toHaveAttribute(
      'href',
      `${window.location.origin}/board?oid=b1&view=analyst`,
    );
    window.history.replaceState(null, '', '/');
  });

  it('gives the point type back when players are not recorded', () => {
    renderWithI18n(
      <StatsSection
        settings={{ ...settings, trackPlayers: false }}
        setSetting={vi.fn()}
        hasPlayers
      />,
    );
    expect(screen.getByLabelText('Track point types')).toBeEnabled();
    expect(screen.getByLabelText('Track point types')).not.toBeChecked();
  });
});
