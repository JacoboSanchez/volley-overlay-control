import { useCallback, useEffect, useRef, useState } from 'react';
import { getOverlays } from '../api/overlays';
import type { OverlayPayload } from '../api/overlays';
import { deleteMatches, listReportDays, listReports } from '../api/reports';
import type { MatchSummary } from '../api/reports';
import AddToTournamentDialog from '../components/AddToTournamentDialog';
import EmptyState from '../components/EmptyState';
import MatchCalendar from '../components/MatchCalendar';
import MatchTeams from '../components/MatchTeams';
import { useToast } from '../components/Toast';
import { useConfirm } from '../components/ConfirmProvider';
import { useSelection } from '../hooks/useSelection';
import { useI18n } from '../i18n';
import TournamentsPanel from './TournamentsPanel';

type SortKey = 'ended' | 'duration';
type SortDir = 'asc' | 'desc';
type Tab = 'reports' | 'tournaments';
const TABS: readonly Tab[] = ['reports', 'tournaments'];

const PAGE_SIZE = 20;
const MATCH_MODES = ['indoor', 'beach', 'table_tennis'] as const;

export default function ReportsPage() {
  const { t } = useI18n();
  const { toast } = useToast();
  const confirm = useConfirm();
  const [overlays, setOverlays] = useState<OverlayPayload[]>([]);
  const [oid, setOid] = useState('');
  const [matches, setMatches] = useState<MatchSummary[]>([]);
  const [matchDays, setMatchDays] = useState<string[]>([]);
  const [total, setTotal] = useState(0);
  const [day, setDay] = useState<string | null>(null);
  const [modeFilter, setModeFilter] = useState<string>('');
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
  // ``?tab=tournaments`` deep-links the Tournaments tab.
  const tabRefs = useRef<Partial<Record<Tab, HTMLButtonElement | null>>>({});
  const [tab, setTab] = useState<Tab>(() =>
    new URLSearchParams(window.location.search).get('tab') === 'tournaments'
      ? 'tournaments'
      : 'reports',
  );
  const [addOpen, setAddOpen] = useState(false);

  // Delete handlers can outlive the render that created them. Keep the
  // currently displayed query scopes in refs so a completed deletion never
  // invokes an old ``load`` closure after the operator changed controls.
  const listScope = [oid, modeFilter, day ?? '', sortKey, sortDir, page].join('\u0000');
  const daysScope = [oid, modeFilter].join('\u0000');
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
          // otherwise default to the first.
          const wanted = new URLSearchParams(window.location.search).get('oid');
          const match = wanted && ovs.find((o) => o.oid === wanted);
          setOid(match ? match.oid : ovs[0].oid);
        }
      } catch {
        setError(t('acc.reports.errorOverlays'));
      } finally {
        setOverlaysLoaded(true);
      }
    })();
  }, [t]);

  // Overlay/mode/day/sort/page are server-side filters now, so changing one
  // starts a fresh request while the previous may still be in flight. Only
  // the newest may write state: a slower earlier response landing last would
  // otherwise repopulate the table with rows for controls the operator has
  // already moved on from.
  const loadSeq = useRef(0);

  const load = useCallback(async () => {
    const seq = ++loadSeq.current;
    if (!oid) {
      setMatches([]);
      setTotal(0);
      return;
    }
    setLoading(true);
    setError('');
    try {
      const res = await listReports({
        oid,
        ...(modeFilter ? { mode: modeFilter } : {}),
        day,
        sort: sortKey,
        direction: sortDir,
        limit: PAGE_SIZE,
        offset: page * PAGE_SIZE,
      });
      if (seq !== loadSeq.current) return;
      setMatches(res.matches);
      setTotal(res.count);
    } catch {
      if (seq !== loadSeq.current) return;
      setError(t('acc.reports.errorReports'));
    } finally {
      // The newest request owns the spinner; a superseded one must not
      // clear it while its replacement is still running.
      if (seq === loadSeq.current) setLoading(false);
    }
  }, [day, modeFilter, oid, page, sortDir, sortKey, t]);

  useEffect(() => {
    void load();
  }, [load]);

  // Calendar dots are a separate scalar-only query. Re-read them when the
  // overlay or mode changes, never on page/sort/day changes — plus after a
  // deletion, which can empty a day the calendar would otherwise keep
  // offering until the operator switched overlay or mode.
  const daysSeq = useRef(0);
  const loadDays = useCallback(() => {
    const seq = ++daysSeq.current;
    if (!oid) {
      setMatchDays([]);
      return Promise.resolve();
    }
    return listReportDays({ oid, ...(modeFilter ? { mode: modeFilter } : {}) })
      .then((res) => {
        // Same ordering guard as ``load``.
        if (seq === daysSeq.current) setMatchDays(res.days);
      })
      .catch(() => {
        if (seq === daysSeq.current) setMatchDays([]);
      });
  }, [modeFilter, oid]);

  useEffect(() => {
    void loadDays();
  }, [loadDays]);

  const pageCount = Math.max(1, Math.ceil(total / PAGE_SIZE));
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
  const filtersActive = Boolean(modeFilter || day);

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
    if (next === 'reports') void load();
  }

  /** Select a tab and move keyboard focus to it (arrow keys, and the
   *  "Add matches…" hand-off whose own button unmounts with its panel). */
  function focusTab(next: Tab) {
    selectTab(next);
    tabRefs.current[next]?.focus();
  }

  function onTabKeyDown(e: React.KeyboardEvent) {
    const i = TABS.indexOf(tab);
    const next =
      e.key === 'ArrowRight'
        ? TABS[(i + 1) % TABS.length]
        : e.key === 'ArrowLeft'
          ? TABS[(i + TABS.length - 1) % TABS.length]
          : e.key === 'Home'
            ? TABS[0]
            : e.key === 'End'
              ? TABS[TABS.length - 1]
              : undefined;
    if (!next) return;
    e.preventDefault();
    focusTab(next);
  }

  async function onAddedToTournament(name: string, added: number) {
    setAddOpen(false);
    sel.clear();
    toast(t('acc.tournaments.toastAdded', { n: added, name }));
    // Refresh the Tournament column for the rows just added.
    await load();
  }

  return (
    <div>
      <h2>{t('acc.reports.title')}</h2>
      <p className="acc-muted">{t('acc.reports.intro')}</p>
      {error && <div className="acc-error">{error}</div>}

      <div className="acc-tabs" role="tablist" aria-label={t('acc.reports.title')}>
        {TABS.map((key) => (
          <button
            key={key}
            ref={(el) => {
              tabRefs.current[key] = el;
            }}
            type="button"
            role="tab"
            id={`reports-tab-${key}`}
            aria-selected={tab === key}
            aria-controls="reports-tabpanel"
            // Roving tabindex: Tab reaches the selected tab, arrows move between them.
            tabIndex={tab === key ? 0 : -1}
            className={`acc-tab${tab === key ? ' is-active' : ''}`}
            onClick={() => selectTab(key)}
            onKeyDown={onTabKeyDown}
          >
            {t(key === 'reports' ? 'acc.tournaments.tabAll' : 'acc.tournaments.tabTournaments')}
          </button>
        ))}
      </div>

      <div role="tabpanel" id="reports-tabpanel" aria-labelledby={`reports-tab-${tab}`}>
        {tab === 'tournaments' ? (
          <TournamentsPanel overlays={overlays} onAddMatches={() => focusTab('reports')} />
        ) : overlaysLoaded && !error && overlays.length === 0 ? (
          <EmptyState action={{ to: '/overlays', label: t('acc.cta.createScoreboard') }}>
            {t('acc.reports.emptyNoOverlays')}
          </EmptyState>
        ) : (
          <>
            <label className="acc-field" style={{ maxWidth: 320, marginTop: 12 }}>
              <span>{t('acc.reports.scoreboard')}</span>
              <select
                className="acc-input"
                value={oid}
                onChange={(e) => {
                  setOid(e.target.value);
                  setDay(null);
                  setModeFilter('');
                  setPage(0);
                  clearSelection();
                }}
              >
                {overlays.map((o) => (
                  <option key={o.oid} value={o.oid}>
                    {o.description ? `${o.oid} — ${o.description}` : o.oid}
                  </option>
                ))}
              </select>
            </label>

            {loading ? (
              <p className="acc-muted">{t('acc.common.loading')}</p>
            ) : total === 0 && !filtersActive ? (
              <EmptyState>{t('acc.reports.emptyNoMatches')}</EmptyState>
            ) : (
              <>
                <div className="acc-row acc-reports-filters">
                  <label className="acc-filter-inline">
                    <span>{t('acc.reports.matchType')}</span>
                    <select
                      className="acc-input acc-filter-select"
                      value={modeFilter}
                      onChange={(e) => {
                        setModeFilter(e.target.value);
                        setDay(null);
                        setPage(0);
                        clearSelection();
                      }}
                      data-testid="reports-mode-filter"
                    >
                      <option value="">{t('acc.reports.allTypes')}</option>
                      {MATCH_MODES.map((m) => (
                        <option key={m} value={m}>
                          {t(`rules.mode.${m}`)}
                        </option>
                      ))}
                    </select>
                  </label>
                  <MatchCalendar
                    key={oid + modeFilter}
                    matchDays={matchDays}
                    selected={day}
                    onSelect={(value) => {
                      setDay(value);
                      setPage(0);
                      clearSelection();
                    }}
                  />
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
                  <EmptyState>
                    {day
                      ? t('acc.reports.emptyNoMatchesDay')
                      : t('acc.reports.emptyNoMatchesFilter')}
                  </EmptyState>
                ) : (
                  <table className="acc-table">
                    <thead>
                      <tr>
                        <th scope="col" style={{ width: 32 }}>
                          <input
                            type="checkbox"
                            aria-label={
                              allPageSelected
                                ? t('acc.reports.deselectPage')
                                : t('acc.reports.selectPage')
                            }
                            title={
                              allPageSelected
                                ? t('acc.reports.deselectPage')
                                : t('acc.reports.selectPage')
                            }
                            checked={allPageSelected}
                            ref={(el) => {
                              if (el) el.indeterminate = somePageSelected && !allPageSelected;
                            }}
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
                              aria-label={t('acc.reports.selectMatch')}
                              checked={sel.has(m.match_id)}
                              onChange={() => sel.toggle(m.match_id)}
                            />
                          </td>
                          <td data-label={t('acc.reports.colEnded')}>
                            {m.ended_at ? new Date(m.ended_at * 1000).toLocaleString() : '—'}
                          </td>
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
                {pageCount > 1 && (
                  <div className="acc-row" style={{ alignItems: 'center', gap: 10, marginTop: 4 }}>
                    <button
                      type="button"
                      className="acc-btn ghost"
                      disabled={safePage <= 0}
                      onClick={() => setPage(safePage - 1)}
                    >
                      {t('acc.reports.prevPage')}
                    </button>
                    <span className="acc-muted">
                      {t('acc.reports.pageOf', { page: safePage + 1, pages: pageCount })}
                    </span>
                    <button
                      type="button"
                      className="acc-btn ghost"
                      disabled={safePage >= pageCount - 1}
                      onClick={() => setPage(safePage + 1)}
                    >
                      {t('acc.reports.nextPage')}
                    </button>
                  </div>
                )}
              </>
            )}
          </>
        )}
      </div>

      <AddToTournamentDialog
        open={addOpen}
        matchIds={sel.ids}
        oid={oid}
        onClose={() => setAddOpen(false)}
        onAdded={onAddedToTournament}
        onPartial={() => void load()}
      />
    </div>
  );
}
