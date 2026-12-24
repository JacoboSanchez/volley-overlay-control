/** Longest link the server stores (``MAX_VIDEO_URL_LENGTH``). */
export const MAX_VIDEO_URL_LENGTH = 2048;

/**
 * Whether *url* is a web address the match video link accepts — any http or
 * https link, whatever the platform. Mirrors ``app/video_url.py``, which has
 * the final say.
 */
export function isVideoUrl(url: string): boolean {
  if (url.length > MAX_VIDEO_URL_LENGTH || !/^https?:\/\/[^\s\\]+$/i.test(url)) return false;
  try {
    return new URL(url).hostname !== '';
  } catch {
    return false;
  }
}
