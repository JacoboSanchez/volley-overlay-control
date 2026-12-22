import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { screen, fireEvent, waitFor, act } from '@testing-library/react';
import App from '../App';
import * as appApi from '../api/app';
import * as boardApi from '../api/board';
import * as httpApi from '../api/http';
import * as overlaysApi from '../api/overlays';
import { renderWithI18n, mockGameState, mockCustomization } from './helpers';
import { HUD_AUTO_HIDE_MS } from '../constants';

vi.mock('../api/app', () => ({
  getAppConfig: vi.fn(),
}));
vi.mock('../api/board', () => ({
  initSession: vi.fn(),
  getCustomization: vi.fn(),
  getLinks: vi.fn(),
  addPoint: vi.fn(),
  amendPoint: vi.fn(),
  getAudit: vi.fn(),
  addSet: vi.fn(),
  addTimeout: vi.fn(),
  changeServe: vi.fn(),
  setScore: vi.fn(),
  setSets: vi.fn(),
  resetGame: vi.fn(),
  setVisibility: vi.fn(),
  setSimpleMode: vi.fn(),
  setSetSummary: vi.fn(),
  POINT_TYPES: ['ace', 'kill', 'block', 'opp_error'],
  ERROR_TYPES: ['other'],
  getBoardRosters: vi.fn().mockResolvedValue({ options: [], team_1: null, team_2: null }),
  getBoardGroups: vi.fn().mockResolvedValue({ groups: [], selected_id: null }),
  getBoardGroupTeams: vi.fn().mockResolvedValue({}),
  setBoardSelectedGroup: vi.fn().mockResolvedValue({ ok: true, selected_id: null }),
  getStyles: vi.fn(),
  getStyleCapabilities: vi.fn(),
  updateCustomization: vi.fn(),
}));
vi.mock('../api/http', () => ({
  ApiError: class ApiError extends Error {
    status: number;
    detail: string;
    constructor(status: number, message: string, detail?: string) {
      super(message);
      this.status = status;
      this.detail = detail || message;
    }
  },
  setControlToken: vi.fn(),
  setPublicUser: vi.fn(),
}));
vi.mock('../api/overlays', () => ({
  getOverlays: vi.fn(),
}));

vi.mock('../api/websocket', () => ({
  createWebSocket: vi.fn(() => ({
    close: vi.fn(),
    onclose: null,
    onerror: null,
  })),
}));

