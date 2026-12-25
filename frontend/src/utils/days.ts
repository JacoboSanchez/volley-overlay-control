/** Local calendar days as ``YYYY-MM-DD`` keys — the unit the match filters
 *  select by. Everything here works in the viewer's own time zone. */

/** The ``YYYY-MM-DD`` key of a date's local calendar day. */
export function ymd(d: Date): string {
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
}

/** Noon keeps day arithmetic clear of daylight-saving midnights. */
export function at(day: string): Date {
  return new Date(`${day}T12:00:00`);
}

/** Local day key for a match's ``ended_at`` (unix seconds). The lists are
 *  filtered by the server, so today only the tests read days off timestamps. */
export function dayKey(ts: number): string {
  return ymd(new Date(ts * 1000));
}

export function nextDay(day: string): string {
  const d = at(day);
  d.setDate(d.getDate() + 1);
  return ymd(d);
}

/** Every day from *a* to *b*, both included, whichever comes first. */
export function daysBetween(a: string, b: string): string[] {
  const [from, to] = a <= b ? [a, b] : [b, a];
  const out: string[] = [];
  for (let day = from; day <= to; day = nextDay(day)) out.push(day);
  return out;
}

/** The selected days as runs of consecutive days: ``[first, last]`` each. */
export function dayRuns(days: readonly string[]): [string, string][] {
  const runs: [string, string][] = [];
  for (const day of [...new Set(days)].sort()) {
    const last = runs[runs.length - 1];
    if (last && nextDay(last[1]) === day) last[1] = day;
    else runs.push([day, day]);
  }
  return runs;
}

/** Epoch bounds of a run of local days: inclusive start, exclusive end.
 *  Constructing both midnights in local time also handles 23/25-hour
 *  daylight-saving transition days correctly. */
export function runBounds([first, last]: readonly [string, string]): [number, number] {
  const start = new Date(`${first}T00:00:00`);
  const end = new Date(`${nextDay(last)}T00:00:00`);
  return [start.getTime() / 1000, end.getTime() / 1000];
}

/** "12 Dec 2026" for one day, "12 Dec – 14 Dec" for a longer run — with the
 *  years spelled out when the run crosses into another one. */
export function formatRun([first, last]: readonly [string, string], lang: string): string {
  const long = (day: string) =>
    at(day).toLocaleDateString(lang, { day: 'numeric', month: 'short', year: 'numeric' });
  if (first === last) return long(first);
  if (first.slice(0, 4) !== last.slice(0, 4)) return `${long(first)} – ${long(last)}`;
  const short = (day: string) =>
    at(day).toLocaleDateString(lang, { day: 'numeric', month: 'short' });
  return `${short(first)} – ${short(last)}`;
}

/** A unix time as a ``datetime-local`` field writes it, in local time. */
export function localDateTime(seconds: number): string {
  const d = new Date(seconds * 1000);
  const two = (n: number) => String(n).padStart(2, '0');
  return `${ymd(d)}T${two(d.getHours())}:${two(d.getMinutes())}`;
}
