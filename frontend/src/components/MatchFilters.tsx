import { useEffect, useId, useMemo, useRef, useState } from 'react';
import type { ReactNode } from 'react';
import type { OverlayPayload } from '../api/overlays';
import { listReportDays, listReportFacets } from '../api/reports';
import type { ReportDaysParams, ReportFacets } from '../api/reports';
import { useI18n } from '../i18n';
import type { Translate } from '../i18n';
import { dayRuns, formatRun } from '../utils/days';
import { overlayLabel } from '../utils/overlayLabel';

/** Filters shared by the report list and the "add matches" picker. */

const NO_FACETS: ReportFacets = { modes: [], teams: [] };
const NO_DAYS: string[] = [];

/** An event as the filters need it. */
export interface EventOption {
  id: number;
  name: string;
}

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

/** What an Event choice is called: the event's name, "Not in an event", or
 *  nothing for "any" (and for an event that is not in *events*). */
export function eventName(
  choice: EventChoice,
  events: readonly EventOption[],
  t: Translate,
): string {
  if (choice === 'none') return t('acc.reports.noEvent');
  return events.find((e) => String(e.id) === choice)?.name ?? '';
}

/** The facets of a scoreboard, and whether they are that scoreboard's yet:
 *  until *loaded*, the empty lists say nothing about what it holds. */
export interface MatchFacets extends ReportFacets {
  loaded: boolean;
}

/**
 * What the caller's matches offer to filter by — for one scoreboard, or all
 * of them without *oid*. Re-read whenever *refresh* changes (a deletion can
 * remove the last match of a type). A failed read offers nothing, which
 * only hides the Type filter and the team suggestions.
 */
export function useMatchFacets(oid: string | undefined, enabled = true, refresh = 0): MatchFacets {
  // ``null`` until the first answer: no scoreboard's facets are known yet.
  const [state, setState] = useState<{ key: string; facets: ReportFacets } | null>(null);
  const key = oid ?? '';
  useEffect(() => {
    if (!enabled) return;
    let stale = false;
    listReportFacets(key || undefined)
      .then((facets) => {
        if (!stale) setState({ key, facets });
      })
      .catch(() => {
        if (!stale) setState({ key, facets: NO_FACETS });
      });
    return () => {
      stale = true;
    };
  }, [key, enabled, refresh]);
  // Another scoreboard's facets are not this one's: offer nothing meanwhile.
  const loaded = enabled && state?.key === key;
  const facets = loaded && state ? state.facets : NO_FACETS;
  return useMemo(() => ({ ...facets, loaded }), [facets, loaded]);
}

/**
 * The days with a match under *params* (the list's filters, minus the days
 * themselves), for the calendar's dots. Re-read whenever *refresh* changes.
 * ``scope`` names the filters the days belong to: until they arrive ``days``
 * is empty, never the days of the filters before — so a calendar keyed by
 * ``scope`` opens on the newest month of its own days.
 */
