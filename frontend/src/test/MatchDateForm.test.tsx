import { afterEach, describe, expect, it, vi } from 'vitest';
import { act, cleanup, fireEvent, screen, waitFor } from '@testing-library/react';
import MatchDateForm from '../components/MatchDateForm';
import { localDateTime } from '../utils/days';
import { renderWithI18n } from './helpers';

const START = new Date(2026, 11, 25, 9, 5, 42).getTime() / 1000;
const onSave = vi.fn<(startedAt: number) => Promise<void>>();
const onClose = vi.fn();

function open(started_at: number | null = START) {
  const match = {
    match_id: 'm1',
    oid: 'o1',
    started_at,
    ended_at: START + 5400,
    duration_s: 5400,
    winning_team: 1,
  };
  renderWithI18n(<MatchDateForm match={match} onSave={onSave} onClose={onClose} />);
  return screen.getByLabelText<HTMLInputElement>('Match start');
}
const save = () => fireEvent.click(screen.getByRole('button', { name: 'Save' }));

afterEach(() => {
  vi.useRealTimers();
  vi.clearAllMocks();
});

describe('MatchDateForm', () => {
  it('starts from the match, and saves nothing if it stays', () => {
    expect(open().value).toBe('2026-12-25T09:05');
    save();
    expect(onSave).not.toHaveBeenCalled();
    expect(onClose).toHaveBeenCalledOnce();
  });

  it('falls back to the end of a match without a start', () => {
    expect(open(null).value).toBe(localDateTime(START + 5400));
  });

  it('closes nothing else when it was dismissed while saving', async () => {
    let finish = () => {};
    onSave.mockReturnValueOnce(new Promise((resolve) => (finish = resolve)));
    fireEvent.change(open(), { target: { value: '2024-03-09T18:30' } });
    save();
    cleanup();
    await act(async () => finish());
    expect(onSave).toHaveBeenCalledOnce();
    expect(onClose).not.toHaveBeenCalled();
  });

  it('refuses an empty or future date, and keeps the form when saving fails', async () => {
    vi.useFakeTimers({ toFake: ['Date'], now: START * 1000 + 6_000_000 });
    const input = open();
    fireEvent.change(input, { target: { value: '' } });
    save();
    expect(screen.getByRole('alert')).toHaveTextContent('Enter the date');
    fireEvent.change(input, { target: { value: '2027-01-01T10:00' } });
    save();
    expect(screen.getByRole('alert')).toHaveTextContent('future');
    expect(onSave).not.toHaveBeenCalled();

    onSave.mockRejectedValueOnce(new Error('offline'));
    fireEvent.change(input, { target: { value: '2024-03-09T18:30' } });
    save();
    await waitFor(() => expect(screen.getByRole('alert')).toHaveTextContent('Could not change'));
    expect(onClose).not.toHaveBeenCalled();
  });
});
