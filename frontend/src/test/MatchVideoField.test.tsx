import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, fireEvent, screen, waitFor } from '@testing-library/react';
import MatchVideoField, { type MatchVideo } from '../components/MatchVideoField';
import { isVideoUrl } from '../utils/videoUrl';
import { renderWithI18n } from './helpers';

vi.mock('../api/reports', () => ({ setMatchVideo: vi.fn() }));
import { setMatchVideo } from '../api/reports';

const URL_A = 'https://video.example/a';
const URL_B = 'http://peertube.example/w/b';

const save = vi.fn<MatchVideo['save']>();
const video = (overrides: Partial<MatchVideo> = {}): MatchVideo => ({
  url: null,
  reportId: null,
  startedAt: 1000,
  owner: true,
  editable: true,
  save,
  ...overrides,
});
const field = () => screen.getByLabelText<HTMLInputElement>('Match video');
const type = (value: string) => fireEvent.change(field(), { target: { value } });

beforeEach(() => {
  save.mockResolvedValue({ success: true } as Awaited<ReturnType<MatchVideo['save']>>);
  vi.mocked(setMatchVideo).mockResolvedValue(undefined);
});
afterEach(() => vi.clearAllMocks());

describe('isVideoUrl', () => {
  it('accepts any web address and nothing else', () => {
    for (const ok of [URL_A, URL_B, 'HTTPS://Video.Example/x?t=1#a']) {
      expect(isVideoUrl(ok), ok).toBe(true);
    }
    for (const bad of [
      'javascript:alert(1)',
      'video.example/a',
      '//video.example/a',
      'https://',
      'https://video.example/a b',
      'https://video.example\\@evil.example',
      `https://video.example/${'a'.repeat(2048)}`,
    ]) {
      expect(isVideoUrl(bad), bad).toBe(false);
    }
  });
});

describe('MatchVideoField, before and during the match', () => {
  it('saves on leaving the field, once', async () => {
    renderWithI18n(<MatchVideoField video={video({ owner: false })} />);
    type(`  ${URL_A} `);
    fireEvent.keyDown(field(), { key: 'Enter' });
    fireEvent.blur(field());
    await waitFor(() => expect(save).toHaveBeenCalledWith(URL_A));
    expect(save).toHaveBeenCalledTimes(1);
  });

  it('does not save what is not a link', () => {
    renderWithI18n(<MatchVideoField video={video()} />);
    type('video.example/a');
    fireEvent.blur(field());
    expect(screen.getByRole('alert')).toHaveTextContent('http://');
    expect(save).not.toHaveBeenCalled();
  });

  it('saves when it is closed without leaving the field', () => {
    const { unmount } = renderWithI18n(<MatchVideoField video={video()} />);
    type(URL_A);
    unmount();
    expect(save).toHaveBeenCalledWith(URL_A);
  });

  it('saves nothing when nothing was typed', () => {
    const { unmount } = renderWithI18n(<MatchVideoField video={video({ url: URL_A })} />);
    fireEvent.blur(field());
    unmount();
    expect(save).not.toHaveBeenCalled();
  });

  it('removes the link with the clear button', () => {
    renderWithI18n(<MatchVideoField video={video({ url: URL_A })} />);
    fireEvent.click(screen.getByRole('button', { name: 'Clear video link' }));
    expect(save).toHaveBeenCalledWith(null);
    expect(field().value).toBe('');
  });

  it('keeps the text and tries again after a failure', async () => {
    save.mockResolvedValueOnce({ success: false });
    renderWithI18n(<MatchVideoField video={video()} />);
    type(URL_A);
    fireEvent.blur(field());
    expect(await screen.findByRole('alert')).toHaveTextContent('Could not save');
    expect(field().value).toBe(URL_A);
    fireEvent.blur(field());
    await waitFor(() => expect(save).toHaveBeenCalledTimes(2));
  });

  it('follows the board, but never over text being typed', () => {
    const { rerender } = renderWithI18n(<MatchVideoField video={video()} />);
    rerender(<MatchVideoField video={video({ url: URL_A })} />);
    expect(field().value).toBe(URL_A);
    // A reset empties it.
    rerender(<MatchVideoField video={video()} />);
    expect(field().value).toBe('');
    type('https://vid');
    rerender(<MatchVideoField video={video({ url: URL_A })} />);
    expect(field().value).toBe('https://vid');
  });
});

describe('MatchVideoField, from the public bookmark', () => {
  const visitor = { owner: false, editable: false };

  it('shows the link but no field', () => {
    renderWithI18n(<MatchVideoField video={video({ ...visitor, url: URL_A })} />);
    expect(screen.getByRole('link', { name: URL_A })).toHaveAttribute('href', URL_A);
    expect(screen.queryByRole('textbox')).toBeNull();
  });

  it('shows nothing when there is no link', () => {
    renderWithI18n(<MatchVideoField video={video(visitor)} />);
    expect(screen.queryByText('Match video')).toBeNull();
  });
});

