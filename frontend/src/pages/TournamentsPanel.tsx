import { useCallback, useEffect, useState } from 'react';
import type { OverlayPayload } from '../api/overlays';
import { listTournaments } from '../api/tournaments';
import type { Tournament } from '../api/tournaments';
import CopyField from '../components/CopyField';
import EmptyState from '../components/EmptyState';
import RetryError from '../components/RetryError';
import NewTournamentDialog from '../components/tournaments/NewTournamentDialog';
import { useI18n } from '../i18n';

/** The Reports page's "Tournaments" tab: the owner's tournaments, each with
 *  its share link, and the way to create one. Opening a tournament hands
 *  over to ``TournamentView``. */
export default function TournamentsPanel({
  overlays,
  onOpen,
}: {
  overlays: OverlayPayload[];
  onOpen: (id: number) => void;
}) {
  const { t } = useI18n();
  const [tournaments, setTournaments] = useState<Tournament[] | null>(null);
  const [creating, setCreating] = useState(false);
  const [error, setError] = useState('');

  const load = useCallback(async () => {
    setError('');
    try {
      setTournaments(await listTournaments());
    } catch {
      setTournaments([]);
      setError(t('acc.tournaments.errorLoad'));
    }
  }, [t]);

  useEffect(() => {
    void load();
  }, [load]);

  return (
    <div>
      <div className="acc-trn-toolbar">
        <p className="acc-muted">{t('acc.tournaments.intro')}</p>
        <button type="button" className="acc-btn" onClick={() => setCreating(true)}>
          {t('acc.tournaments.newTournament')}
        </button>
      </div>
      {error && <RetryError message={error} onRetry={() => void load()} />}
      {tournaments === null ? (
        <p className="acc-muted">{t('acc.common.loading')}</p>
      ) : tournaments.length === 0 ? (
        !error && <EmptyState>{t('acc.tournaments.empty')}</EmptyState>
      ) : (
        <div className="acc-trn-list">
          {tournaments.map((x) => (
            <div key={x.id} className="acc-trn-item">
              <div className="acc-trn-item-head">
                <strong>{x.name}</strong>
                <span className="acc-pill">
                  {t('acc.tournaments.matchCount', { n: x.match_count })}
                </span>
                {x.phases.length > 0 && (
                  <span className="acc-pill">
                    {t('acc.tournaments.phaseCount', { n: x.phases.length })}
                  </span>
                )}
                <button
                  type="button"
                  className="acc-btn ghost"
                  aria-label={t('acc.tournaments.openNamed', { name: x.name })}
                  onClick={() => onOpen(x.id)}
                >
                  {t('acc.common.open')}
                </button>
              </div>
              <CopyField value={x.share_url} label={t('acc.tournaments.shareTitle')} />
            </div>
          ))}
        </div>
      )}
      <NewTournamentDialog
        open={creating}
        overlays={overlays}
        onClose={() => setCreating(false)}
        onCreated={(created) => {
          setCreating(false);
          onOpen(created.id);
        }}
      />
    </div>
  );
}
