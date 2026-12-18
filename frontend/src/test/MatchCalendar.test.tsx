import { useState } from 'react';
import { describe, it, expect, vi } from 'vitest';
import { screen, fireEvent, waitFor } from '@testing-library/react';
import { renderWithI18n } from './helpers';
import MatchCalendar from '../components/MatchCalendar';
import { dayKey, dayRuns, daysBetween, runBounds } from '../utils/days';

// A fixed local day: 2026-03-15 12:00 local → unix seconds.
const MAR_15 = Math.floor(new Date(2026, 2, 15, 12, 0, 0).getTime() / 1000);
const DAYS = ['2026-03-15', '2026-03-20'];

/** The calendar as a page holds it: the selection lives outside. */
function Held({
  onSelect,
  initial = [],
}: {
  onSelect?: (d: string[]) => void;
  initial?: string[];
}) {
  const [selected, setSelected] = useState<string[]>(initial);
  return (
    <MatchCalendar
      matchDays={DAYS}
      selected={selected}
      onSelect={(next) => {
        setSelected(next);
        onSelect?.(next);
      }}
    />
  );
}

const trigger = () => screen.getByRole('button', { name: /^Days:/ });
const day = (n: number) => screen.getByRole('button', { name: String(n) });
const pressed = () =>
  screen
    .getAllByRole('button', { pressed: true })
    .map((b) => b.textContent)
    .join(',');

