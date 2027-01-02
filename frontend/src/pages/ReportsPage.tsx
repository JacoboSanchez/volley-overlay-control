import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { getOverlays } from '../api/overlays';
import type { OverlayPayload } from '../api/overlays';
import {
  deleteMatches,
  getMatchVideo,
  listReports,
  setMatchDate,
  setMatchVideo,
} from '../api/reports';
import type { MatchSummary } from '../api/reports';
import { listTournaments } from '../api/tournaments';
import type { Tournament } from '../api/tournaments';
import AddToTournamentDialog from '../components/AddToTournamentDialog';
import Dialog from '../components/Dialog';
import EmptyState from '../components/EmptyState';
import MatchCalendar from '../components/MatchCalendar';
import {
  EventFilter,
  FilterChips,
  FilterField,
  ResultStatus,
  ScoreboardFilter,
  TeamFilter,
  TypeFilter,
  useMatchDays,
  useMatchFacets,
  useMatchFilters,
} from '../components/MatchFilters';
import MatchDateForm from '../components/MatchDateForm';
import MatchVideoForm from '../components/MatchVideoForm';
import MatchTeams, {
  MatchDuration,
  MatchEnded,
  MatchEventsCell,
  MatchScoreboard,
} from '../components/MatchTeams';
import Pager from '../components/Pager';
import SelectAllCheckbox from '../components/SelectAllCheckbox';
import { matchLabel } from '../utils/matchLabel';
import { MATCH_PAGE_SIZE, pageCountFor } from '../utils/paging';
import TabList, { TabPanel } from '../components/TabList';
import { useToast } from '../components/Toast';
import { useConfirm } from '../components/ConfirmProvider';
import { useSelection } from '../hooks/useSelection';
import { useI18n } from '../i18n';
import { openPage } from '../utils/openPage';
import type { VideoTiming } from '../utils/videoTiming';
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

/** What of a match is being edited: its video or its date. */
interface Editing {
  what: 'video' | 'date';
  match: MatchSummary;
}

/** The address of the report that led to this form, never any other page. */
function reportToReturnTo({ what, match: { match_id: matchId } }: Editing): string | null {
  const params = new URLSearchParams(window.location.search);
  const back = params.get('return');
  if (!back || params.get(what) !== matchId) return null;
  const path = `/match/${matchId}/report`;
  if (back === path) return path;
  return back.startsWith(`${path}?`) ? `${path}?${back.slice(path.length + 1)}` : null;
}

