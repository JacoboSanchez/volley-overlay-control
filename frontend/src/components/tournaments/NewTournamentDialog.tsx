import { useState } from 'react';
import type { OverlayPayload } from '../../api/overlays';
import { createTournament } from '../../api/tournaments';
import type { TournamentDetail } from '../../api/tournaments';
import { useAsyncRunner } from '../../hooks/useAsyncAction';
import { useI18n } from '../../i18n';
import { overlayLabel } from '../../utils/overlayLabel';
import Dialog from '../Dialog';

interface FormProps {
  overlays: OverlayPayload[];
  onClose: () => void;
  onCreated: (created: TournamentDetail) => void;
}

/** Create a tournament: its name and the scoreboards whose finished matches
 *  should join it on their own. Phases are set up afterwards, in its view. */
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
  const [oids, setOids] = useState<string[]>([]);
  const creating = useAsyncRunner();

  const canSubmit = !creating.pending && name.trim().length > 0;

  function submit() {
    if (!canSubmit) return;
    void creating.run(
      async () =>
        onCreated(
          await createTournament({
            name: name.trim(),
            ...(oids.length ? { auto_add_oids: oids } : {}),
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
          <p className="acc-muted">{t('acc.tournaments.autoAddHint')}</p>
        </fieldset>
      )}
      <div className="acc-btn-row acc-tdialog-actions">
        <button type="button" className="acc-btn ghost" onClick={onClose}>
          {t('acc.common.cancel')}
        </button>
        {/* Not ``disabled``: a failed submit must not drop keyboard focus. */}
        <button type="submit" className="acc-btn" aria-disabled={!canSubmit}>
          {t('acc.tournaments.create')}
        </button>
      </div>
    </form>
  );
}
