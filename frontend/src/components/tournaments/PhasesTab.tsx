import { useEffect, useRef, useState } from 'react';
import type { TournamentPhase, TournamentPhaseInput } from '../../api/tournaments';
import { useI18n } from '../../i18n';
import { useConfirm } from '../ConfirmProvider';
import type { TournamentTabProps } from './shared';

/** The tournament's phases in playing order, which one names the winner, and
 *  an outline of what that produces on the shared page. */
export default function PhasesTab({ detail, busy, run, update }: TournamentTabProps) {
  const { t } = useI18n();
  const confirm = useConfirm();
  const [newPhase, setNewPhase] = useState('');
  const newPhaseInput = useRef<HTMLInputElement>(null);
  const phases = detail.phases;
  const counts = new Map<number, number>();
  for (const m of detail.matches) {
    if (m.phase_id != null) counts.set(m.phase_id, (counts.get(m.phase_id) ?? 0) + 1);
  }
  const decider = phases.find((p) => p.decides_winner) ?? null;

  /** Save the complete ordered phase list, then re-read (a deleted phase
   *  unfiles its matches server-side). */
  function save(next: TournamentPhaseInput[]): Promise<boolean> {
    return run(() => update({ phases: next }));
  }

  // Common starting points, offered while there are no phases. They are
  // only a shortcut: what the shared page shows follows from the phases.
  const groups = { name: t('acc.tournaments.tplGroups'), is_group: true };
  const semis = { name: t('acc.tournaments.tplSemis') };
  const final = { name: t('acc.tournaments.tplFinal'), decides_winner: true };
  const season = {
    name: t('acc.tournaments.tplLeaguePhase'),
    is_group: true,
    decides_winner: true,
  };
  const presets: TournamentPhaseInput[][] = [[groups, semis, final], [semis, final], [season]];
  const presetLabel = (preset: TournamentPhaseInput[]) =>
    preset
      .map((x) => (x.is_group ? t('acc.tournaments.presetGroup', { name: x.name }) : x.name))
      .join(' · ');
  /** Automatically added matches start in the first phase, so a group stage
   *  fills its standings without any filing by hand. */
  async function applyPreset(preset: TournamentPhaseInput[]) {
    // The buttons go once there are phases; keep focus inside the card.
    if (await save(preset.map((x, i) => ({ ...x, auto_add_target: i === 0 })))) {
      newPhaseInput.current?.focus();
    }
  }

  async function onAdd() {
    const name = newPhase.trim();
    if (!name) return;
    // Keep the typed name until the save goes through (a duplicate is rejected).
    if (await save([...phases, { name }])) setNewPhase('');
  }

  function onMove(index: number, delta: number) {
    const next = [...phases];
    const [moved] = next.splice(index, 1);
    if (!moved) return;
    next.splice(index + delta, 0, moved);
    void save(next);
  }

  async function onDelete(phase: TournamentPhase) {
    if (busy) return;
    const n = counts.get(phase.id) ?? 0;
    if (n > 0) {
      const ok = await confirm({
        title: t('acc.tournaments.confirmPhaseTitle', { name: phase.name }),
        message: t('acc.tournaments.confirmPhaseMsg', { n }),
        confirmLabel: t('acc.tournaments.phaseRemove'),
        danger: true,
      });
      if (!ok) return;
    }
    // Its row is gone afterwards; keep focus inside the phases card.
    if (await save(phases.filter((p) => p.id !== phase.id))) newPhaseInput.current?.focus();
  }

  const winnerHint = !decider
    ? t('acc.tournaments.winnerNoneHint')
    : decider.is_group
      ? t('acc.tournaments.winnerLeaderHint', { phase: decider.name })
      : t('acc.tournaments.winnerChampionHint', { phase: decider.name });

  return (
    <div className="acc-trn-cards">
      <section className="acc-overlay-panel acc-trn-card-wide">
        <h3>{t('acc.tournaments.phasesTitle')}</h3>
        <p className="acc-muted">{t('acc.tournaments.phasesHint')}</p>
        {phases.length > 0 && (
          <ol className="acc-trn-phases">
            {phases.map((p, i) => (
              <li key={p.id} className="acc-trn-phase">
                <span className="acc-trn-phase-n" aria-hidden="true">
                  {i + 1}
                </span>
                <PhaseNameInput
                  name={p.name}
                  label={t('acc.tournaments.phaseName')}
                  busy={busy}
                  onRename={(name) => save(phases.map((x) => (x.id === p.id ? { ...x, name } : x)))}
                />
                <select
                  className="acc-input"
                  value={p.is_group ? 'group' : 'matches'}
                  aria-label={t('acc.tournaments.phaseType', { name: p.name })}
                  aria-disabled={busy}
                  onChange={(e) =>
                    void save(
                      phases.map((x) =>
                        x.id === p.id ? { ...x, is_group: e.target.value === 'group' } : x,
                      ),
                    )
                  }
                >
                  <option value="matches">{t('acc.tournaments.typeMatches')}</option>
                  <option value="group">{t('acc.tournaments.typeGroup')}</option>
                </select>
                <span className="acc-muted acc-trn-phase-count">
                  {t('acc.tournaments.matchCount', { n: counts.get(p.id) ?? 0 })}
                </span>
                <span className="acc-trn-phase-actions">
                  <IconButton
                    icon="expand_less"
                    label={t('acc.tournaments.phaseMoveUpNamed', { name: p.name })}
                    disabled={busy || i === 0}
                    onClick={() => onMove(i, -1)}
                  />
                  <IconButton
                    icon="expand_more"
                    label={t('acc.tournaments.phaseMoveDownNamed', { name: p.name })}
                    disabled={busy || i === phases.length - 1}
                    onClick={() => onMove(i, 1)}
                  />
                  <IconButton
                    icon="delete"
                    label={t('acc.tournaments.phaseRemoveNamed', { name: p.name })}
                    disabled={busy}
                    onClick={() => void onDelete(p)}
                  />
                </span>
              </li>
            ))}
          </ol>
        )}
        <form
          className="acc-trn-phase-add"
          onSubmit={(e) => {
            e.preventDefault();
            void onAdd();
          }}
        >
          <input
            ref={newPhaseInput}
            className="acc-input"
            value={newPhase}
            maxLength={60}
            placeholder={t('acc.tournaments.phaseNewPlaceholder')}
            aria-label={t('acc.tournaments.phaseNewLabel')}
            onChange={(e) => setNewPhase(e.target.value)}
            data-testid="tournament-phase-input"
          />
          <button
            type="submit"
            className="acc-btn ghost"
            // Not ``disabled``: the button would drop focus once the add clears
            // the input. ``onAdd`` ignores an empty name.
            aria-disabled={busy || !newPhase.trim()}
          >
            {t('acc.tournaments.phaseAdd')}
          </button>
        </form>
        {phases.length === 0 && (
          <div className="acc-trn-presets">
            <span className="acc-muted" id="tournament-presets-label">
              {t('acc.tournaments.presetsLabel')}
            </span>
            <div className="acc-btn-row" role="group" aria-labelledby="tournament-presets-label">
              {presets.map((preset) => {
                const label = presetLabel(preset);
                return (
                  <button
                    key={label}
                    type="button"
                    className="acc-btn ghost"
                    aria-disabled={busy}
                    onClick={() => void applyPreset(preset)}
                  >
                    {label}
                  </button>
                );
              })}
            </div>
            <span className="acc-muted">{t('acc.tournaments.presetsNote')}</span>
          </div>
        )}
      </section>

      {phases.length > 0 && (
        <section className="acc-overlay-panel acc-trn-card">
          <h3>{t('acc.tournaments.winnerTitle')}</h3>
          <label className="acc-field">
            <span>{t('acc.tournaments.winnerLabel')}</span>
            <select
              className="acc-input"
              value={decider ? String(decider.id) : ''}
              aria-disabled={busy}
              onChange={(e) => {
                const id = e.target.value ? Number(e.target.value) : null;
                // Only one phase decides the winner; '' clears it.
                void save(phases.map((p) => ({ ...p, decides_winner: p.id === id })));
              }}
              data-testid="tournament-winner"
            >
              <option value="">{t('acc.tournaments.winnerNobody')}</option>
              {phases.map((p) => (
                <option key={p.id} value={p.id}>
                  {t(p.is_group ? 'acc.tournaments.winnerLeaderOf' : 'acc.tournaments.winnerOf', {
                    phase: p.name,
                  })}
                </option>
              ))}
            </select>
          </label>
          <p className="acc-muted">{winnerHint}</p>
        </section>
      )}

      <section className="acc-overlay-panel acc-trn-card">
        <h3>{t('acc.tournaments.outlineTitle')}</h3>
        <p className="acc-muted">{t('acc.tournaments.outlineHint')}</p>
        <ol className="acc-trn-outline">
          {decider && (
            <li>
              <strong>
                {t(decider.is_group ? 'acc.tournaments.leader' : 'acc.tournaments.champion')}
              </strong>
              <span className="acc-muted">
                {t('acc.tournaments.outlineWinner', { phase: decider.name })}
              </span>
            </li>
          )}
          {phases.length === 0 ? (
            <li>
              <strong>{t('acc.tournaments.tabMatches')}</strong>
              <span className="acc-muted">{t('acc.tournaments.outlineList')}</span>
            </li>
          ) : (
            [...phases].reverse().map((p) => (
              <li key={p.id}>
                <strong>{p.name}</strong>
                <span className="acc-muted">
                  {t(p.is_group ? 'acc.tournaments.outlineGroup' : 'acc.tournaments.tabMatches')}
                </span>
              </li>
            ))
          )}
        </ol>
        <a className="acc-btn ghost" href={detail.share_url} target="_blank" rel="noreferrer">
          {t('acc.tournaments.openShared')}
        </a>
      </section>
    </div>
  );
}

