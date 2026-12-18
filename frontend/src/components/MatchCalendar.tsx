import { useEffect, useMemo, useRef, useState } from 'react';
import { useI18n } from '../i18n';
import { at, dayRuns, daysBetween, formatRun, ymd } from '../utils/days';

export interface MatchCalendarProps {
  /** Local ``YYYY-MM-DD`` keys that contain at least one archived match. */
  matchDays: string[];
  /** Selected days as ``YYYY-MM-DD`` keys; empty for "all days". */
  selected: readonly string[];
  onSelect: (days: string[]) => void;
}

function mostRecentMonth(matchDays: string[]) {
  const mostRecent = matchDays.reduce(
    (latest, candidate) => (candidate > latest ? candidate : latest),
    '',
  );
  const base = mostRecent ? at(mostRecent) : new Date();
  return { year: base.getFullYear(), month: base.getMonth() };
}

/**
 * Month calendar that marks the days with archived matches and picks the
 * days a match list is filtered to: a click picks one day, a click on a
 * second day the range between them (Shift-click extends a selection from
 * the day it started on), and
 * Ctrl/⌘-click — or the "Pick several days" box, for touch — adds or removes
 * single days. Self-contained (no date library, no browser-native picker) so
 * it looks the same everywhere and can highlight which days have matches.
 */
