import { useI18n } from '../i18n';

/** Previous / "Page x of y" / Next for a paged list. Renders nothing when
 *  there is only one page. `page` is zero-based. */
export default function Pager({
  page,
  pageCount,
  onPage,
  className = '',
}: {
  page: number;
  pageCount: number;
  onPage: (page: number) => void;
  className?: string;
}) {
  const { t } = useI18n();
  if (pageCount <= 1) return null;
  return (
    <div className={`acc-row acc-pager${className ? ` ${className}` : ''}`}>
      <button
        type="button"
        className="acc-btn ghost"
        disabled={page <= 0}
        onClick={() => onPage(page - 1)}
      >
        {t('acc.reports.prevPage')}
      </button>
      <span className="acc-muted">
        {t('acc.reports.pageOf', { page: page + 1, pages: pageCount })}
      </span>
      <button
        type="button"
        className="acc-btn ghost"
        disabled={page >= pageCount - 1}
        onClick={() => onPage(page + 1)}
      >
        {t('acc.reports.nextPage')}
      </button>
    </div>
  );
}
