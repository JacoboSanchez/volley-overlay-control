import {
  createContext,
  useContext,
  useState,
  useCallback,
  useEffect,
  useMemo,
  type ReactNode,
} from 'react';
import { TEAM_A_COLOR, TEAM_B_COLOR } from '../theme';
import { defaultKeyboardShortcutsEnabled } from './useKeyboardShortcuts';
import {
  getScopedItem,
  setScopedItem,
  storagePrefix,
  useStorageScope,
  type StorageScope,
} from '../storage/ScopedStorage';

/**
 * Theme preference. ``'auto'`` follows the OS ``prefers-color-scheme``
 * media query and updates live as the OS preference changes. ``true``
 * forces dark mode; ``false`` forces light mode.
 */
export type ThemePreference = boolean | 'auto';

export interface Settings {
  darkMode: ThemePreference;
  followTeamColors: boolean;
  showIcon: boolean;
  iconOpacity: number;
  autoSimple: boolean;
  autoSimpleOnTimeout: boolean;
  showPreview: boolean;
  selectedFont: string;
  team1BtnColor: string;
  team1BtnText: string;
  team2BtnColor: string;
  team2BtnText: string;
  autoHide: boolean;
  autoHideSeconds: number;
  /**
   * Haptic feedback toggle. When ``true`` the operator's device
   * vibrates briefly on confirmed double-tap-undo gestures and on
   * set / match / finished transitions. Defaults to ``false`` so a
   * fresh install doesn't surprise the operator with vibration on
   * the first scoring tap; the toggle in GeneralSection opts in.
   * Devices without ``navigator.vibrate`` (desktop browsers, iOS
   * Safari pre-18.4) no-op silently regardless of the toggle.
   */
  haptics: boolean;
  /**
   * Whether the operator has dismissed the first-use gesture tour.
   * Persists across sessions so the coachmark only fires once per
   * device/profile by default. The Behavior section exposes a
   * "Replay tour" affordance that flips this back to ``false``.
   */
  gestureTourSeen: boolean;
  /**
   * Keyboard shortcuts for the scoreboard operator (A/B = add point,
   * Z = undo, 1/2 = serve, Q/P = timeout, Space = start, H = toggle
   * overlay, S = simple mode, ? = help). Default ON for fine-pointer
   * devices (mouse / keyboard), OFF for coarse-pointer (touch-only)
   * so accidental keystrokes on tablets with a screen keyboard don't
   * score points.
   */
  keyboardShortcuts: boolean;
  /**
   * Feature flag for the "set summary overlay" — a recap panel that
   * replaces the scoreboard between sets in OBS. Default OFF: the
   * toggle button is hidden in ``ControlButtons`` until the operator
   * opts in from the config panel. Existing setups don't get a
   * surprise extra button.
   */
  setSummaryEnabled: boolean;
  /**
   * When ``setSummaryEnabled`` is on, fire the recap automatically
   * after each set transition. Off by default so the operator opts in
   * explicitly — auto-pilot behaviour is surprising for someone used
   * to driving the recap by hand.
   */
  autoShowSetSummary: boolean;
  /**
   * Seconds to wait between a set ending and the recap appearing —
   * gives the broadcast camera time to linger on the players' reaction
   * before the overlay covers them. ``0`` skips the wait.
   */
  autoShowSetSummaryDelay: number;
  /**
   * Seconds the recap stays visible before auto-dismissing. The
   * dismiss is also cut short the moment play resumes (a new point in
   * the next set yields back to the live scoreboard immediately).
   */
  autoShowSetSummaryDuration: number;
  /**
   * Opt-in per-point classification. When ``true`` a tap on a score
   * button opens a quick picker (ace / kill / block / opponent error /
   * quick point) instead of scoring immediately, so the operator can
   * tag how the rally was won. Default OFF — the fast tap-to-score
   * flow is unchanged for everyone who doesn't opt in.
   */
  trackPointTypes: boolean;
  /**
   * When ``trackPointTypes`` is on, expand "opponent error" into a
   * second step that classifies the specific cause (serve / attack /
   * reception / setting / defense / ball-handling / net / position /
   * other). No effect while ``trackPointTypes`` is off. Default OFF.
   */
  extendedErrorTracking: boolean;
  /**
   * Ask which player was involved in each point. Only matters while a team
   * of the board has a player roster; it also asks for the point type, which
   * decides whose player it is. Default ON: choosing a roster is the opt-in.
   */
  trackPlayers: boolean;
  /**
   * Show an "on-air" indicator on the control bar that lights when at
   * least one OBS browser source or spectator is connected to this
   * overlay's output. Lets the operator confirm the scoreboard is
   * actually reaching the stream. Default OFF (opt-in).
   */
  showOnAir: boolean;
  /**
   * Show a "View match report" button on the board when a match
   * finishes, linking straight to its archived report. Default ON.
   */
  showReportLink: boolean;
}

