import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { getOverlays } from '../api/overlays';
import type { OverlayPayload } from '../api/overlays';
import { deleteMatches, listReportDays, listReports } from '../api/reports';
import type { MatchSummary } from '../api/reports';
import { listTournaments } from '../api/tournaments';
import type { Tournament } from '../api/tournaments';
import AddToTournamentDialog from '../components/AddToTournamentDialog';
import EmptyState from '../components/EmptyState';
import MatchCalendar from '../components/MatchCalendar';
import {
  dayChips,
  EventFilter,
  eventParams,
  FilterChips,
  FilterField,
  modeLabel,
  TeamFilter,
  TypeFilter,
  useMatchFacets,
} from '../components/MatchFilters';
import type { EventChoice, FilterChip } from '../components/MatchFilters';
import MatchTeams, { MatchDuration, MatchEnded } from '../components/MatchTeams';
import Pager from '../components/Pager';
import SelectAllCheckbox from '../components/SelectAllCheckbox';
import { matchLabel } from '../utils/matchLabel';
import { MATCH_PAGE_SIZE } from '../utils/paging';
import TabList, { TabPanel } from '../components/TabList';
import { useToast } from '../components/Toast';
import { useConfirm } from '../components/ConfirmProvider';
import { useSelection } from '../hooks/useSelection';
import { useI18n } from '../i18n';
import { overlayLabel } from '../utils/overlayLabel';
import TournamentsPanel from './TournamentsPanel';
import TournamentView from './TournamentView';

type SortKey = 'ended' | 'duration';
type SortDir = 'asc' | 'desc';
type Tab = 'reports' | 'tournaments';
const TABS: readonly Tab[] = ['reports', 'tournaments'];

/** Which scoreboards the list covers: every one of the account's, or one.
 *  ``null`` (the state's start) means the overlays have not loaded yet. */
type Board = { all: true } | { all: false; oid: string };
const ALL_BOARDS: Board = { all: true };
/** ``<option>`` value of "All scoreboards" — no overlay id is empty. */
const ALL_VALUE = '';