export default function ReportsPage() {
  const { t } = useI18n();
  const { toast } = useToast();
  const confirm = useConfirm();
  const [overlays, setOverlays] = useState<OverlayPayload[]>([]);
  const [board, setBoard] = useState<Board | null>(null);
  const allBoards = board?.all === true;
  // The ``oid`` the requests carry: none while every scoreboard is listed.
  const oid = board && !board.all ? board.oid : undefined;
  const boardKey = board === null ? 'pending' : board.all ? 'all' : `one:${board.oid}`;
  const [matches, setMatches] = useState<MatchSummary[]>([]);
  const [total, setTotal] = useState(0);
  // The caller's events, for the Event filter — and whether that list was
  // read: only then does a missing event mean it no longer exists.
  const [events, setEvents] = useState<Tournament[]>([]);
  const [eventsLoaded, setEventsLoaded] = useState(false);
  // A scoreboard with no match at all needs no filters, only saying so —
  // which is also how the page starts, until its first list arrives.
  const [knownEmpty, setKnownEmpty] = useState(true);
  // Bumped by a deletion or a new date: either can take the last match of a
  // type, a team or a day away.
  const [archiveVersion, setArchiveVersion] = useState(0);
  const facets = useMatchFacets(oid, board !== null, archiveVersion);
  const sel = useSelection<string>();
  // Stable across selection changes, unlike `sel` itself — safe as an effect dep.
  const { clear: clearSelection } = sel;
  const [sortKey, setSortKey] = useState<SortKey>('ended');
  const [sortDir, setSortDir] = useState<SortDir>('desc');
  const [page, setPage] = useState(0);
  /** A filter change shows a different list: first page, nothing ticked. */
  const resetList = useCallback(() => {
    setPage(0);
    clearSelection();
  }, [clearSelection]);
  const filters = useMatchFilters({ facets, events, eventsLoaded, onRefilter: resetList });
  const { days, mode: modeFilter, event: eventFilter, team } = filters.values;
  const filtersActive = filters.active;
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
  const [editing, setEditing] = useState<Editing | null>(null);
  // The tournament being managed; its view takes over the whole page.
  const [openTournament, setOpenTournament] = useState<number | null>(null);

  // Delete handlers can outlive the render that created them. Keep the
  // currently displayed query scope in a ref so a completed deletion never
  // invokes an old ``load`` closure after the operator changed controls.
  const filterScope = [boardKey, filters.key].join('\u0000');
  const listScope = [filterScope, days.join(','), sortKey, sortDir, page].join('\u0000');
  const listScopeRef = useRef(listScope);
  listScopeRef.current = listScope;

  // Calendar dots are a separate scalar-only query, re-read when the
  // scoreboard, type, event or team changes (never on page/sort/day changes)
  // and after a deletion, which can empty a day.
  const daysParams = useMemo(
    () => ({ ...(oid ? { oid } : {}), ...filters.params }),
    [oid, filters.params],
  );
  const matchDays = useMatchDays(daysParams, board !== null, archiveVersion);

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
      setEventsLoaded(true);
    } catch {
      // Without the list the Event filter only offers "any" and "none".
    }
  }, []);

  useEffect(() => {
    void loadEvents();
  }, [loadEvents]);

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
        ...filters.params,
        days,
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
  }, [boardKey, days, filters.params, filtersActive, oid, page, sortDir, sortKey, t]);
  // For what finishes later, when the filters may be others.
  const loadRef = useRef(load);
  loadRef.current = load;

  useEffect(() => {
    void load();
  }, [load]);

  const pageCount = pageCountFor(total);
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

  // The header checkbox selects/clears just the rows on the *current page*,
  // adding to (or removing from) any selection made on other pages — so a
  // multi-page delete still works by paging and selecting each page in turn.
  const pageIds = matches.map((m) => m.match_id);
  const allPageSelected = sel.allSelected(pageIds);
  const somePageSelected = sel.someSelected(pageIds);

  async function deleteIds(ids: string[]) {
    const startedListScope = listScope;

    async function refreshStillActiveScopes() {
      // The deleted matches may have been the last of their type, team or
      // day: re-read the facets and the calendar of whatever is on screen.
      setArchiveVersion((v) => v + 1);
      if (listScopeRef.current === startedListScope) {
        if (page !== 0) setPage(0);
        else await load();
      }
    }

    setDeleting(true);
    try {
      const result = await deleteMatches(ids);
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

  async function saveVideo(m: MatchSummary, url: string | null, timing?: VideoTiming | null) {
    await setMatchVideo(m.match_id, url, timing);
    setMatches((rows) =>
      rows.map((row) => (row.match_id === m.match_id ? { ...row, video_url: url } : row)),
    );
  }

  async function saveDate(m: MatchSummary, startedAt: number) {
    await setMatchDate(m.match_id, startedAt);
    // It may belong on another page, or no longer match the chosen days: do
    // not leave it ticked out of sight.
    clearSelection();
    setArchiveVersion((v) => v + 1);
    void loadRef.current();
  }

  // ``?video=<match>`` and ``?date=<match>`` open that form at once: it is
  // where the report's own buttons lead, and ``return`` the way back to it.
  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const what = params.has('date') ? 'date' : 'video';
    const id = params.get(what);
    if (!id) return undefined;
    let current = true;
    getMatchVideo(id).then(
      ({ match }) => {
        if (current) setEditing({ what, match });
      },
      () => {
        if (current) toast(t('acc.reports.errorReports'), 'error');
      },
    );
    return () => {
      current = false;
    };
  }, [t, toast]);

  function closeForm() {
    const back = editing && reportToReturnTo(editing);
    setEditing(null);
    if (back) openPage(back);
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
              <ScoreboardFilter
                id="reports-scoreboard"
                overlays={overlays}
                value={oid ?? ''}
                allowAll={overlays.length > 1}
                onChange={(next) => {
                  setBoard(next ? { all: false, oid: next } : ALL_BOARDS);
                  resetList();
                }}
              />
              {/* Outside the loading switch below: a filter being typed into
                  must not unmount while its own request is in flight. */}
              {!knownEmpty && (
                <>
                  <TypeFilter
                    modes={facets.modes}
                    value={modeFilter}
                    onChange={filters.set.mode}
                    testId="reports-mode-filter"
                  />
                  <FilterField label={t('acc.reports.days')}>
                    <MatchCalendar
                      // Remounted per set of filters, and empty until their
                      // days arrive: it opens on the newest month of those.
                      key={matchDays.scope}
                      matchDays={matchDays.days}
                      selected={days}
                      onSelect={filters.set.days}
                    />
                  </FilterField>
                  <EventFilter events={events} value={eventFilter} onChange={filters.set.event} />
                  <TeamFilter teams={facets.teams} value={team} onChange={filters.set.team} />
                  {/* Not ``disabled`` or conditional: it keeps focus when used. */}
                  <button
                    type="button"
                    className="acc-link acc-link-btn"
                    aria-disabled={!filtersActive}
                    onClick={filters.clear}
                  >
                    {t('acc.common.clearFilters')}
                  </button>
                </>
              )}
            </div>
            {!knownEmpty && <FilterChips chips={filters.chips} />}
            <ResultStatus shown={loading ? null : matches.length} total={total} />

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
                              <MatchScoreboard m={m} overlays={overlays} />
                            </td>
                          )}
                          <td data-label={t('acc.reports.colMatch')}>
                            <MatchTeams m={m} />
                          </td>
                          <MatchEventsCell m={m} />
                          <td data-label={t('acc.reports.colDuration')}>
                            <MatchDuration m={m} />
                          </td>
                          <td>
                            <div className="acc-row acc-row-end acc-reports-actions">
                              {m.video_url && (
                                <a
                                  className="acc-btn ghost"
                                  href={m.video_url}
                                  target="_blank"
                                  rel="noopener noreferrer"
                                  aria-label={t('video.watch')}
                                  title={t('video.watch')}
                                >
                                  <span className="material-icons">play_arrow</span>
                                </a>
                              )}
                              <button
                                type="button"
                                className="acc-btn ghost"
                                aria-label={t('matchDate.change')}
                                title={t('matchDate.change')}
                                onClick={() => setEditing({ what: 'date', match: m })}
                              >
                                <span className="material-icons">calendar_month</span>
                              </button>
                              <button
                                type="button"
                                className="acc-btn ghost"
                                aria-label={t(m.video_url ? 'video.edit' : 'video.add')}
                                title={t(m.video_url ? 'video.edit' : 'video.add')}
                                onClick={() => setEditing({ what: 'video', match: m })}
                              >
                                {m.video_url ? (
                                  <span className="material-icons">edit</span>
                                ) : (
                                  t('video.addShort')
                                )}
                              </button>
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
              </>
            )}
            {/* Outside the loading switch: "Next" keeps the focus while the
                page it asked for loads. */}
            <Pager page={safePage} pageCount={pageCount} onPage={setPage} />
          </>
        )}
      </TabPanel>

      <Dialog open={editing !== null} onClose={closeForm} ariaLabelledBy="match-form-title">
        {editing && (
          <div className={`match-${editing.what}-dialog`}>
            <h3 className="dialog-title" id="match-form-title">
              {t(editing.what === 'date' ? 'matchDate.title' : 'video.title')}
            </h3>
            <p className="acc-muted">{matchLabel(editing.match, t)}</p>
            {editing.what === 'date' ? (
              <MatchDateForm
                key={editing.match.match_id}
                match={editing.match}
                onSave={(startedAt) => saveDate(editing.match, startedAt)}
                onClose={closeForm}
              />
            ) : (
              <MatchVideoForm
                key={editing.match.match_id}
                url={editing.match.video_url ?? null}
                matchId={editing.match.match_id}
                onSave={(url, timing) => saveVideo(editing.match, url, timing)}
                onClose={closeForm}
              />
            )}
          </div>
        )}
      </Dialog>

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