function IconButton({
  icon,
  label,
  disabled,
  onClick,
}: {
  icon: string;
  label: string;
  disabled: boolean;
  onClick: () => void;
}) {
  return (
    <button
      type="button"
      className="acc-iconbtn"
      title={label}
      aria-label={label}
      aria-disabled={disabled}
      onClick={() => {
        if (!disabled) onClick();
      }}
    >
      <span className="material-icons" aria-hidden="true">
        {icon}
      </span>
    </button>
  );
}

/** A phase's name, editable in place and saved on blur / Enter. The draft is
 *  local so a blank or rejected rename snaps back to the saved name. */
function PhaseNameInput({
  name,
  label,
  busy,
  onRename,
}: {
  name: string;
  label: string;
  busy: boolean;
  onRename: (name: string) => Promise<boolean>;
}) {
  const [draft, setDraft] = useState(name);
  useEffect(() => setDraft(name), [name]);

  async function commit() {
    const next = draft.trim();
    if (!next || next === name) {
      setDraft(name);
      return;
    }
    if (!(await onRename(next))) setDraft(name);
  }

  return (
    <input
      className="acc-input"
      value={draft}
      maxLength={60}
      aria-label={label}
      readOnly={busy}
      aria-disabled={busy}
      onChange={(e) => setDraft(e.target.value)}
      onBlur={() => void commit()}
      onKeyDown={(e) => {
        if (e.key === 'Enter') e.currentTarget.blur();
      }}
    />
  );
}
