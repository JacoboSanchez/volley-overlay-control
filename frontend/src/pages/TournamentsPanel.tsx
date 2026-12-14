import { useCallback, useEffect, useRef, useState } from 'react';
import type { OverlayPayload } from '../api/overlays';
import type { MatchSummary } from '../api/reports';
import {
  createTournament,
  deleteTournament,
  getTournament,
  listTournaments,
  regenerateTournamentLink,
  removeTournamentMatches,
  setTournamentMatchPhase,
  updateTournament,
} from '../api/tournaments';
import type {
  Tournament,
  TournamentDetail,
  TournamentPhase,
  TournamentPhaseInput,
} from '../api/tournaments';
import { useConfirm } from '../components/ConfirmProvider';
import CopyField from '../components/CopyField';
import EmptyState from '../components/EmptyState';
import MatchTeams from '../components/MatchTeams';
import { useToast } from '../components/Toast';
import { useI18n } from '../i18n';

/** The Reports page's "Tournaments" tab: the owner's tournaments, and — once
 *  one is opened — its share link, auto-add scoreboards and member matches. */
export default function TournamentsPanel({
  overlays,
  onAddMatches,
}: {
  overlays: OverlayPayload[];
  /** Switch back to the "All reports" tab to pick matches. */
  onAddMatches: () => void;
}) {
  const { t } = useI18n();
  const { toast } = useToast();
  const [tournaments, setTournaments] = useState<Tournament[] | null>(null);
  const [openId, setOpenId] = useState<number | null>(null);
  const [newName, setNewName] = useState('');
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

  async function onCreate() {
    const name = newName.trim();
    if (!name || creating) return;
    setCreating(true);
    try {
      const created = await createTournament({ name });
      setNewName('');
      await load();
      setOpenId(created.id);
    } catch {
      toast(t('acc.tournaments.errorSave'), 'error');
    } finally {
      setCreating(false);
    }
  }

  if (openId !== null) {
    return (
      <TournamentView
        id={openId}
        overlays={overlays}
        total={tournaments?.length ?? 0}
        onAddMatches={onAddMatches}
        onBack={() => {
          setOpenId(null);
          void load();
        }}
      />
    );
  }

  return (
    <div>
      <p className="acc-muted">{t('acc.tournaments.intro')}</p>
      {error && <div className="acc-error">{error}</div>}
      <form
        className="acc-row"
        onSubmit={(e) => {
          e.preventDefault();
          void onCreate();
        }}
      >
        <label className="acc-field" style={{ flex: '1 1 240px', maxWidth: 360, marginBottom: 0 }}>
          <span>{t('acc.tournaments.nameLabel')}</span>
          <input
            className="acc-input"
            value={newName}
            maxLength={120}
            onChange={(e) => setNewName(e.target.value)}
          />
        </label>
        <button type="submit" className="acc-btn" disabled={creating || !newName.trim()}>
          {t('acc.tournaments.create')}
        </button>
      </form>
      {tournaments === null ? (
        <p className="acc-muted">{t('acc.common.loading')}</p>
      ) : tournaments.length === 0 ? (
        !error && <EmptyState>{t('acc.tournaments.empty')}</EmptyState>
      ) : (
        <div className="acc-tlist">
          {tournaments.map((x) => (
            <div key={x.id} className="acc-tcard">
              <div className="acc-tcard-head">
                <strong>{x.name}</strong>
                <span className="acc-pill">
                  {t('acc.tournaments.matchCount', { n: x.match_count })}
                </span>
                <button type="button" className="acc-btn ghost" onClick={() => setOpenId(x.id)}>
                  {t('acc.tournaments.manage')}
                </button>
              </div>
              <CopyField value={x.share_url} label={t('acc.tournaments.shareTitle')} />
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

function TournamentView({
  id,
  overlays,
  total,
  onBack,
  onAddMatches,
}: {
  id: number;
  overlays: OverlayPayload[];
  total: number;
  onBack: () => void;
  onAddMatches: () => void;
}) {
  const { t } = useI18n();
  const { toast } = useToast();
  const confirm = useConfirm();
  const [detail, setDetail] = useState<TournamentDetail | null>(null);
  const [error, setError] = useState('');
  const [renaming, setRenaming] = useState(false);
  const [draftName, setDraftName] = useState('');
  const [busy, setBusy] = useState(false);
  const [newPhase, setNewPhase] = useState('');
  // '' = every phase, 'none' = matches without one, otherwise a phase id.
  const [phaseFilter, setPhaseFilter] = useState('');
  // Only the newest load may write state (a slow earlier response must not
  // undo a fresher one after a remove / regenerate).
  const seq = useRef(0);
  const matchesHeading = useRef<HTMLHeadingElement>(null);
  const newPhaseInput = useRef<HTMLInputElement>(null);

  const load = useCallback(async () => {
    const mine = ++seq.current;
    setError('');
    try {
      const res = await getTournament(id);
      if (mine === seq.current) setDetail(res);
    } catch {
      if (mine === seq.current) setError(t('acc.tournaments.errorLoad'));
    }
  }, [id, t]);

  useEffect(() => {
    void load();
  }, [load]);

  /** Run one mutation with the shared in-flight guard and error toast.
   *  Resolves to whether it went through.
   *
   *  While one is in flight the controls are ``aria-disabled`` rather than
   *  ``disabled``: disabling the focused control would drop keyboard focus
   *  to the top of the page. This guard is what actually blocks a second
   *  action. */
  async function run(action: () => Promise<void>): Promise<boolean> {
    if (busy) return false;
    setBusy(true);
    try {
      await action();
      return true;
    } catch {
      toast(t('acc.tournaments.errorSave'), 'error');
      return false;
    } finally {
      setBusy(false);
    }
  }

  const retry = (
    <div className="acc-error">
      {error}{' '}
      <button type="button" className="acc-btn ghost" onClick={() => void load()}>
        {t('acc.tournaments.retry')}
      </button>
    </div>
  );
  if (!detail) {
    return (
      <div>
        <BackButton onBack={onBack} total={total} />
        {error ? retry : <p className="acc-muted">{t('acc.common.loading')}</p>}
      </div>
    );
  }

  const followed = new Set(detail.auto_add_oids);

  function onRename() {
    const name = draftName.trim();
    if (!name) return;
    void run(async () => {
      const res = await updateTournament(id, { name });
      setDetail((d) => (d ? { ...d, name: res.name } : d));
      setRenaming(false);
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
      await deleteTournament(id);
      onBack();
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
      const res = await regenerateTournamentLink(id);
      setDetail((d) => (d ? { ...d, share_url: res.share_url, share_token: res.share_token } : d));
      toast(t('acc.tournaments.toastRegenerated'));
    });
  }

  function onToggleFollow(oid: string, on: boolean) {
    const next = new Set(followed);
    if (on) next.add(oid);
    else next.delete(oid);
    void run(async () => {
      const res = await updateTournament(id, { auto_add_oids: [...next] });
      setDetail((d) => (d ? { ...d, auto_add_oids: res.auto_add_oids } : d));
    });
  }

  /** Save the complete ordered phase list, then re-read (a deleted phase
   *  unassigns its matches server-side). */
  function savePhases(next: TournamentPhaseInput[]): Promise<boolean> {
    return run(async () => {
      await updateTournament(id, { phases: next });
      await load();
    });
  }

  async function onAddPhase() {
    const name = newPhase.trim();
    if (!name || !detail) return;
    // Keep the typed name until the save goes through (a duplicate is rejected).
    if (await savePhases([...detail.phases, { name }])) setNewPhase('');
  }

  function onRenamePhase(phase: TournamentPhase, name: string): Promise<boolean> {
    if (!detail) return Promise.resolve(false);
    return savePhases(detail.phases.map((p) => (p.id === phase.id ? { ...p, name } : p)));
  }

  function onSetGroup(phase: TournamentPhase, isGroup: boolean) {
    if (!detail) return;
    void savePhases(
      detail.phases.map((p) => (p.id === phase.id ? { ...p, is_group: isGroup } : p)),
    );
  }

  /** Only one phase decides the winner; ``null`` clears it. */
  function onSetDecider(phaseId: number | null) {
    if (!detail) return;
    void savePhases(detail.phases.map((p) => ({ ...p, decides_winner: p.id === phaseId })));
  }

  function onMovePhase(index: number, delta: number) {
    if (!detail) return;
    const next = [...detail.phases];
    const [moved] = next.splice(index, 1);
    if (!moved) return;
    next.splice(index + delta, 0, moved);
    void savePhases(next);
  }

  function onSetPhase(m: MatchSummary, value: string) {
    const phaseId = value ? Number(value) : null;
    void run(async () => {
      await setTournamentMatchPhase(id, [m.match_id], phaseId);
      setDetail((d) =>
        d
          ? {
              ...d,
              matches: d.matches.map((x) =>
                x.match_id === m.match_id ? { ...x, phase_id: phaseId } : x,
              ),
            }
          : d,
      );
    });
  }

  const hasPhases = detail.phases.length > 0;
  // A filter pointing at a phase that was just deleted falls back to "all".
  const activeFilter =
    phaseFilter === 'none' || detail.phases.some((p) => String(p.id) === phaseFilter)
      ? phaseFilter
      : '';
  const visibleMatches = detail.matches.filter((m) =>
    activeFilter === ''
      ? true
      : activeFilter === 'none'
        ? m.phase_id == null
        : String(m.phase_id) === activeFilter,
  );

  function onRemove(m: MatchSummary) {
    void run(async () => {
      await removeTournamentMatches(id, [m.match_id]);
      toast(t('acc.tournaments.toastRemoved'));
      await load();
      // The row (and its focused Remove button) is gone: park focus on the
      // section heading instead of letting it fall back to the page top.
      matchesHeading.current?.focus();
    });
  }

  return (
    <div className="acc-tview">
      <BackButton onBack={onBack} total={total} />
      {error && retry}
      <div className="acc-thead">
        {renaming ? (
          <form
            className="acc-thead-rename"
            onSubmit={(e) => {
              e.preventDefault();
              onRename();
            }}
          >
            <input
              className="acc-input"
              value={draftName}
              maxLength={120}
              aria-label={t('acc.tournaments.nameLabel')}
              onChange={(e) => setDraftName(e.target.value)}
            />
            <button
              type="submit"
              className="acc-btn"
              disabled={!draftName.trim()}
              aria-disabled={busy}
            >
              {t('acc.common.save')}
            </button>
            <button type="button" className="acc-btn ghost" onClick={() => setRenaming(false)}>
              {t('acc.common.cancel')}
            </button>
          </form>
        ) : (
          <>
            <h3>{detail.name}</h3>
            <button
              type="button"
              className="acc-btn ghost"
              onClick={() => {
                setDraftName(detail.name);
                setRenaming(true);
              }}
            >
              {t('acc.tournaments.rename')}
            </button>
            <button
              type="button"
              className="acc-btn danger ghost"
              aria-disabled={busy}
              onClick={onDelete}
            >
              {t('acc.tournaments.deleteTournament')}
            </button>
          </>
        )}
      </div>

      <div className="acc-tpanels">
        <section className="acc-overlay-panel acc-tpanel-share">
          <h4>{t('acc.tournaments.shareTitle')}</h4>
          <p className="acc-muted">{t('acc.tournaments.shareHint')}</p>
          <div className="acc-tshare-row">
            <CopyField value={detail.share_url} label={t('acc.tournaments.shareTitle')} />
            <a className="acc-btn ghost" href={detail.share_url} target="_blank" rel="noreferrer">
              {t('acc.common.open')}
            </a>
          </div>
          <div className="acc-tshare-foot">
            <span>
              <span className="acc-pill is-on">{t('acc.tournaments.permanent')}</span>{' '}
              <span className="acc-muted">{t('acc.tournaments.permanentHint')}</span>
            </span>
            <button
              type="button"
              className="acc-btn ghost"
              aria-disabled={busy}
              onClick={onRegenerate}
            >
              {t('acc.tournaments.regenerate')}
            </button>
          </div>
        </section>
        <section className="acc-overlay-panel acc-tpanel-auto">
          <h4>{t('acc.tournaments.autoAddTitle')}</h4>
          <p className="acc-muted">{t('acc.tournaments.autoAddHint')}</p>
          {overlays.map((o) => (
            <label key={o.oid} className="acc-tdialog-check">
              <input
                type="checkbox"
                checked={followed.has(o.oid)}
                aria-disabled={busy}
                onChange={(e) => onToggleFollow(o.oid, e.target.checked)}
              />
              <span>{o.description ? `${o.oid} — ${o.description}` : o.oid}</span>
            </label>
          ))}
        </section>
        <section className="acc-overlay-panel acc-tpanel-phases">
          <h4>{t('acc.tournaments.phasesTitle')}</h4>
          <p className="acc-muted">{t('acc.tournaments.phasesHint')}</p>
          <p className="acc-muted">{t('acc.tournaments.phaseKindsHint')}</p>
          {detail.phases.map((p, i) => (
            <div key={p.id} className="acc-tphase">
              <PhaseNameInput
                name={p.name}
                label={t('acc.tournaments.phaseName')}
                busy={busy}
                onRename={(name) => onRenamePhase(p, name)}
              />
              <label className="acc-tphase-opt">
                <input
                  type="checkbox"
                  checked={p.is_group}
                  aria-disabled={busy}
                  onChange={(e) => onSetGroup(p, e.target.checked)}
                />
                <span>{t('acc.tournaments.phaseGroup')}</span>
              </label>
              <label className="acc-tphase-opt">
                <input
                  type="radio"
                  name="tournament-phase-decides"
                  checked={p.decides_winner}
                  aria-disabled={busy}
                  onChange={() => onSetDecider(p.id)}
                />
                <span>{t('acc.tournaments.phaseDecides')}</span>
              </label>
              <button
                type="button"
                className="acc-iconbtn"
                title={t('acc.tournaments.phaseMoveUp')}
                aria-label={t('acc.tournaments.phaseMoveUp')}
                aria-disabled={busy || i === 0}
                onClick={() => {
                  if (i > 0) onMovePhase(i, -1);
                }}
              >
                <span className="material-icons" aria-hidden="true">
                  expand_less
                </span>
              </button>
              <button
                type="button"
                className="acc-iconbtn"
                title={t('acc.tournaments.phaseMoveDown')}
                aria-label={t('acc.tournaments.phaseMoveDown')}
                aria-disabled={busy || i === detail.phases.length - 1}
                onClick={() => {
                  if (i < detail.phases.length - 1) onMovePhase(i, 1);
                }}
              >
                <span className="material-icons" aria-hidden="true">
                  expand_more
                </span>
              </button>
              <button
                type="button"
                className="acc-iconbtn"
                title={t('acc.tournaments.phaseRemove')}
                aria-label={t('acc.tournaments.phaseRemove')}
                aria-disabled={busy}
                onClick={() => {
                  void savePhases(detail.phases.filter((x) => x.id !== p.id)).then((ok) => {
                    // Its row is gone; keep focus inside the phases panel.
                    if (ok) newPhaseInput.current?.focus();
                  });
                }}
              >
                <span className="material-icons" aria-hidden="true">
                  delete
                </span>
              </button>
            </div>
          ))}
          {detail.phases.length > 0 && (
            <label className="acc-tphase-opt acc-tphase-none">
              <input
                type="radio"
                name="tournament-phase-decides"
                checked={!detail.phases.some((p) => p.decides_winner)}
                aria-disabled={busy}
                onChange={() => onSetDecider(null)}
              />
              <span>{t('acc.tournaments.phaseDecidesNone')}</span>
            </label>
          )}
          <form
            className="acc-tphase"
            onSubmit={(e) => {
              e.preventDefault();
              void onAddPhase();
            }}
          >
            <input
              ref={newPhaseInput}
              className="acc-input"
              value={newPhase}
              maxLength={60}
              placeholder={t('acc.tournaments.phaseName')}
              aria-label={t('acc.tournaments.phaseName')}
              onChange={(e) => setNewPhase(e.target.value)}
              data-testid="tournament-phase-input"
            />
            <button
              type="submit"
              className="acc-btn ghost"
              disabled={!newPhase.trim()}
              aria-disabled={busy}
            >
              {t('acc.tournaments.phaseAdd')}
            </button>
          </form>
        </section>
      </div>

      <div className="acc-thead acc-thead--matches">
        <h4 ref={matchesHeading} tabIndex={-1}>
          {t('acc.tournaments.matchesTitle')}{' '}
          <span className="acc-pill">{visibleMatches.length}</span>
        </h4>
        {hasPhases && (
          <select
            className="acc-input acc-filter-select"
            value={activeFilter}
            aria-label={t('acc.tournaments.phaseCol')}
            onChange={(e) => setPhaseFilter(e.target.value)}
            data-testid="tournament-phase-filter"
          >
            <option value="">{t('acc.tournaments.phaseAll')}</option>
            {detail.phases.map((p) => (
              <option key={p.id} value={p.id}>
                {p.name}
              </option>
            ))}
            <option value="none">{t('acc.tournaments.phaseNone')}</option>
          </select>
        )}
        <button type="button" className="acc-btn ghost" onClick={onAddMatches}>
          {t('acc.tournaments.addMatches')}
        </button>
      </div>
      {visibleMatches.length === 0 ? (
        <EmptyState>
          {t(
            detail.matches.length === 0
              ? 'acc.tournaments.emptyMatches'
              : 'acc.tournaments.emptyPhaseMatches',
          )}
        </EmptyState>
      ) : (
        <table className="acc-table">
          <thead>
            <tr>
              <th scope="col">{t('acc.reports.colEnded')}</th>
              <th scope="col">{t('acc.reports.scoreboard')}</th>
              {hasPhases && <th scope="col">{t('acc.tournaments.phaseCol')}</th>}
              <th scope="col">{t('acc.reports.colMatch')}</th>
              <th scope="col">{t('acc.reports.colDuration')}</th>
              <th scope="col"></th>
            </tr>
          </thead>
          <tbody>
            {visibleMatches.map((m) => (
              <tr key={m.match_id}>
                <td data-label={t('acc.reports.colEnded')}>
                  {m.ended_at ? new Date(m.ended_at * 1000).toLocaleString() : '—'}
                </td>
                <td data-label={t('acc.reports.scoreboard')}>
                  <span className="acc-pill">{m.oid}</span>
                </td>
                {hasPhases && (
                  <td data-label={t('acc.tournaments.phaseCol')}>
                    <select
                      className="acc-input acc-filter-select"
                      value={m.phase_id ?? ''}
                      aria-label={t('acc.tournaments.phaseCol')}
                      aria-disabled={busy}
                      onChange={(e) => onSetPhase(m, e.target.value)}
                    >
                      <option value="">{t('acc.tournaments.phaseNone')}</option>
                      {detail.phases.map((p) => (
                        <option key={p.id} value={p.id}>
                          {p.name}
                        </option>
                      ))}
                    </select>
                  </td>
                )}
                <td data-label={t('acc.reports.colMatch')}>
                  <MatchTeams m={m} />
                </td>
                <td data-label={t('acc.reports.colDuration')}>
                  {m.duration_s
                    ? t('acc.reports.minutes', { n: Math.round(m.duration_s / 60) })
                    : '—'}
                </td>
                <td>
                  <div className="acc-row" style={{ gap: 6, justifyContent: 'flex-end' }}>
                    <a
                      className="acc-btn ghost"
                      href={`/match/${m.match_id}/report`}
                      target="_blank"
                      rel="noreferrer"
                    >
                      {t('acc.reports.openReport')}
                    </a>
                    <button
                      type="button"
                      className="acc-btn danger ghost"
                      aria-disabled={busy}
                      onClick={() => onRemove(m)}
                    >
                      {t('acc.tournaments.remove')}
                    </button>
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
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

function BackButton({ onBack, total }: { onBack: () => void; total: number }) {
  const { t } = useI18n();
  return (
    <button type="button" className="acc-tback" onClick={onBack}>
      ‹ {t('acc.tournaments.back')}
      {total > 0 ? ` (${total})` : ''}
    </button>
  );
}
