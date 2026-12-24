import { useEffect, useId, useRef, useState, type FormEvent } from 'react';
import { useI18n } from '../i18n';
import { isVideoUrl, MAX_VIDEO_URL_LENGTH } from '../utils/videoUrl';

export interface MatchVideoFormProps {
  /** The link the report has now, ``null`` for none. */
  url: string | null;
  /** Text to start from instead of *url*. */
  initialDraft?: string | undefined;
  /** Store the link (``null`` removes it). A rejection keeps the form open. */
  onSave: (url: string | null) => Promise<void>;
  onClose: () => void;
}

/** Edits the video link of a match that already has a report. */
export default function MatchVideoForm({
  url,
  initialDraft,
  onSave,
  onClose,
}: MatchVideoFormProps) {
  const { t } = useI18n();
  const id = useId();
  const inputRef = useRef<HTMLInputElement>(null);
  const [draft, setDraft] = useState(initialDraft ?? url ?? '');
  const [error, setError] = useState<'video.invalid' | 'video.saveFailed' | null>(null);
  const saving = useRef(false);
  const mounted = useRef(true);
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
    saving.current = true;
    setError(null);
    try {
      await onSave(next || null);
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
          setError(null);
        }}
        aria-invalid={error === 'video.invalid'}
        aria-describedby={`${id}-hint`}
      />
      <p className="match-video-hint" id={`${id}-hint`}>
        {t('video.publicHint')}
      </p>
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
