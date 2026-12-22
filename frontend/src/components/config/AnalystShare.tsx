import { Suspense, lazy, useEffect, useState } from 'react';
import * as api from '../../api/overlays';
import { useI18n } from '../../i18n';
import { writeToClipboard } from '../../utils/clipboard';
import { analystUrl } from '../../utils/links';
import Dialog from '../Dialog';

const QrCode = lazy(() => import('../QrCode'));

/** The analyst link that opens without a login, or ``null`` while unknown.
 *
 *  A no-login board is already at such an address. The owner's address only
 *  works for the owner, so theirs comes from the board's control link. */
function useAnalystLink(oid: string | undefined, operator: boolean) {
  const [controlUrl, setControlUrl] = useState<string | null>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    setControlUrl(null);
    setFailed(false);
    if (operator) return undefined;
    let current = true;
    api
      .getOverlays()
      .then((rows) => rows.find((row) => row.oid === oid)?.control_url)
      .catch(() => null)
      .then((url) => {
        if (!current) return;
        setControlUrl(url ?? null);
        setFailed(!url);
      });
    return () => {
      current = false;
    };
  }, [oid, operator]);
  const base = operator ? window.location.href : controlUrl;
  return { link: base && analystUrl(base), failed };
}

export interface AnalystShareProps {
  oid?: string | undefined;
  /** Opened through a no-login link rather than by the signed-in owner. */
  operator?: boolean;
}

/** Hands the analyst's screen to a second person, or opens it here. */
export default function AnalystShare({ oid, operator = false }: AnalystShareProps) {
  const { t } = useI18n();
  const { link, failed } = useAnalystLink(oid, operator);
  const [copied, setCopied] = useState(false);
  const [showQr, setShowQr] = useState(false);
  const title = t('behavior.analyst.title');

  const copy = async () => {
    if (!link) return;
    await writeToClipboard(link);
    setCopied(true);
    setTimeout(() => setCopied(false), 1500);
  };
  const share = () => {
    // Rejects when the person closes the menu; copying stays at hand.
    if (link) navigator.share({ title, url: link }).catch(() => {});
  };

  return (
    <section className="analyst-share" aria-labelledby="analyst-share-title">
      <h4 id="analyst-share-title">{title}</h4>
      <p className="config-help-text">{t('behavior.analyst.description')}</p>
      <div className="analyst-share-actions">
        {!failed && (
          <>
            {typeof navigator.share === 'function' && (
              <button type="button" className="config-inline-btn" disabled={!link} onClick={share}>
                <span className="material-icons" aria-hidden="true">
                  share
                </span>
                {t('behavior.analyst.share')}
              </button>
            )}
            <button type="button" className="config-inline-btn" disabled={!link} onClick={copy}>
              <span className="material-icons" aria-hidden="true">
                {copied ? 'check' : 'content_copy'}
              </span>
              <span aria-live="polite">
                {copied ? t('acc.common.copied') : t('behavior.analyst.copy')}
              </span>
            </button>
            <button
              type="button"
              className="config-inline-btn"
              disabled={!link}
              onClick={() => setShowQr(true)}
            >
              <span className="material-icons" aria-hidden="true">
                qr_code
              </span>
              {t('behavior.analyst.qr')}
            </button>
          </>
        )}
        <a
          className="config-inline-btn"
          href={analystUrl(window.location.href, oid)}
          target="_blank"
          rel="noreferrer"
        >
          <span className="material-icons" aria-hidden="true">
            open_in_new
          </span>
          {t('behavior.analyst.open')}
        </a>
      </div>
      <p className="config-help-text" role={failed ? 'alert' : undefined}>
        {t(failed ? 'behavior.analyst.noLink' : 'behavior.analyst.warning')}
      </p>
      {link && (
        <Dialog open={showQr} onClose={() => setShowQr(false)} ariaLabelledBy="analyst-qr-title">
          <h3 className="dialog-title" id="analyst-qr-title">
            {title}
          </h3>
          <Suspense fallback={<div className="qr-code" />}>
            <QrCode value={link} label={t('behavior.analyst.qr')} />
          </Suspense>
          <p className="config-help-text qr-hint">{t('behavior.analyst.qrHint')}</p>
          <div className="dialog-actions">
            <button className="dialog-btn dialog-btn-cancel" onClick={() => setShowQr(false)}>
              <span className="material-icons" aria-hidden="true">
                close
              </span>
              {t('links.close')}
            </button>
          </div>
        </Dialog>
      )}
    </section>
  );
}
