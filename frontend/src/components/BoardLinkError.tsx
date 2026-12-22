import { useI18n } from '../i18n';

/**
 * A board that did not load for someone without a login. Claims that the link
 * is dead only when the server rejected the credential (401/403/404): a
 * network failure or 5xx is a transient outage, where "ask the owner for a new
 * link" would be wrong advice.
 */
export default function BoardLinkError({
  title,
  error,
  status,
}: {
  title: string;
  error: string;
  status: number | null;
}) {
  const { t } = useI18n();
  const rejected = status === 401 || status === 403 || status === 404;
  return (
    <div className="init-screen" role="alert">
      <h1 className="init-title">{title}</h1>
      <h2 className="init-label" style={{ fontSize: '1.1rem' }}>
        {rejected ? t('board.invalidLink.title') : t('board.loadError.title')}
      </h2>
      <p className="init-error">{error}</p>
      <p className="init-label">
        {rejected ? t('board.invalidLink.body') : t('board.loadError.body')}
      </p>
    </div>
  );
}
