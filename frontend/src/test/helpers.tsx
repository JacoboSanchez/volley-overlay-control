import { type ReactElement, type ReactNode } from 'react';
import { render, waitFor, type RenderOptions } from '@testing-library/react';
import { I18nProvider } from '../i18n';
import { SettingsProvider } from '../hooks/useSettings';
import type { GameState } from '../api/board';
import {
  BoardContextProvider,
  type BoardActionsValue,
  type BoardLayoutValue,
  type BoardStateValue,
  type BoardThemeValue,
} from '../board/BoardContexts';

// Use the ``wrapper`` option (rather than wrapping ``ui`` inline) so the
// providers are re-applied by ``rerender`` too — otherwise a rerender drops
// the I18n/Settings context and any component calling ``useI18n`` throws.
export function renderWithI18n(ui: ReactElement, options: Omit<RenderOptions, 'wrapper'> = {}) {
  const Wrapper = ({ children }: { children: ReactNode }) => (
    <I18nProvider>
      <SettingsProvider>{children}</SettingsProvider>
    </I18nProvider>
  );
  return render(ui, { wrapper: Wrapper, ...options });
}

export const mockGameState: GameState = {
  revision: 3,
  controller_count: 1,
  team_1: {
    sets: 1,
    timeouts: 1,
    timeouts_by_set: { set_1: 0, set_2: 1 },
    serving: true,
    scores: { set_1: 25, set_2: 12 },
  },
  team_2: {
    sets: 0,
    timeouts: 0,
    timeouts_by_set: { set_1: 0, set_2: 0 },
    serving: false,
    scores: { set_1: 20, set_2: 10 },
  },
  visible: true,
  simple_mode: false,
  match_finished: false,
  current_set: 1,
  serve: '1',
  config: { sets_limit: 5, points_limit: 25 },
  can_undo: false,
  set_summary: false,
  set_summary_set_num: null,
  set_summary_style: 'brand_ledger',
  sides_swapped: false,
  auto_swap_sides: false,
  obs_clients: 0,
  last_match_id: null,
};

export const mockCustomization = {
  'Team 1 Name': 'Home',
  'Team 1 Color': '#0000ff',
  'Team 1 Text Color': '#ffffff',
  'Team 1 Logo': '',
  'Team 2 Name': 'Away',
  'Team 2 Color': '#ff0000',
  'Team 2 Text Color': '#ffffff',
  'Team 2 Logo': '',
  Logos: 'true',
  Gradient: 'false',
  'Color 1': '#2a2f35',
  'Text Color 1': '#ffffff',
  'Color 2': '#ffffff',
  'Text Color 2': '#2a2f35',
  Height: 10,
  Width: 30,
  'Left-Right': -33,
  'Up-Down': -41.1,
};

const noop = () => {};

export interface BoardContextOverrides {
  state?: Omit<Partial<BoardStateValue>, 'state'> & { state?: GameState };
  actions?: Partial<BoardActionsValue>;
  theme?: Partial<BoardThemeValue>;
  layout?: Partial<BoardLayoutValue>;
}

/** Default board contexts for focused component tests. */
export function boardContextValues(overrides: BoardContextOverrides = {}) {
  const state: BoardStateValue = {
    state: mockGameState,
    confirmedState: mockGameState,
    customization: mockCustomization,
    currentSet: 1,
    setsLimit: 5,
    simpleMode: false,
    matchFinished: false,
    sidesSwapped: false,
    previewData: null,
    showPreview: false,
    setSummaryEnabled: false,
    showOnAir: true,
    showReportLink: true,
    recentEvents: [],
    ...overrides.state,
  };
  const actions: BoardActionsValue = {
    onAddPoint: noop,
    onAddSet: noop,
    onAddTimeout: noop,
    onChangeServe: noop,
    onDoubleTapScore: noop,
    onDoubleTapTimeout: noop,
    onLongPressScore: noop,
    onLongPressSet: noop,
    onSwapSides: noop,
    onToggleVisibility: noop,
    onToggleSimpleMode: noop,
    onUndoLast: noop,
    onTogglePreview: noop,
    onToggleSetSummary: noop,
    onStartMatch: noop,
    onReset: noop,
    onOpenConfig: noop,
    onOpenShare: noop,
    onOpenHistory: noop,
    onToggleControls: noop,
    ...overrides.actions,
  };
  const theme: BoardThemeValue = {
    btnColorA: '#2196f3',
    btnTextA: '#ffffff',
    btnColorB: '#f44336',
    btnTextB: '#ffffff',
    iconLogoA: null,
    iconLogoB: null,
    iconOpacity: 50,
    fontStyle: { fontFamily: undefined, fontScale: 1, fontOffsetY: 0, fontOffsetX: 0 },
    ...overrides.theme,
  };
  const layout: BoardLayoutValue = {
    isPortrait: false,
    buttonSize: 150,
    compactLandscape: false,
    showControls: true,
    ...overrides.layout,
  };
  return { state, actions, theme, layout };
}

export function renderWithBoard(
  ui: ReactElement,
  overrides: BoardContextOverrides = {},
  options: Omit<RenderOptions, 'wrapper'> = {},
) {
  const values = boardContextValues(overrides);
  return renderWithI18n(<BoardContextProvider {...values}>{ui}</BoardContextProvider>, options);
}

/** The cell of day *n* in an open ``MatchCalendar`` (its accessible name is
 *  the whole localized date, so tests go by the number it shows). */
export function calendarDay(n: number): HTMLElement {
  const cell = [...document.querySelectorAll<HTMLElement>('button.acc-cal-cell')].find(
    (b) => b.textContent === String(n),
  );
  if (!cell) throw new Error(`The calendar shows no day ${n}`);
  return cell;
}

export function findCalendarDay(n: number): Promise<HTMLElement> {
  return waitFor(() => calendarDay(n));
}
