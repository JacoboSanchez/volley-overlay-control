import { beforeEach, describe, expect, it, vi } from 'vitest';
import { act, fireEvent, screen, within } from '@testing-library/react';
import type { AuditRecord } from '../api/board';
import AnalystView from '../analyst/AnalystView';
import { useBoardRosters } from '../hooks/useBoardRosters';
import { useGameState } from '../hooks/useGameState';
import { mockCustomization, mockGameState, renderWithI18n } from './helpers';

vi.mock('../hooks/useGameState', () => ({ useGameState: vi.fn() }));
vi.mock('../hooks/useBoardRosters', () => ({ useBoardRosters: vi.fn() }));
vi.mock('../hooks/useAppConfig', () => ({ useAppConfig: () => ({ title: 'Board' }) }));

const EMMA = { id: 1, number: 7, name: 'Emma' };
const OLIVIA = { id: 2, number: 9, name: 'Olivia' };
const amendPoint = vi.fn();
const refresh = vi.fn();
const reload = vi.fn();
const initialize = vi.fn();

let t1 = 0;
let clock = 0;
/** Past the time in which a tap counts as the second half of a double one. */
const later = () => {
  clock += 1000;
};
const point = (ts: number, params: Record<string, unknown> = {}): AuditRecord =>
  ({
    ts,
    action: 'add_point',
    params: { team: 1, undo: false, ...params },
    result: { score_set: 1, team_1: { score: ts }, team_2: { score: t1 } },
  }) as unknown as AuditRecord;

function board(records: AuditRecord[], over: Record<string, unknown> = {}) {
  vi.mocked(useGameState).mockReturnValue({
    state: mockGameState,
    customization: mockCustomization,
    connected: true,
    error: null,
    errorStatus: null,
    initialize,
    actions: { amendPoint },
    audit: { records, loading: false, error: null, refresh },
    ...over,
  } as unknown as ReturnType<typeof useGameState>);
}
const squads = (one = [EMMA, OLIVIA], two: (typeof EMMA)[] = []) =>
  vi.mocked(useBoardRosters).mockReturnValue({ 1: one, 2: two, loading: false, reload });
const show = () => renderWithI18n(<AnalystView oid="b" />);
const asked = () => within(screen.getByTestId('analyst-current')).getByRole('heading').textContent;
const rows = (id: string) =>
  within(screen.getByTestId(id))
    .getAllByRole('button')
    .map((b) => b.textContent);

