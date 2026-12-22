import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Link, Navigate, useParams } from 'react-router';
import * as api from '../api/rosters';
import EmptyState from '../components/EmptyState';
import RetryError from '../components/RetryError';
import MatchesChart, { matchDay } from '../components/rosters/MatchesChart';
import {
  balance,
  filterMatches,
  matchTally,
  playerName,
  playerRows,
  points,
  signed,
  sum,
  type StatsFilter,
  type StatsRow,
} from '../components/rosters/rosterStats';
import { rosterLabel } from '../components/rosters/rosterUtils';
import { apiErrorMessage } from '../hooks/useAsyncAction';
import { useI18n } from '../i18n';

const COLUMNS = {
  matches: (r: StatsRow) => r.matches,
  points,
  perMatch: (r: StatsRow) => points(r) / r.matches,
  kill: (r: StatsRow) => r.kill,
  ace: (r: StatsRow) => r.ace,
  block: (r: StatsRow) => r.block,
  error: (r: StatsRow) => r.error,
  balance,
};
type Column = keyof typeof COLUMNS;
const COLUMN_KEYS = Object.keys(COLUMNS) as Column[];
const NO_FILTER: StatsFilter = { tournamentId: null, from: '', to: '' };

/** A roster's statistics across the matches it was used in. */
export default function RosterStatsPage() {
  const rosterId = Number(useParams().rosterId);
  if (!Number.isInteger(rosterId)) return <Navigate to="/teams" replace />;
  // Another roster starts over: its matches, filters and players are others.
  return <RosterStatsView key={rosterId} rosterId={rosterId} />;
}

