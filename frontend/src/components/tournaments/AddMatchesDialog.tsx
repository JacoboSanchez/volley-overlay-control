import { useEffect, useRef, useState } from 'react';
import type { OverlayPayload } from '../../api/overlays';
import { listReportDays, listReports } from '../../api/reports';
import type { MatchSummary } from '../../api/reports';
import { addTournamentMatches } from '../../api/tournaments';
import type { TournamentDetail } from '../../api/tournaments';
import { useSelection } from '../../hooks/useSelection';
import { useI18n } from '../../i18n';
import Dialog from '../Dialog';
import MatchTeams from '../MatchTeams';

const PAGE_SIZE = 20;

function dayLabel(day: string): string {
  return new Date(`${day}T00:00:00`).toLocaleDateString(undefined, {
    weekday: 'short',
    day: 'numeric',
    month: 'short',
    year: 'numeric',
  });
}

/** Pick finished matches from every scoreboard of the account and add them
 *  to *tournament*, optionally filing them under a phase in the same step. */
export default function AddMatchesDialog({
  open,
  tournament,
  overlays,
  initialPhaseId,
  onClose,
  onAdded,
}: {
  open: boolean;
  tournament: TournamentDetail;
  overlays: OverlayPayload[];
  /** The phase to preselect under "File under" (a section's own Add button). */
  initialPhaseId: number | null;
  /** The parent should re-read the tournament on close: a failed add is sent
   *  in chunks, so some matches may still have gone in. */
  onClose: () => void;
  onAdded: (added: number) => void;
}) {
  const { t } = useI18n();
  const [oid, setOid] = useState('');
  const [day, setDay] = useState('');
  const [hideMembers, setHideMembers] = useState(true);
  const [page, setPage] = useState(0);
  const [rows, setRows] = useState<MatchSummary[] | null>(null);
  const [total, setTotal] = useState(0);
  const [days, setDays] = useState<string[]>([]);
  const [phase, setPhase] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [attempt, setAttempt] = useState(0);
  const sel = useSelection<string>();
  const { clear: clearSelection } = sel;
  const tournamentId = tournament.id;

  useEffect(() => {
    if (!open) return;
    setOid('');
    setDay('');
    setHideMembers(true);
    setPage(0);
    setPhase(initialPhaseId === null ? '' : String(initialPhaseId));
    setError('');
    clearSelection();
  }, [open, initialPhaseId, clearSelection]);

  // Only the newest request may write: a filter change starts a new one
  // while the previous can still be in flight.
  const listSeq = useRef(0);
  useEffect(() => {
    if (!open) return;
    const seq = ++listSeq.current;
    setRows(null);
    setError('');
    listReports({
      ...(oid ? { oid } : {}),
      day: day || null,
      limit: PAGE_SIZE,
      offset: page * PAGE_SIZE,
      notInTournament: hideMembers ? tournamentId : null,
    })
      .then((res) => {
        if (seq !== listSeq.current) return;
        setRows(res.matches);
        setTotal(res.count);
      })
      .catch(() => {
        if (seq !== listSeq.current) return;
        setRows([]);
        setTotal(0);
        setError(t('acc.reports.errorReports'));
      });
  }, [open, oid, day, page, hideMembers, tournamentId, attempt, t]);

  const daysSeq = useRef(0);
  useEffect(() => {
    if (!open) return;
    const seq = ++daysSeq.current;
    listReportDays({
      ...(oid ? { oid } : {}),
      notInTournament: hideMembers ? tournamentId : null,
    })
      .then((res) => {
        if (seq === daysSeq.current) setDays(res.days);
      })
      .catch(() => {
        if (seq === daysSeq.current) setDays([]);
      });
  }, [open, oid, hideMembers, tournamentId]);

  const pageCount = Math.max(1, Math.ceil(total / PAGE_SIZE));
  const isMember = (m: MatchSummary) => m.tournaments?.some((x) => x.id === tournamentId) ?? false;
  const pickable = (rows ?? []).filter((m) => !isMember(m)).map((m) => m.match_id);
  const allPicked = sel.allSelected(pickable);
  const somePicked = sel.someSelected(pickable);
  const filtered = Boolean(oid || day);

  async function submit() {
    if (busy || sel.size === 0) return;
    setBusy(true);
    setError('');
    try {
      const added = await addTournamentMatches(tournamentId, sel.ids, phase ? Number(phase) : null);
      onAdded(added);
    } catch {
      setError(t('acc.tournaments.errorAdd'));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Dialog open={open} onClose={onClose} ariaLabelledBy="add-matches-title">
      <form
        className="acc-tdialog acc-trn-picker"
        onSubmit={(e) => {
          e.preventDefault();
          void submit();
        }}
      >
        <div>
          <h3 className="dialog-title" id="add-matches-title">
            {t('acc.tournaments.addMatchesTo', { name: tournament.name })}
          </h3>
          <p className="acc-muted">{t('acc.tournaments.pickerHint')}</p>
        </div>
        <div className="acc-trn-picker-filters">
          <label className="acc-filter-inline">
            <span>{t('acc.reports.scoreboard')}</span>
            <select
              className="acc-input acc-filter-select"
              value={oid}
              onChange={(e) => {
                setOid(e.target.value);
                setDay('');
                setPage(0);
              }}
              data-testid="picker-scoreboard"
            >
              <option value="">{t('acc.tournaments.pickerAllScoreboards')}</option>
              {overlays.map((o) => (
                <option key={o.oid} value={o.oid}>
                  {o.description ? `${o.oid} — ${o.description}` : o.oid}
                </option>
              ))}
            </select>
          </label>
          <label className="acc-filter-inline">
            <span>{t('acc.tournaments.pickerDay')}</span>
            <select
              className="acc-input acc-filter-select"
              value={day}
              onChange={(e) => {
                setDay(e.target.value);
                setPage(0);
              }}
              data-testid="picker-day"
            >
              <option value="">{t('acc.reports.allDays')}</option>
              {days.map((d) => (
                <option key={d} value={d}>
                  {dayLabel(d)}
                </option>
              ))}
            </select>
          </label>
          <label className="acc-tdialog-check acc-trn-picker-hide">
            <input
              type="checkbox"
              checked={hideMembers}
              onChange={(e) => {
                setHideMembers(e.target.checked);
                setDay('');
                setPage(0);
              }}
            />
            <span>{t('acc.tournaments.pickerHide')}</span>
          </label>
        </div>
        {error && (
          <div className="acc-error">
            {error}{' '}
            {rows !== null && rows.length === 0 && (
              <button
                type="button"
                className="acc-btn ghost"
                onClick={() => setAttempt((n) => n + 1)}
              >
                {t('acc.tournaments.retry')}
              </button>
            )}
          </div>
        )}
        <div className="acc-trn-picker-list">
          {rows === null ? (
            <p className="acc-muted">{t('acc.common.loading')}</p>
          ) : rows.length === 0 ? (
            !error && (
              <p className="acc-trn-empty">
                {t(filtered ? 'acc.reports.emptyNoMatchesFilter' : 'acc.tournaments.pickerEmpty')}
              </p>
            )
          ) : (
            <table className="acc-table acc-trn-matches">
              <thead>
                <tr>
                  <th scope="col" style={{ width: 32 }}>
                    <input
                      type="checkbox"
                      aria-label={
                        allPicked ? t('acc.reports.deselectPage') : t('acc.reports.selectPage')
                      }
                      title={
                        allPicked ? t('acc.reports.deselectPage') : t('acc.reports.selectPage')
                      }
                      checked={allPicked}
                      disabled={pickable.length === 0}
                      ref={(el) => {
                        if (el) el.indeterminate = somePicked && !allPicked;
                      }}
                      onChange={() => sel.toggleAll(pickable)}
                    />
                  </th>
                  <th scope="col">{t('acc.reports.colEnded')}</th>
                  <th scope="col">{t('acc.reports.scoreboard')}</th>
                  <th scope="col">{t('acc.reports.colMatch')}</th>
                  <th scope="col">{t('acc.reports.colDuration')}</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((m) => {
                  const member = isMember(m);
                  return (
                    <tr key={m.match_id}>
                      <td>
                        <input
                          type="checkbox"
                          aria-label={t('acc.reports.selectMatch')}
                          checked={!member && sel.has(m.match_id)}
                          disabled={member}
                          onChange={() => sel.toggle(m.match_id)}
                        />
                      </td>
                      <td data-label={t('acc.reports.colEnded')}>
                        {m.ended_at ? new Date(m.ended_at * 1000).toLocaleString() : '—'}
                      </td>
                      <td data-label={t('acc.reports.scoreboard')}>
                        <span className="acc-pill">{m.oid}</span>
                      </td>
                      <td data-label={t('acc.reports.colMatch')}>
                        <MatchTeams m={m} />
                        {member && (
                          <span className="acc-pill is-on acc-trn-inpill">
                            {t('acc.tournaments.pickerAlready')}
                          </span>
                        )}
                      </td>
                      <td data-label={t('acc.reports.colDuration')}>
                        {m.duration_s
                          ? t('acc.reports.minutes', { n: Math.round(m.duration_s / 60) })
                          : '—'}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          )}
        </div>
        {pageCount > 1 && (
          <div className="acc-row acc-trn-picker-pages">
            <button
              type="button"
              className="acc-btn ghost"
              disabled={page <= 0}
              onClick={() => setPage(page - 1)}
            >
              {t('acc.reports.prevPage')}
            </button>
            <span className="acc-muted">
              {t('acc.reports.pageOf', { page: page + 1, pages: pageCount })}
            </span>
            <button
              type="button"
              className="acc-btn ghost"
              disabled={page >= pageCount - 1}
              onClick={() => setPage(page + 1)}
            >
              {t('acc.reports.nextPage')}
            </button>
          </div>
        )}
        <div className="acc-trn-picker-foot">
          {tournament.phases.length > 0 && (
            <label className="acc-filter-inline">
              <span>{t('acc.tournaments.fileUnder')}</span>
              <select
                className="acc-input acc-filter-select"
                value={phase}
                onChange={(e) => setPhase(e.target.value)}
                data-testid="picker-phase"
              >
                <option value="">{t('acc.tournaments.phaseNone')}</option>
                {tournament.phases.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name}
                  </option>
                ))}
              </select>
            </label>
          )}
          <span className="acc-trn-spacer" />
          <button type="button" className="acc-btn ghost" onClick={onClose}>
            {t('acc.common.cancel')}
          </button>
          <button type="submit" className="acc-btn" disabled={busy || sel.size === 0}>
            {t('acc.tournaments.pickerAdd', { n: sel.size })}
          </button>
        </div>
      </form>
    </Dialog>
  );
}
