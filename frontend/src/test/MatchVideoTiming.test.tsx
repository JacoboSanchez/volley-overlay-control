import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, screen, waitFor } from '@testing-library/react';
import { getMatchVideo, type MatchVideoInfo } from '../api/reports';
import MatchVideoForm from '../components/MatchVideoForm';
import { clock, parseClock, VIDEO_PRESETS, videoLinkAt } from '../utils/videoTiming';
import cases from './fixtures/videoLinks.json';
import { renderWithI18n } from './helpers';

vi.mock('../api/reports', () => ({ getMatchVideo: vi.fn() }));

const URL_A = 'https://video.example/watch?v=a';
const YOUTUBE = { param: 't', format: 'seconds', position: 'query' } as const;
const info = (overrides: Partial<MatchVideoInfo> = {}): MatchVideoInfo => ({
  match: {} as MatchVideoInfo['match'],
  video_url: URL_A,
  video_timing: null,
  last_format: null,
  moments: [
    { kind: 'start', at: 0, set: null, score: null },
    { kind: 'point', at: 31, set: 1, score: [1, 0] },
    { kind: 'set_end', at: 1510, set: 1, score: [25, 23] },
  ],
  check: { kind: 'point', at: 2290, set: 2, score: [14, 12] },
  ...overrides,
});

const onSave = vi.fn<(url: string | null, timing?: unknown) => Promise<void>>();
const onClose = vi.fn();
function open(loaded = info()) {
  vi.mocked(getMatchVideo).mockResolvedValue(loaded);
  renderWithI18n(<MatchVideoForm matchId="m1" url={URL_A} onSave={onSave} onClose={onClose} />);
  return screen.findByRole('checkbox', { name: 'Open the video at any point' });
}
const press = (name: string) => fireEvent.click(screen.getByRole('button', { name }));
const time = () => screen.getByLabelText<HTMLInputElement>('Time in the video');
const setTime = (value: string) => fireEvent.change(time(), { target: { value } });

beforeEach(() => {
  onSave.mockResolvedValue(undefined);
});
afterEach(() => vi.clearAllMocks());

describe('video links', () => {
  // The same cases as the server's, which builds the links of the report.
  it.each(cases)('$url at $second', ({ url, param, format, position, second, link }) => {
    const parts = videoLinkAt(url, { param, format, position } as never, second);
    expect(parts.before + parts.time + parts.after).toBe(link);
  });

  it('has no two presets alike, or the choice could not be shown again', () => {
    const ways = VIDEO_PRESETS.map((p) => [p.param, p.format, p.position].join());
    expect(new Set(ways).size).toBe(ways.length);
  });

  it('reads the times players show', () => {
    expect(['12:34', '1:02:03', '90', ' 0:05 '].map(parseClock)).toEqual([754, 3723, 90, 5]);
    expect(['', '1:75', '-1', '1:2:3:4', 'x', '999999'].map(parseClock)).toEqual(
      Array(6).fill(null),
    );
    expect([5, 754, 3723].map(clock)).toEqual(['0:05', '12:34', '1:02:03']);
  });
});

