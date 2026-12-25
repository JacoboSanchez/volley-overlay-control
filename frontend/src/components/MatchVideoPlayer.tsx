import { useId, useState } from 'react';
import type { MatchVideoInfo } from '../api/reports';
import { useI18n } from '../i18n';
import { pastedAddress, playerChoice } from '../utils/videoPlayer';
import { videoLinkAt } from '../utils/videoTiming';
import type { TimingDraft } from './MatchVideoTiming';

export interface MatchVideoPlayerProps {
  info: MatchVideoInfo;
  /** The video link as typed so far. */
  url: string;
  draft: TimingDraft;
  onChange: (draft: TimingDraft) => void;
  /** The second of the video to try the player at. */
  second: number;
  /** The address was refused. */
  invalid: boolean;
}

/** Chooses whether the report plays the video itself, and from what address. */
export default function MatchVideoPlayer({
  info,
  url,
  draft,
  onChange,
  second,
  invalid,
}: MatchVideoPlayerProps) {
  const { t } = useI18n();
  const id = useId();
  const [editing, setEditing] = useState(false);
  const [preview, setPreview] = useState<string | null>(null);
  const { on, offered, address, player } = playerChoice(draft, info, url);
  const typing = editing || !offered;
  const link = player && videoLinkAt(player.url, player, second);
  const source =
    player &&
    `/match/${encodeURIComponent(info.match.match_id)}/video-preview?${new URLSearchParams({
      player: JSON.stringify(player),
      second: String(second),
    })}`;

  return (
    <div role="group" aria-labelledby={`${id}-title`} className="match-video-player">
      <h4 id={`${id}-title`}>{t('video.player')}</h4>
      <div className="match-video-switch">
        <input
          id={`${id}-on`}
          type="checkbox"
          checked={on}
          onChange={(e) => onChange({ ...draft, player: e.target.checked })}
          aria-describedby={`${id}-hint`}
        />
        <div>
          <label htmlFor={`${id}-on`}>{t('video.playIn')}</label>
          <p className="match-video-hint" id={`${id}-hint`}>
            {t('video.playInHint')}
          </p>
        </div>
      </div>
      {on && (
        <>
          {!typing && link && (
            <p className="match-video-format">
              {t('video.playerAddress')}{' '}
              <code>
                {link.before}
                {link.time}
                {link.after}
              </code>
              <button type="button" className="match-video-change" onClick={() => setEditing(true)}>
                {t('video.change')}
              </button>
            </p>
          )}
          {typing && (
            <div>
              <label>
                <span>{t('video.playerAddress')}</span>
                <input
                  className="match-video-input"
                  type="text"
                  inputMode="url"
                  autoCapitalize="off"
                  autoComplete="off"
                  spellCheck={false}
                  placeholder="https://"
                  value={address}
                  onChange={(e) =>
                    onChange({ ...draft, player: true, address: pastedAddress(e.target.value) })
                  }
                  aria-invalid={invalid}
                  aria-describedby={`${id}-paste`}
                />
              </label>
              <p className="match-video-hint" id={`${id}-paste`}>
                {t('video.playerPaste')}
              </p>
              {offered && (
                <button
                  type="button"
                  className="match-video-change"
                  onClick={() => {
                    setEditing(false);
                    onChange({ ...draft, player: true, address: offered });
                  }}
                >
                  {t('video.playerOffer')}
                </button>
              )}
            </div>
          )}
          {source && preview !== source && (
            <div>
              <button type="button" className="match-video-try" onClick={() => setPreview(source)}>
                <span className="material-icons" aria-hidden="true">
                  play_arrow
                </span>
                {t('video.preview')}
              </button>
            </div>
          )}
          {source && preview === source && (
            <div>
              <iframe
                className="match-video-preview"
                src={source}
                title={t('video.preview')}
                allow="autoplay; encrypted-media; fullscreen; picture-in-picture"
              />
              <p className="match-video-hint">{t('video.previewHint')}</p>
            </div>
          )}
        </>
      )}
    </div>
  );
}
