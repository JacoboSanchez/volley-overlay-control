import { useState } from 'react';
import type { OverlayPayload } from '../../api/overlays';
import { createTournament } from '../../api/tournaments';
import type { TournamentDetail, TournamentPhaseInput } from '../../api/tournaments';
import { useAsyncRunner } from '../../hooks/useAsyncAction';
import { useI18n } from '../../i18n';
import { overlayLabel } from '../../utils/overlayLabel';
import Dialog from '../Dialog';

/** The starting shapes offered when creating a tournament. Each one only
 *  pre-fills the phase list — everything stays editable afterwards. */
export type TournamentFormat = 'list' | 'league' | 'knockout';
const FORMATS: readonly TournamentFormat[] = ['list', 'league', 'knockout'];

interface FormProps {
  overlays: OverlayPayload[];
  onClose: () => void;
  onCreated: (created: TournamentDetail) => void;
}

/** Create a tournament: its name, a format that sets up the phases, and the
 *  scoreboards whose finished matches should join it on their own. */
export default function NewTournamentDialog({ open, ...form }: FormProps & { open: boolean }) {
  return (
    <Dialog open={open} onClose={form.onClose} ariaLabelledBy="new-tournament-title">
      {/* Mounted only while open, so every opening starts from a blank form. */}
      <NewTournamentForm {...form} />
    </Dialog>
  );
}

function NewTournamentForm({ overlays, onClose, onCreated }: FormProps) {
  const { t } = useI18n();
  const [name, setName] = useState('');
  const [format, setFormat] = useState<TournamentFormat>('list');
  const [oids, setOids] = useState<string[]>([]);
  const creating = useAsyncRunner();

  /** The phases a format starts with, in playing order, named in the
   *  operator's language (the shared page shows them as typed). */
  function phasesFor(kind: TournamentFormat): TournamentPhaseInput[] {
    // Automatically added matches start in the first phase, so a league or
    // group stage fills its standings without any filing by hand.
    if (kind === 'league') {
      return [
        {
          name: t('acc.tournaments.tplLeaguePhase'),
          is_group: true,
          decides_winner: true,
          auto_add_target: true,
        },
      ];
    }
    if (kind === 'knockout') {
      return [
        { name: t('acc.tournaments.tplGroups'), is_group: true, auto_add_target: true },
        { name: t('acc.tournaments.tplSemis') },
        { name: t('acc.tournaments.tplFinal'), decides_winner: true },
      ];
    }
    return [];
  }

  const phases = phasesFor(format);
  const canSubmit = !creating.pending && name.trim().length > 0;

  function submit() {
    if (!canSubmit) return;
    void creating.run(
      async () =>
        onCreated(
          await createTournament({
            name: name.trim(),
            ...(oids.length ? { auto_add_oids: oids } : {}),
            ...(phases.length ? { phases } : {}),
          }),
        ),
      { fallback: t('acc.tournaments.errorSave') },
    );
  }

  return (
    <form
      className="acc-tdialog acc-trn-newdialog"
      onSubmit={(e) => {
        e.preventDefault();
        submit();
      }}
    >
      <h3 className="dialog-title" id="new-tournament-title">
        {t('acc.tournaments.newTournament')}
      </h3>
      {creating.error && <div className="acc-error">{creating.error}</div>}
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
      <fieldset className="acc-trn-fieldset">
        <legend>{t('acc.tournaments.formatLabel')}</legend>
        <div className="acc-tdialog-options">
          {FORMATS.map((kind) => (
            <label
              key={kind}
              className={`acc-tdialog-option${format === kind ? ' is-selected' : ''}`}
            >
              <input
                type="radio"
                name="tournament-format"
                checked={format === kind}
                onChange={() => setFormat(kind)}
              />
              <span>
                {t(`acc.tournaments.format.${kind}`)}
                <small>{t(`acc.tournaments.format.${kind}Hint`)}</small>
              </span>
            </label>
          ))}
        </div>
        <p className="acc-muted">{t('acc.tournaments.formatNote')}</p>
      </fieldset>
      {overlays.length > 0 && (
        <fieldset className="acc-trn-fieldset">
          <legend>{t('acc.tournaments.autoAddFrom')}</legend>
          {overlays.map((o) => (
            <label key={o.oid} className="acc-tdialog-check">
              <input
                type="checkbox"
                checked={oids.includes(o.oid)}
                onChange={(e) =>
                  setOids((prev) =>
                    e.target.checked ? [...prev, o.oid] : prev.filter((x) => x !== o.oid),
                  )
                }
              />
              <span>{overlayLabel(o)}</span>
            </label>
          ))}
          <p className="acc-muted">
            {t('acc.tournaments.autoAddHint')}
            {phases[0]
              ? ` ${t('acc.tournaments.autoAddFiledHint', { phase: phases[0].name })}`
              : ''}
          </p>
        </fieldset>
      )}
      <div className="acc-btn-row acc-tdialog-actions">
        <button type="button" className="acc-btn ghost" onClick={onClose}>
          {t('acc.common.cancel')}
        </button>
        <button type="submit" className="acc-btn" disabled={!canSubmit}>
          {t('acc.tournaments.create')}
        </button>
      </div>
    </form>
  );
}
