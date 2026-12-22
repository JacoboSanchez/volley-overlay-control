import { act, fireEvent, render, screen } from '@testing-library/react';
import { Link, MemoryRouter } from 'react-router';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import AccountThemeButton from '../components/AccountThemeButton';
import {
  ACCOUNT_THEME_KEY,
  AccountThemeRoot,
  applyAccountTheme,
  setAccountTheme,
} from '../hooks/useAccountTheme';
import { I18nProvider } from '../i18n';
import { migrateLegacyStorage } from '../storage/ScopedStorage';

const root = document.documentElement;
const isLight = () => root.classList.contains('light');

function setOsDark(dark: boolean) {
  const handlers = new Set<() => void>();
  const query = {
    matches: dark,
    addEventListener: (_: string, fn: () => void) => handlers.add(fn),
    removeEventListener: (_: string, fn: () => void) => handlers.delete(fn),
  };
  vi.stubGlobal('matchMedia', () => query);
  return (next: boolean) => {
    query.matches = next;
    handlers.forEach((fn) => fn());
  };
}

function renderAt(path: string) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <I18nProvider>
        <AccountThemeRoot />
        <AccountThemeButton />
        <Link to="/teams">teams</Link>
      </I18nProvider>
    </MemoryRouter>,
  );
}

describe('account theme', () => {
  beforeEach(() => {
    localStorage.clear();
    root.classList.remove('light');
  });
  afterEach(() => {
    vi.unstubAllGlobals();
    root.classList.remove('light');
  });

  it('follows the browser by default, also when it changes', () => {
    const change = setOsDark(false);
    renderAt('/login');
    expect(isLight()).toBe(true);
    act(() => change(true));
    expect(isLight()).toBe(false);
  });

  it('cycles auto, light, dark and saves the choice', () => {
    setOsDark(true);
    renderAt('/login');
    const button = screen.getByRole('button', { name: 'Theme: Automatic' });
    fireEvent.click(button);
    expect(button).toHaveAccessibleName('Theme: Light');
    expect(isLight()).toBe(true);
    expect(localStorage.getItem(ACCOUNT_THEME_KEY)).toBe('light');
    fireEvent.click(button);
    expect(button).toHaveAccessibleName('Theme: Dark');
    expect(isLight()).toBe(false);
    fireEvent.click(button);
    expect(button).toHaveAccessibleName('Theme: Automatic');
  });

  it('leaves the board alone and takes over again on leaving it', () => {
    setOsDark(true);
    root.classList.add('light'); // The board's own setting.
    renderAt('/board?oid=demo');
    act(() => setAccountTheme('dark'));
    expect(isLight()).toBe(true);
    fireEvent.click(screen.getByText('teams'));
    expect(isLight()).toBe(false);
  });

  it('ignores the board preference and an unknown stored value', () => {
    setOsDark(true);
    localStorage.setItem('volley_darkMode', 'false');
    localStorage.setItem(ACCOUNT_THEME_KEY, 'sepia');
    applyAccountTheme();
    expect(isLight()).toBe(false);
  });

  it('survives the migration of browser settings into the first account', () => {
    setAccountTheme('light');
    migrateLegacyStorage('user:1');
    expect(localStorage.getItem(ACCOUNT_THEME_KEY)).toBe('light');
  });
});