describe('MatchVideoField, when something else happens meanwhile', () => {
  const refused = { success: false } as Awaited<ReturnType<MatchVideo['save']>>;

  it('takes a link back that is still being saved', async () => {
    let answer = (_: typeof refused) => {};
    save.mockReturnValueOnce(new Promise((resolve) => (answer = resolve)));
    renderWithI18n(<MatchVideoField video={video()} />);
    type(URL_A);
    fireEvent.blur(field());
    fireEvent.click(screen.getByRole('button', { name: 'Clear video link' }));
    expect(save.mock.calls).toEqual([[URL_A], [null]]);
    await act(async () => answer({ success: true } as typeof refused));
    expect(field().value).toBe('');
  });

  it('drops a link that could not be saved when the board is reset', async () => {
    save.mockResolvedValue(refused);
    const { rerender } = renderWithI18n(<MatchVideoField video={video()} />);
    type(URL_A);
    fireEvent.blur(field());
    await screen.findByRole('alert');
    rerender(<MatchVideoField video={video({ startedAt: null })} />);
    expect(field().value).toBe('');
    expect(screen.queryByRole('alert')).toBeNull();
    fireEvent.blur(field());
    expect(save).toHaveBeenCalledTimes(1);
  });

  it('keeps a link typed before the match when the match starts', () => {
    const { rerender } = renderWithI18n(<MatchVideoField video={video({ startedAt: null })} />);
    type(URL_A);
    rerender(<MatchVideoField video={video()} />);
    expect(field().value).toBe(URL_A);
  });

  it('offers the owner to put a link that came too late in the report', async () => {
    save.mockResolvedValue(refused);
    const { rerender } = renderWithI18n(<MatchVideoField video={video()} />);
    type(URL_A);
    rerender(<MatchVideoField video={video({ reportId: 'match_1' })} />);
    expect(await screen.findByLabelText('Video link')).toHaveValue(URL_A);
    expect(screen.getByRole('alert')).toHaveTextContent('ended before');
    fireEvent.click(screen.getByRole('button', { name: 'Save' }));
    await waitFor(() => expect(setMatchVideo).toHaveBeenCalledWith('match_1', URL_A));
    await waitFor(() => expect(screen.queryByRole('alert')).toBeNull());
  });

  it('tells an operator that a link came too late', async () => {
    save.mockResolvedValue(refused);
    const operator = video({ owner: false });
    const { rerender } = renderWithI18n(<MatchVideoField video={operator} />);
    type(URL_A);
    rerender(<MatchVideoField video={{ ...operator, reportId: 'match_1' }} />);
    expect(await screen.findByRole('alert')).toHaveTextContent(URL_A);
  });
});

describe('MatchVideoField, once the match has a report', () => {
  const finished = (overrides: Partial<MatchVideo> = {}) =>
    video({ url: URL_A, reportId: 'match_1', ...overrides });

  it('lets the owner edit the link of the report', async () => {
    renderWithI18n(<MatchVideoField video={finished()} />);
    expect(screen.getByText('Saved in the match report')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: URL_A })).toHaveAttribute('href', URL_A);
    fireEvent.click(screen.getByRole('button', { name: 'Edit' }));
    fireEvent.change(screen.getByLabelText('Video link'), { target: { value: URL_B } });
    fireEvent.click(screen.getByRole('button', { name: 'Save' }));
    await waitFor(() => expect(setMatchVideo).toHaveBeenCalledWith('match_1', URL_B));
    await waitFor(() => expect(screen.queryByLabelText('Video link')).toBeNull());
    expect(screen.getByRole('button', { name: 'Edit' })).toHaveFocus();
    expect(save).not.toHaveBeenCalled();
  });

  it('shows an operator the link without the edit button', () => {
    renderWithI18n(<MatchVideoField video={finished({ owner: false })} />);
    expect(screen.getByRole('link', { name: URL_A })).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Edit' })).toBeNull();
  });

  it('offers the owner to add a missing link, and an operator nothing', () => {
    const { rerender } = renderWithI18n(<MatchVideoField video={finished({ url: null })} />);
    expect(screen.getByRole('button', { name: 'Add video' })).toBeInTheDocument();
    rerender(<MatchVideoField video={finished({ url: null, owner: false })} />);
    expect(screen.queryByRole('button')).toBeNull();
    expect(screen.getByText('The next match starts without a video link.')).toBeInTheDocument();
  });

  it('starts the next match with an empty field', () => {
    const { rerender } = renderWithI18n(<MatchVideoField video={finished()} />);
    rerender(<MatchVideoField video={video()} />);
    expect(field().value).toBe('');
  });
});
