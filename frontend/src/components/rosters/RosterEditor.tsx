import { useState } from 'react';
import * as api from '../../api/rosters';
import type { TeamOut } from '../../api/teams';
import { useToastAction } from '../../hooks/useToastAction';
import { useI18n } from '../../i18n';
import { useToast } from '../Toast';
import TeamSelect from './TeamSelect';
import {
  CATEGORY_MAX,
  MAX_PLAYERS,
  NAME_MAX,
  POSITIONS,
  categoryTaken,
  isBlank,
  isComplete,
  newDraft,
  parsePlayers,
  repeatedNumber,
  toDraft,
  toInput,
  type PlayerDraft,
} from './rosterUtils';

/** Edits one roster. Seeded from `roster` on mount and again from each save's
 *  response, so a second save sends the ids the first one created. */
export default function RosterEditor({
  roster,
  rosters,
  teams,
  onBusy,
  onSaved,
  onDelete,
}: {
  roster: api.Roster;
  rosters: api.Roster[];
  teams: TeamOut[];
  /** Whether a save is running: closing the editor then would lose its result. */
  onBusy: (busy: boolean) => void;
  onSaved: (roster: api.Roster) => void;
  onDelete: () => void;
}) {
  const { t } = useI18n();
  const { toast } = useToast();
  const [pickedTeam, setPickedTeam] = useState<number | null>(null);
  const [category, setCategory] = useState(roster.category);
  const [enabled, setEnabled] = useState(roster.enabled);
  const [players, setPlayers] = useState<PlayerDraft[]>(() => roster.players.map(toDraft));
  const [pasting, setPasting] = useState(false);
  const [pasted, setPasted] = useState('');
  const [rejected, setRejected] = useState(0);

  // The roster's own team unless another was picked; null once it was deleted.
  const wanted = pickedTeam ?? roster.team_id;
  const teamId = teams.some((x) => x.id === wanted) ? wanted : null;

  const filled = players.filter((p) => !isBlank(p));
  const repeated = repeatedNumber(filled.filter(isComplete));
  const error = categoryTaken(rosters, teamId, category, roster.id)
    ? t('acc.rosters.categoryTaken')
    : filled.some((p) => !isComplete(p))
      ? t('acc.rosters.errorIncomplete')
      : repeated !== null
        ? t('acc.rosters.errorRepeated', { n: repeated })
        : '';

  function edit(key: number, patch: Partial<PlayerDraft>) {
    setPlayers((rows) => rows.map((r) => (r.key === key ? { ...r, ...patch } : r)));
  }

  const { run: save, pending } = useToastAction(async () => {
    onBusy(true);
    try {
      const saved = await api.updateRoster(roster.id, {
        ...(teamId !== null && teamId !== roster.team_id ? { team_id: teamId } : {}),
        category,
        enabled,
        players: filled.map(toInput),
      });
      setPickedTeam(null);
      setCategory(saved.category);
      setPlayers(saved.players.map(toDraft));
      onSaved(saved);
    } finally {
      onBusy(false);
    }
    toast(t('acc.rosters.toastSaved'));
  }, t('acc.rosters.errorGeneric'));

  function addPasted() {
    const taken = players.filter((p) => p.number.trim()).map((p) => Number(p.number));
    const parsed = parsePlayers(pasted, taken, MAX_PLAYERS - filled.length);
    setPlayers([...filled, ...parsed.players]);
    // What could not be added stays in the box, to be corrected.
    setPasted(parsed.rejected.join('\n'));
    setRejected(parsed.rejected.length);
    if (parsed.rejected.length === 0) setPasting(false);
  }

  return (
    <fieldset className="acc-roster-editor" data-testid="roster-editor" disabled={pending}>
      {roster.team_id === null && <p className="acc-muted">{t('acc.rosters.deletedHint')}</p>}
      <div className="acc-roster-head">
        <div className="acc-field">
          <span>{t('acc.rosters.team')}</span>
          <TeamSelect teams={teams} value={teamId} onChange={setPickedTeam} />
        </div>
        <label className="acc-field">
          <span>{t('acc.rosters.category')}</span>
          <input
            className="acc-input"
            value={category}
            maxLength={CATEGORY_MAX}
            placeholder={t('acc.rosters.categoryPlaceholder')}
            onChange={(e) => setCategory(e.target.value)}
          />
        </label>
      </div>
      <label className="acc-roster-toggle">
        <input type="checkbox" checked={enabled} onChange={(e) => setEnabled(e.target.checked)} />
        {t('acc.rosters.enabled')}
      </label>
      <p className="acc-muted">{t('acc.rosters.enabledHint')}</p>

      {players.length > 0 && (
        <>
          <ul className="acc-roster-players">
            {players.map((p, i) => {
              const who = p.name.trim() || t('acc.rosters.playerN', { n: i + 1 });
              return (
                <li key={p.key} className={p.available ? '' : 'is-unavailable'}>
                  <input
                    className="acc-input acc-roster-players__num"
                    inputMode="numeric"
                    maxLength={2}
                    placeholder="0"
                    aria-label={`${t('acc.rosters.number')} – ${who}`}
                    value={p.number}
                    onChange={(e) => edit(p.key, { number: e.target.value.replace(/\D/g, '') })}
                  />
                  <input
                    className="acc-input acc-roster-players__name"
                    maxLength={NAME_MAX}
                    placeholder={t('acc.rosters.name')}
                    aria-label={`${t('acc.rosters.name')} – ${who}`}
                    value={p.name}
                    onChange={(e) => edit(p.key, { name: e.target.value })}
                  />
                  <select
                    className="acc-input acc-roster-players__pos"
                    aria-label={`${t('acc.rosters.position')} – ${who}`}
                    value={p.position}
                    onChange={(e) =>
                      edit(p.key, { position: e.target.value as PlayerDraft['position'] })
                    }
                  >
                    <option value="">{t('acc.rosters.noPosition')}</option>
                    {POSITIONS.map((pos) => (
                      <option key={pos} value={pos}>
                        {t(`acc.rosters.pos.${pos}`)}
                      </option>
                    ))}
                  </select>
                  <label className="acc-roster-toggle">
                    <input
                      type="checkbox"
                      checked={p.available}
                      aria-label={`${t('acc.rosters.available')} – ${who}`}
                      onChange={(e) => edit(p.key, { available: e.target.checked })}
                    />
                    {t('acc.rosters.available')}
                  </label>
                  <button
                    type="button"
                    className="acc-gchip__x"
                    aria-label={t('acc.rosters.removePlayer', { name: who })}
                    title={t('acc.rosters.removePlayer', { name: who })}
                    onClick={() => setPlayers((rows) => rows.filter((r) => r.key !== p.key))}
                  >
                    <span aria-hidden="true">×</span>
                  </button>
                </li>
              );
            })}
          </ul>
          <p className="acc-muted">{t('acc.rosters.availableHint')}</p>
        </>
      )}

      <div className="acc-btn-row">
        <button
          type="button"
          className="acc-btn secondary"
          disabled={players.length >= MAX_PLAYERS}
          onClick={() => setPlayers((rows) => [...rows, newDraft()])}
        >
          {t('acc.rosters.addPlayer')}
        </button>
        <button
          type="button"
          className={`acc-btn ghost${pasting ? ' is-active' : ''}`}
          aria-expanded={pasting}
          onClick={() => setPasting((v) => !v)}
        >
          {t('acc.rosters.paste')}
        </button>
      </div>

      {pasting && (
        <div className="acc-overlay-panel" style={{ marginTop: 12 }}>
          <label className="acc-field">
            <span>{t('acc.rosters.pasteHint')}</span>
            <textarea
              className="acc-input"
              rows={6}
              value={pasted}
              onChange={(e) => {
                setPasted(e.target.value);
                setRejected(0);
              }}
            />
          </label>
          {rejected > 0 && (
            <div className="acc-error" role="alert">
              {t('acc.rosters.pasteLeft', { n: rejected })}
            </div>
          )}
          <button type="button" className="acc-btn" disabled={!pasted.trim()} onClick={addPasted}>
            {t('acc.rosters.pasteAdd')}
          </button>
        </div>
      )}

      {error && (
        <div className="acc-error" role="alert" style={{ marginTop: 12 }}>
          {error}
        </div>
      )}
      <div className="acc-tcard__editor-actions">
        <button className="acc-btn" disabled={pending || error !== ''} onClick={() => void save()}>
          {t('acc.common.save')}
        </button>
        <button className="acc-btn danger" disabled={pending} onClick={onDelete}>
          {t('acc.common.delete')}
        </button>
      </div>
    </fieldset>
  );
}
