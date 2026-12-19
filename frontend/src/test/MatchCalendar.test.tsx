import { useState } from 'react';
import { describe, it, expect, vi } from 'vitest';
import { screen, fireEvent, waitFor } from '@testing-library/react';
import { calendarDay as day, renderWithI18n } from './helpers';
import MatchCalendar from '../components/MatchCalendar';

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
const pressed = () =>
  screen
    .getAllByRole('button', { pressed: true })
    .map((b) => b.textContent)
    .join(',');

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

  it('ranges from the only chosen day when the selection came from outside', () => {
    const onSelect = vi.fn();
    const { rerender } = renderWithI18n(
      <MatchCalendar matchDays={DAYS} selected={[]} onSelect={onSelect} />,
    );
    fireEvent.click(trigger());
    fireEvent.click(day(12)); // anchors on the 12th…
    // …but the page shows another single day (the chip was replaced): the
    // hint still promises a range, and it starts from the day on screen.
    rerender(<MatchCalendar matchDays={DAYS} selected={['2026-03-20']} onSelect={onSelect} />);
    expect(screen.getByText(/Click another day for a range/)).toBeInTheDocument();
    fireEvent.click(day(18));
    expect(onSelect).toHaveBeenLastCalledWith(['2026-03-18', '2026-03-19', '2026-03-20']);
  });

  it('does not range from a day that is no longer chosen', () => {
    const onSelect = vi.fn();
    const { rerender } = renderWithI18n(
      <MatchCalendar matchDays={DAYS} selected={[]} onSelect={onSelect} />,
    );
    fireEvent.click(trigger());
    fireEvent.click(day(12));
    rerender(<MatchCalendar matchDays={DAYS} selected={[]} onSelect={onSelect} />);
    fireEvent.click(day(15));
    expect(onSelect).toHaveBeenLastCalledWith(['2026-03-15']);
  });

  it('keeps the first day of a range as the anchor a Shift-click extends from', () => {
    const onSelect = vi.fn();
    renderWithI18n(<Held onSelect={onSelect} />);
    fireEvent.click(trigger());
    fireEvent.click(day(12));
    fireEvent.click(day(14));
    fireEvent.click(day(16), { shiftKey: true });
    expect(onSelect).toHaveBeenLastCalledWith([
      '2026-03-12',
      '2026-03-13',
      '2026-03-14',
      '2026-03-15',
      '2026-03-16',
    ]);
    expect(pressed()).toBe('12,13,14,15,16');
  });

  it('names each day by its whole date, and says which ones have matches', () => {
    renderWithI18n(<MatchCalendar matchDays={DAYS} selected={[]} onSelect={vi.fn()} />);
    fireEvent.click(trigger());
    expect(day(15)).toHaveAccessibleName('Sunday, March 15, 2026, has matches');
    expect(day(10)).toHaveAccessibleName('Tuesday, March 10, 2026');
    // Pressed or not is the button's state, not part of its name.
    expect(screen.getByRole('button', { name: /March 20, 2026, has matches/ })).toHaveAttribute(
      'aria-pressed',
      'false',
    );
  });

  it('says how to pick days in each way of picking', () => {
    renderWithI18n(<Held />);
    fireEvent.click(trigger());
    expect(screen.getByText('Click a day to start.')).toBeInTheDocument();
    fireEvent.click(day(12));
    expect(
      screen.getByText('Click another day for a range, or Ctrl/⌘-click to add single days.'),
    ).toBeInTheDocument();
    // With the box ticked a click never makes a range, so the hint does not
    // promise one.
    fireEvent.click(screen.getByRole('checkbox', { name: 'Pick several days' }));
    expect(screen.getByText('Click days to add or remove them.')).toBeInTheDocument();
    fireEvent.click(day(20));
    expect(screen.getByText('2 days selected.')).toBeInTheDocument();
  });
});
