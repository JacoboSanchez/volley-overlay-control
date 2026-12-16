import { useEffect, useState } from 'react';
import type { OverlayPayload } from '../../api/overlays';
import { listReportDays, listReports } from '../../api/reports';
import type { MatchSummary } from '../../api/reports';
import { addTournamentMatches } from '../../api/tournaments';
import type { TournamentDetail } from '../../api/tournaments';
import { useAsyncRunner } from '../../hooks/useAsyncAction';
import { useSelection } from '../../hooks/useSelection';
import { useI18n } from '../../i18n';
import { overlayLabel } from '../../utils/overlayLabel';
import Dialog from '../Dialog';
import Pager from '../Pager';
import MatchTable from './MatchTable';
import PhaseSelect from './PhaseSelect';

const PAGE_SIZE = 20;

function dayLabel(day: string): string {
  return new Date(`${day}T00:00:00`).toLocaleDateString(undefined, {
    weekday: 'short',
    day: 'numeric',
    month: 'short',
    year: 'numeric',
  });
}

interface PickerProps {
  tournament: TournamentDetail;
  overlays: OverlayPayload[];
  /** The phase to preselect under "File under" (a section's own Add button). */
  initialPhaseId: number | null;
  /** The parent should re-read the tournament on close: a failed add is sent
   *  in chunks, so some matches may still have gone in. */
  onClose: () => void;
  onAdded: (added: number) => void;
}

/** Pick finished matches from every scoreboard of the account and add them
 *  to *tournament*, optionally filing them under a phase in the same step. */
export default function AddMatchesDialog({ open, ...picker }: PickerProps & { open: boolean }) {
  return (
    <Dialog open={open} onClose={picker.onClose} ariaLabelledBy="add-matches-title">
      {/* Mounted only while open, so every opening starts from a clean slate. */}
      <Picker {...picker} />
    </Dialog>
  );
}

function Picker({ tournament, overlays, initialPhaseId, onClose, onAdded }: PickerProps) {
  const { t } = useI18n();
  const [oid, setOid] = useState('');
  const [day, setDay] = useState('');
  const [hideMembers, setHideMembers] = useState(true);
  const [page, setPage] = useState(0);
  const [rows, setRows] = useState<MatchSummary[] | null>(null);
  const [total, setTotal] = useState(0);
  const [days, setDays] = useState<string[]>([]);
  const [phaseId, setPhaseId] = useState(initialPhaseId);
  const [loadFailed, setLoadFailed] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const adding = useAsyncRunner();
  const sel = useSelection<string>();
  const tournamentId = tournament.id;

  // A filter change starts a new request while the previous one can still
  // be in flight: the cleanup flag keeps a late answer from overwriting it.
  useEffect(() => {
    let stale = false;
    setRows(null);
    setLoadFailed(false);
    listReports({
      ...(oid ? { oid } : {}),
      day: day || null,
      limit: PAGE_SIZE,
      offset: page * PAGE_SIZE,
      notInTournament: hideMembers ? tournamentId : null,
    })
      .then((res) => {
        if (stale) return;
        setRows(res.matches);
        setTotal(res.count);
      })
      .catch(() => {
        if (stale) return;
        setRows([]);
        setTotal(0);
        setLoadFailed(true);
      });
    return () => {
      stale = true;
    };
  }, [oid, day, page, hideMembers, tournamentId, attempt]);

  useEffect(() => {
    let stale = false;
    listReportDays({
      ...(oid ? { oid } : {}),
      notInTournament: hideMembers ? tournamentId : null,
    })
      .then((res) => {
        if (!stale) setDays(res.days);
      })
      .catch(() => {
        if (!stale) setDays([]);
      });
    return () => {
      stale = true;
    };
  }, [oid, hideMembers, tournamentId]);

  const pageCount = Math.max(1, Math.ceil(total / PAGE_SIZE));
  const isMember = (m: MatchSummary) => m.tournaments?.some((x) => x.id === tournamentId) ?? false;
  const filtered = Boolean(oid || day);

  function submit() {
    if (adding.pending || sel.size === 0) return;
    void adding.run(
      async () => onAdded(await addTournamentMatches(tournamentId, sel.ids, phaseId)),
      { fallback: t('acc.tournaments.errorAdd') },
    );
  }

  return (
    <form
      className="acc-tdialog acc-trn-picker"
      onSubmit={(e) => {
        e.preventDefault();
        submit();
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
                {overlayLabel(o)}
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
      {adding.error && <div className="acc-error">{adding.error}</div>}
      {loadFailed && (
        <div className="acc-error">
          {t('acc.reports.errorReports')}{' '}
          <button type="button" className="acc-btn ghost" onClick={() => setAttempt((n) => n + 1)}>
            {t('acc.tournaments.retry')}
          </button>
        </div>
      )}
      <div className="acc-trn-picker-list">
        {rows === null ? (
          <p className="acc-muted">{t('acc.common.loading')}</p>
        ) : rows.length === 0 ? (
          !loadFailed && (
            <p className="acc-trn-empty">
              {t(filtered ? 'acc.reports.emptyNoMatchesFilter' : 'acc.tournaments.pickerEmpty')}
            </p>
          )
        ) : (
          <MatchTable
            matches={rows}
            sel={sel}
            selectAllLabel={(all) => t(all ? 'acc.reports.deselectPage' : 'acc.reports.selectPage')}
            isLocked={isMember}
            lockedBadge={t('acc.tournaments.pickerAlready')}
          />
        )}
      </div>
      <Pager page={page} pageCount={pageCount} onPage={setPage} />
      <div className="acc-trn-picker-foot">
        {tournament.phases.length > 0 && (
          <label className="acc-filter-inline">
            <span>{t('acc.tournaments.fileUnder')}</span>
            <PhaseSelect
              className="acc-input acc-filter-select"
              phases={tournament.phases}
              value={phaseId}
              onChange={setPhaseId}
              testId="picker-phase"
            />
          </label>
        )}
        <span className="acc-trn-spacer" />
        <button type="button" className="acc-btn ghost" onClick={onClose}>
          {t('acc.common.cancel')}
        </button>
        <button type="submit" className="acc-btn" disabled={adding.pending || sel.size === 0}>
          {t('acc.tournaments.pickerAdd', { n: sel.size })}
        </button>
      </div>
    </form>
  );
}