describe('AnalystView', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    t1 = 0;
    vi.spyOn(performance, 'now').mockImplementation(() => clock);
    later();
    amendPoint.mockResolvedValue({ success: true });
    squads();
  });

  it('asks about the newest point and saves type and player', async () => {
    board([point(1), point(2)]);
    show();
    expect(useGameState).toHaveBeenCalledWith('b', { auditEnabled: true, auditFull: true });
    expect(initialize).toHaveBeenCalledTimes(1);
    expect(asked()).toBe('Point for HomeSet 1 · 2–0');
    expect(rows('analyst-waiting')).toEqual(['HomeNo typeSet 1 · 1–0']);
    fireEvent.click(screen.getByTestId('analyst-type-kill'));
    expect(amendPoint).not.toHaveBeenCalled();
    await act(async () => fireEvent.click(screen.getByTestId('analyst-player-9')));
    expect(amendPoint).toHaveBeenCalledWith(2, {
      pointType: 'kill',
      errorType: undefined,
      playerId: 2,
    });
    // On to the one before, without waiting for the server's log.
    expect(asked()).toContain('1–0');
  });

  it('keeps the point it asks about when more are scored', () => {
    board([point(1)]);
    const { rerender } = show();
    fireEvent.click(screen.getByTestId('analyst-type-ace'));
    board([point(1), point(2)]);
    rerender(<AnalystView oid="b" />);
    expect(asked()).toContain('1–0');
    expect(screen.getByTestId('analyst-type-ace')).toHaveAttribute('aria-pressed', 'true');
    expect(rows('analyst-waiting')).toHaveLength(1);
  });

  it('moves on when the point is undone or answered elsewhere', () => {
    board([point(1), point(2)]);
    const { rerender } = show();
    board([point(1), point(2, { point_type: 'ace', player: EMMA })]);
    rerender(<AnalystView oid="b" />);
    expect(asked()).toContain('1–0');
    expect(rows('analyst-done')).toEqual(['HomeAce: 7 EmmaSet 1 · 2–0']);
    board([]);
    rerender(<AnalystView oid="b" />);
    expect(screen.getByText(/All caught up/)).toBeInTheDocument();
  });

  it('asks for the player of the team that erred, or the cause without one', async () => {
    squads([], [EMMA]);
    board([point(1), point(2, { team: 2 })]);
    show();
    // Team 2 won it by an error of team 1, which has no players.
    fireEvent.click(screen.getByTestId('analyst-type-opp_error'));
    expect(screen.queryByTestId('analyst-player-7')).toBeNull();
    await act(async () => fireEvent.click(screen.getByTestId('analyst-error-net_fault')));
    expect(amendPoint).toHaveBeenCalledWith(2, {
      pointType: 'opp_error',
      errorType: 'net_fault',
    });
    later();
    fireEvent.click(screen.getByTestId('analyst-type-opp_error'));
    fireEvent.click(screen.getByTestId('analyst-error-net_fault'));
    await act(async () => fireEvent.click(screen.getByTestId('analyst-player-7')));
    expect(amendPoint).toHaveBeenLastCalledWith(1, {
      pointType: 'opp_error',
      errorType: 'net_fault',
      playerId: 1,
    });
  });

  it('saves the type at once for a team without players', async () => {
    board([point(1, { team: 2 })]);
    show();
    await act(async () => fireEvent.click(screen.getByTestId('analyst-type-block')));
    expect(amendPoint).toHaveBeenCalledWith(1, { pointType: 'block' });
  });

  it('skips a point but keeps it at hand, and corrects any other', async () => {
    board([point(1, { point_type: 'ace', player: EMMA }), point(2)]);
    show();
    fireEvent.click(screen.getByRole('button', { name: 'Skip' }));
    expect(screen.getByText(/All caught up/)).toBeInTheDocument();
    expect(rows('analyst-waiting')).toHaveLength(1);
    later();
    fireEvent.click(within(screen.getByTestId('analyst-done')).getByRole('button'));
    expect(screen.getByTestId('analyst-player-7')).toHaveAttribute('aria-current', 'true');
    await act(async () => fireEvent.click(screen.getByTestId('analyst-unassigned')));
    expect(amendPoint).toHaveBeenCalledWith(1, {
      pointType: 'ace',
      errorType: undefined,
      playerId: null,
    });
  });

  it('asks again about a point that could not be saved', async () => {
    amendPoint.mockResolvedValue({ success: false });
    board([point(1)]);
    show();
    fireEvent.click(screen.getByTestId('analyst-type-ace'));
    await act(async () => fireEvent.click(screen.getByTestId('analyst-player-7')));
    expect(asked()).toContain('1–0');
    expect(refresh).toHaveBeenCalled();
    expect(reload).toHaveBeenCalled();
  });

  it('does not take a double tap for an answer about the next point', async () => {
    squads([], []);
    board([point(1), point(2)]);
    show();
    await act(async () => fireEvent.click(screen.getByTestId('analyst-type-ace')));
    fireEvent.click(screen.getByTestId('analyst-type-ace'));
    fireEvent.click(screen.getByRole('button', { name: 'Skip' }));
    expect(amendPoint).toHaveBeenCalledTimes(1);
    expect(asked()).toContain('1–0');
    expect(screen.getByRole('heading', { level: 1 })).toHaveFocus();
  });

  it('waits for the players of a roster instead of saving without one', async () => {
    const state = {
      ...mockGameState,
      team_1: { ...mockGameState.team_1, roster_id: 4 },
    };
    vi.mocked(useBoardRosters).mockReturnValue({ 1: [], 2: [], loading: true, reload });
    board([point(1)], { state });
    const { rerender } = show();
    expect(screen.queryByText(/No team has a player roster/)).toBeNull();
    fireEvent.click(screen.getByTestId('analyst-type-kill'));
    expect(amendPoint).not.toHaveBeenCalled();
    squads();
    rerender(<AnalystView oid="b" />);
    await act(async () => fireEvent.click(screen.getByTestId('analyst-player-7')));
    expect(amendPoint).toHaveBeenCalledWith(1, expect.objectContaining({ playerId: 1 }));
  });

  it('says why it stopped, and never that all is done after a failed read', () => {
    const audit = { records: [], loading: false, error: 'Offline', refresh };
    board([], { audit, connected: false, error: 'Link revoked' });
    show();
    expect(screen.getAllByRole('alert').map((a) => a.textContent)).toEqual([
      'Link revoked',
      expect.stringContaining('Offline'),
    ]);
    expect(screen.queryByText(/All caught up/)).toBeNull();
  });

  it('shows the score, and explains a link that no longer works', () => {
    board([]);
    const { unmount } = show();
    expect(screen.getByTestId('analyst-score-1')).toHaveTextContent('25');
    expect(screen.getByTestId('analyst-score-2')).toHaveTextContent('20');
    unmount();
    board([], { state: null, error: 'Unknown token', errorStatus: 403 });
    show();
    expect(screen.getByRole('alert')).toHaveTextContent('This control link is no longer valid');
  });
});
