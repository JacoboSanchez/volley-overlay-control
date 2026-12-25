/** Links that open a match's video at one moment — ``app/video_timing.py``,
 *  which builds the ones in the report, is the reference. */

import type { components } from '../api/schema';

export type VideoTimeFormat = components['schemas']['VideoTimeFormat'];
export type VideoTiming = components['schemas']['VideoTiming'];

/** Sites known to write their times in a given way. A preset only fills the
 *  three settings in: nothing is ever read from the link itself. */
export const VIDEO_PRESETS = [
  { key: 'youtube', label: 'YouTube', param: 't', format: 'seconds', position: 'query' },
  { key: 'peertube', label: 'PeerTube', param: 'start', format: 'units', position: 'query' },
  { key: 'twitch', label: 'Twitch', param: 't', format: 'units', position: 'query' },
  { key: 'vimeo', label: 'Vimeo', param: 't', format: 'units', position: 'fragment' },
  {
    key: 'dailymotion',
    label: 'Dailymotion',
    param: 'start',
    format: 'seconds',
    position: 'query',
  },
  // The W3C media fragment every browser understands.
  { key: 'file', label: null, param: 't', format: 'seconds', position: 'fragment' },
] as const satisfies readonly (VideoTimeFormat & { key: string; label: string | null })[];

export const sameFormat = (a: VideoTimeFormat, b: VideoTimeFormat) =>
  a.param === b.param && a.format === b.format && a.position === b.position;

/** The platform chosen in the form, if it is one of the presets. */
export function presetOf({ format, other }: { format: VideoTimeFormat | null; other: boolean }) {
  return (!other && format && VIDEO_PRESETS.find((p) => sameFormat(p, format))) || null;
}

export const TIME_FORMATS: readonly VideoTimeFormat['format'][] = [
  'seconds',
  'seconds_unit',
  'units',
  'clock',
];

export const isTimeParam = (name: string) => /^[A-Za-z0-9_.-]{1,32}$/.test(name);

const two = (n: number) => String(n).padStart(2, '0');

export function formatVideoTime(seconds: number, format: VideoTimeFormat['format']): string {
  const h = Math.floor(seconds / 3600);
  const m = Math.floor(seconds / 60) % 60;
  const s = seconds % 60;
  if (format === 'seconds') return String(seconds);
  if (format === 'seconds_unit') return `${seconds}s`;
  if (format === 'clock') return `${two(h)}:${two(m)}:${two(s)}`;
  return `${h ? `${h}h` : ''}${h || m ? `${m}m` : ''}${s}s`;
}

/** Splits the link to *second* into what was there and the time added. */
export function videoLinkAt(
  url: string,
  { param, format, position }: VideoTimeFormat,
  second: number,
): { before: string; time: string; after: string } {
  const [base = '', ...rest] = url.split('#');
  const fragment = rest.join('#');
  const [path = '', ...queryParts] = base.split('?');
  const time = `${param}=${formatVideoTime(second, format)}`;
  const others = (params: string) =>
    params
      .split('&')
      .filter((part) => part && decode(part.split('=')[0]!) !== param)
      .map((part) => `${part}&`)
      .join('');
  if (position === 'fragment') return { before: `${base}#${others(fragment)}`, time, after: '' };
  return {
    before: `${path}?${others(queryParts.join('?'))}`,
    time,
    after: rest.length ? `#${fragment}` : '',
  };
}

function decode(text: string): string {
  try {
    return decodeURIComponent(text.replaceAll('+', ' '));
  } catch {
    return text;
  }
}

/** ``754`` → ``12:34``; the way players show a time. */
export function clock(seconds: number): string {
  const h = Math.floor(seconds / 3600);
  const m = Math.floor(seconds / 60) % 60;
  return h ? `${h}:${two(m)}:${two(seconds % 60)}` : `${m}:${two(seconds % 60)}`;
}

/** Longest video time accepted: ten days, the server's own limit. */
const MAX_SECONDS = 864_000;

/** ``12:34`` or ``1:02:03`` (or plain seconds) → seconds; ``null`` if neither. */
export function parseClock(text: string): number | null {
  const value = text.trim();
  if (!/^\d{1,6}(:[0-5]?\d){0,2}$/.test(value)) return null;
  const seconds = value.split(':').reduce((total, part) => total * 60 + Number(part), 0);
  return seconds <= MAX_SECONDS ? seconds : null;
}
