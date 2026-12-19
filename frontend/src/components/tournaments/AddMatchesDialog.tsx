import { useCallback, useEffect, useMemo, useState } from 'react';
import type { OverlayPayload } from '../../api/overlays';
import { listReports } from '../../api/reports';
import type { MatchSummary } from '../../api/reports';
import { addTournamentMatches } from '../../api/tournaments';
import type { TournamentDetail } from '../../api/tournaments';
import { useAsyncRunner } from '../../hooks/useAsyncAction';
import { useSelection } from '../../hooks/useSelection';
import { useI18n } from '../../i18n';
import { MATCH_PAGE_SIZE as PAGE_SIZE, pageCountFor } from '../../utils/paging';
import Dialog from '../Dialog';
import MatchCalendar from '../MatchCalendar';
import {
  FilterChips,
  FilterField,
  ResultStatus,
  ScoreboardFilter,
  TeamFilter,
  TypeFilter,
  useMatchDays,
  useMatchFacets,
  useMatchFilters,
} from '../MatchFilters';
import Pager from '../Pager';
import RetryError from '../RetryError';
import MatchTable from './MatchTable';
import PhaseSelect from './PhaseSelect';

/** Which matches the picker lists, by where they already are. */
type Show = 'this' | 'any' | 'all';
const SHOWS: readonly Show[] = ['this', 'any', 'all'];
const SHOW_LABEL = {
  this: 'acc.tournaments.pickerShowThis',
  any: 'acc.tournaments.pickerShowAny',
  all: 'acc.tournaments.pickerShowAll',
} as const;

interface PickerProps {
  tournament: TournamentDetail;
  overlays: OverlayPayload[];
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

function Picker({ tournament, overlays, onClose, onAdded }: PickerProps) {
  const { t } = useI18n();
  const [oid, setOid] = useState('');
  const [show, setShow] = useState<Show>('this');
  const facets = useMatchFacets(oid || undefined);
  const [page, setPage] = useState(0);
  const [rows, setRows] = useState<MatchSummary[] | null>(null);
  const [total, setTotal] = useState(0);
  const [phaseId, setPhaseId] = useState<number | null>(null);
  const [loadFailed, setLoadFailed] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const adding = useAsyncRunner();
  const sel = useSelection<string>();
  const { clear: clearSelection } = sel;
  const tournamentId = tournament.id;

  /** A filter change shows a different list: start it from its first page
   *  with nothing ticked, so "Add N" only ever counts rows that were seen
   *  under the filters now on screen. (Paging keeps the selection.) */
  const resetList = useCallback(() => {
    setPage(0);
    clearSelection();
  }, [clearSelection]);
  const filters = useMatchFilters({ facets, onRefilter: resetList });
  const selectedDays = filters.values.days;
  const where = useMemo(
    () =>
      show === 'this'
        ? { notInTournament: tournamentId }
        : show === 'any'
          ? { noTournament: true }
          : {},
    [show, tournamentId],
  );
  // What both the list and its calendar are asked for.
  const scope = useMemo(
    () => ({ ...(oid ? { oid } : {}), ...filters.params, ...where }),
    [oid, filters.params, where],
  );
  const days = useMatchDays(scope);

  // A filter change starts a new request while the previous one can still
  // be in flight: the cleanup flag keeps a late answer from overwriting it.
  useEffect(() => {
    let stale = false;
    setRows(null);
    setLoadFailed(false);
    listReports({
      ...scope,
      days: selectedDays,
      limit: PAGE_SIZE,
      offset: page * PAGE_SIZE,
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
  }, [scope, selectedDays, page, attempt]);

  const pageCount = pageCountFor(total);
  const isMember = (m: MatchSummary) => m.tournaments?.some((x) => x.id === tournamentId) ?? false;
  const filtered = Boolean(oid || filters.active || show !== 'this');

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
      <div className="acc-fbar">
        <ScoreboardFilter
          id="picker-scoreboard"
          testId="picker-scoreboard"
          overlays={overlays}
          value={oid}
          onChange={(next) => {
            setOid(next);
            resetList();
          }}
        />
        <TypeFilter
          modes={facets.modes}
          value={filters.values.mode}
          onChange={filters.set.mode}
          testId="picker-mode"
        />
        <FilterField label={t('acc.reports.days')}>
          <MatchCalendar
            // Remounted per set of filters, and empty until their days arrive:
            // the calendar opens on the newest month of its first days only.
            key={days.scope}
            matchDays={days.days}
            selected={selectedDays}
            onSelect={filters.set.days}
          />
        </FilterField>
        <TeamFilter teams={facets.teams} value={filters.values.team} onChange={filters.set.team} />
        <FilterField label={t('acc.tournaments.pickerShow')} htmlFor="picker-show">
          <select
            id="picker-show"
            className="acc-input acc-filter-select"
            value={show}
            onChange={(e) => {
              setShow(e.target.value as Show);
              resetList();
            }}
            data-testid="picker-show"
          >
            {SHOWS.map((key) => (
              <option key={key} value={key}>
                {t(SHOW_LABEL[key])}
              </option>
            ))}
          </select>
        </FilterField>
      </div>
      <FilterChips chips={filters.chips} />
      <ResultStatus shown={rows === null ? null : rows.length} total={total} />
      {adding.error && <div className="acc-error">{adding.error}</div>}
      {loadFailed && (
        <RetryError
          message={t('acc.reports.errorReports')}
          onRetry={() => setAttempt((n) => n + 1)}
        />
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
            overlays={overlays}
            sel={sel}
            selectAllLabel={(all) => t(all ? 'acc.reports.deselectPage' : 'acc.reports.selectPage')}
            isLocked={isMember}
            lockedBadge={t('acc.tournaments.pickerAlready')}
            eventColumn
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
        {/* Not ``disabled``: a failed add must not drop keyboard focus. */}
        <button type="submit" className="acc-btn" aria-disabled={adding.pending || sel.size === 0}>
          {t('acc.tournaments.pickerAdd', { n: sel.size })}
        </button>
      </div>
    </form>
  );
}
