import { afterAll, beforeAll, describe, expect, it, vi } from 'vitest';
import { dayKey, dayRuns, daysBetween, formatRun, nextDay, runBounds } from '../utils/days';

/** Run *body* with the process in *zone*: Node re-reads ``TZ`` whenever it
 *  is assigned, so the local-time helpers can be tried where the clocks
 *  change — whatever zone the machine running the tests is in. */
function inZone(zone: string, body: () => void) {
  describe(zone, () => {
    beforeAll(() => {
      vi.stubEnv('TZ', zone);
    });
    afterAll(() => {
      vi.unstubAllEnvs();
    });
    body();
  });
}

describe('day helpers', () => {
  it('derives a local day key from a unix timestamp', () => {
    const noon = Math.floor(new Date(2026, 2, 15, 12, 0, 0).getTime() / 1000);
    expect(dayKey(noon)).toBe('2026-03-15');
  });

  it('lists the days between two days, in either order, across a month end', () => {
    expect(daysBetween('2026-03-30', '2026-04-01')).toEqual([
      '2026-03-30',
      '2026-03-31',
      '2026-04-01',
    ]);
    expect(daysBetween('2026-04-01', '2026-03-31')).toEqual(['2026-03-31', '2026-04-01']);
  });

  it('steps over a year end and a leap day', () => {
    expect(nextDay('2026-12-31')).toBe('2027-01-01');
    expect(daysBetween('2028-02-28', '2028-03-01')).toEqual([
      '2028-02-28',
      '2028-02-29',
      '2028-03-01',
    ]);
  });

  it('groups selected days into runs of consecutive days', () => {
    expect(dayRuns(['2026-03-14', '2026-03-12', '2026-03-13', '2026-03-19'])).toEqual([
      ['2026-03-12', '2026-03-14'],
      ['2026-03-19', '2026-03-19'],
    ]);
  });

  it('bounds a run by local midnights: first day in, day after the last out', () => {
    const [from, to] = runBounds(['2026-03-12', '2026-03-14']);
    expect(from).toBe(new Date(2026, 2, 12).getTime() / 1000);
    expect(to).toBe(new Date(2026, 2, 15).getTime() / 1000);
  });

  it('names one day with its year, and a run by its two ends', () => {
    expect(formatRun(['2026-12-12', '2026-12-12'], 'en')).toBe('Dec 12, 2026');
    expect(formatRun(['2026-12-12', '2026-12-14'], 'en')).toBe('Dec 12 – Dec 14');
  });

  it('spells the years out when a run crosses into another year', () => {
    expect(formatRun(['2026-12-30', '2027-01-02'], 'en')).toBe('Dec 30, 2026 – Jan 2, 2027');
  });
});

// Days on which the clocks change are 23 or 25 hours long; a day's bounds
// must still be its own two midnights, and its neighbours stay neighbours.
const HOUR = 3600;

inZone('Europe/Berlin', () => {
  it('is in that zone', () => {
    expect(new Date(2026, 0, 1, 12).getTimezoneOffset()).toBe(-60);
  });

  it('bounds the 23-hour and the 25-hour day', () => {
    const [springFrom, springTo] = runBounds(['2026-03-29', '2026-03-29']);
    expect(springTo - springFrom).toBe(23 * HOUR);
    const [autumnFrom, autumnTo] = runBounds(['2026-10-25', '2026-10-25']);
    expect(autumnTo - autumnFrom).toBe(25 * HOUR);
    for (const [day, from, to] of [
      ['2026-03-29', springFrom, springTo],
      ['2026-10-25', autumnFrom, autumnTo],
    ] as const) {
      expect(dayKey(from)).toBe(day);
      expect(dayKey(to - 1)).toBe(day);
      expect(dayKey(to)).toBe(nextDay(day));
    }
  });

  it('keeps runs whole across both changes', () => {
    expect(dayRuns(['2026-03-28', '2026-03-30', '2026-03-29', '2026-10-25', '2026-10-26'])).toEqual(
      [
        ['2026-03-28', '2026-03-30'],
        ['2026-10-25', '2026-10-26'],
      ],
    );
    expect(daysBetween('2026-10-24', '2026-10-26')).toHaveLength(3);
  });
});

// Chile changes its clocks at midnight: the spring day has no 00:00 at all.
inZone('America/Santiago', () => {
  it('bounds the day whose midnight does not exist', () => {
    const [from, to] = runBounds(['2026-09-06', '2026-09-06']);
    expect(to - from).toBe(23 * HOUR);
    expect(dayKey(from)).toBe('2026-09-06');
    expect(dayKey(to - 1)).toBe('2026-09-06');
    expect(dayKey(to)).toBe('2026-09-07');
    expect(daysBetween('2026-09-05', '2026-09-07')).toEqual([
      '2026-09-05',
      '2026-09-06',
      '2026-09-07',
    ]);
  });

  it('bounds the 25-hour day', () => {
    const [from, to] = runBounds(['2026-04-04', '2026-04-04']);
    expect(to - from).toBe(25 * HOUR);
    expect(dayKey(to)).toBe('2026-04-05');
  });
});
