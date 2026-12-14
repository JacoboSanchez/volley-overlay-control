import { useEffect, useState } from 'react';
import {
  addTournamentMatches,
  createTournament,
  listTournaments,
  TOURNAMENT_MATCH_CHUNK,
} from '../api/tournaments';
import type { Tournament } from '../api/tournaments';
import { useI18n } from '../i18n';
import Dialog from './Dialog';

const NEW = 'new';

export interface AddToTournamentDialogProps {
  open: boolean;
  /** The selected matches to add. */
  matchIds: string[];
  /** The scoreboard the selection came from — offered for auto-add on a new tournament. */
  oid: string;
  onClose: () => void;
  /** Fired after the matches were added; ``added`` excludes ones already in it. */
  onAdded: (tournamentName: string, added: number) => void;
}

/** Pick an existing tournament, or name a new one, for the selected matches. */
export default function AddToTournamentDialog({
  open,
  matchIds,
  oid,
  onClose,
  onAdded,
}: AddToTournamentDialogProps) {
  const { t } = useI18n();
  const [tournaments, setTournaments] = useState<Tournament[] | null>(null);
  const [choice, setChoice] = useState<string>(NEW);
  const [name, setName] = useState('');
  const [autoAdd, setAutoAdd] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    if (!open) return;
    let stale = false;
    setTournaments(null);
    setChoice(NEW);
    setName('');
    setAutoAdd(false);
    setError('');
    listTournaments()
      .then((rows) => {
        if (stale) return;
        setTournaments(rows);
        if (rows[0]) setChoice(String(rows[0].id));
      })
      .catch(() => {
        if (!stale) setTournaments([]);
      });
    return () => {
      stale = true;
    };
  }, [open]);

  const isNew = choice === NEW;
  const canSubmit = !busy && tournaments !== null && (!isNew || name.trim().length > 0);

  async function submit() {
    if (!canSubmit) return;
    setBusy(true);
    setError('');
    try {
      if (isNew) {
        const created = await createTournament({
          name: name.trim(),
          match_ids: matchIds.slice(0, TOURNAMENT_MATCH_CHUNK),
          ...(autoAdd && oid ? { auto_add_oids: [oid] } : {}),
        });
        let added = created.match_count;
        if (matchIds.length > TOURNAMENT_MATCH_CHUNK) {
          added += await addTournamentMatches(created.id, matchIds.slice(TOURNAMENT_MATCH_CHUNK));
        }
        onAdded(created.name, added);
      } else {
        const target = tournaments?.find((x) => String(x.id) === choice);
        if (!target) return;
        const added = await addTournamentMatches(target.id, matchIds);
        onAdded(target.name, added);
      }
    } catch {
      setError(t('acc.tournaments.errorAdd'));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Dialog open={open} onClose={onClose} ariaLabelledBy="add-tournament-title">
      <form
        className="acc-tdialog"
        onSubmit={(e) => {
          e.preventDefault();
          void submit();
        }}
      >
        <h3 className="dialog-title" id="add-tournament-title">
          {t('acc.tournaments.dialogTitle', { n: matchIds.length })}
        </h3>
        <p className="acc-muted">{t('acc.tournaments.dialogHint')}</p>
        {error && <div className="acc-error">{error}</div>}
        {tournaments === null ? (
          <p className="acc-muted">{t('acc.common.loading')}</p>
        ) : (
          <div className="acc-tdialog-options" role="radiogroup">
            {tournaments.map((x) => (
              <label
                key={x.id}
                className={`acc-tdialog-option${choice === String(x.id) ? ' is-selected' : ''}`}
              >
                <input
                  type="radio"
                  name="tournament"
                  checked={choice === String(x.id)}
                  onChange={() => setChoice(String(x.id))}
                />
                <span>
                  {x.name}
                  <small>{t('acc.tournaments.matchCount', { n: x.match_count })}</small>
                </span>
              </label>
            ))}
            <label className={`acc-tdialog-option${isNew ? ' is-selected' : ''}`}>
              <input
                type="radio"
                name="tournament"
                checked={isNew}
                onChange={() => setChoice(NEW)}
              />
              <span>
                {t('acc.tournaments.newOption')}
                <small>{t('acc.tournaments.newOptionHint')}</small>
              </span>
            </label>
          </div>
        )}
        {isNew && tournaments !== null && (
          <>
            <label className="acc-field">
              <span>{t('acc.tournaments.nameLabel')}</span>
              <input
                className="acc-input"
                value={name}
                maxLength={120}
                onChange={(e) => setName(e.target.value)}
                data-testid="tournament-name-input"
              />
            </label>
            {oid && (
              <label className="acc-tdialog-check">
                <input
                  type="checkbox"
                  checked={autoAdd}
                  onChange={(e) => setAutoAdd(e.target.checked)}
                />
                <span>{t('acc.tournaments.autoAddOne', { oid })}</span>
              </label>
            )}
          </>
        )}
        <div className="acc-btn-row acc-tdialog-actions">
          <button type="button" className="acc-btn ghost" onClick={onClose}>
            {t('acc.common.cancel')}
          </button>
          <button type="submit" className="acc-btn" disabled={!canSubmit}>
            {isNew ? t('acc.tournaments.createAndAdd') : t('acc.tournaments.add')}
          </button>
        </div>
      </form>
    </Dialog>
  );
}