describe('App', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    Object.defineProperty(window, 'location', {
      value: { protocol: 'https:', host: 'localhost', search: '', href: 'https://localhost' },
      writable: true,
    });
    vi.mocked(overlaysApi.getOverlays).mockResolvedValue([]);
    vi.mocked(appApi.getAppConfig).mockResolvedValue({
      title: 'Volley Scoreboard',
      stale_set_threshold_minutes: 60,
    });
    vi.mocked(boardApi.initSession).mockResolvedValue({ success: true, state: mockGameState });
    vi.mocked(boardApi.getCustomization).mockResolvedValue(mockCustomization);
    vi.mocked(boardApi.getLinks).mockResolvedValue({ control: '', overlay: '', preview: '' });
    vi.mocked(boardApi.updateCustomization).mockResolvedValue({ success: true });
  });

  it('renders OID entry screen initially', () => {
    renderWithI18n(<App />);
    expect(screen.getByText('Volley Scoreboard')).toBeInTheDocument();
    expect(screen.getByPlaceholderText('my-overlay')).toBeInTheDocument();
  });

  it('connect button is disabled when OID input is empty', () => {
    renderWithI18n(<App />);
    const btn = screen.getByText('Connect');
    expect(btn).toBeDisabled();
  });

  it('connect button is enabled when OID input has value', () => {
    renderWithI18n(<App />);
    const input = screen.getByPlaceholderText('my-overlay');
    fireEvent.change(input, { target: { value: 'test-oid' } });
    expect(screen.getByText('Connect')).not.toBeDisabled();
  });

  it('initializes session on form submit', async () => {
    renderWithI18n(<App />);
    const input = screen.getByPlaceholderText('my-overlay');
    fireEvent.change(input, { target: { value: 'my-oid' } });
    fireEvent.submit(input.closest('form')!);

    await waitFor(() => {
      expect(boardApi.initSession).toHaveBeenCalledWith('my-oid');
    });
  });

  it('shows error message when session init fails', async () => {
    vi.mocked(boardApi.initSession).mockResolvedValue({ success: false, message: 'Invalid OID' });
    renderWithI18n(<App />);
    const input = screen.getByPlaceholderText('my-overlay');
    fireEvent.change(input, { target: { value: 'bad' } });
    fireEvent.submit(input.closest('form')!);

    await waitFor(() => {
      expect(screen.getByText('Invalid OID')).toBeInTheDocument();
    });
  });

  it('renders scoreboard after successful init', async () => {
    renderWithI18n(<App />);
    const input = screen.getByPlaceholderText('my-overlay');
    fireEvent.change(input, { target: { value: 'valid-oid' } });
    fireEvent.submit(input.closest('form')!);

    await waitFor(() => {
      expect(screen.getByTestId('team-1-sets')).toBeInTheDocument();
      expect(screen.getByTestId('team-2-sets')).toBeInTheDocument();
    });
  });

  describe('with a player roster', () => {
    beforeEach(() => {
      localStorage.setItem('volley_keyboardShortcuts', 'true');
      localStorage.setItem('volley_gestureTourSeen', 'true');
    });
    afterEach(() => localStorage.clear());

    const roster = {
      id: 1,
      team_name: 'Home',
      category: '',
      players: [{ id: 5, number: 7, name: 'Marta Ruiz', position: null, available: true }],
    };

    async function openBoard() {
      vi.mocked(boardApi.initSession).mockResolvedValue({
        success: true,
        state: { ...mockGameState, team_1: { ...mockGameState.team_1, roster_id: 1 } },
      });
      vi.mocked(boardApi.getBoardRosters).mockResolvedValue({
        options: [],
        team_1: roster,
        team_2: null,
      } as unknown as boardApi.BoardRosters);
      vi.mocked(boardApi.addPoint).mockResolvedValue({ success: true });
      renderWithI18n(<App />);
      const input = screen.getByPlaceholderText('my-overlay');
      fireEvent.change(input, { target: { value: 'oid' } });
      fireEvent.submit(input.closest('form')!);
      await screen.findByTestId('team-1-score');
      await waitFor(() => expect(boardApi.getBoardRosters).toHaveBeenCalled());
      await act(async () => {});
    }

    it('asks for the player, and ignores shortcuts meanwhile', async () => {
      await openBoard();
      fireEvent.keyDown(document, { key: 'a' });
      fireEvent.click(await screen.findByTestId('point-picker-kill'));
      // B would otherwise reopen the picker for the other team, half answered.
      fireEvent.keyDown(document, { key: 'b' });
      fireEvent.click(screen.getByTestId('point-picker-player-7'));
      await waitFor(() => expect(boardApi.addPoint).toHaveBeenCalledTimes(1));
      expect(vi.mocked(boardApi.addPoint).mock.calls[0]).toEqual([
        'oid',
        1,
        false,
        'kill',
        undefined,
        mockGameState.revision,
        5,
      ]);
    });

    it('corrects a recorded point from the history', async () => {
      const point = (ts: number, point_type: string) => ({
        ts,
        action: 'add_point',
        params: { team: 1 as const, undo: false, point_type },
      });
      const records = [point(1, 'kill'), point(2, 'opp_error')];
      vi.mocked(boardApi.getAudit).mockResolvedValue({
        oid: 'oid',
        count: 2,
        version: 1,
        records,
      } as unknown as boardApi.AuditResponse);
      vi.mocked(boardApi.amendPoint).mockResolvedValue({ success: false });
      await openBoard();
      fireEvent.click(screen.getByRole('button', { name: 'History' }));
      const row = (type: string) => screen.findByRole('button', { name: new RegExp(type) });

      // Loading the whole match must not start the session again.
      fireEvent.click(screen.getByTestId('recent-audit-unassigned'));
      await waitFor(() =>
        expect(boardApi.getAudit).toHaveBeenLastCalledWith('oid', 1000, expect.anything()),
      );
      expect(boardApi.initSession).toHaveBeenCalledTimes(1);
      fireEvent.click(screen.getByTestId('recent-audit-unassigned'));

      fireEvent.click(await row('Kill'));
      fireEvent.click(screen.getByTestId('point-picker-unassigned'));
      await waitFor(() => expect(boardApi.amendPoint).toHaveBeenCalledTimes(1));
      const { revision } = mockGameState;
      expect(boardApi.amendPoint).toHaveBeenLastCalledWith(
        'oid',
        1,
        { pointType: 'kill', errorType: undefined, playerId: null },
        revision,
      );
      // It failed: the roster may have changed, so it is read again.
      await waitFor(() => expect(boardApi.getBoardRosters).toHaveBeenCalledTimes(2));

      // The other team has no players here: say nothing about its player.
      fireEvent.click(await row('Opponent error'));
      fireEvent.click(screen.getByTestId('point-picker-opp_error'));
      await waitFor(() => expect(boardApi.amendPoint).toHaveBeenCalledTimes(2));
      expect(vi.mocked(boardApi.amendPoint).mock.calls[1]![2].playerId).toBeUndefined();
    });

    it('scores at once on a device that does not record players', async () => {
      localStorage.setItem('volley_trackPlayers', 'false');
      try {
        await openBoard();
        fireEvent.keyDown(document, { key: 'a' });
        await waitFor(() => expect(boardApi.addPoint).toHaveBeenCalledTimes(1));
        expect(screen.queryByTestId('point-picker-kill')).toBeNull();
      } finally {
        localStorage.removeItem('volley_trackPlayers');
      }
    });
  });

  it('renders predefined overlays dropdown when available', async () => {
    vi.mocked(overlaysApi.getOverlays).mockResolvedValue([
      { oid: 'overlay-1', name: 'My Overlay' },
      { oid: 'overlay-2', name: 'Other Overlay' },
    ] as unknown as overlaysApi.OverlayPayload[]);
    renderWithI18n(<App />);

    await waitFor(() => {
      expect(screen.getByText('My Overlay')).toBeInTheDocument();
      expect(screen.getByText('Other Overlay')).toBeInTheDocument();
    });
  });

  it('switches to config tab when config button clicked', async () => {
    renderWithI18n(<App />);
    const input = screen.getByPlaceholderText('my-overlay');
    fireEvent.change(input, { target: { value: 'oid' } });
    fireEvent.submit(input.closest('form')!);

    await waitFor(() => {
      expect(screen.getByTestId('config-tab-button')).toBeInTheDocument();
    });

    // Mock additional API calls that ConfigPanel makes
    vi.mocked(boardApi.getBoardGroups).mockResolvedValue({ groups: [], selected_id: null });
    vi.mocked(boardApi.getBoardGroupTeams).mockResolvedValue({});
    vi.mocked(boardApi.getStyles).mockResolvedValue([]);
    vi.mocked(boardApi.getStyleCapabilities).mockResolvedValue({});

    fireEvent.click(screen.getByTestId('config-tab-button'));

    // Owner mode: the top bar names the current board via the overlay
    // switcher instead of the static "Config" title.
    await waitFor(() => {
      expect(screen.getByTestId('overlay-switcher-trigger')).toHaveTextContent('oid');
    });
  });

  it('switches boards in place from the config panel switcher', async () => {
    vi.mocked(overlaysApi.getOverlays).mockResolvedValue([
      {
        oid: 'court-a',
        name: 'court-a',
        description: null,
      },
      {
        oid: 'court-b',
        name: 'court-b',
        description: 'Side court',
      },
    ] as unknown as overlaysApi.OverlayPayload[]);
    const replaceState = vi.spyOn(window.history, 'replaceState').mockImplementation(() => {});

    renderWithI18n(<App />);
    const input = screen.getByPlaceholderText('my-overlay');
    fireEvent.change(input, { target: { value: 'court-a' } });
    fireEvent.submit(input.closest('form')!);
    await waitFor(() => {
      expect(boardApi.initSession).toHaveBeenCalledWith('court-a');
    });

    fireEvent.click(screen.getByTestId('config-tab-button'));
    const trigger = await screen.findByTestId('overlay-switcher-trigger');
    await waitFor(() => expect(trigger).not.toBeDisabled());
    fireEvent.click(trigger);
    fireEvent.click(await screen.findByText('court-b'));

    // The session re-inits on the new oid, the URL is kept honest for
    // reloads, and the panel drops back to the scoreboard.
    await waitFor(() => {
      expect(boardApi.initSession).toHaveBeenCalledWith('court-b');
    });
    expect(replaceState).toHaveBeenCalled();
    const newUrl = String(replaceState.mock.calls.at(-1)![2]);
    expect(newUrl).toContain('oid=court-b');
    expect(screen.getByTestId('config-tab-button')).toBeInTheDocument();
    expect(localStorage.setItem).toHaveBeenCalledWith('volley_oid', 'court-b');
    replaceState.mockRestore();
  });

  it('drops the ?u param from the URL when switching boards in owner mode', async () => {
    // An owner opening their own ?u= bookmark gets upgraded to owner mode by
    // the /board route; the stale ``u`` must not survive a board switch —
    // the switched-to board may not have the public bookmark opted in.
    vi.mocked(overlaysApi.getOverlays).mockResolvedValue([
      { oid: 'court-a', name: 'court-a', description: null },
      { oid: 'court-b', name: 'court-b', description: null },
    ] as unknown as overlaysApi.OverlayPayload[]);
    Object.defineProperty(window, 'location', {
      value: {
        protocol: 'https:',
        host: 'localhost',
        search: '?u=alex&oid=court-a',
        href: 'https://localhost/board?u=alex&oid=court-a',
      },
      writable: true,
    });
    const replaceState = vi.spyOn(window.history, 'replaceState').mockImplementation(() => {});

    renderWithI18n(<App />);
    await waitFor(() => {
      expect(boardApi.initSession).toHaveBeenCalledWith('court-a');
    });

    fireEvent.click(screen.getByTestId('config-tab-button'));
    const trigger = await screen.findByTestId('overlay-switcher-trigger');
    await waitFor(() => expect(trigger).not.toBeDisabled());
    fireEvent.click(trigger);
    fireEvent.click(await screen.findByText('court-b'));

    await waitFor(() => {
      expect(boardApi.initSession).toHaveBeenCalledWith('court-b');
    });
    const newUrl = String(replaceState.mock.calls.at(-1)![2]);
    expect(newUrl).toContain('oid=court-b');
    expect(newUrl).not.toContain('u=alex');
    replaceState.mockRestore();
  });

  it('persists OID to localStorage on connect', async () => {
    renderWithI18n(<App />);
    const input = screen.getByPlaceholderText('my-overlay');
    fireEvent.change(input, { target: { value: 'persist-oid' } });
    fireEvent.submit(input.closest('form')!);

    await waitFor(() => {
      expect(localStorage.setItem).toHaveBeenCalledWith('volley_oid', 'persist-oid');
    });
  });

  it("syncs the operator's UI locale onto the overlay customization", async () => {
    // ``mockCustomization`` has no ``locale`` key; the test renders
    // under the default I18nProvider so the resolved lang is ``en``.
    // The write goes through the shared mutation queue, which snapshots
    // the revision when the queued write runs. Here it runs before the
    // first state has landed, so it goes out unconditional — a later
    // point can no longer collide with it over a shared revision.
    renderWithI18n(<App />);
    const input = screen.getByPlaceholderText('my-overlay');
    fireEvent.change(input, { target: { value: 'locale-sync-oid' } });
    fireEvent.submit(input.closest('form')!);
    await waitFor(() => {
      expect(boardApi.updateCustomization).toHaveBeenCalledWith(
        'locale-sync-oid',
        { locale: 'en' },
        undefined,
      );
    });
  });

  it('seeds initial OID from ?control= query alias', async () => {
    Object.defineProperty(window, 'location', {
      value: {
        protocol: 'https:',
        host: 'localhost',
        search: '?control=alias-oid',
        href: 'https://localhost/?control=alias-oid',
      },
      writable: true,
    });
    renderWithI18n(<App />);
    // OID seeded from the URL skips the InitScreen entirely — the
    // operator goes straight from URL → scoreboard via the
    // connecting skeleton. We assert the OID was honoured by
    // checking it reached initSession + localStorage, not by
    // digging for an InitScreen input that no longer renders.
    await waitFor(() => {
      expect(boardApi.initSession).toHaveBeenCalledWith('alias-oid');
    });
    await waitFor(() => {
      expect(localStorage.setItem).toHaveBeenCalledWith('volley_oid', 'alias-oid');
    });
  });

  it('shows the invalid-link panel (not the owner InitScreen) when a capability link fails', async () => {
    vi.mocked(boardApi.initSession).mockRejectedValue(
      new httpApi.ApiError(
        403,
        'API POST /session/init failed (403): {"detail":"Invalid or revoked control link."}',
        'Invalid or revoked control link.',
      ),
    );
    renderWithI18n(<App controlToken="revoked-token" />);
    await waitFor(() => {
      expect(screen.getByText('This control link is no longer valid')).toBeInTheDocument();
    });
    // The clean detail is surfaced, and the owner-only OID entry is absent.
    expect(screen.getByText('Invalid or revoked control link.')).toBeInTheDocument();
    expect(screen.queryByPlaceholderText('my-overlay')).not.toBeInTheDocument();
    expect(overlaysApi.getOverlays).not.toHaveBeenCalled();
  });

  it('shows a transient-outage panel (not "link revoked") when a capability init fails with a network/5xx error', async () => {
    vi.mocked(boardApi.initSession).mockRejectedValue(new Error('Failed to fetch'));
    renderWithI18n(<App controlToken="live-token" />);
    await waitFor(() => {
      expect(screen.getByText('Could not load the scoreboard')).toBeInTheDocument();
    });
    // The link is (as far as we know) fine — do not tell the operator to
    // ask the owner for a new one.
    expect(screen.queryByText('This control link is no longer valid')).not.toBeInTheDocument();
    expect(screen.getByText('Failed to fetch')).toBeInTheDocument();
  });

  it('hides an on-air recap even when the set-summary setting is off on this device', async () => {
    // Recap put on air elsewhere; this device keeps the default
    // ``setSummaryEnabled: false``.
    localStorage.clear();
    vi.mocked(boardApi.initSession).mockResolvedValue({
      success: true,
      state: { ...mockGameState, set_summary: true, set_summary_set_num: 1 },
    });
    vi.mocked(boardApi.setSetSummary).mockResolvedValue({
      success: true,
      state: { ...mockGameState, set_summary: false },
    });
    renderWithI18n(<App />);
    const input = screen.getByPlaceholderText('my-overlay');
    fireEvent.change(input, { target: { value: 'recap-oid' } });
    fireEvent.submit(input.closest('form')!);

    fireEvent.click(await screen.findByTestId('set-summary-notice-deactivate'));
    await waitFor(() => {
      expect(boardApi.setSetSummary).toHaveBeenCalledWith('recap-oid', false, expect.anything());
    });
  });

  describe('HUD auto-hide', () => {
    // Shrink the viewport below the persistent-controls breakpoint so the
    // inactivity timer is actually engaged.
    beforeEach(() => {
      Object.defineProperty(window, 'innerWidth', { configurable: true, value: 400 });
      Object.defineProperty(window, 'innerHeight', { configurable: true, value: 700 });
      vi.useFakeTimers();
    });
    afterEach(() => {
      vi.useRealTimers();
    });

    async function bootApp() {
      renderWithI18n(<App />);
      const input = screen.getByPlaceholderText('my-overlay');
      fireEvent.change(input, { target: { value: 'auto-hide-oid' } });
      fireEvent.submit(input.closest('form')!);
      await vi.waitFor(() => {
        expect(screen.getByTestId('team-1-sets')).toBeInTheDocument();
      });
    }

    it('keeps the HUD visible while the match is pending (no match_started_at)', async () => {
      vi.mocked(boardApi.initSession).mockResolvedValue({
        success: true,
        state: { ...mockGameState, match_started_at: null },
      });
      await bootApp();
      const hud = document.querySelector('.hud-controls')!;
      expect(hud.classList.contains('ui-hidden')).toBe(false);
      act(() => {
        vi.advanceTimersByTime(HUD_AUTO_HIDE_MS + 500);
      });
      expect(hud.classList.contains('ui-hidden')).toBe(false);
    });

    it('auto-hides the HUD after inactivity once the match has started', async () => {
      vi.mocked(boardApi.initSession).mockResolvedValue({
        success: true,
        state: { ...mockGameState, match_started_at: 1700000000 },
      });
      await bootApp();
      const hud = document.querySelector('.hud-controls')!;
      expect(hud.classList.contains('ui-hidden')).toBe(false);
      act(() => {
        vi.advanceTimersByTime(HUD_AUTO_HIDE_MS + 500);
      });
      expect(hud.classList.contains('ui-hidden')).toBe(true);
    });
  });
});
