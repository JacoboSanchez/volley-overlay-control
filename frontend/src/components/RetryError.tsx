import { useI18n } from '../i18n';

/** An inline error for a load that failed, with the button that tries again. */
export default function RetryError({ message, onRetry }: { message: string; onRetry: () => void }) {
  const { t } = useI18n();
  return (
    <div className="acc-error">
      {message}{' '}
      <button type="button" className="acc-btn ghost" onClick={onRetry}>
        {t('acc.tournaments.retry')}
      </button>
    </div>
  );
}
