import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, fireEvent, screen, waitFor } from '@testing-library/react';
import * as api from '../api/overlays';
import AnalystShare from '../components/config/AnalystShare';
import { writeToClipboard } from '../utils/clipboard';
import { renderWithI18n } from './helpers';

vi.mock('../api/overlays', () => ({ getOverlays: vi.fn() }));
vi.mock('../utils/clipboard', () => ({ writeToClipboard: vi.fn().mockResolvedValue(undefined) }));

const LINK = 'https://club.example/board?c=ctl&view=analyst';
const overlays = (rows: unknown[]) =>
  vi.mocked(api.getOverlays).mockResolvedValue(rows as api.OverlayPayload[]);
const button = (name: string) => screen.getByRole('button', { name });

describe('AnalystShare', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    window.history.replaceState(null, '', '/board?oid=b1');
    overlays([
      { oid: 'other', control_url: 'https://club.example/board?c=no' },
      { oid: 'b1', control_url: 'https://club.example/board?c=ctl' },
    ]);
  });
  afterEach(() => {
    Reflect.deleteProperty(navigator, 'share');
    window.history.replaceState(null, '', '/');
  });

  it("copies the link that needs no login, never the owner's own address", async () => {
    renderWithI18n(<AnalystShare oid="b1" />);
    expect(button('Copy link')).toBeDisabled();
    await waitFor(() => expect(button('Copy link')).toBeEnabled());
    await act(async () => fireEvent.click(button('Copy link')));
    expect(writeToClipboard).toHaveBeenCalledWith(LINK);
    expect(button('Copied!')).toBeInTheDocument();
    // Opening it here keeps the owner's session.
    expect(screen.getByRole('link', { name: 'Open here' })).toHaveAttribute(
      'href',
      `${window.location.origin}/board?oid=b1&view=analyst`,
    );
  });

  it('shares through the device where it can, also when that is cancelled', async () => {
    const { unmount } = renderWithI18n(<AnalystShare oid="b1" />);
    expect(screen.queryByRole('button', { name: 'Share' })).toBeNull();
    unmount();

    const share = vi.fn().mockRejectedValue(new DOMException('', 'AbortError'));
    Object.defineProperty(navigator, 'share', { value: share, configurable: true });
    renderWithI18n(<AnalystShare oid="b1" />);
    await waitFor(() => expect(button('Share')).toBeEnabled());
    await act(async () => fireEvent.click(button('Share')));
    expect(share).toHaveBeenCalledWith({ title: 'Analyst screen', url: LINK });
  });

  it('shows the link as a QR code', async () => {
    renderWithI18n(<AnalystShare oid="b1" />);
    await waitFor(() => expect(button('QR code')).toBeEnabled());
    fireEvent.click(button('QR code'));
    const code = await screen.findByRole('img', { name: 'QR code' });
    expect(code.querySelector('path')?.getAttribute('d')).toMatch(/^M4 4h1/);
    fireEvent.click(button('Close'));
    expect(screen.queryByRole('dialog')).toBeNull();
  });

  it('passes on the no-login link it was opened with', async () => {
    window.history.replaceState(null, '', '/board?c=tok');
    renderWithI18n(<AnalystShare oid="tok" operator />);
    await act(async () => fireEvent.click(button('Copy link')));
    expect(writeToClipboard).toHaveBeenCalledWith(
      `${window.location.origin}/board?c=tok&view=analyst`,
    );
    expect(api.getOverlays).not.toHaveBeenCalled();
  });

  it('offers no link that would not work', async () => {
    vi.mocked(api.getOverlays).mockRejectedValue(new Error('offline'));
    renderWithI18n(<AnalystShare oid="b1" />);
    expect(await screen.findByRole('alert')).toHaveTextContent('could not be loaded');
    expect(screen.queryByRole('button')).toBeNull();
    expect(screen.getByRole('link', { name: 'Open here' })).toBeInTheDocument();
  });
});
