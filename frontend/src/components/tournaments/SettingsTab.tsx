import { useEffect, useState } from 'react';
import type { OverlayPayload } from '../../api/overlays';
import { deleteTournament, regenerateTournamentLink } from '../../api/tournaments';
import { useI18n } from '../../i18n';
import { overlayLabel } from '../../utils/overlayLabel';
import { useConfirm } from '../ConfirmProvider';
import CopyField from '../CopyField';
import { useToast } from '../Toast';
import PhaseSelect from './PhaseSelect';
import type { TournamentTabProps } from './shared';

/** The share link, the scoreboards that feed the tournament on their own
 *  (and the phase those matches are filed under), its name, and deleting it. */
export default function SettingsTab({
  detail,
  busy,
  run,
  reload,
  update: save,
  apply,
  overlays,
  onDeleted,
}: TournamentTabProps & {
  overlays: OverlayPayload[];
  onDeleted: () => void;
}) {
  const { t } = useI18n();
  const { toast } = useToast();
  const confirm = useConfirm();
  const [draftName, setDraftName] = useState(detail.name);
  useEffect(() => setDraftName(detail.name), [detail.name]);
  const followed = new Set(detail.auto_add_oids);
  const nameChanged = draftName.trim().length > 0 && draftName.trim() !== detail.name;

  function update(body: Parameters<typeof save>[0], done?: () => void) {
    void run(async () => {
      await save(body);
      done?.();
    });
  }

  async function onRegenerate() {
    if (busy) return;
    const ok = await confirm({
      title: t('acc.tournaments.confirmRegenTitle'),
      message: t('acc.tournaments.confirmRegenMsg'),
      confirmLabel: t('acc.tournaments.regenerate'),
      danger: true,
    });
    if (!ok) return;
    void run(async () => {
      apply(await regenerateTournamentLink(detail.id));
      await reload();
      toast(t('acc.tournaments.toastRegenerated'));
    });
  }

  async function onDelete() {
    if (busy) return;
    const ok = await confirm({
      title: t('acc.tournaments.confirmDeleteTitle'),
      message: t('acc.tournaments.confirmDeleteMsg'),
      confirmLabel: t('acc.common.delete'),
      danger: true,
    });
    if (!ok) return;
    void run(async () => {
      await deleteTournament(detail.id);
      onDeleted();
    });
  }

  return (
    <div className="acc-trn-cards">
      <section className="acc-overlay-panel acc-trn-card-wide">
        <h3>{t('acc.tournaments.shareTitle')}</h3>
        <p className="acc-muted">{t('acc.tournaments.shareHint')}</p>
        <div className="acc-tshare-row">
          <CopyField value={detail.share_url} label={t('acc.tournaments.shareTitle')} />
          <a className="acc-btn ghost" href={detail.share_url} target="_blank" rel="noreferrer">
            {t('acc.common.open')}
          </a>
        </div>
        <div className="acc-tshare-foot">
          <span className="acc-trn-permanent">
            <span className="acc-pill is-on">{t('acc.tournaments.permanent')}</span>
            <span className="acc-muted">{t('acc.tournaments.permanentHint')}</span>
          </span>
          <button
            type="button"
            className="acc-btn ghost"
            aria-disabled={busy}
            onClick={() => void onRegenerate()}
          >
            {t('acc.tournaments.regenerate')}
          </button>
        </div>
      </section>

      <section className="acc-overlay-panel acc-trn-card">
        <h3>{t('acc.tournaments.autoAddTitle')}</h3>
        <p className="acc-muted">{t('acc.tournaments.autoAddHint')}</p>
        {overlays.length === 0 && (
          <p className="acc-muted">{t('acc.tournaments.autoAddNoBoards')}</p>
        )}
        {overlays.map((o) => (
          <label key={o.oid} className="acc-tdialog-check">
            <input
              type="checkbox"
              checked={followed.has(o.oid)}
              aria-disabled={busy}
              onChange={(e) => {
                const next = new Set(followed);
                if (e.target.checked) next.add(o.oid);
                else next.delete(o.oid);
                update({ auto_add_oids: [...next] });
              }}
            />
            <span>{overlayLabel(o)}</span>
          </label>
        ))}
        {detail.phases.length > 0 && (
          <div className="acc-trn-autophase">
            <label className="acc-field">
              <span>{t('acc.tournaments.autoAddPhase')}</span>
              <PhaseSelect
                phases={detail.phases}
                value={detail.phases.find((p) => p.auto_add_target)?.id ?? null}
                busy={busy}
                onChange={(id) =>
                  update({
                    phases: detail.phases.map((p) => ({ ...p, auto_add_target: p.id === id })),
                  })
                }
                testId="tournament-auto-phase"
              />
            </label>
            <p className="acc-muted">{t('acc.tournaments.autoAddPhaseHint')}</p>
          </div>
        )}
      </section>

      <section className="acc-overlay-panel acc-trn-card">
        <h3>{t('acc.tournaments.settingsTitle')}</h3>
        <form
          className="acc-trn-rename"
          onSubmit={(e) => {
            e.preventDefault();
            if (nameChanged) update({ name: draftName.trim() }, () => toast(t('acc.common.saved')));
          }}
        >
          <label className="acc-field">
            <span>{t('acc.tournaments.nameLabel')}</span>
            <input
              className="acc-input"
              value={draftName}
              maxLength={120}
              onChange={(e) => setDraftName(e.target.value)}
            />
          </label>
          <button
            type="submit"
            className="acc-btn ghost"
            // Not ``disabled``: it would drop focus once the name is saved.
            aria-disabled={busy || !nameChanged}
          >
            {t('acc.tournaments.saveName')}
          </button>
        </form>
        <div className="acc-trn-danger">
          <span className="acc-muted">{t('acc.tournaments.deleteHint')}</span>
          <button
            type="button"
            className="acc-btn danger ghost"
            aria-disabled={busy}
            onClick={() => void onDelete()}
          >
            {t('acc.tournaments.deleteTournament')}
          </button>
        </div>
      </section>
    </div>
  );
}
