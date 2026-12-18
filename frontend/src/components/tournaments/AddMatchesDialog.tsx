import { useEffect, useMemo, useState } from 'react';
import type { OverlayPayload } from '../../api/overlays';
import { listReportDays, listReports } from '../../api/reports';
import type { MatchSummary } from '../../api/reports';
import { addTournamentMatches } from '../../api/tournaments';
import type { TournamentDetail } from '../../api/tournaments';
import { useAsyncRunner } from '../../hooks/useAsyncAction';
import { useSelection } from '../../hooks/useSelection';
import { useI18n } from '../../i18n';
import { overlayLabel } from '../../utils/overlayLabel';
import { MATCH_PAGE_SIZE as PAGE_SIZE } from '../../utils/paging';
import Dialog from '../Dialog';
import MatchCalendar from '../MatchCalendar';
import {
  dayChips,
  FilterChips,
  FilterField,
  modeLabel,
  TeamFilter,
  TypeFilter,
  useMatchFacets,
} from '../MatchFilters';
import type { FilterChip } from '../MatchFilters';
import Pager from '../Pager';
import RetryError from '../RetryError';
import MatchTable from './MatchTable';
import PhaseSelect from './PhaseSelect';

const NO_DAYS: string[] = [];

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
  const { t, lang } = useI18n();
  const [oid, setOid] = useState('');
  const [selectedDays, setSelectedDays] = useState<string[]>([]);
  const [mode, setMode] = useState('');
  const [team, setTeam] = useState('');
  const [show, setShow] = useState<Show>('this');
  const facets = useMatchFacets(oid || undefined);
  const [page, setPage] = useState(0);
  const [rows, setRows] = useState<MatchSummary[] | null>(null);
  const [total, setTotal] = useState(0);
  // The days with a match, and the filters they were read for.
  const [days, setDays] = useState<{ key: string; days: string[] }>({ key: '', days: [] });
  const [phaseId, setPhaseId] = useState<number | null>(null);
  const [loadFailed, setLoadFailed] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const adding = useAsyncRunner();
  const sel = useSelection<string>();
  const tournamentId = tournament.id;

  // A type none of the listed scoreboard's matches have is no filter.
  const activeMode = facets.modes.includes(mode) ? mode : '';
  const where = useMemo(
    () =>
      show === 'this'
        ? { notInTournament: tournamentId }
        : show === 'any'
          ? { noTournament: true }
          : {},
    [show, tournamentId],
  );
  const daysKey = [oid, activeMode, team, show].join('|');

  // A filter change starts a new request while the previous one can still
  // be in flight: the cleanup flag keeps a late answer from overwriting it.
  useEffect(() => {
    let stale = false;
    setRows(null);
    setLoadFailed(false);
    listReports({
      ...(oid ? { oid } : {}),
      ...(activeMode ? { mode: activeMode } : {}),
      ...(team ? { team } : {}),
      days: selectedDays,
      limit: PAGE_SIZE,
      offset: page * PAGE_SIZE,
      ...where,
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
  }, [oid, activeMode, team, selectedDays, page, where, attempt]);

  useEffect(() => {
    let stale = false;
    const key = daysKey;
    listReportDays({
      ...(oid ? { oid } : {}),
      ...(activeMode ? { mode: activeMode } : {}),
      ...(team ? { team } : {}),
      ...where,
    })
      .then((res) => {
        if (!stale) setDays({ key, days: res.days });
      })
      .catch(() => {
        if (!stale) setDays({ key, days: [] });
      });
    return () => {
      stale = true;
    };
  }, [oid, activeMode, team, where, daysKey]);

  const pageCount = Math.max(1, Math.ceil(total / PAGE_SIZE));
  const isMember = (m: MatchSummary) => m.tournaments?.some((x) => x.id === tournamentId) ?? false;
  const filtered = Boolean(oid || selectedDays.length || activeMode || team || show !== 'this');

  /** A filter change shows a different list: start it from its first page
   *  with nothing ticked, so "Add N" only ever counts rows that were seen
   *  under the filters now on screen. (Paging keeps the selection.) */
  function refilter(change: () => void) {
    change();
    setPage(0);
    sel.clear();
  }

  const chips: FilterChip[] = dayChips(selectedDays, lang, (next) =>
    refilter(() => setSelectedDays(next)),
  );
  if (activeMode) {
    chips.push({
      key: 'type',
      label: t('acc.reports.chipType', { value: modeLabel(activeMode, t) }),
      onRemove: () => refilter(() => setMode('')),
    });
  }
  if (team) {
    chips.push({
      key: 'team',
      label: t('acc.reports.chipTeam', { value: team }),
      onRemove: () => refilter(() => setTeam('')),
    });
  }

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
        <FilterField label={t('acc.reports.scoreboard')} htmlFor="picker-scoreboard">
          <select
            id="picker-scoreboard"
            className="acc-input acc-filter-select"
            value={oid}
            onChange={(e) => refilter(() => setOid(e.target.value))}
            data-testid="picker-scoreboard"
          >
            <option value="">{t('acc.tournaments.pickerAllScoreboards')}</option>
            {overlays.map((o) => (
              <option key={o.oid} value={o.oid}>
                {overlayLabel(o)}
              </option>
            ))}
          </select>
        </FilterField>
        <TypeFilter
          modes={facets.modes}
          value={activeMode}
          onChange={(next) => refilter(() => setMode(next))}
          testId="picker-mode"
        />
        <FilterField label={t('acc.reports.days')}>
          <MatchCalendar
            // Remounted per set of filters, and empty until their days arrive:
            // the calendar opens on the newest month of its first days only.
            key={daysKey}
            matchDays={days.key === daysKey ? days.days : NO_DAYS}
            selected={selectedDays}
            onSelect={(next) => refilter(() => setSelectedDays(next))}
          />
        </FilterField>
        <TeamFilter
          teams={facets.teams}
          value={team}
          onChange={(next) => refilter(() => setTeam(next))}
        />
        <FilterField label={t('acc.tournaments.pickerShow')} htmlFor="picker-show">
          <select
            id="picker-show"
            className="acc-input acc-filter-select"
            value={show}
            onChange={(e) => refilter(() => setShow(e.target.value as Show))}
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
      <FilterChips chips={chips} />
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
