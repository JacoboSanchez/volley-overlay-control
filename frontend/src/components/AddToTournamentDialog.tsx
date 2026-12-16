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
  /** Fired when a new tournament was created but not every match made it in. */
  onPartial?: () => void;
}

/** Pick an existing tournament, or name a new one, for the selected matches. */
export default function AddToTournamentDialog({
  open,
  matchIds,
  oid,
  onClose,
  onAdded,
  onPartial,
}: AddToTournamentDialogProps) {
  const { t } = useI18n();
  const [tournaments, setTournaments] = useState<Tournament[] | null>(null);
  const [choice, setChoice] = useState<string>(NEW);
  const [name, setName] = useState('');
  const [autoAdd, setAutoAdd] = useState(false);
  // '' = no phase, otherwise a phase id of the chosen tournament.
  const [phase, setPhase] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  // A failed list load is not "no tournaments": offering only "New" would
  // invite a duplicate of one that already exists.
  const [loadFailed, setLoadFailed] = useState(false);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    if (!open) return;
    setChoice(NEW);
    setName('');
    setAutoAdd(false);
    setPhase('');
    setError('');
  }, [open]);

  useEffect(() => {
    if (!open) return;
    let stale = false;
    setTournaments(null);
    setLoadFailed(false);
    listTournaments()
      .then((rows) => {
        if (stale) return;
        setTournaments(rows);
        if (rows[0]) setChoice(String(rows[0].id));
      })
      .catch(() => {
        if (!stale) setLoadFailed(true);
      });
    return () => {
      stale = true;
    };
  }, [open, attempt]);

  const isNew = choice === NEW;
  const chosen = tournaments?.find((x) => String(x.id) === choice);
  // A phase id belongs to one tournament: ignore one left over from another.
  const activePhase = chosen?.phases.some((p) => String(p.id) === phase) ? phase : '';
  const canSubmit = !busy && tournaments !== null && (!isNew || name.trim().length > 0);

  /** The tournament exists but the follow-up chunk failed: select it, so the
   *  retry adds the rest (already-added matches are skipped) instead of
   *  creating a second tournament with the same name. */
  function onPartialFailure(created: Tournament) {
    setTournaments((rows) => [created, ...(rows ?? []).filter((x) => x.id !== created.id)]);
    setChoice(String(created.id));
    setError(t('acc.tournaments.errorPartial', { name: created.name }));
    onPartial?.();
  }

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
          try {
            added += await addTournamentMatches(created.id, matchIds.slice(TOURNAMENT_MATCH_CHUNK));
          } catch {
            onPartialFailure(created);
            return;
          }
        }
        onAdded(created.name, added);
      } else {
        if (!chosen) return;
        const added = await addTournamentMatches(
          chosen.id,
          matchIds,
          activePhase ? Number(activePhase) : null,
        );
        onAdded(chosen.name, added);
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
        {loadFailed ? (
          <div className="acc-error">
            {t('acc.tournaments.errorLoad')}{' '}
            <button
              type="button"
              className="acc-btn ghost"
              onClick={() => setAttempt((n) => n + 1)}
            >
              {t('acc.tournaments.retry')}
            </button>
          </div>
        ) : tournaments === null ? (
          <p className="acc-muted">{t('acc.common.loading')}</p>
        ) : (
          <div
            className="acc-tdialog-options"
            role="radiogroup"
            aria-labelledby="add-tournament-title"
          >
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
        {chosen && chosen.phases.length > 0 && (
          <label className="acc-field">
            <span>{t('acc.tournaments.fileUnder')}</span>
            <select
              className="acc-input"
              value={activePhase}
              onChange={(e) => setPhase(e.target.value)}
              data-testid="add-tournament-phase"
            >
              <option value="">{t('acc.tournaments.phaseNone')}</option>
              {chosen.phases.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}
                </option>
              ))}
            </select>
          </label>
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