describe('MatchVideoForm timing', () => {
  it('sets it up from nothing', async () => {
    fireEvent.click(await open());
    press('Save');
    expect(screen.getByRole('alert')).toHaveTextContent('Choose where the video is.');
    press('YouTube');
    press('Save');
    expect(screen.getByRole('alert')).toHaveTextContent('Enter a time');
    setTime('12:34');
    expect(screen.getByRole('link', { name: /Try it/ })).toHaveAttribute('href', `${URL_A}&t=3044`);
    press('One second later');
    expect(time().value).toBe('12:35');
    press('Save');
    await waitFor(() => expect(onClose).toHaveBeenCalled());
    expect(onSave).toHaveBeenCalledExactlyOnceWith(URL_A, { ...YOUTUBE, offset: 755 });
  });

  it('lines up any of the moments, and shows the same offset at the others', async () => {
    fireEvent.click(await open(info({ last_format: YOUTUBE })));
    // The format used last is offered again.
    expect(screen.getByRole('button', { name: 'YouTube' })).toHaveAttribute('aria-pressed', 'true');
    fireEvent.change(screen.getByLabelText('Moment'), { target: { value: '2' } });
    setTime('37:44');
    fireEvent.change(screen.getByLabelText('Moment'), { target: { value: '0' } });
    expect(time().value).toBe('12:34');
    press('Save');
    await waitFor(() => expect(onSave).toHaveBeenCalledWith(URL_A, { ...YOUTUBE, offset: 754 }));
  });

  it('accepts a recording that began after the match', async () => {
    fireEvent.click(await open(info({ last_format: YOUTUBE })));
    fireEvent.change(screen.getByLabelText('Moment'), { target: { value: '1' } });
    setTime('0:10');
    // The start was not recorded: it has no time to show or to adjust.
    fireEvent.change(screen.getByLabelText('Moment'), { target: { value: '0' } });
    expect(time().value).toBe('');
    expect(screen.getByRole('button', { name: 'One second later' })).toBeDisabled();
    press('Save');
    await waitFor(() => expect(onSave).toHaveBeenCalledWith(URL_A, { ...YOUTUBE, offset: -21 }));
  });

  it('asks to line up another video again', async () => {
    await open(info({ video_timing: { ...YOUTUBE, offset: 754 } }));
    const link = screen.getByLabelText('Video link');
    fireEvent.change(link, { target: { value: 'https://video.example/b' } });
    expect(time().value).toBe('');
    press('Save');
    expect(screen.getByRole('alert')).toHaveTextContent('Enter a time');
    expect(onSave).not.toHaveBeenCalled();
    fireEvent.change(link, { target: { value: URL_A } });
    expect(time().value).toBe('12:34');
  });

  it('asks for it too when the other video was typed before the timing loaded', async () => {
    let arrive = (_: MatchVideoInfo) => {};
    vi.mocked(getMatchVideo).mockReturnValue(new Promise((resolve) => (arrive = resolve)));
    renderWithI18n(<MatchVideoForm matchId="m1" url={URL_A} onSave={onSave} onClose={onClose} />);
    fireEvent.change(screen.getByLabelText('Video link'), {
      target: { value: 'https://video.example/b' },
    });
    arrive(info({ video_timing: { ...YOUTUBE, offset: 754 } }));
    await screen.findByRole('checkbox');
    expect(time().value).toBe('');
    press('Save');
    expect(screen.getByRole('alert')).toHaveTextContent('Enter a time');
    expect(onSave).not.toHaveBeenCalled();
  });

  it('takes any other way to write the time', async () => {
    await open(info({ video_timing: { ...YOUTUBE, offset: 754 } }));
    press('Change');
    fireEvent.change(screen.getByLabelText('Parameter name'), { target: { value: 'at' } });
    expect(screen.getByRole('button', { name: 'Other' })).toHaveAttribute('aria-pressed', 'true');
    fireEvent.change(screen.getByLabelText('Time format'), { target: { value: 'clock' } });
    fireEvent.change(screen.getByLabelText('Goes in the link'), { target: { value: 'fragment' } });
    expect(screen.getByText('#at=00:50:44')).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText('Parameter name'), { target: { value: 'a&b' } });
    press('Save');
    expect(screen.getByRole('alert')).toHaveTextContent('parameter name');
    expect(onSave).not.toHaveBeenCalled();
  });

  it('turns it off', async () => {
    fireEvent.click(await open(info({ video_timing: { ...YOUTUBE, offset: 754 } })));
    press('Save');
    await waitFor(() => expect(onSave).toHaveBeenCalledWith(URL_A, null));
  });

  it('only changes the link when the timing could not be loaded', async () => {
    vi.mocked(getMatchVideo).mockRejectedValue(new Error('offline'));
    renderWithI18n(<MatchVideoForm matchId="m1" url={URL_A} onSave={onSave} onClose={onClose} />);
    expect(await screen.findByRole('alert')).toHaveTextContent('Saving only changes the link.');
    press('Save');
    await waitFor(() => expect(onSave).toHaveBeenCalledWith(URL_A, undefined));
  });

  it('offers nothing for a match without a point-by-point log', async () => {
    vi.mocked(getMatchVideo).mockResolvedValue(info({ moments: [], check: null }));
    renderWithI18n(<MatchVideoForm matchId="m1" url={URL_A} onSave={onSave} onClose={onClose} />);
    await waitFor(() => expect(getMatchVideo).toHaveBeenCalled());
    await Promise.resolve();
    expect(screen.queryByRole('checkbox')).toBeNull();
  });
});
