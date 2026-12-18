import { useEffect, useId, useRef, useState } from 'react';
import type { ReactNode } from 'react';
import { listReportFacets } from '../api/reports';
import type { ReportFacets } from '../api/reports';
import { useI18n } from '../i18n';
import type { Translate } from '../i18n';
import { dayRuns, formatRun } from '../utils/days';

/** Filters shared by the report list and the "add matches" picker. */

const NO_FACETS: ReportFacets = { modes: [], teams: [] };

/** Past this many events the Event filter is typed into, not scrolled. */
export const EVENT_SELECT_LIMIT = 15;

/** The Event filter's value: any event, none at all, or one event's id. */
export type EventChoice = '' | 'none' | `${number}`;

/** The list parameters an Event choice stands for. */
export function eventParams(choice: EventChoice): {
  tournamentId?: number;
  noTournament?: boolean;
} {
  if (choice === 'none') return { noTournament: true };
  return choice ? { tournamentId: Number(choice) } : {};
}

/**
 * What the caller's matches offer to filter by — for one scoreboard, or all
 * of them without *oid*. Re-read whenever *refresh* changes (a deletion can
 * remove the last match of a type). A failed read offers nothing, which
 * only hides the Type filter and the team suggestions.
 */
export function useMatchFacets(oid: string | undefined, enabled = true, refresh = 0): ReportFacets {
  const [state, setState] = useState<{ key: string; facets: ReportFacets }>({
    key: '',
    facets: NO_FACETS,
  });
  const key = `${oid ?? ''}`;
  useEffect(() => {
    if (!enabled) return;
    let stale = false;
    listReportFacets(oid || undefined)
      .then((facets) => {
        if (!stale) setState({ key: oid ?? '', facets });
      })
      .catch(() => {
        if (!stale) setState({ key: oid ?? '', facets: NO_FACETS });
      });
    return () => {
      stale = true;
    };
  }, [oid, enabled, refresh]);
  // Another scoreboard's facets are not this one's: offer nothing meanwhile.
  return state.key === key ? state.facets : NO_FACETS;
}

/** One labelled control of a filter bar. */
export function FilterField({
  label,
  htmlFor,
  children,
}: {
  label: string;
  htmlFor?: string | undefined;
  children: ReactNode;
}) {
  return (
    <div className="acc-ffield">
      {htmlFor ? <label htmlFor={htmlFor}>{label}</label> : <span>{label}</span>}
      {children}
    </div>
  );
}

export function modeLabel(mode: string, t: Translate): string {
  const key = `rules.mode.${mode}`;
  const label = t(key);
  // An unknown type (a newer server) still gets a name: its own.
  return label === key ? mode : label;
}

/** The match-type filter: only when the matches span more than one type,
 *  and offering only the types that occur. */
export function TypeFilter({
  modes,
  value,
  onChange,
  testId,
}: {
  modes: readonly string[];
  value: string;
  onChange: (mode: string) => void;
  testId?: string | undefined;
}) {
  const { t } = useI18n();
  const id = useId();
  if (modes.length < 2) return null;
  return (
    <FilterField label={t('acc.reports.matchType')} htmlFor={id}>
      <select
        id={id}
        className="acc-input acc-filter-select"
        value={modes.includes(value) ? value : ''}
        onChange={(e) => onChange(e.target.value)}
        data-testid={testId}
      >
        <option value="">{t('acc.reports.allTypes')}</option>
        {modes.map((m) => (
          <option key={m} value={m}>
            {modeLabel(m, t)}
          </option>
        ))}
      </select>
    </FilterField>
  );
}

const TEAM_DEBOUNCE_MS = 300;

/** Free-text team filter with the known team names as suggestions. The
 *  list is asked for once typing pauses, not on every keystroke. */
export function TeamFilter({
  teams,
  value,
  onChange,
}: {
  teams: readonly string[];
  value: string;
  onChange: (team: string) => void;
}) {
  const { t } = useI18n();
  const id = useId();
  const [text, setText] = useState(value);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const latest = useRef(onChange);
  latest.current = onChange;

  // Follow a value set from outside (a removed chip, "Clear filters"), but
  // leave the box alone while it only differs by the spaces being typed.
  useEffect(() => {
    setText((current) => (current.trim() === value ? current : value));
  }, [value]);

  useEffect(
    () => () => {
      if (timer.current) clearTimeout(timer.current);
    },
    [],
  );

  function edit(next: string) {
    setText(next);
    if (timer.current) clearTimeout(timer.current);
    timer.current = setTimeout(() => latest.current(next.trim()), TEAM_DEBOUNCE_MS);
  }

  return (
    <FilterField label={t('acc.reports.teamFilter')} htmlFor={id}>
      <input
        id={id}
        type="text"
        className="acc-input acc-filter-select acc-filter-team"
        value={text}
        placeholder={t('acc.reports.anyTeam')}
        autoComplete="off"
        list={`${id}-teams`}
        onChange={(e) => edit(e.target.value)}
      />
      <datalist id={`${id}-teams`}>
        {teams.map((name) => (
          <option key={name} value={name} />
        ))}
      </datalist>
    </FilterField>
  );
}

