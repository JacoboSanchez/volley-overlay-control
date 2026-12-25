import { useEffect, useId, useRef, useState, type FormEvent } from 'react';
import { getMatchVideo, type MatchVideoInfo } from '../api/reports';
import { useI18n } from '../i18n';
import type { VideoTiming } from '../utils/videoTiming';
import { isVideoUrl, MAX_VIDEO_URL_LENGTH } from '../utils/videoUrl';
import MatchVideoTiming, {
  readTiming,
  timingDraft,
  timingForLink,
  type TimingDraft,
  type TimingError,
} from './MatchVideoTiming';

type FormError = TimingError | 'video.invalid' | 'video.saveFailed' | 'video.timingFailed';

const isTimingError = (error: FormError | null): error is TimingError =>
  error === 'video.pickPlatform' || error === 'video.badParam' || error === 'video.badTime';

export interface MatchVideoFormProps {
  /** The match whose points can also be lined up with the video. Without it
   *  only the link is edited, and the timing is left as it is. */
  matchId?: string;
  /** The link the report has now, ``null`` for none. */
  url: string | null;
  /** Text to start from instead of *url*. */
  initialDraft?: string | undefined;
  /** Store the video, as ``setMatchVideo`` takes it. A rejection keeps the
   *  form open. */
  onSave: (url: string | null, timing?: VideoTiming | null) => Promise<void>;
  onClose: () => void;
}

/** Edits the video link of a match that already has a report. */
export default function MatchVideoForm({
  matchId,
  url,
  initialDraft,
  onSave,
  onClose,
}: MatchVideoFormProps) {
  const { t } = useI18n();
  const id = useId();
  const inputRef = useRef<HTMLInputElement>(null);
  const [draft, setDraft] = useState(initialDraft ?? url ?? '');
  const [error, setError] = useState<FormError | null>(null);
  const saving = useRef(false);
  const mounted = useRef(true);
  // Until it arrives the link can already be edited; the timing cannot, and
  // is left alone.
  const [info, setInfo] = useState<MatchVideoInfo | null>(null);
  const [timing, setTiming] = useState<TimingDraft | null>(null);
  useEffect(() => {
    if (!matchId) return undefined;
    let current = true;
    getMatchVideo(matchId).then(
      (loaded) => {
        if (!current) return;
        setInfo(loaded);
        // Another link may have been typed meanwhile.
        const typed = inputRef.current?.value.trim() ?? '';
        setTiming(timingForLink(timingDraft(loaded), loaded, typed));
      },
      () => {
        if (current) setError('video.timingFailed');
      },
    );
    return () => {
      current = false;
    };
  }, [matchId]);
  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
    };
  }, []);

  // After the dialog around the form (if any) has taken the focus itself.
  useEffect(() => {
    const timer = setTimeout(() => inputRef.current?.select(), 50);
    return () => clearTimeout(timer);
  }, []);

  async function save(next: string) {
    if (saving.current) return;
    if (next && !isVideoUrl(next)) {
      setError('video.invalid');
      inputRef.current?.focus();
      return;
    }
    const nextTiming = next && timing ? readTiming(timing) : undefined;
    if (typeof nextTiming === 'string') {
      setError(nextTiming);
      return;
    }
    saving.current = true;
    setError(null);
    try {
      await onSave(next || null, nextTiming);
      // Dismissed while saving: another match's form may be open by now.
      if (mounted.current) onClose();
    } catch {
      setError('video.saveFailed');
    } finally {
      saving.current = false;
    }
  }

  return (
    <form
      className="match-video-form"
      noValidate
      onSubmit={(e: FormEvent) => {
        e.preventDefault();
        void save(draft.trim());
      }}
    >
      <label className="config-label" htmlFor={`${id}-url`}>
        {t('video.link')}
      </label>
      <input
        ref={inputRef}
        id={`${id}-url`}
        className="match-video-input"
        type="url"
        autoComplete="off"
        placeholder="https://"
        maxLength={MAX_VIDEO_URL_LENGTH}
        value={draft}
        onChange={(e) => {
          setDraft(e.target.value);
          if (info && timing) setTiming(timingForLink(timing, info, e.target.value.trim()));
          setError(null);
        }}
        aria-invalid={error === 'video.invalid'}
        aria-describedby={`${id}-hint`}
      />
      <p className="match-video-hint" id={`${id}-hint`}>
        {t('video.publicHint')}
      </p>
      {info && timing && info.moments.length > 0 && (
        <MatchVideoTiming
          info={info}
          url={draft}
          draft={timing}
          onChange={(next) => {
            setTiming(next);
            setError(null);
          }}
          error={isTimingError(error) ? error : null}
        />
      )}
      {error && (
        <p className="match-video-error" role="alert">
          {t(error)}
        </p>
      )}
      <div className="dialog-actions">
        {url && (
          <button
            type="button"
            className="dialog-btn dialog-btn-danger match-video-remove"
            onClick={() => void save('')}
          >
            {t('video.remove')}
          </button>
        )}
        <button type="button" className="dialog-btn match-video-plain" onClick={onClose}>
          {t('acc.common.cancel')}
        </button>
        <button type="submit" className="dialog-btn dialog-btn-ok">
          {t('acc.common.save')}
        </button>
      </div>
    </form>
  );
}
