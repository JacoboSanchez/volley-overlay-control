import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router';
import { I18nProvider } from '../i18n';
import AccountSettingsPage from '../pages/AccountSettingsPage';

vi.mock('../auth/AuthContext', () => ({
  useAuth: () => ({
    ctx: { user: { username: 'alex', display_name: 'Alex', email: 'a@b.c', role: 'user' } },
    refresh: vi.fn(),
  }),
}));

vi.mock('../api/auth', () => ({
  updateMe: vi.fn(),
  changePassword: vi.fn(),
  deleteMe: vi.fn(),
}));
vi.mock('../api/http', () => ({
  ApiError: class ApiError extends Error {
    detail = '';
    status = 0;
  },
}));

function renderPage() {
  return render(
    <MemoryRouter>
      <I18nProvider>
        <AccountSettingsPage />
      </I18nProvider>
    </MemoryRouter>,
  );
}

describe('AccountSettingsPage language preference', () => {
  beforeEach(() => {
    localStorage.clear();
  });

  it('renders the account page in English by default with a language selector', () => {
    renderPage();
    expect(screen.getByRole('heading', { name: 'Account', level: 2 })).toBeInTheDocument();
    expect(screen.getByText('Preferences')).toBeInTheDocument();
    // The language <select> defaults to English.
    expect(screen.getByText('English')).toBeInTheDocument();
  });

  it('switches the whole account UI to the chosen language and persists it', async () => {
    renderPage();
    // Find the language selector and pick Spanish.
    const select = screen.getByRole('combobox', { name: /Language/ }) as HTMLSelectElement;
    fireEvent.change(select, { target: { value: 'es' } });

    // Account-page strings now render in Spanish…
    await waitFor(() => {
      expect(screen.getByRole('heading', { name: 'Cuenta', level: 2 })).toBeInTheDocument();
    });
    expect(screen.getByText('Preferencias')).toBeInTheDocument();
    expect(screen.getByText('Zona de peligro')).toBeInTheDocument();
    // …and the choice is saved for next time.
    expect(localStorage.getItem('volley_lang')).toBe('es');
  });

  it('saves the theme chosen for the menu and account pages', () => {
    renderPage();
    const select = screen.getByRole('combobox', { name: /Theme/ });
    expect(select).toHaveValue('auto');
    fireEvent.change(select, { target: { value: 'light' } });
    expect(select).toHaveValue('light');
    expect(localStorage.getItem('volley:account-theme')).toBe('light');
  });
});
