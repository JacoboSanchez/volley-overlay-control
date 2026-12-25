/** The player that shows a match's video inside its report. As with the
 *  presets, the owner says where the video is and may change the address: the
 *  server only stores it. */

import type { MatchVideoInfo } from '../api/reports';
import type { components } from '../api/schema';
import { presetOf, sameFormat, type VideoTimeFormat } from './videoTiming';
import { isVideoUrl } from './videoUrl';

export type VideoPlayer = components['schemas']['VideoPlayer'];
type Preset = NonNullable<ReturnType<typeof presetOf>>['key'];

/** Players that take a time in another way than the site's links. */
const PLAYER_TIME: Partial<Record<Preset, VideoTimeFormat>> = {
  youtube: { param: 'start', format: 'seconds', position: 'query' },
  twitch: { param: 'time', format: 'units', position: 'query' },
  dailymotion: { param: 'startTime', format: 'seconds', position: 'query' },
};

const isPlayerUrl = (url: string) => isVideoUrl(url) && /^https:/i.test(url);

/** The address of the site's player for a link, where it follows from it. */
export function offeredAddress(preset: Preset | undefined, link: string): string | null {
  if (!isPlayerUrl(link)) return null;
  const url = new URL(link);
  if (preset === 'file') return link;
  if (preset === 'youtube') {
    const id =
      url.searchParams.get('v') ??
      (url.hostname === 'youtu.be'
        ? url.pathname.slice(1)
        : /^\/(?:live|shorts|embed)\/([^/]+)/.exec(url.pathname)?.[1]);
    return id && /^[\w-]{6,}$/.test(id) ? `https://www.youtube.com/embed/${id}?autoplay=1` : null;
  }
  if (preset === 'peertube') {
    const id = /^\/(?:w|videos\/watch|videos\/embed)\/([\w-]{6,})\/?$/.exec(url.pathname)?.[1];
    return id ? `${url.origin}/videos/embed/${id}?autoplay=1` : null;
  }
  return null;
}

/** The address in *text*, which may be the whole ``<iframe>`` a site gives. */
export function pastedAddress(text: string): string {
  const value = text.trim();
  if (!value.startsWith('<')) return value;
  const src = new DOMParser()
    .parseFromString(value, 'text/html')
    .querySelector('iframe')
    ?.getAttribute('src');
  return src ? src.trim().replace(/^\/\//, 'https://') : value;
}

export interface PlayerChoice {
  on: boolean;
  /** Offered for the link, ``null`` when it has to be pasted. */
  offered: string | null;
  address: string;
  /** ``null`` while the address cannot be used. */
  player: VideoPlayer | null;
}

/** The player as the form has it: what the owner chose, or else where it
 *  starts, which is on only if there is an address to play. */
export function playerChoice(
  draft: {
    format: VideoTimeFormat | null;
    other: boolean;
    player: boolean | null;
    address: string | null;
  },
  info: MatchVideoInfo,
  url: string,
): PlayerChoice {
  const preset = presetOf(draft);
  const link = url.trim();
  const offered = offeredAddress(preset?.key, link);
  const timing = info.video_timing;
  // The saved address is that of the saved link, on that site.
  const saved =
    timing?.player && link === info.video_url && draft.format && sameFormat(timing, draft.format)
      ? timing.player
      : null;
  const address = draft.address ?? saved?.url ?? offered ?? '';
  const time = (preset && PLAYER_TIME[preset.key]) || draft.format;
  let player: VideoPlayer | null = null;
  if (saved && address === saved.url) player = saved;
  else if (time && isPlayerUrl(address)) {
    const { param, format, position } = time;
    player = {
      url: address,
      kind: preset?.key === 'file' ? 'video' : 'frame',
      param,
      format,
      position,
    };
  }
  return {
    on: draft.player ?? (info.player_default === 'on' && player !== null),
    offered,
    address,
    player,
  };
}