const DEFAULTS: Settings = {
  darkMode: 'auto',
  followTeamColors: false,
  showIcon: false,
  iconOpacity: 50,
  autoSimple: false,
  autoSimpleOnTimeout: false,
  showPreview: true,
  selectedFont: 'Default',
  team1BtnColor: TEAM_A_COLOR,
  team1BtnText: '#ffffff',
  team2BtnColor: TEAM_B_COLOR,
  team2BtnText: '#ffffff',
  autoHide: false,
  autoHideSeconds: 5,
  haptics: false,
  gestureTourSeen: false,
  keyboardShortcuts: defaultKeyboardShortcutsEnabled(),
  setSummaryEnabled: false,
  autoShowSetSummary: false,
  autoShowSetSummaryDelay: 5,
  autoShowSetSummaryDuration: 15,
  trackPointTypes: false,
  extendedErrorTracking: false,
  trackPlayers: true,
  showOnAir: false,
  showReportLink: true,
};

/**
 * Resolve a :class:`ThemePreference` to a concrete boolean.
 * ``'auto'`` consults ``prefers-color-scheme`` (defaulting to dark when
 * the media query is unavailable, e.g. SSR or test environments).
 */
export function resolveDarkMode(pref: ThemePreference): boolean {
  if (pref === 'auto') {
    if (typeof window === 'undefined' || typeof window.matchMedia !== 'function') {
      return true;
    }
    return window.matchMedia('(prefers-color-scheme: dark)').matches;
  }
  return pref;
}

function readAll(scope: StorageScope): Settings {
  const result: Settings = { ...DEFAULTS };
  for (const key of Object.keys(DEFAULTS) as Array<keyof Settings>) {
    try {
      const v = getScopedItem(scope, key);
      // JSON.parse returns ``any``; we route through Object.assign rather
      // than a mutating index assignment so we avoid the ``as unknown as``
      // double-cast the previous version needed to bypass keyof Settings's
      // write-side narrowness.
      if (v !== null) Object.assign(result, { [key]: JSON.parse(v) });
    } catch {
      /* use default */
    }
  }
  return result;
}

export type SetSetting = <K extends keyof Settings>(key: K, value: Settings[K]) => void;

export interface SettingsContextValue {
  settings: Settings;
  setSetting: SetSetting;
}

const SettingsContext = createContext<SettingsContextValue | undefined>(undefined);

export function SettingsProvider({ children }: { children: ReactNode }) {
  const storageScope = useStorageScope();
  const [settings, setSettings] = useState<Settings>(() => readAll(storageScope));

  const setSetting = useCallback<SetSetting>(
    (key, value) => {
      setSettings((prev) => {
        if (prev[key] === value) return prev;
        try {
          setScopedItem(storageScope, key, JSON.stringify(value));
        } catch (e) {
          console.warn('Failed to save setting ' + String(key) + ':', e);
        }
        return { ...prev, [key]: value };
      });
    },
    [storageScope],
  );

  useEffect(() => {
    setSettings(readAll(storageScope));
  }, [storageScope]);

  useEffect(() => {
    function onStorage(e: StorageEvent) {
      if (e.key === null || e.key.startsWith(storagePrefix(storageScope))) {
        setSettings(readAll(storageScope));
      }
    }
    window.addEventListener('storage', onStorage);
    return () => window.removeEventListener('storage', onStorage);
  }, [storageScope]);

  useEffect(() => {
    const apply = () => {
      const isDark = resolveDarkMode(settings.darkMode);
      document.documentElement.classList.toggle('light', !isDark);
    };
    apply();

    if (
      settings.darkMode !== 'auto' ||
      typeof window === 'undefined' ||
      typeof window.matchMedia !== 'function'
    ) {
      return;
    }

    const mql = window.matchMedia('(prefers-color-scheme: dark)');
    mql.addEventListener('change', apply);
    return () => mql.removeEventListener('change', apply);
  }, [settings.darkMode]);

  const value = useMemo(() => ({ settings, setSetting }), [settings, setSetting]);

  return <SettingsContext.Provider value={value}>{children}</SettingsContext.Provider>;
}

export function useSettings(): SettingsContextValue {
  const ctx = useContext(SettingsContext);
  if (!ctx) throw new Error('useSettings must be used within a SettingsProvider');
  return ctx;
}

export { DEFAULTS as SETTINGS_DEFAULTS };