export default function ReportsPage() {
  const { t, lang } = useI18n();
  const { toast } = useToast();
  const confirm = useConfirm();
  const [overlays, setOverlays] = useState<OverlayPayload[]>([]);
  const [board, setBoard] = useState<Board | null>(null);
  const allBoards = board?.all === true;
  // The ``oid`` the requests carry: none while every scoreboard is listed.
  const oid = board && !board.all ? board.oid : undefined;
  const boardKey = board === null ? 'pending' : board.all ? 'all' : `one:${board.oid}`;
  const [matches, setMatches] = useState<MatchSummary[]>([]);
  const [matchDays, setMatchDays] = useState<string[]>([]);
  const [total, setTotal] = useState(0);
  const [days, setDays] = useState<string[]>([]);
  const [modeFilter, setModeFilter] = useState<string>('');
  const [eventFilter, setEventFilter] = useState<EventChoice>('');
  const [team, setTeam] = useState('');
  // The caller's events, for the Event filter.
  const [events, setEvents] = useState<Tournament[]>([]);
  // A scoreboard with no match at all needs no filters, only saying so —
  // which is also how the page starts, until its first list arrives.
  const [knownEmpty, setKnownEmpty] = useState(true);
  const [facetsVersion, setFacetsVersion] = useState(0);
  const facets = useMatchFacets(oid, board !== null, facetsVersion);
  const sel = useSelection<string>();
  // Stable across selection changes, unlike `sel` itself — safe as an effect dep.
  const { clear: clearSelection } = sel;
  const [sortKey, setSortKey] = useState<SortKey>('ended');
  const [sortDir, setSortDir] = useState<SortDir>('desc');
  const [page, setPage] = useState(0);
  // In-flight guard: a fast double-tap must not fan out the delete twice.
  const [deleting, setDeleting] = useState(false);
  const [loading, setLoading] = useState(false);
  const [overlaysLoaded, setOverlaysLoaded] = useState(false);
  const [error, setError] = useState('');
  // ``?tab=events`` deep-links the Events tab (tournaments in the code).
  const [tab, setTab] = useState<Tab>(() =>
    new URLSearchParams(window.location.search).get('tab') === 'events' ? 'tournaments' : 'reports',
  );
  const [addOpen, setAddOpen] = useState(false);
  // The tournament being managed; its view takes over the whole page.
  const [openTournament, setOpenTournament] = useState<number | null>(null);

  // Delete handlers can outlive the render that created them. Keep the
  // currently displayed query scopes in refs so a completed deletion never
  // invokes an old ``load`` closure after the operator changed controls.
  const filterScope = [boardKey, modeFilter, eventFilter, team].join('\u0000');
  const listScope = [filterScope, days.join(','), sortKey, sortDir, page].join('\u0000');
  const daysScope = filterScope;
  const filtersActive = Boolean(modeFilter || days.length || eventFilter || team);
  const listScopeRef = useRef(listScope);
  const daysScopeRef = useRef(daysScope);
  listScopeRef.current = listScope;
  daysScopeRef.current = daysScope;

  useEffect(() => {
    void (async () => {
      try {
        const ovs = await getOverlays();
        setOverlays(ovs);
        if (ovs[0]) {
          // Honour a ``?oid=`` deep link (e.g. the board's "All reports"
          // share link) when it matches one of the user's overlays;
          // otherwise list every scoreboard — or the only one there is.
          const wanted = new URLSearchParams(window.location.search).get('oid');
          const match = wanted && ovs.find((o) => o.oid === wanted);
          if (match) setBoard({ all: false, oid: match.oid });
          else setBoard(ovs.length > 1 ? ALL_BOARDS : { all: false, oid: ovs[0].oid });
        }
      } catch {
        setError(t('acc.reports.errorOverlays'));
      } finally {
        setOverlaysLoaded(true);
      }
    })();
  }, [t]);

  const loadEvents = useCallback(async () => {
    try {
      setEvents(await listTournaments());
    } catch {
      // Without the list the Event filter only offers "any" and "none".
    }
  }, []);

  useEffect(() => {
    void loadEvents();
  }, [loadEvents]);

  // A type the scoreboard on screen has no match of cannot be filtered by
  // (another scoreboard was picked, or its last such match was deleted).
  useEffect(() => {
    if (modeFilter && !facets.modes.includes(modeFilter)) setModeFilter('');
  }, [facets.modes, modeFilter]);

  // Nor can an event that no longer exists.
  useEffect(() => {
    if (eventFilter && eventFilter !== 'none' && events.length > 0) {
      if (!events.some((e) => String(e.id) === eventFilter)) setEventFilter('');
    }
  }, [eventFilter, events]);

  // Overlay/mode/day/sort/page are server-side filters now, so changing one
  // starts a fresh request while the previous may still be in flight. Only
  // the newest may write state: a slower earlier response landing last would
  // otherwise repopulate the table with rows for controls the operator has
  // already moved on from.
  const loadSeq = useRef(0);

  const load = useCallback(async () => {
    const seq = ++loadSeq.current;
    if (boardKey === 'pending') {
      setMatches([]);
      setTotal(0);
      return;
    }
    setLoading(true);
    setError('');
    try {
      const res = await listReports({
        ...(oid ? { oid } : {}),
        ...(modeFilter ? { mode: modeFilter } : {}),
        days,
        ...eventParams(eventFilter),
        ...(team ? { team } : {}),
        sort: sortKey,
        direction: sortDir,
        limit: MATCH_PAGE_SIZE,
        offset: page * MATCH_PAGE_SIZE,
      });
      if (seq !== loadSeq.current) return;
      setMatches(res.matches);
      setTotal(res.count);
      setKnownEmpty(res.count === 0 && !filtersActive);
    } catch {
      if (seq !== loadSeq.current) return;
      setError(t('acc.reports.errorReports'));
    } finally {
      // The newest request owns the spinner; a superseded one must not
      // clear it while its replacement is still running.
      if (seq === loadSeq.current) setLoading(false);
    }
  }, [
    boardKey,
    days,
    eventFilter,
    filtersActive,
    modeFilter,
    oid,
    page,
    sortDir,
    sortKey,
    t,
    team,
  ]);

  useEffect(() => {
    void load();
  }, [load]);

  // Calendar dots are a separate scalar-only query. Re-read them when the
  // overlay, type, event or team changes, never on page/sort/day changes — plus after a
  // deletion, which can empty a day the calendar would otherwise keep
  // offering until the operator switched overlay or mode.
  const daysSeq = useRef(0);
  const loadDays = useCallback(() => {
    const seq = ++daysSeq.current;
    if (boardKey === 'pending') {
      setMatchDays([]);
      return Promise.resolve();
    }
    return listReportDays({
      ...(oid ? { oid } : {}),
      ...(modeFilter ? { mode: modeFilter } : {}),
      ...eventParams(eventFilter),
      ...(team ? { team } : {}),
    })
      .then((res) => {
        // Same ordering guard as ``load``.
        if (seq === daysSeq.current) setMatchDays(res.days);
      })
      .catch(() => {
        if (seq === daysSeq.current) setMatchDays([]);
      });
  }, [boardKey, eventFilter, modeFilter, oid, team]);

  useEffect(() => {
    void loadDays();
  }, [loadDays]);

  const pageCount = Math.max(1, Math.ceil(total / MATCH_PAGE_SIZE));
  const safePage = Math.min(page, pageCount - 1);

  useEffect(() => {
    if (page !== safePage) setPage(safePage);
  }, [page, safePage]);

  function toggleSort(key: SortKey) {
    setPage(0);
    clearSelection();
    if (key === sortKey) {
      setSortDir((d) => (d === 'asc' ? 'desc' : 'asc'));
    } else {
      setSortKey(key);
      // Dates default newest-first; durations default longest-first.
      setSortDir('desc');
    }
  }

  function sortArrow(key: SortKey) {
    if (key !== sortKey) return '';
    return sortDir === 'asc' ? ' ▲' : ' ▼';
  }

  const someSelected = sel.size > 0;

  /** A filter change shows a different list: first page, nothing ticked. */
  const refilter = useCallback(
    (change: () => void) => {
      change();
      setPage(0);
      clearSelection();
    },
    [clearSelection],
  );

  const chips = useMemo<FilterChip[]>(() => {
    const out = dayChips(days, lang, (next) => refilter(() => setDays(next)));
    if (modeFilter) {
      out.push({
        key: 'type',
        label: t('acc.reports.chipType', { value: modeLabel(modeFilter, t) }),
        onRemove: () => refilter(() => setModeFilter('')),
      });
    }
    if (eventFilter) {
      const name =
        eventFilter === 'none'
          ? t('acc.reports.noEvent')
          : (events.find((e) => String(e.id) === eventFilter)?.name ?? '');
      out.push({
        key: 'event',
        label: eventFilter === 'none' ? name : t('acc.reports.chipEvent', { value: name }),
        onRemove: () => refilter(() => setEventFilter('')),
      });
    }
    if (team) {
      out.push({
        key: 'team',
        label: t('acc.reports.chipTeam', { value: team }),
        onRemove: () => refilter(() => setTeam('')),
      });
    }
    return out;
  }, [days, eventFilter, events, lang, modeFilter, refilter, t, team]);

  function clearFilters() {
    if (!filtersActive) return;
    refilter(() => {
      setDays([]);
      setModeFilter('');
      setEventFilter('');
      setTeam('');
    });
  }

  // The header checkbox selects/clears just the rows on the *current page*,
  // adding to (or removing from) any selection made on other pages — so a
  // multi-page delete still works by paging and selecting each page in turn.
  const pageIds = matches.map((m) => m.match_id);
  const allPageSelected = sel.allSelected(pageIds);
  const somePageSelected = sel.someSelected(pageIds);

  async function deleteIds(ids: string[]) {
    const startedListScope = listScope;
    const startedDaysScope = daysScope;

    async function refreshStillActiveScopes() {
      if (listScopeRef.current === startedListScope) {
        if (page !== 0) setPage(0);
        else await load();
      }
      // ``load`` can remain in flight while the operator changes overlay or
      // mode, so validate the calendar scope again immediately before using
      // this render's ``loadDays`` closure.
      if (daysScopeRef.current === startedDaysScope) await loadDays();
    }

    setDeleting(true);
    try {
      const result = await deleteMatches(ids);
      // The deleted matches may have been the last of their type or team.
      setFacetsVersion((v) => v + 1);
      sel.clear();
      await refreshStillActiveScopes();
      if (result.deleted > 0) toast(t('acc.reports.toastDeleted', { n: result.deleted }));
      if (result.deleted < result.requested) toast(t('acc.reports.errorDelete'), 'error');
    } catch {
      toast(t('acc.reports.errorDelete'), 'error');
      // A large selection is sent in chunks, so a failure can still leave
      // earlier chunks deleted. The client cannot safely distinguish a
      // rejected chunk from a committed chunk whose response was lost, so
      // discard the whole selection rather than retaining stale ids.
      sel.clear();
      await refreshStillActiveScopes();
    } finally {
      setDeleting(false);
    }
  }

  async function onDeleteOne(m: MatchSummary) {
    if (deleting) return;
    const ok = await confirm({
      title: t('acc.reports.confirmDeleteTitle'),
      message: t('acc.reports.confirmDeleteMsg'),
      confirmLabel: t('acc.common.delete'),
      danger: true,
    });
    if (!ok) return;
    await deleteIds([m.match_id]);
  }

  async function onDeleteSelected() {
    if (deleting) return;
    const ids = sel.ids;
    if (ids.length === 0) return;
    const ok = await confirm({
      title: t('acc.reports.confirmDeleteSelectedTitle'),
      message: t('acc.reports.confirmDeleteSelectedMsg', { n: ids.length }),
      confirmLabel: t('acc.common.delete'),
      danger: true,
    });
    if (!ok) return;
    await deleteIds(ids);
  }

  function selectTab(next: Tab) {
    if (next === tab) return;
    setTab(next);
    // Tournaments can be renamed / deleted and matches removed in the
    // Tournaments tab, so the Tournament column is re-read on the way back.
    if (next === 'reports') {
      void load();
      void loadEvents();
    }
  }

  // Leaving a tournament unmounts whatever had focus there: land on the tab
  // the operator came back to instead of the top of the page.
  const leftTournament = useRef(false);
  useEffect(() => {
    if (!leftTournament.current) return;
    leftTournament.current = false;
    document.getElementById(`reports-tab-${tab}`)?.focus();
  });

  function exitTournament(next: Tab) {
    leftTournament.current = true;
    setOpenTournament(null);
    selectTab(next);
  }

  async function onAddedToTournament(name: string, added: number) {
    setAddOpen(false);
    sel.clear();
    toast(t('acc.tournaments.toastAdded', { n: added, name }));
    // Refresh the Tournament column for the rows just added, and the Event
    // filter for an event the dialog may have created.
    void loadEvents();
    await load();
  }

  if (openTournament !== null) {
    return <TournamentView id={openTournament} overlays={overlays} onExit={exitTournament} />;
  }

  return (
    <div>
      <h2>{t('acc.reports.title')}</h2>
      <p className="acc-muted">{t('acc.reports.intro')}</p>
      {error && <div className="acc-error">{error}</div>}

      <TabList
        tabs={TABS.map((key) => ({
          key,
          label: t(key === 'reports' ? 'acc.tournaments.tabAll' : 'acc.tournaments.tabTournaments'),
        }))}
        value={tab}
        onChange={selectTab}
        idPrefix="reports-tab"
        panelId="reports-tabpanel"
        ariaLabel={t('acc.reports.title')}
      />

      <TabPanel idPrefix="reports-tab" panelId="reports-tabpanel" value={tab}>
        {tab === 'tournaments' ? (
          <TournamentsPanel overlays={overlays} onOpen={setOpenTournament} />
        ) : overlaysLoaded && !error && overlays.length === 0 ? (
          <EmptyState action={{ to: '/overlays', label: t('acc.cta.createScoreboard') }}>
            {t('acc.reports.emptyNoOverlays')}
          </EmptyState>
        ) : (
          <>
            <div className="acc-fbar">
              <FilterField label={t('acc.reports.scoreboard')} htmlFor="reports-scoreboard">
                <select
                  id="reports-scoreboard"
                  className="acc-input acc-filter-select"
                  value={oid ?? ALL_VALUE}
                  onChange={(e) => {
                    const next = e.target.value;
                    refilter(() =>
                      setBoard(next === ALL_VALUE ? ALL_BOARDS : { all: false, oid: next }),
                    );
                  }}
                >
                  {overlays.length > 1 && (
                    <option value={ALL_VALUE}>{t('acc.reports.allScoreboards')}</option>
                  )}
                  {overlays.map((o) => (
                    <option key={o.oid} value={o.oid}>
                      {overlayLabel(o)}
                    </option>
                  ))}
                </select>
              </FilterField>
              {/* Outside the loading switch below: a filter being typed into
                  must not unmount while its own request is in flight. */}
              {!knownEmpty && (
                <>
                  <TypeFilter
                    modes={facets.modes}
                    value={modeFilter}
                    onChange={(mode) => refilter(() => setModeFilter(mode))}
                    testId="reports-mode-filter"
                  />
                  <FilterField label={t('acc.reports.days')}>
                    <MatchCalendar
                      key={daysScope}
                      matchDays={matchDays}
                      selected={days}
                      onSelect={(next) => refilter(() => setDays(next))}
                    />
                  </FilterField>
                  <EventFilter
                    events={events}
                    value={eventFilter}
                    onChange={(choice) => refilter(() => setEventFilter(choice))}
                  />
                  <TeamFilter
                    teams={facets.teams}
                    value={team}
                    onChange={(next) => refilter(() => setTeam(next))}
                  />
                  {/* Not ``disabled`` or conditional: it keeps focus when used. */}
                  <button
                    type="button"
                    className="acc-cal-link acc-fclear"
                    aria-disabled={!filtersActive}
                    onClick={clearFilters}
                  >
                    {t('acc.reports.clearFilters')}
                  </button>
                </>
              )}
            </div>
            {!knownEmpty && <FilterChips chips={chips} />}

            {loading ? (
              <p className="acc-muted">{t('acc.common.loading')}</p>
            ) : total === 0 && !filtersActive ? (
              <EmptyState>{t('acc.reports.emptyNoMatches')}</EmptyState>
            ) : (
              <>
                <div className="acc-row acc-reports-filters">
                  <span className="acc-muted">
                    {t('acc.reports.showing', { shown: matches.length, total })}
                  </span>
                  {someSelected && (
                    <button
                      type="button"
                      className="acc-btn"
                      disabled={deleting}
                      onClick={() => setAddOpen(true)}
                    >
                      {t('acc.tournaments.addSelected')}
                    </button>
                  )}
                  {someSelected && (
                    <button
                      type="button"
                      className="acc-btn danger"
                      disabled={deleting}
                      onClick={onDeleteSelected}
                    >
                      {t('acc.reports.deleteSelected', {
                        n: sel.size,
                      })}
                    </button>
                  )}
                </div>
                {matches.length === 0 ? (
                  <EmptyState>{t('acc.reports.emptyNoMatchesFilter')}</EmptyState>
                ) : (
                  <table className="acc-table">
                    <thead>
                      <tr>
                        <th scope="col" className="acc-col-check">
                          <SelectAllCheckbox
                            label={t(
                              allPageSelected
                                ? 'acc.reports.deselectPage'
                                : 'acc.reports.selectPage',
                            )}
                            checked={allPageSelected}
                            indeterminate={somePageSelected}
                            onChange={() => sel.toggleAll(pageIds)}
                          />
                        </th>
                        <th scope="col">
                          <button
                            type="button"
                            className="acc-sort-th"
                            onClick={() => toggleSort('ended')}
                          >
                            {t('acc.reports.colEnded')}
                            {sortArrow('ended')}
                          </button>
                        </th>
                        {allBoards && <th scope="col">{t('acc.reports.scoreboard')}</th>}
                        <th scope="col">{t('acc.reports.colMatch')}</th>
                        <th scope="col">{t('acc.tournaments.col')}</th>
                        <th scope="col">
                          <button
                            type="button"
                            className="acc-sort-th"
                            onClick={() => toggleSort('duration')}
                          >
                            {t('acc.reports.colDuration')}
                            {sortArrow('duration')}
                          </button>
                        </th>
                        <th scope="col"></th>
                      </tr>
                    </thead>
                    <tbody>
                      {matches.map((m) => (
                        <tr key={m.match_id}>
                          <td>
                            <input
                              type="checkbox"
                              aria-label={t('acc.reports.selectMatch', { match: matchLabel(m, t) })}
                              checked={sel.has(m.match_id)}
                              onChange={() => sel.toggle(m.match_id)}
                            />
                          </td>
                          <td data-label={t('acc.reports.colEnded')}>
                            <MatchEnded m={m} />
                          </td>
                          {allBoards && (
                            <td data-label={t('acc.reports.scoreboard')}>
                              <span className="acc-pill">{m.oid}</span>
                            </td>
                          )}
                          <td data-label={t('acc.reports.colMatch')}>
                            <MatchTeams m={m} />
                          </td>
                          <td
                            // Stacked phone layout: no empty padded block for a
                            // match that is in no tournament.
                            className={m.tournaments?.length ? undefined : 'acc-td-empty'}
                            data-label={
                              m.tournaments?.length ? t('acc.tournaments.col') : undefined
                            }
                          >
                            {m.tournaments?.map((x) => (
                              <span key={x.id} className="acc-pill is-on acc-tpill">
                                {x.name}
                              </span>
                            ))}
                          </td>
                          <td data-label={t('acc.reports.colDuration')}>
                            <MatchDuration m={m} />
                          </td>
                          <td>
                            <div className="acc-row acc-row-end" style={{ gap: 6 }}>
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
                                aria-label={t('acc.reports.deleteOne')}
                                title={t('acc.reports.deleteOne')}
                                disabled={deleting}
                                onClick={() => onDeleteOne(m)}
                              >
                                <span className="material-icons">delete</span>
                              </button>
                            </div>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                )}
                <Pager page={safePage} pageCount={pageCount} onPage={setPage} />
              </>
            )}
          </>
        )}
      </TabPanel>

      <AddToTournamentDialog
        open={addOpen}
        matchIds={sel.ids}
        oid={oid ?? ''}
        onClose={() => setAddOpen(false)}
        onAdded={onAddedToTournament}
        onPartial={() => void load()}
      />
    </div>
  );
}