describe('day helpers', () => {
  it('derives a local day key from a unix timestamp', () => {
    expect(dayKey(MAR_15)).toBe('2026-03-15');
  });

  it('lists the days between two days, in either order, across a month end', () => {
    expect(daysBetween('2026-03-30', '2026-04-01')).toEqual([
      '2026-03-30',
      '2026-03-31',
      '2026-04-01',
    ]);
    expect(daysBetween('2026-04-01', '2026-03-31')).toEqual(['2026-03-31', '2026-04-01']);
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
});

describe('MatchCalendar', () => {
  it('opens to the most recent match month and marks the days with matches', () => {
    renderWithI18n(<MatchCalendar matchDays={DAYS} selected={[]} onSelect={vi.fn()} />);
    expect(trigger()).toHaveTextContent('All days');
    fireEvent.click(trigger());
    expect(screen.getByText(/March 2026/i)).toBeInTheDocument();
    expect(day(15)).toHaveClass('has-match');
    // A day without matches can still end a range, so it stays clickable.
    expect(day(10)).not.toHaveClass('has-match');
    expect(day(10)).toBeEnabled();
  });

  it('moves to the latest month when asynchronously loaded days first arrive', async () => {
    const { rerender } = renderWithI18n(
      <MatchCalendar matchDays={[]} selected={[]} onSelect={vi.fn()} />,
    );
    fireEvent.click(trigger());

    rerender(<MatchCalendar matchDays={['2024-03-15']} selected={[]} onSelect={vi.fn()} />);
    await waitFor(() => expect(screen.getByText(/March 2024/i)).toBeInTheDocument());

    // Later refreshes must not undo a month the operator navigated to.
    fireEvent.click(screen.getByRole('button', { name: /next month/i }));
    expect(screen.getByText(/April 2024/i)).toBeInTheDocument();
    rerender(<MatchCalendar matchDays={['2025-06-10']} selected={[]} onSelect={vi.fn()} />);
    expect(screen.getByText(/April 2024/i)).toBeInTheDocument();
  });

  it('picks one day on a click and stays open; a second click on it clears', () => {
    const onSelect = vi.fn();
    renderWithI18n(<Held onSelect={onSelect} />);
    fireEvent.click(trigger());
    fireEvent.click(day(20));
    expect(onSelect).toHaveBeenLastCalledWith(['2026-03-20']);
    expect(day(20)).toHaveAttribute('aria-pressed', 'true');
    expect(trigger()).toHaveTextContent(/20/);

    fireEvent.click(day(20));
    expect(onSelect).toHaveBeenLastCalledWith([]);
    expect(trigger()).toHaveTextContent('All days');
  });

  it('turns a click on a second day into the range between them', () => {
    const onSelect = vi.fn();
    renderWithI18n(<Held onSelect={onSelect} />);
    fireEvent.click(trigger());
    fireEvent.click(day(14));
    fireEvent.click(day(12));
    expect(onSelect).toHaveBeenLastCalledWith(['2026-03-12', '2026-03-13', '2026-03-14']);
    expect(pressed()).toBe('12,13,14');
    expect(trigger()).toHaveTextContent(/12.*–.*14/);

    // With a range chosen, a plain click starts over from that day.
    fireEvent.click(day(20));
    expect(onSelect).toHaveBeenLastCalledWith(['2026-03-20']);
  });

  it('adds and removes single days on Ctrl/⌘-click', () => {
    const onSelect = vi.fn();
    renderWithI18n(<Held onSelect={onSelect} />);
    fireEvent.click(trigger());
    fireEvent.click(day(12));
    fireEvent.click(day(15), { ctrlKey: true });
    fireEvent.click(day(20), { metaKey: true });
    expect(onSelect).toHaveBeenLastCalledWith(['2026-03-12', '2026-03-15', '2026-03-20']);
    expect(trigger()).toHaveTextContent('3 days');

    fireEvent.click(day(15), { ctrlKey: true });
    expect(onSelect).toHaveBeenLastCalledWith(['2026-03-12', '2026-03-20']);
  });

  it('extends the selection to a Shift-clicked day', () => {
    const onSelect = vi.fn();
    renderWithI18n(<Held onSelect={onSelect} />);
    fireEvent.click(trigger());
    fireEvent.click(day(5));
    fireEvent.click(day(10), { ctrlKey: true });
    fireEvent.click(day(12), { shiftKey: true });
    expect(onSelect).toHaveBeenLastCalledWith([
      '2026-03-05',
      '2026-03-10',
      '2026-03-11',
      '2026-03-12',
    ]);
  });

  it('toggles single days on plain clicks while "Pick several days" is ticked', () => {
    const onSelect = vi.fn();
    renderWithI18n(<Held onSelect={onSelect} />);
    fireEvent.click(trigger());
    fireEvent.click(screen.getByRole('checkbox', { name: 'Pick several days' }));
    fireEvent.click(day(12));
    fireEvent.click(day(20));
    expect(onSelect).toHaveBeenLastCalledWith(['2026-03-12', '2026-03-20']);
    fireEvent.click(day(12));
    expect(onSelect).toHaveBeenLastCalledWith(['2026-03-20']);
  });

  it('clears with "All days", and closes with Done back onto the trigger', () => {
    const onSelect = vi.fn();
    renderWithI18n(<Held onSelect={onSelect} initial={['2026-03-15']} />);
    fireEvent.click(trigger());
    const all = screen.getByRole('button', { name: 'All days' });
    all.focus();
    fireEvent.click(all);
    expect(onSelect).toHaveBeenLastCalledWith([]);
    // Still there, still focused: clearing must not drop keyboard focus.
    expect(all).toHaveFocus();
    expect(all).toHaveAttribute('aria-disabled', 'true');

    fireEvent.click(screen.getByRole('button', { name: 'Done' }));
    expect(screen.queryByRole('dialog')).toBeNull();
    expect(trigger()).toHaveFocus();
  });

  it('does not range from a day that was removed from outside', () => {
    const onSelect = vi.fn();
    const { rerender } = renderWithI18n(
      <MatchCalendar matchDays={DAYS} selected={[]} onSelect={onSelect} />,
    );
    fireEvent.click(trigger());
    fireEvent.click(day(12)); // anchors on the 12th…
    // …but the page shows another single day (the chip was replaced).
    rerender(<MatchCalendar matchDays={DAYS} selected={['2026-03-20']} onSelect={onSelect} />);
    fireEvent.click(day(15));
    expect(onSelect).toHaveBeenLastCalledWith(['2026-03-15']);
  });
});