function RosterStatsView({ rosterId }: { rosterId: number }) {
  const { t, lang } = useI18n();
  const [stats, setStats] = useState<api.RosterStats | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [filter, setFilter] = useState(NO_FILTER);
  const [playerId, setPlayerId] = useState<number | null>(null);
  const [sort, setSort] = useState<{ column: Column; down: boolean }>({
    column: 'points',
    down: true,
  });
  const requestRef = useRef(0);

  const load = useCallback(async () => {
    const request = ++requestRef.current;
    try {
      const got = await api.getRosterStats(rosterId);
      if (request !== requestRef.current) return;
      setStats(got);
      setError(null);
    } catch (err) {
      if (request === requestRef.current) setError(err ?? true);
    }
  }, [rosterId]);

  useEffect(() => {
    void load();
    return () => {
      requestRef.current += 1;
    };
  }, [load]);

  const matches = useMemo(() => filterMatches(stats?.matches ?? [], filter), [stats, filter]);
  const rows = useMemo(() => playerRows(matches), [matches]);

  const failure = error !== null && (
    <RetryError
      message={apiErrorMessage(error, t('acc.rstats.errorLoad'))}
      onRetry={() => void load()}
    />
  );
  const name = stats && rosterLabel(stats);
  const crumbs = (
    <nav className="acc-trn-crumbs" aria-label={t('acc.tournaments.breadcrumb')}>
      <Link to="/teams">{t('acc.nav.teams')}</Link>
      {name && (
        <>
          <span aria-hidden="true">›</span>
          <span aria-current="page">{name}</span>
        </>
      )}
    </nav>
  );
  if (!stats) {
    return (
      <div>
        {crumbs}
        {failure || <p className="acc-muted">{t('acc.common.loading')}</p>}
      </div>
    );
  }

  const value = COLUMNS[sort.column];
  const order = (r: StatsRow) => (sort.down ? -value(r) : value(r));
  const named = rows
    .filter((r) => r.playerId !== null)
    .sort((a, b) => order(a) - order(b) || balance(b) - balance(a));
  const nobody = rows.find((r) => r.playerId === null);
  const total: StatsRow = { ...sum(rows), playerId: null, matches: matches.length };
  const untyped = matches.reduce((n, m) => n + m.untyped, 0);
  const won = matches.filter((m) => m.won === true).length;
  const lost = matches.filter((m) => m.won === false).length;
  const filtered = filter.tournamentId !== null || !!filter.from || !!filter.to;
  // A filter may leave out every match of the chosen player.
  const picked = named.some((r) => r.playerId === playerId) ? playerId : null;
  const who = picked === null ? t('acc.rstats.team') : playerName(stats, picked);
  const decimal = new Intl.NumberFormat(lang, {
    minimumFractionDigits: 1,
    maximumFractionDigits: 1,
  });
  const format = (row: StatsRow, column: Column) => {
    if (column === 'balance') return signed(balance(row));
    if (column === 'perMatch') return row.matches ? decimal.format(COLUMNS.perMatch(row)) : '—';
    return COLUMNS[column](row);
  };
  const cells = (row: StatsRow) => COLUMN_KEYS.map((c) => <td key={c}>{format(row, c)}</td>);

  return (
    <div>
      {crumbs}
      {failure}
      <h2>{t('acc.rstats.heading', { name: name ?? '' })}</h2>
      <p className="acc-muted">{t('acc.rstats.desc')}</p>

      {stats.matches.length === 0 ? (
        <EmptyState>{t('acc.rstats.none')}</EmptyState>
      ) : (
        <>
          <div className="acc-fbar">
            {stats.tournaments.length > 0 && (
              <label className="acc-ffield">
                <span>{t('acc.tournaments.col')}</span>
                <select
                  className="acc-input acc-filter-select"
                  value={filter.tournamentId ?? ''}
                  onChange={(e) =>
                    setFilter({ ...filter, tournamentId: Number(e.target.value) || null })
                  }
                >
                  <option value="">{t('acc.reports.anyEvent')}</option>
                  {stats.tournaments.map((x) => (
                    <option key={x.id} value={x.id}>
                      {x.name}
                    </option>
                  ))}
                </select>
              </label>
            )}
            {(['from', 'to'] as const).map((end) => (
              <label key={end} className="acc-ffield">
                <span>{t(`acc.rstats.${end}`)}</span>
                <input
                  type="date"
                  className="acc-input"
                  value={filter[end]}
                  onChange={(e) => setFilter({ ...filter, [end]: e.target.value })}
                />
              </label>
            ))}
            {filtered && (
              <button type="button" className="acc-btn ghost" onClick={() => setFilter(NO_FILTER)}>
                {t('acc.common.clearFilters')}
              </button>
            )}
          </div>
          <p className="acc-rstats-summary" role="status">
            {t('acc.rstats.summary', { n: matches.length, won, lost })}
          </p>
          {stats.omitted > 0 && (
            <p className="acc-muted">
              {t('acc.rstats.omitted', { n: stats.matches.length, omitted: stats.omitted })}
            </p>
          )}

          {matches.length === 0 ? (
            <EmptyState>{t('acc.rstats.noneFiltered')}</EmptyState>
          ) : (
            <>
              <div className="acc-section">
                <h3>{t('acc.rstats.players')}</h3>
                <div className="acc-rstats-scroll">
                  <table className="acc-rstats-table" data-testid="roster-stats">
                    <thead>
                      <tr>
                        <th scope="col">{t('acc.rstats.player')}</th>
                        {COLUMN_KEYS.map((c) => {
                          const on = sort.column === c;
                          return (
                            <th
                              key={c}
                              scope="col"
                              aria-sort={on ? (sort.down ? 'descending' : 'ascending') : undefined}
                            >
                              <button
                                type="button"
                                className="acc-sort-th"
                                onClick={() => setSort({ column: c, down: on ? !sort.down : true })}
                              >
                                {t(`acc.rstats.${c}`)}
                                {on && <span aria-hidden="true">{sort.down ? ' ▼' : ' ▲'}</span>}
                              </button>
                            </th>
                          );
                        })}
                      </tr>
                    </thead>
                    <tbody>
                      {named.map((row) => {
                        const player = stats.players.find((p) => p.id === row.playerId);
                        const on = row.playerId === picked;
                        return (
                          <tr key={row.playerId} className={on ? 'is-selected' : undefined}>
                            <th scope="row">
                              <button
                                type="button"
                                className="acc-link"
                                aria-pressed={on}
                                onClick={() => setPlayerId(on ? null : row.playerId)}
                              >
                                <b>{player?.number}</b> {player?.name}
                              </button>
                              {player && !player.in_roster && (
                                <span className="acc-pill">{t('acc.rstats.left')}</span>
                              )}
                            </th>
                            {cells(row)}
                          </tr>
                        );
                      })}
                      {nobody && (
                        <tr className="acc-rstats-dim">
                          <th scope="row">{t('playerPicker.unassigned')}</th>
                          {cells(nobody)}
                        </tr>
                      )}
                    </tbody>
                    <tfoot>
                      <tr>
                        <th scope="row">{t('acc.rstats.total')}</th>
                        {cells(total)}
                      </tr>
                    </tfoot>
                  </table>
                </div>
                <p className="acc-muted">
                  {t('acc.rstats.note')}
                  {untyped > 0 && ` ${t('acc.rstats.untyped', { n: untyped })}`}
                </p>
              </div>

              <div className="acc-section">
                <h3>{t('acc.rstats.byMatch', { who })}</h3>
                <label className="acc-ffield acc-rstats-who">
                  <span>{t('acc.rstats.show')}</span>
                  <select
                    className="acc-input acc-filter-select"
                    value={picked ?? ''}
                    onChange={(e) => setPlayerId(Number(e.target.value) || null)}
                  >
                    <option value="">{t('acc.rstats.team')}</option>
                    {named.map((r) => (
                      <option key={r.playerId} value={r.playerId ?? ''}>
                        {playerName(stats, r.playerId ?? 0)}
                      </option>
                    ))}
                  </select>
                </label>
                <MatchesChart
                  // The match pointed at is of the matches shown until now.
                  key={`${picked}:${matches.length}`}
                  matches={matches}
                  playerId={picked}
                  label={t('acc.rstats.byMatch', { who })}
                />
                <div className="acc-rstats-scroll">
                  <table className="acc-rstats-table" data-testid="roster-stats-matches">
                    <thead>
                      <tr>
                        <th scope="col">{t('acc.reports.colMatch')}</th>
                        <th scope="col">{t('acc.rstats.result')}</th>
                        {(['points', 'kill', 'ace', 'block', 'error', 'balance'] as const).map(
                          (c) => (
                            <th key={c} scope="col">
                              {t(`acc.rstats.${c}`)}
                            </th>
                          ),
                        )}
                      </tr>
                    </thead>
                    <tbody>
                      {matches.map((m) => {
                        const tally = matchTally(m, picked);
                        const rival = m.rival_name || t('acc.rstats.rivalUnnamed');
                        return (
                          <tr key={`${m.match_id}:${m.team}`}>
                            <th scope="row">
                              <a
                                href={`/match/${m.match_id}/report`}
                                target="_blank"
                                rel="noreferrer"
                                className="acc-link"
                              >
                                {rival}
                              </a>{' '}
                              <span className="acc-muted">{matchDay(m, lang)}</span>
                            </th>
                            <td>
                              {m.won !== null &&
                                `${t(m.won ? 'acc.rstats.won' : 'acc.rstats.lost')} `}
                              {m.sets_won}–{m.sets_lost}
                            </td>
                            <td>{points(tally)}</td>
                            <td>{tally.kill}</td>
                            <td>{tally.ace}</td>
                            <td>{tally.block}</td>
                            <td>{tally.error}</td>
                            <td>{signed(balance(tally))}</td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              </div>
            </>
          )}
        </>
      )}
    </div>
  );
}
