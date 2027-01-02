import { useId } from 'react';
import MatchVideoPlayer from './MatchVideoPlayer';
import type { MatchVideoInfo } from '../api/reports';
import { useI18n } from '../i18n';
import {
  clock,
  formatVideoTime,
  isTimeParam,
  parseClock,
  TIME_FORMATS,
  presetOf,
  VIDEO_PRESETS,
  videoLinkAt,
  type VideoTimeFormat,
  type VideoTiming,
} from '../utils/videoTiming';
import { playerChoice } from '../utils/videoPlayer';
import { isVideoUrl } from '../utils/videoUrl';

type Moment = MatchVideoInfo['moments'][number];

/** What the form holds while the timing is being set up. */
export interface TimingDraft {
  on: boolean;
  /** ``null`` until a platform is picked. */
  format: VideoTimeFormat | null;
  /** The three settings are shown, and "Other" is the chosen platform. */
  other: boolean;
  details: boolean;
  /** Index of the moment being lined up. */
  moment: number;
  /** The video's second at which the match starts; ``null`` while unknown. */
  offset: number | null;
  /** The text of the time field, which belongs to the moment. */
  time: string;
  /** Whether the report plays the video; ``null`` until the owner chooses. */
  player: boolean | null;
  /** The player's address as typed; ``null`` for the one that is offered. */
  address: string | null;
}

export type TimingError =
  'video.pickPlatform' | 'video.badParam' | 'video.badTime' | 'video.badPlayer';

export function timingDraft({ video_timing, last_format, moments }: MatchVideoInfo): TimingDraft {
  const { offset = null, player, ...format } = video_timing ?? {};
  return {
    on: video_timing !== null,
    format: video_timing ? (format as VideoTimeFormat) : last_format,
    other: false,
    details: false,
    moment: 0,
    offset,
    time: offset === null ? '' : timeAt(offset, moments[0]),
    player: player === undefined ? null : player !== null,
    address: null,
  };
}

/** The saved time belongs to the saved link: another video has to be lined up
 *  again, and typing the first link back brings its time back. */
export function timingForLink(draft: TimingDraft, info: MatchVideoInfo, url: string): TimingDraft {
  const saved = info.video_timing?.offset;
  if (saved === undefined) return draft;
  if (url !== info.video_url) {
    return draft.offset === saved ? { ...draft, offset: null, time: '' } : draft;
  }
  return draft.offset === null && !draft.time
    ? { ...draft, offset: saved, time: timeAt(saved, info.moments[draft.moment]) }
    : draft;
}

/** The timing to store — ``null`` when it is off — or what is missing. */
export function readTiming(
  draft: TimingDraft,
  info: MatchVideoInfo,
  url: string,
): VideoTiming | null | TimingError {
  if (!draft.on) return null;
  if (!draft.format) return 'video.pickPlatform';
  if (!isTimeParam(draft.format.param)) return 'video.badParam';
  if (draft.offset === null) return 'video.badTime';
  const timing = { ...draft.format, offset: draft.offset };
  // Left out, the server keeps what it has: nothing, or a player that cannot
  // be used now.
  if (info.player_default === 'disabled') return timing;
  const { on, player } = playerChoice(draft, info, url);
  if (on) return player ? { ...timing, player } : 'video.badPlayer';
  return draft.player === null ? timing : { ...timing, player: null };
}

/** Empty for a moment that was over before the recording began. */
function timeAt(offset: number, moment: Moment | undefined): string {
  const second = offset + (moment?.at ?? 0);
  return second < 0 ? '' : clock(second);
}

export interface MatchVideoTimingProps {
  info: MatchVideoInfo;
  /** The link as typed so far. */
  url: string;
  draft: TimingDraft;
  onChange: (draft: TimingDraft) => void;
  /** The form's error, which may be about one of the fields here. */
  error: string | null;
}

/** Sets up how each point of a match opens its video: how the site writes a
 *  time in a link, and where in the video the match is. */