/** The Event filter: a dropdown of the caller's events, or — past
 *  {@link EVENT_SELECT_LIMIT} of them — a box to type an event's name into. */
export function EventFilter({
  events,
  value,
  onChange,
}: {
  events: readonly { id: number; name: string }[];
  value: EventChoice;
  onChange: (choice: EventChoice) => void;
}) {
  const { t } = useI18n();
  const id = useId();
  const noneLabel = t('acc.reports.noEvent');
  const nameOf = (choice: EventChoice) =>
    choice === 'none' ? noneLabel : (events.find((e) => String(e.id) === choice)?.name ?? '');
  const [text, setText] = useState(() => nameOf(value));
  const typed = events.length > EVENT_SELECT_LIMIT;

  // A choice made elsewhere (a removed chip) rewrites the box; typing a
  // name that is not an event's (yet) does not.
  const shown = useRef(value);
  useEffect(() => {
    if (shown.current === value) return;
    shown.current = value;
    setText(nameOf(value));
    // eslint-disable-next-line react-hooks/exhaustive-deps -- follows `value` only
  }, [value]);

  if (!typed) {
    return (
      <FilterField label={t('acc.tournaments.col')} htmlFor={id}>
        <select
          id={id}
          className="acc-input acc-filter-select"
          value={value}
          onChange={(e) => onChange(e.target.value as EventChoice)}
        >
          <option value="">{t('acc.reports.anyEvent')}</option>
          <option value="none">{noneLabel}</option>
          {events.map((e) => (
            <option key={e.id} value={String(e.id)}>
              {e.name}
            </option>
          ))}
        </select>
      </FilterField>
    );
  }

  function edit(next: string) {
    setText(next);
    const wanted = next.trim().toLowerCase();
    const match = events.find((e) => e.name.trim().toLowerCase() === wanted);
    const choice: EventChoice = !wanted
      ? ''
      : wanted === noneLabel.toLowerCase()
        ? 'none'
        : match
          ? `${match.id}`
          : value;
    // Half a name is not a choice: the filter changes on a whole one.
    if (!wanted || wanted === noneLabel.toLowerCase() || match) {
      shown.current = choice;
      if (choice !== value) onChange(choice);
    }
  }

  return (
    <FilterField label={t('acc.tournaments.col')} htmlFor={id}>
      <input
        id={id}
        type="text"
        className="acc-input acc-filter-select acc-filter-team"
        value={text}
        placeholder={t('acc.reports.anyEvent')}
        autoComplete="off"
        list={`${id}-events`}
        onChange={(e) => edit(e.target.value)}
      />
      <datalist id={`${id}-events`}>
        <option value={noneLabel} />
        {events.map((e) => (
          <option key={e.id} value={e.name} />
        ))}
      </datalist>
    </FilterField>
  );
}

export interface FilterChip {
  key: string;
  label: string;
  onRemove: () => void;
}

/** One removable chip per run of consecutive selected days. */
export function dayChips(
  days: readonly string[],
  lang: string,
  onChange: (days: string[]) => void,
): FilterChip[] {
  return dayRuns(days).map((run) => ({
    key: `days:${run[0]}`,
    label: formatRun(run, lang),
    onRemove: () => onChange(days.filter((d) => d < run[0] || d > run[1])),
  }));
}

/** The active filters, each removable on its own. Always rendered, so a
 *  removed chip can hand its focus to the group instead of losing it. */
export function FilterChips({ chips }: { chips: readonly FilterChip[] }) {
  const { t } = useI18n();
  const group = useRef<HTMLDivElement>(null);
  return (
    <div
      ref={group}
      className="acc-fchips"
      role="group"
      aria-label={t('acc.reports.activeFilters')}
      tabIndex={-1}
    >
      {chips.map((chip) => (
        <span key={chip.key} className="acc-fchip">
          {chip.label}
          <button
            type="button"
            aria-label={t('acc.reports.removeFilter', { filter: chip.label })}
            onClick={() => {
              chip.onRemove();
              group.current?.focus();
            }}
          >
            <span aria-hidden="true">×</span>
          </button>
        </span>
      ))}
    </div>
  );
}
