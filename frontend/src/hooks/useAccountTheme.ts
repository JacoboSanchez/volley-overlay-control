import { useLayoutEffect, useSyncExternalStore } from 'react';
import { useLocation } from 'react-router';
import { resolveDarkMode } from './useSettings';

/** Theme of the menu, sign-in and account pages. The control board keeps its
 *  own ``darkMode`` setting (``useSettings``); neither affects the other. */
export type AccountTheme = 'auto' | 'light' | 'dark';

export const ACCOUNT_THEMES: { value: AccountTheme; labelKey: string; icon: string }[] = [
  { value: 'auto', labelKey: 'acc.account.themeAuto', icon: 'brightness_auto' },
  { value: 'light', labelKey: 'acc.account.themeLight', icon: 'light_mode' },
  { value: 'dark', labelKey: 'acc.account.themeDark', icon: 'dark_mode' },
];

/** One value per browser, not per account: the sign-in page needs it before
 *  anyone is signed in. Deliberately not ``volley_*``, which the account
 *  storage migration moves into the first account and deletes. */
export const ACCOUNT_THEME_KEY = 'volley:account-theme';

const listeners = new Set<() => void>();
// Holds the choice for this page view when localStorage is unavailable.
let unsaved: AccountTheme | null = null;

function readTheme(): AccountTheme {
  if (unsaved) return unsaved;
  try {
    const stored = localStorage.getItem(ACCOUNT_THEME_KEY);
    return stored === 'light' || stored === 'dark' ? stored : 'auto';
  } catch {
    return 'auto';
  }
}

export function setAccountTheme(theme: AccountTheme): void {
  try {
    localStorage.setItem(ACCOUNT_THEME_KEY, theme);
    unsaved = null;
  } catch {
    unsaved = theme;
  }
  listeners.forEach((notify) => notify());
}

function subscribe(notify: () => void): () => void {
  listeners.add(notify);
  window.addEventListener('storage', notify);
  return () => {
    listeners.delete(notify);
    window.removeEventListener('storage', notify);
  };
}

export function useAccountTheme(): AccountTheme {
  return useSyncExternalStore(subscribe, readTheme);
}

export function isAccountRoute(pathname: string): boolean {
  return pathname.replace(/\/+$/, '') !== '/board';
}

export function applyAccountTheme(theme: AccountTheme = readTheme()): void {
  const dark = resolveDarkMode(theme === 'auto' ? 'auto' : theme === 'dark');
  document.documentElement.classList.toggle('light', !dark);
}

/** Keeps the root ``light`` class on the account theme everywhere but on
 *  /board, where ``SettingsProvider`` owns it. */
export function AccountThemeRoot(): null {
  const theme = useAccountTheme();
  const active = isAccountRoute(useLocation().pathname);

  useLayoutEffect(() => {
    if (!active) return undefined;
    applyAccountTheme(theme);
    if (theme !== 'auto' || typeof window.matchMedia !== 'function') return undefined;
    const query = window.matchMedia('(prefers-color-scheme: dark)');
    const onChange = () => applyAccountTheme(theme);
    query.addEventListener('change', onChange);
    return () => query.removeEventListener('change', onChange);
  }, [theme, active]);

  return null;
}
