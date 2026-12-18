import type { MatchSummary } from '../../api/reports';
import type { Selection } from '../../hooks/useSelection';
import { useI18n } from '../../i18n';
import { matchLabel } from '../../utils/matchLabel';
import MatchTeams, { MatchDuration, MatchEnded } from '../MatchTeams';
import SelectAllCheckbox from '../SelectAllCheckbox';

/** A selectable list of matches from any of the account's scoreboards: when,
 *  where, who and how long. Shared by the tournament's own sections and the
 *  match picker, so both stack the same way on a phone. */
export default function MatchTable({
  matches,
  sel,
  selectAllLabel,
  ariaLabel,
  lockedBadge,
  isLocked,
  reportLinks = false,
  eventColumn = false,
}: {
  matches: readonly MatchSummary[];
  sel: Selection<string>;
  /** Names the header checkbox; *all* says whether it would deselect. */
  selectAllLabel: (all: boolean) => string;
  ariaLabel?: string | undefined;
  /** Rows that cannot be selected, and the pill that says why. */
  isLocked?: (m: MatchSummary) => boolean;
  lockedBadge?: string;
  /** Add a trailing column that opens each match's report. */
  reportLinks?: boolean;
  /** Add a column naming the events each match is already in. */
  eventColumn?: boolean;
}) {
  const { t } = useI18n();
  const selectable = matches.filter((m) => !isLocked?.(m)).map((m) => m.match_id);
  const all = sel.allSelected(selectable);

  return (
    <table className="acc-table acc-trn-matches" aria-label={ariaLabel}>
      <thead>
        <tr>
          <th scope="col">
            {/* On a phone the header row is this cell alone, with its name
                spelled out next to the box (CSS). */}
            <label className="acc-trn-selectall">
              <SelectAllCheckbox
                label={selectAllLabel(all)}
                checked={all}
                indeterminate={sel.someSelected(selectable)}
                disabled={selectable.length === 0}
                onChange={() => sel.toggleAll(selectable)}
              />
              <span aria-hidden="true">{selectAllLabel(all)}</span>
            </label>
          </th>
          <th scope="col">{t('acc.reports.colEnded')}</th>
          <th scope="col">{t('acc.reports.scoreboard')}</th>
          <th scope="col">{t('acc.reports.colMatch')}</th>
          <th scope="col">{t('acc.reports.colDuration')}</th>
          {eventColumn && (
            <th scope="col" className="acc-trn-evcol">
              {t('acc.tournaments.col')}
            </th>
          )}
          {reportLinks && <th scope="col"></th>}
        </tr>
      </thead>
      <tbody>
        {matches.map((m) => {
          const locked = isLocked?.(m) ?? false;
          return (
            <tr key={m.match_id}>
              <td>
                <input
                  type="checkbox"
                  aria-label={t('acc.reports.selectMatch', { match: matchLabel(m, t) })}
                  checked={!locked && sel.has(m.match_id)}
                  disabled={locked}
                  onChange={() => sel.toggle(m.match_id)}
                />
              </td>
              <td data-label={t('acc.reports.colEnded')}>
                <MatchEnded m={m} />
              </td>
              <td data-label={t('acc.reports.scoreboard')}>
                <span className="acc-pill">{m.oid}</span>
              </td>
              <td data-label={t('acc.reports.colMatch')}>
                <MatchTeams m={m} />
                {locked && lockedBadge && (
                  <span className="acc-pill is-on acc-trn-inpill">{lockedBadge}</span>
                )}
              </td>
              <td data-label={t('acc.reports.colDuration')}>
                <MatchDuration m={m} />
              </td>
              {eventColumn && (
                <td
                  className={`acc-trn-evcol${m.tournaments?.length ? '' : ' acc-td-empty'}`}
                  data-label={m.tournaments?.length ? t('acc.tournaments.col') : undefined}
                >
                  {m.tournaments?.map((x) => (
                    <span key={x.id} className="acc-pill is-on acc-tpill">
                      {x.name}
                    </span>
                  ))}
                </td>
              )}
              {reportLinks && (
                <td>
                  <div className="acc-row acc-row-end">
                    <a
                      className="acc-btn ghost"
                      href={`/match/${m.match_id}/report`}
                      target="_blank"
                      rel="noreferrer"
                    >
                      {t('acc.reports.openReport')}
                    </a>
                  </div>
                </td>
              )}
            </tr>
          );
        })}
      </tbody>
    </table>
  );
}