export function useMatchDays(
  params: ReportDaysParams,
  enabled = true,
  refresh = 0,
): { days: string[]; scope: string } {
  const scope = JSON.stringify(params);
  const [state, setState] = useState<{ scope: string; days: string[] } | null>(null);
  useEffect(() => {
    if (!enabled) return;
    let stale = false;
    listReportDays(JSON.parse(scope) as ReportDaysParams)
      .then((res) => {
        if (!stale) setState({ scope, days: res.days });
      })
      .catch(() => {
        if (!stale) setState({ scope, days: NO_DAYS });
      });
    return () => {
      stale = true;
    };
  }, [scope, enabled, refresh]);
  return { days: enabled && state?.scope === scope ? state.days : NO_DAYS, scope };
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

/** The scoreboard a match list covers; ``''`` stands for all of them. */
export function ScoreboardFilter({
  overlays,
  value,
  onChange,
  allowAll = true,
  id,
  testId,
}: {
  overlays: readonly OverlayPayload[];
  value: string;
  onChange: (oid: string) => void;
  /** Offer "All scoreboards" (pointless with a single one). */
  allowAll?: boolean | undefined;
  id: string;
  testId?: string | undefined;
}) {
  const { t } = useI18n();
  return (
    <FilterField label={t('acc.reports.scoreboard')} htmlFor={id}>
      <select
        id={id}
        className="acc-input acc-filter-select"
        value={value}
        onChange={(e) => onChange(e.target.value)}
        data-testid={testId}
      >
        {allowAll && <option value="">{t('acc.reports.allScoreboards')}</option>}
        {overlays.map((o) => (
          <option key={o.oid} value={o.oid}>
            {overlayLabel(o)}
          </option>
        ))}
      </select>
    </FilterField>
  );
}

/** A text box that suggests *options* as it is typed into. */
function SuggestInput({
  id,
  value,
  placeholder,
  options,
  onText,
  onBlur,
}: {
  id: string;
  value: string;
  placeholder: string;
  options: readonly string[];
  onText: (text: string) => void;
  onBlur?: (() => void) | undefined;
}) {
  return (
    <>
      <input
        id={id}
        type="text"
        className="acc-input acc-filter-select acc-filter-team"
        value={value}
        placeholder={placeholder}
        autoComplete="off"
        list={`${id}-options`}
        onChange={(e) => onText(e.target.value)}
        onBlur={onBlur}
      />
      <datalist id={`${id}-options`}>
        {options.map((option) => (
          <option key={option} value={option} />
        ))}
      </datalist>
    </>
  );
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
  // Text still waiting for its pause is superseded: it must not come back
  // as a filter a moment after the operator cleared it.
  useEffect(() => {
    if (timer.current) clearTimeout(timer.current);
    timer.current = null;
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
      <SuggestInput
        id={id}
        value={text}
        placeholder={t('acc.reports.anyTeam')}
        options={teams}
        onText={edit}
      />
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
  events: readonly EventOption[];
  value: EventChoice;
  onChange: (choice: EventChoice) => void;
}) {
  const { t } = useI18n();
  const id = useId();
  const noneLabel = t('acc.reports.noEvent');
  const nameOf = (choice: EventChoice) => eventName(choice, events, t);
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

  // Two events can share a name; a datalist offers it once.
  const options = [...new Set([noneLabel, ...events.map((e) => e.name)])];

  function edit(next: string) {
    setText(next);
    const wanted = next.trim().toLowerCase();
    const match = events.find((e) => e.name.trim().toLowerCase() === wanted);
    // Half a name is no event: the list is not left filtered by the event
    // the box named before, which it no longer shows.
    const choice: EventChoice =
      wanted === noneLabel.toLowerCase() ? 'none' : match ? `${match.id}` : '';
    shown.current = choice;
    if (choice !== value) onChange(choice);
  }

  return (
    <FilterField label={t('acc.tournaments.col')} htmlFor={id}>
      <SuggestInput
        id={id}
        value={text}
        placeholder={t('acc.reports.anyEvent')}
        options={options}
        onText={edit}
        // Left holding half a name, the box goes back to saying what the
        // list is filtered by.
        onBlur={() => setText(nameOf(value))}
      />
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

/** Says how many matches the filters left, to a screen reader only: the
 *  list changes far from the control that changed it. Always rendered, and
 *  empty while loading, so each new count is announced. */
export function ResultStatus({ shown, total }: { shown: number | null; total: number }) {
  const { t } = useI18n();
  return (
    <p className="acc-sr-only" role="status">
      {shown === null ? '' : t('acc.reports.resultStatus', { shown, total })}
    </p>
  );
}

export interface MatchFilterValues {
  days: string[];
  mode: string;
  team: string;
  event: EventChoice;
}

/**
 * The filters of a match list — days, type, team and (with *events*) event —
 * as the report list and the "add matches" picker both hold them.
 *
 * *onRefilter* runs on every change of what is filtered by, including the
 * ones nobody clicked: it is where the list goes back to its first page with
 * nothing ticked. A type stays chosen while another scoreboard's facets
 * load, and is dropped once they show that scoreboard has no such match;
 * likewise an event that turns out to be gone.
 */
export function useMatchFilters({
  facets,
  events,
  eventsLoaded = true,
  onRefilter,
}: {
  facets: MatchFacets;
  /** Omit for a list without an Event filter. */
  events?: readonly EventOption[] | undefined;
  eventsLoaded?: boolean | undefined;
  onRefilter: () => void;
}) {
  const { t, lang } = useI18n();
  const [days, setDays] = useState<string[]>([]);
  const [mode, setMode] = useState('');
  const [team, setTeam] = useState('');
  const [event, setEvent] = useState<EventChoice>('');
  const refilter = useRef(onRefilter);
  refilter.current = onRefilter;

  const set = useMemo(() => {
    const changing =
      <T,>(setter: (value: T) => void) =>
      (value: T) => {
        setter(value);
        refilter.current();
      };
    return {
      days: changing(setDays),
      mode: changing(setMode),
      team: changing(setTeam),
      event: changing(setEvent),
    };
  }, []);

  useEffect(() => {
    if (mode && facets.loaded && !facets.modes.includes(mode)) set.mode('');
  }, [mode, facets.loaded, facets.modes, set]);

  useEffect(() => {
    if (!events || !eventsLoaded || !event || event === 'none') return;
    if (!events.some((e) => String(e.id) === event)) set.event('');
  }, [event, events, eventsLoaded, set]);

  const active = Boolean(days.length || mode || team || event);

  function clear() {
    if (!active) return;
    setDays([]);
    setMode('');
    setTeam('');
    setEvent('');
    refilter.current();
  }

  const chips = useMemo<FilterChip[]>(() => {
    const out = dayChips(days, lang, set.days);
    if (mode) {
      out.push({
        key: 'type',
        label: t('acc.reports.chipType', { value: modeLabel(mode, t) }),
        onRemove: () => set.mode(''),
      });
    }
    if (event) {
      const name = eventName(event, events ?? [], t);
      out.push({
        key: 'event',
        label: event === 'none' ? name : t('acc.reports.chipEvent', { value: name }),
        onRemove: () => set.event(''),
      });
    }
    if (team) {
      out.push({
        key: 'team',
        label: t('acc.reports.chipTeam', { value: team }),
        onRemove: () => set.team(''),
      });
    }
    return out;
  }, [days, event, events, lang, mode, set, t, team]);

  /** What the list and its calendar are asked for, the days aside. */
  const params = useMemo(
    () => ({
      ...(mode ? { mode } : {}),
      ...(team ? { team } : {}),
      ...eventParams(event),
    }),
    [mode, team, event],
  );

  return {
    values: { days, mode, team, event } satisfies MatchFilterValues,
    set,
    clear,
    active,
    chips,
    params,
    /** Changes with every filter but the days. */
    key: [mode, event, team].join('\u0000'),
  };
}