export default function MatchCalendar({ matchDays, selected, onSelect }: MatchCalendarProps) {
  const { t, lang } = useI18n();
  const [open, setOpen] = useState(false);
  const wrap = useRef<HTMLDivElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  // The day a range would start from, and whether plain clicks toggle days.
  const [anchor, setAnchor] = useState<string | null>(null);
  const [several, setSeveral] = useState(false);
  const chosen = useMemo(() => new Set(selected), [selected]);

  function pick(key: string, e: { ctrlKey: boolean; metaKey: boolean; shiftKey: boolean }) {
    // The day a range starts from: the one last picked here or, when the
    // selection came from outside (a removed chip, a reopened page), the
    // only day there is.
    const only = chosen.size === 1 ? ([...chosen][0] ?? null) : null;
    const from = anchor !== null && chosen.has(anchor) ? anchor : only;
    if (e.ctrlKey || e.metaKey || several) {
      const next = new Set(chosen);
      if (!next.delete(key)) next.add(key);
      setAnchor(next.has(key) ? key : null);
      onSelect([...next].sort());
    } else if (e.shiftKey && from !== null) {
      onSelect([...new Set([...chosen, ...daysBetween(from, key)])].sort());
    } else if (chosen.size === 1 && chosen.has(key)) {
      setAnchor(null);
      onSelect([]);
    } else if (from !== null && chosen.size === 1) {
      // The range keeps its first day as the anchor, so a Shift-click can
      // still move its other end.
      setAnchor(from);
      onSelect(daysBetween(from, key));
    } else {
      setAnchor(key);
      onSelect([key]);
    }
  }

  /** Close the popover from inside it: its focused control unmounts, so
   *  focus goes back to the trigger rather than to the top of the page. */
  const close = () => {
    setOpen(false);
    trigger.current?.focus();
  };

  const daysWithMatches = useMemo(() => {
    return new Set(matchDays);
  }, [matchDays]);

  // Month on screen; defaults to the most recent match (list is newest-first).
  const [view, setView] = useState(() => mostRecentMonth(matchDays));
  const initializedFromMatches = useRef(matchDays.length > 0);
  const manuallyNavigated = useRef(false);

  useEffect(() => {
    if (initializedFromMatches.current || matchDays.length === 0) return;
    initializedFromMatches.current = true;
    // The days query commonly finishes after the table, so the component can
    // mount empty. Move to the newest report month once that first real data
    // arrives, unless the operator already chose a month manually.
    if (!manuallyNavigated.current) setView(mostRecentMonth(matchDays));
  }, [matchDays]);

  useEffect(() => {
    if (!open) return;
    function onDown(e: PointerEvent) {
      if (wrap.current && !wrap.current.contains(e.target as Node)) setOpen(false);
    }
    document.addEventListener('pointerdown', onDown);
    return () => document.removeEventListener('pointerdown', onDown);
  }, [open]);

  const monthLabel = new Date(view.year, view.month, 1).toLocaleDateString(lang, {
    month: 'long',
    year: 'numeric',
  });

  // Monday-first weekday initials, localized. 2024-01-01 was a Monday.
  const weekdays = useMemo(
    () =>
      Array.from({ length: 7 }, (_, i) =>
        new Date(2024, 0, 1 + i).toLocaleDateString(lang, { weekday: 'short' }),
      ),
    [lang],
  );

  const cells = useMemo(() => {
    const offset = (new Date(view.year, view.month, 1).getDay() + 6) % 7; // Mon-first
    const days = new Date(view.year, view.month + 1, 0).getDate();
    return [
      ...Array.from({ length: offset }, () => null),
      ...Array.from({ length: days }, (_, i) => i + 1),
    ];
  }, [view]);

  const shift = (delta: number) => {
    manuallyNavigated.current = true;
    setView((v) => {
      const d = new Date(v.year, v.month + delta, 1);
      return { year: d.getFullYear(), month: d.getMonth() };
    });
  };

  const runs = dayRuns(selected);
  const triggerLabel =
    runs.length === 0
      ? t('acc.reports.allDays')
      : runs.length === 1 && runs[0]
        ? formatRun(runs[0], lang)
        : t('acc.reports.nDays', { n: chosen.size });
  const hint =
    several && chosen.size < 2
      ? t('acc.reports.calHintSeveral')
      : chosen.size === 0
        ? t('acc.reports.calHintStart')
        : chosen.size === 1
          ? t('acc.reports.calHintOne')
          : t('acc.reports.calHintMany', { n: chosen.size });
  const fullDate = (day: Date) =>
    day.toLocaleDateString(lang, {
      weekday: 'long',
      day: 'numeric',
      month: 'long',
      year: 'numeric',
    });

  return (
    // Escape closes the popover only — not a dialog the calendar sits in.
    // eslint-disable-next-line jsx-a11y/no-static-element-interactions
    <div
      className="acc-cal"
      ref={wrap}
      onKeyDown={(e) => {
        if (!open || e.key !== 'Escape') return;
        e.stopPropagation();
        e.nativeEvent.stopImmediatePropagation();
        close();
      }}
    >
      <button
        ref={trigger}
        type="button"
        className={`acc-btn ghost acc-cal-trigger${chosen.size ? ' is-active' : ''}`}
        aria-label={`${t('acc.reports.days')}: ${triggerLabel}`}
        aria-expanded={open}
        onClick={() => setOpen((o) => !o)}
      >
        <span className="material-icons" aria-hidden="true">
          calendar_month
        </span>
        <span>{triggerLabel}</span>
      </button>
      {open && (
        <div className="acc-cal-pop" role="dialog" aria-label={t('acc.reports.filterByDay')}>
          <div className="acc-cal-head">
            <button
              type="button"
              className="acc-cal-nav"
              aria-label={t('acc.reports.prevMonth')}
              onClick={() => shift(-1)}
            >
              <span className="material-icons">chevron_left</span>
            </button>
            <span className="acc-cal-month">{monthLabel}</span>
            <button
              type="button"
              className="acc-cal-nav"
              aria-label={t('acc.reports.nextMonth')}
              onClick={() => shift(1)}
            >
              <span className="material-icons">chevron_right</span>
            </button>
          </div>
          <div className="acc-cal-grid acc-cal-weekdays">
            {weekdays.map((w, i) => (
              <span key={i} className="acc-cal-weekday">
                {w}
              </span>
            ))}
          </div>
          <div className="acc-cal-grid">
            {cells.map((d, i) => {
              if (d == null) return <span key={`b${i}`} className="acc-cal-cell acc-cal-blank" />;
              const date = new Date(view.year, view.month, d);
              const key = ymd(date);
              const has = daysWithMatches.has(key);
              const sel = chosen.has(key);
              return (
                <button
                  key={key}
                  type="button"
                  className={`acc-cal-cell${has ? ' has-match' : ''}${sel ? ' is-selected' : ''}`}
                  data-day={key}
                  // The bare number says neither the month nor the dot.
                  aria-label={
                    has
                      ? t('acc.reports.calDayHasMatches', { date: fullDate(date) })
                      : fullDate(date)
                  }
                  aria-pressed={sel}
                  onClick={(e) => pick(key, e)}
                >
                  {d}
                </button>
              );
            })}
          </div>
          <p className="acc-cal-hint" aria-live="polite">
            {hint}
          </p>
          <div className="acc-cal-foot">
            <label className="acc-cal-several">
              <input
                type="checkbox"
                checked={several}
                onChange={(e) => setSeveral(e.target.checked)}
              />
              <span>{t('acc.reports.pickSeveral')}</span>
            </label>
            <span className="acc-cal-foot-actions">
              {/* Not ``disabled``: clearing must not drop keyboard focus. */}
              <button
                type="button"
                className="acc-link acc-link-btn"
                aria-disabled={chosen.size === 0}
                onClick={() => {
                  setAnchor(null);
                  if (chosen.size) onSelect([]);
                }}
              >
                {t('acc.reports.allDays')}
              </button>
              <button type="button" className="acc-link acc-link-btn" onClick={close}>
                {t('acc.reports.calDone')}
              </button>
            </span>
          </div>
        </div>
      )}
    </div>
  );
}
