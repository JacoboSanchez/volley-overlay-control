import { ACCOUNT_THEMES, setAccountTheme, useAccountTheme } from '../hooks/useAccountTheme';
import { useI18n } from '../i18n';

/** Theme switch for the pages without a menu (sign-in, sign-up…). Shows the
 *  theme in use; each click moves to the next one. */
export default function AccountThemeButton() {
  const { t } = useI18n();
  const theme = useAccountTheme();
  const index = ACCOUNT_THEMES.findIndex(({ value }) => value === theme);
  const current = ACCOUNT_THEMES[index];
  const next = ACCOUNT_THEMES[(index + 1) % ACCOUNT_THEMES.length];
  if (!current || !next) return null;
  const label = `${t('acc.account.theme')}: ${t(current.labelKey)}`;
  return (
    <button
      type="button"
      className="acc-theme-btn"
      title={label}
      aria-label={label}
      onClick={() => setAccountTheme(next.value)}
    >
      <span className="material-icons" aria-hidden="true">
        {current.icon}
      </span>
    </button>
  );
}
