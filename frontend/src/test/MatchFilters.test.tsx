import { useState } from 'react';
import { act, fireEvent, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { renderWithI18n } from './helpers';
import {
  EVENT_SELECT_LIMIT,
  EventFilter,
  eventName,
  eventParams,
  FilterChips,
  ScoreboardFilter,
  TeamFilter,
  TypeFilter,
  useMatchDays,
  useMatchFacets,
  useMatchFilters,
} from '../components/MatchFilters';
import type { EventChoice, EventOption } from '../components/MatchFilters';
import type { OverlayPayload } from '../api/overlays';

vi.mock('../api/reports', () => ({
  listReportDays: vi.fn(),
  listReportFacets: vi.fn(),
}));

import * as reportsApi from '../api/reports';

// The filters of the report list and of the "add matches" picker, tried on
// their own: the pages' tests only check what each page does with them.

const cups = (n: number): EventOption[] =>
  Array.from({ length: n }, (_, i) => ({ id: i + 1, name: `Cup ${i + 1}` }));

describe('eventParams / eventName', () => {
  it('never asks for an event and for "no event" at once', () => {
    expect(eventParams('')).toEqual({});
    expect(eventParams('none')).toEqual({ noTournament: true });
    expect(eventParams('7')).toEqual({ tournamentId: 7 });
  });

  it('names a choice', () => {
    const t = (key: string) => key;
    expect(eventName('2', cups(3), t)).toBe('Cup 2');
    expect(eventName('none', cups(3), t)).toBe('acc.reports.noEvent');
    expect(eventName('', cups(3), t)).toBe('');
    expect(eventName('9', cups(3), t)).toBe('');
  });
});

describe('TypeFilter', () => {
  it('offers only the types there are', () => {
    renderWithI18n(
      <TypeFilter modes={['beach', 'table_tennis']} value="" onChange={vi.fn()} testId="type" />,
    );
    expect(
      [...screen.getByTestId('type').querySelectorAll('option')].map((o) => o.textContent),
    ).toEqual(['All types', 'Beach', 'Table tennis']);
  });

  it('is not there while the matches are all of one type', () => {
    renderWithI18n(<TypeFilter modes={['indoor']} value="" onChange={vi.fn()} testId="type" />);
    expect(screen.queryByTestId('type')).toBeNull();
    expect(screen.queryByLabelText('Type')).toBeNull();
  });
});

describe('ScoreboardFilter', () => {
  const overlays = [
    { oid: 'o1', description: 'Centre court' },
    { oid: 'o2', description: null },
  ] as unknown as OverlayPayload[];

  it('lists the scoreboards under "All scoreboards", and reports the choice', () => {
    const onChange = vi.fn();
    renderWithI18n(<ScoreboardFilter id="sb" overlays={overlays} value="" onChange={onChange} />);
    const select = screen.getByLabelText('Scoreboard');
    expect([...select.querySelectorAll('option')].map((o) => o.textContent)).toEqual([
      'All scoreboards',
      'o1 — Centre court',
      'o2',
    ]);
    fireEvent.change(select, { target: { value: 'o2' } });
    expect(onChange).toHaveBeenCalledWith('o2');
  });

  it('can leave "All scoreboards" out', () => {
    renderWithI18n(
      <ScoreboardFilter
        id="sb"
        overlays={overlays}
        value="o1"
        onChange={vi.fn()}
        allowAll={false}
      />,
    );
    expect(screen.queryByRole('option', { name: 'All scoreboards' })).toBeNull();
  });
});

describe('TeamFilter', () => {
  beforeEach(() => {
    vi.useFakeTimers();
  });
  afterEach(() => {
    vi.useRealTimers();
  });

  function Held({ onChange }: { onChange: (team: string) => void }) {
    const [team, setTeam] = useState('');
    return (
      <>
        <TeamFilter
          teams={['Harbor Herons', 'Ridge Aces']}
          value={team}
          onChange={(next) => {
            setTeam(next);
            onChange(next);
          }}
        />
        <button type="button" onClick={() => setTeam('')}>
          clear
        </button>
        <button type="button" onClick={() => setTeam('Aces')}>
          aces
        </button>
      </>
    );
  }

  it('reports what was typed once the typing pauses, trimmed', () => {
    const onChange = vi.fn();
    renderWithI18n(<Held onChange={onChange} />);
    const box = screen.getByLabelText('Team');
    fireEvent.change(box, { target: { value: 'Rid' } });
    fireEvent.change(box, { target: { value: 'Ridge ' } });
    expect(onChange).not.toHaveBeenCalled();
    act(() => {
      vi.advanceTimersByTime(400);
    });
    expect(onChange).toHaveBeenCalledTimes(1);
    expect(onChange).toHaveBeenCalledWith('Ridge');
    // The box keeps what was typed, trailing space included.
    expect(box).toHaveValue('Ridge ');
    expect(document.querySelectorAll('datalist option')).toHaveLength(2);
  });

  it('forgets text still waiting for its pause when the filter is set from outside', () => {
    const onChange = vi.fn();
    renderWithI18n(<Held onChange={onChange} />);
    const box = screen.getByLabelText('Team');
    fireEvent.change(box, { target: { value: 'Ridge' } });
    act(() => {
      vi.advanceTimersByTime(400);
    });
    expect(onChange).toHaveBeenLastCalledWith('Ridge');

    // More typing, then "Clear filters" before the pause is over.
    fireEvent.change(box, { target: { value: 'Ridge A' } });
    fireEvent.click(screen.getByRole('button', { name: 'clear' }));
    expect(box).toHaveValue('');
    act(() => {
      vi.advanceTimersByTime(400);
    });
    // The cleared filter does not come back.
    expect(onChange).toHaveBeenCalledTimes(1);
    expect(box).toHaveValue('');

    fireEvent.change(box, { target: { value: 'Her' } });
    fireEvent.click(screen.getByRole('button', { name: 'aces' }));
    act(() => {
      vi.advanceTimersByTime(400);
    });
    expect(onChange).toHaveBeenCalledTimes(1);
    expect(box).toHaveValue('Aces');
  });
});

describe('EventFilter', () => {
  function Held({ events, onChange }: { events: EventOption[]; onChange: (c: string) => void }) {
    const [choice, setChoice] = useState<EventChoice>('');
    return (
      <>
        <EventFilter
          events={events}
          value={choice}
          onChange={(next) => {
            setChoice(next);
            onChange(next);
          }}
        />
        <output>{choice || 'any'}</output>
      </>
    );
  }
  const active = () => screen.getByRole('status').textContent;

  it('is a dropdown of the events, with "any" and "not in an event"', () => {
    const onChange = vi.fn();
    renderWithI18n(<Held events={cups(EVENT_SELECT_LIMIT)} onChange={onChange} />);
    const select = screen.getByLabelText('Event');
    expect(select.tagName).toBe('SELECT');
    expect(select.querySelectorAll('option')).toHaveLength(EVENT_SELECT_LIMIT + 2);
    fireEvent.change(select, { target: { value: 'none' } });
    expect(onChange).toHaveBeenLastCalledWith('none');
  });

  it('turns into a search box past fifteen events, filtering on a whole name', () => {
    const onChange = vi.fn();
    renderWithI18n(<Held events={cups(EVENT_SELECT_LIMIT + 1)} onChange={onChange} />);
    const box = screen.getByRole('combobox', { name: 'Event' });
    expect(box.tagName).toBe('INPUT');
    // Half a name is not a choice.
    fireEvent.change(box, { target: { value: 'Cu' } });
    expect(onChange).not.toHaveBeenCalled();
    fireEvent.change(box, { target: { value: 'cup 1' } });
    expect(active()).toBe('1');
    fireEvent.change(box, { target: { value: 'Cup 12' } });
    expect(active()).toBe('12');
    fireEvent.change(box, { target: { value: 'not in an event' } });
    expect(active()).toBe('none');
    fireEvent.change(box, { target: { value: '' } });
    expect(active()).toBe('any');
  });

  it('stops filtering by an event once the box no longer names it', () => {
    const onChange = vi.fn();
    renderWithI18n(<Held events={cups(EVENT_SELECT_LIMIT + 1)} onChange={onChange} />);
    const box = screen.getByRole('combobox', { name: 'Event' });
    fireEvent.change(box, { target: { value: 'Cup 12' } });
    expect(active()).toBe('12');
    // Edited on towards another name: "Cup 12x" is no event.
    fireEvent.change(box, { target: { value: 'Cup 12x' } });
    expect(active()).toBe('any');
    // The typing is left alone while it goes on…
    expect(box).toHaveValue('Cup 12x');
    // …and a box left on half a name goes back to what is filtered by.
    fireEvent.blur(box);
    expect(box).toHaveValue('');

    fireEvent.change(box, { target: { value: 'Cup 3' } });
    fireEvent.blur(box);
    expect(box).toHaveValue('Cup 3');
    expect(active()).toBe('3');
  });
});

describe('FilterChips', () => {
  it('keeps the focus in the group when a chip is removed', () => {
    const onRemove = vi.fn();
    renderWithI18n(<FilterChips chips={[{ key: 'team', label: 'Team: Aces', onRemove }]} />);
    fireEvent.click(screen.getByRole('button', { name: 'Remove filter: Team: Aces' }));
    expect(onRemove).toHaveBeenCalledTimes(1);
    expect(screen.getByRole('group', { name: 'Active filters' })).toHaveFocus();
  });
});

describe('useMatchFilters', () => {
  const facetsOf: Record<string, reportsApi.ReportFacets> = {
    '': { modes: ['indoor', 'beach'], teams: [] },
    o2: { modes: ['indoor', 'beach'], teams: [] },
    o3: { modes: ['indoor'], teams: [] },
  };
  let answerO3: (() => void) | undefined;

  beforeEach(() => {
    vi.clearAllMocks();
    answerO3 = undefined;
    vi.mocked(reportsApi.listReportFacets).mockImplementation((oid) =>
      oid === 'o3'
        ? new Promise((resolve) => {
            answerO3 = () => resolve(facetsOf.o3!);
          })
        : Promise.resolve(facetsOf[oid ?? '']!),
    );
    vi.mocked(reportsApi.listReportDays).mockResolvedValue({ days: [] });
  });

  /** A list as the pages hold one: a scoreboard, the filters, the days. */
  function Harness({
    events,
    eventsLoaded,
    onRefilter,
  }: {
    events?: EventOption[];
    eventsLoaded?: boolean;
    onRefilter: () => void;
  }) {
    const [oid, setOid] = useState('');
    const facets = useMatchFacets(oid || undefined);
    const filters = useMatchFilters({ facets, events, eventsLoaded, onRefilter });
    const days = useMatchDays({ ...(oid ? { oid } : {}), ...filters.params });
    return (
      <>
        {['o2', 'o3'].map((next) => (
          <button key={next} type="button" onClick={() => setOid(next)}>
            {next}
          </button>
        ))}
        <button type="button" onClick={() => filters.set.mode('beach')}>
          beach
        </button>
        <button type="button" onClick={() => filters.set.event('7')}>
          event 7
        </button>
        <button type="button" onClick={() => filters.set.event('none')}>
          no event
        </button>
        <button type="button" onClick={() => filters.set.team('Aces')}>
          team
        </button>
        <button
          type="button"
          onClick={() => filters.set.days(['2026-03-12', '2026-03-13', '2026-03-20'])}
        >
          days
        </button>
        <button type="button" onClick={filters.clear}>
          clear
        </button>
        <FilterChips chips={filters.chips} />
        <output data-testid="params">{JSON.stringify(filters.params)}</output>
        <output data-testid="values">{JSON.stringify(filters.values)}</output>
        <output data-testid="active">{String(filters.active)}</output>
        <output data-testid="loaded">{String(facets.loaded)}</output>
        <output data-testid="scope">{days.scope}</output>
      </>
    );
  }
  const press = (name: string) => fireEvent.click(screen.getByRole('button', { name }));
  const params = () => JSON.parse(screen.getByTestId('params').textContent ?? '');
  const chips = () =>
    screen
      .getAllByRole('button', { name: /^Remove filter:/ })
      .map((b) => b.getAttribute('aria-label'));
  const loaded = () =>
    waitFor(() => expect(screen.getByTestId('loaded')).toHaveTextContent('true'));

  it('holds the filters, their chips and the parameters they stand for', async () => {
    const onRefilter = vi.fn();
    renderWithI18n(<Harness events={[{ id: 7, name: 'Spring Cup' }]} onRefilter={onRefilter} />);
    await loaded();
    expect(screen.getByTestId('active')).toHaveTextContent('false');
    press('beach');
    press('event 7');
    press('team');
    press('days');
    expect(onRefilter).toHaveBeenCalledTimes(4);
    expect(params()).toEqual({ mode: 'beach', team: 'Aces', tournamentId: 7 });
    // One chip per run of consecutive days, then one per filter.
    expect(chips()).toEqual([
      'Remove filter: Mar 12 – Mar 13',
      'Remove filter: Mar 20, 2026',
      'Remove filter: Type: Beach',
      'Remove filter: Event: Spring Cup',
      'Remove filter: Team: Aces',
    ]);
    // The days are the list's alone: the calendar is not asked for them.
    expect(screen.getByTestId('scope').textContent).not.toContain('2026');

    // "Not in an event" takes the event's place, never its side.
    press('no event');
    expect(params()).toEqual({ mode: 'beach', team: 'Aces', noTournament: true });
    expect(chips()).toContain('Remove filter: Not in an event');

    press('Remove filter: Mar 12 – Mar 13');
    expect(JSON.parse(screen.getByTestId('values').textContent ?? '').days).toEqual(['2026-03-20']);
    expect(onRefilter).toHaveBeenCalledTimes(6);

    press('clear');
    expect(params()).toEqual({});
    expect(screen.queryByRole('button', { name: /^Remove filter:/ })).toBeNull();
    expect(onRefilter).toHaveBeenCalledTimes(7);
    // Nothing left to clear: nothing changes.
    press('clear');
    expect(onRefilter).toHaveBeenCalledTimes(7);
  });

  it('keeps the type across a scoreboard switch while its facets load', async () => {
    const onRefilter = vi.fn();
    renderWithI18n(<Harness onRefilter={onRefilter} />);
    await loaded();
    press('beach');
    onRefilter.mockClear();

    press('o2');
    expect(screen.getByTestId('loaded')).toHaveTextContent('false');
    expect(params()).toEqual({ mode: 'beach' });
    await loaded();
    expect(params()).toEqual({ mode: 'beach' });
    expect(onRefilter).not.toHaveBeenCalled();
  });

  it('drops the type once the facets show there is no such match, and says the list changed', async () => {
    const onRefilter = vi.fn();
    renderWithI18n(<Harness onRefilter={onRefilter} />);
    await loaded();
    press('beach');
    onRefilter.mockClear();

    press('o3');
    await waitFor(() => expect(answerO3).toBeDefined());
    expect(params()).toEqual({ mode: 'beach' });
    expect(onRefilter).not.toHaveBeenCalled();
    await act(async () => {
      answerO3?.();
    });
    await waitFor(() => expect(params()).toEqual({}));
    expect(onRefilter).toHaveBeenCalledTimes(1);
    expect(screen.queryByRole('button', { name: /^Remove filter:/ })).toBeNull();
    await waitFor(() => expect(reportsApi.listReportDays).toHaveBeenLastCalledWith({ oid: 'o3' }));
  });

  it('drops an event that is gone, but only once the events were read', async () => {
    const onRefilter = vi.fn();
    const { rerender } = renderWithI18n(
      <Harness events={[]} eventsLoaded={false} onRefilter={onRefilter} />,
    );
    await loaded();
    press('event 7');
    onRefilter.mockClear();
    expect(params()).toEqual({ tournamentId: 7 });

    // Read, and empty: the event is gone — no events at all is an answer.
    rerender(<Harness events={[]} eventsLoaded onRefilter={onRefilter} />);
    await waitFor(() => expect(params()).toEqual({}));
    expect(onRefilter).toHaveBeenCalledTimes(1);

    // "Not in an event" is no event to go missing.
    press('no event');
    onRefilter.mockClear();
    rerender(<Harness events={[{ id: 1, name: 'Cup' }]} eventsLoaded onRefilter={onRefilter} />);
    expect(params()).toEqual({ noTournament: true });
    expect(onRefilter).not.toHaveBeenCalled();
  });
});

describe('useMatchDays', () => {
  function Days({ oid, refresh = 0 }: { oid?: string; refresh?: number }) {
    const { days, scope } = useMatchDays(oid ? { oid } : {}, true, refresh);
    return (
      <>
        <output data-testid="days">{days.join(',')}</output>
        <output data-testid="scope">{scope}</output>
      </>
    );
  }
  const days = () => screen.getByTestId('days').textContent;

  it('never hands out the days of the filters before', async () => {
    const answers = new Map<string, (days: string[]) => void>();
    vi.mocked(reportsApi.listReportDays).mockImplementation(
      (params = {}) =>
        new Promise((resolve) => {
          answers.set(params.oid ?? '', (list) => resolve({ days: list }));
        }),
    );
    const { rerender } = renderWithI18n(<Days />);
    await act(async () => answers.get('')?.(['2026-12-13']));
    expect(days()).toBe('2026-12-13');
    const before = screen.getByTestId('scope').textContent;

    rerender(<Days oid="o2" />);
    // Another scope, named differently, and empty until its own answer.
    expect(screen.getByTestId('scope').textContent).not.toBe(before);
    expect(days()).toBe('');
    await act(async () => answers.get('o2')?.(['2026-10-03']));
    expect(days()).toBe('2026-10-03');
  });

  it('ignores an answer that arrives after the filters moved on', async () => {
    const answers = new Map<string, (days: string[]) => void>();
    vi.mocked(reportsApi.listReportDays).mockImplementation(
      (params = {}) =>
        new Promise((resolve) => {
          answers.set(params.oid ?? '', (list) => resolve({ days: list }));
        }),
    );
    const { rerender } = renderWithI18n(<Days oid="o1" />);
    rerender(<Days oid="o2" />);
    await act(async () => answers.get('o2')?.(['2026-10-03']));
    await act(async () => answers.get('o1')?.(['2026-01-01']));
    expect(days()).toBe('2026-10-03');
  });

  it('re-reads the same filters on a refresh, keeping the days meanwhile', async () => {
    vi.mocked(reportsApi.listReportDays).mockResolvedValue({ days: ['2026-12-13'] });
    const { rerender } = renderWithI18n(<Days />);
    await waitFor(() => expect(days()).toBe('2026-12-13'));
    vi.mocked(reportsApi.listReportDays).mockResolvedValue({ days: [] });
    rerender(<Days refresh={1} />);
    expect(days()).toBe('2026-12-13');
    await waitFor(() => expect(days()).toBe(''));
    expect(reportsApi.listReportDays).toHaveBeenCalledTimes(2);
  });

  it('offers no days when they cannot be read', async () => {
    vi.mocked(reportsApi.listReportDays).mockRejectedValue(new Error('offline'));
    renderWithI18n(<Days />);
    await waitFor(() => expect(reportsApi.listReportDays).toHaveBeenCalled());
    expect(days()).toBe('');
  });
});