export default function MatchVideoTiming({
  info,
  url,
  draft,
  onChange,
  error,
}: MatchVideoTimingProps) {
  const { t } = useI18n();
  const id = useId();
  const { moments, check } = info;
  const { format, offset } = draft;
  const set = (change: Partial<TimingDraft>) => onChange({ ...draft, ...change });
  const setFormat = (change: Partial<VideoTimeFormat>) =>
    format && set({ format: { ...format, ...change }, other: false });

  const preset = presetOf(draft);
  const chosen = preset ? preset.key : format && 'other';
  const platforms = [
    ...VIDEO_PRESETS.map((p) => ({
      key: p.key as string,
      label: p.label ?? t('video.file'),
      pick: () =>
        set({
          format: { param: p.param, format: p.format, position: p.position },
          other: false,
          details: false,
          address: null,
        }),
    })),
    {
      key: 'other',
      label: t('video.other'),
      pick: () =>
        set({
          format: format ?? { param: 't', format: 'seconds', position: 'query' },
          other: true,
          details: true,
          address: null,
        }),
    },
  ];

  const checkSecond = check && offset !== null ? offset + check.at : null;
  const example = checkSecond !== null && checkSecond >= 0 ? checkSecond : 754;
  const link =
    format && isTimeParam(format.param) && checkSecond !== null && checkSecond >= 0
      ? videoLinkAt(url.trim(), format, checkSecond)
      : null;

  const score = (m: Moment) => (m.score ? ` (${m.score.join('–')})` : '');
  const momentLabel = (m: Moment) =>
    m.kind === 'start'
      ? t('video.momentStart')
      : m.kind === 'point'
        ? t('video.momentPoint') + score(m)
        : t('video.momentSetEnd', { n: m.set ?? 1 }) + score(m);
  const at = moments[draft.moment]?.at ?? 0;
  // Not for a moment before the recording, which has no time to adjust.
  const canShift = offset !== null && offset + at >= 0;
  const shift = (by: number) => {
    if (offset === null) return;
    const second = Math.max(0, offset + at + by);
    set({ offset: second - at, time: clock(second) });
  };

  return (
    <div className="match-video-timing">
      <div className="match-video-switch">
        <input
          id={`${id}-on`}
          type="checkbox"
          checked={draft.on}
          onChange={(e) => set({ on: e.target.checked })}
          aria-describedby={`${id}-on-hint`}
        />
        <div>
          <label htmlFor={`${id}-on`}>{t('video.timing')}</label>
          <p className="match-video-hint" id={`${id}-on-hint`}>
            {t('video.timingHint')}
          </p>
        </div>
      </div>
      {draft.on && (
        <>
          <div role="group" aria-labelledby={`${id}-where`}>
            <h4 id={`${id}-where`}>{t('video.where')}</h4>
            <div className="match-video-chips">
              {platforms.map((p) => (
                <button
                  key={p.key}
                  type="button"
                  className="match-video-chip"
                  aria-pressed={p.key === chosen}
                  onClick={p.pick}
                >
                  {p.label}
                </button>
              ))}
            </div>
            {format && (
              <p className="match-video-format">
                {t('video.writtenAs')}{' '}
                <code>
                  {format.position === 'fragment' && '#'}
                  {format.param}={formatVideoTime(example, format.format)}
                </code>
                <button
                  type="button"
                  className="match-video-change"
                  aria-expanded={draft.details}
                  onClick={() => set({ details: !draft.details })}
                >
                  {t(draft.details ? 'video.hideDetails' : 'video.change')}
                </button>
              </p>
            )}
            {format && draft.details && (
              <div className="match-video-details">
                <label>
                  <span>{t('video.param')}</span>
                  <input
                    className="match-video-input"
                    type="text"
                    autoCapitalize="off"
                    autoComplete="off"
                    spellCheck={false}
                    maxLength={32}
                    value={format.param}
                    onChange={(e) => setFormat({ param: e.target.value.trim() })}
                    aria-invalid={error === 'video.badParam'}
                  />
                </label>
                <label>
                  <span>{t('video.format')}</span>
                  <select
                    className="match-video-input"
                    value={format.format}
                    onChange={(e) =>
                      setFormat({ format: e.target.value as VideoTimeFormat['format'] })
                    }
                  >
                    {TIME_FORMATS.map((f) => (
                      <option key={f} value={f}>
                        {formatVideoTime(example, f)}
                      </option>
                    ))}
                  </select>
                </label>
                <label>
                  <span>{t('video.position')}</span>
                  <select
                    className="match-video-input"
                    value={format.position}
                    onChange={(e) =>
                      setFormat({ position: e.target.value as VideoTimeFormat['position'] })
                    }
                  >
                    <option value="query">{t('video.after', { mark: '?' })}</option>
                    <option value="fragment">{t('video.after', { mark: '#' })}</option>
                  </select>
                </label>
              </div>
            )}
          </div>
          <div role="group" aria-labelledby={`${id}-line-up`}>
            <h4 id={`${id}-line-up`}>{t('video.lineUp')}</h4>
            <p className="match-video-hint">{t('video.lineUpHint')}</p>
            <div className="match-video-line-up">
              <label className="match-video-moment">
                <span>{t('video.moment')}</span>
                <select
                  className="match-video-input"
                  value={draft.moment}
                  onChange={(e) => {
                    const moment = Number(e.target.value);
                    set({
                      moment,
                      // The match does not move in the video: only the text does.
                      ...(offset !== null && { time: timeAt(offset, moments[moment]) }),
                    });
                  }}
                >
                  {moments.map((m, i) => (
                    <option key={i} value={i}>
                      {momentLabel(m)}
                    </option>
                  ))}
                </select>
              </label>
              <div className="match-video-time">
                <button
                  type="button"
                  aria-label={t('video.earlier')}
                  disabled={!canShift}
                  onClick={() => shift(-1)}
                >
                  −1 s
                </button>
                <label>
                  <span>{t('video.time')}</span>
                  <input
                    className="match-video-input"
                    type="text"
                    autoComplete="off"
                    placeholder="0:00"
                    value={draft.time}
                    onChange={(e) => {
                      const second = parseClock(e.target.value);
                      set({
                        time: e.target.value,
                        offset: second === null ? null : second - at,
                      });
                    }}
                    aria-invalid={error === 'video.badTime'}
                  />
                </label>
                <button
                  type="button"
                  aria-label={t('video.later')}
                  disabled={!canShift}
                  onClick={() => shift(1)}
                >
                  +1 s
                </button>
              </div>
            </div>
            {check && link && isVideoUrl(url.trim()) && (
              <div className="match-video-check">
                <div>
                  <strong>
                    {t('video.check', { n: check.set ?? 1, score: check.score?.join('–') ?? '' })}
                  </strong>
                  <span className="match-video-hint">
                    {link.before}
                    <mark>{link.time}</mark>
                    {link.after}
                  </span>
                </div>
                <a
                  className="match-video-try"
                  href={new URL(link.before + link.time + link.after).href}
                  target="_blank"
                  rel="noopener noreferrer"
                >
                  <span className="material-icons" aria-hidden="true">
                    play_arrow
                  </span>
                  {t('video.tryIt')}
                </a>
              </div>
            )}
          </div>
          {format && info.player_default !== 'disabled' && (
            <MatchVideoPlayer
              info={info}
              url={url}
              draft={draft}
              onChange={onChange}
              second={example}
              invalid={error === 'video.badPlayer'}
            />
          )}
        </>
      )}
    </div>
  );
}
