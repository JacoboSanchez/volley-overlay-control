import { useEffect, useId, useRef, useState, type FormEvent } from 'react';
import type { MatchSummary } from '../api/reports';
import { useAsyncRunner } from '../hooks/useAsyncAction';
import { useI18n } from '../i18n';
import { localDateTime } from '../utils/days';

export interface MatchDateFormProps {
  match: MatchSummary;
  /** Store the new start (unix seconds). A rejection keeps the form open. */
  onSave: (startedAt: number) => Promise<void>;
  onClose: () => void;
}

/** Changes when an archived match was played. */
export default function MatchDateForm({ match, onSave, onClose }: MatchDateFormProps) {
  const { t } = useI18n();
  const id = useId();
  const { run, pending, error, setError } = useAsyncRunner();
  const start = match.started_at ?? match.ended_at;
  const [saved] = useState(() => (start === null ? '' : localDateTime(start)));
  const [value, setValue] = useState(saved);
  const mounted = useRef(true);
  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
    };
  }, []);

  function submit(e: FormEvent) {
    e.preventDefault();
    if (pending) return;
    const time = new Date(value).getTime();
    if (Number.isNaN(time)) {
      setError(t('matchDate.invalid'));
    } else if (value === saved) {
      onClose();
    } else if (time > Date.now()) {
      setError(t('matchDate.future'));
    } else {
      void run(
        async () => {
          await onSave(time / 1000);
          // Dismissed while saving: another match's form may be open by now.
          if (mounted.current) onClose();
        },
        { fallback: t('matchDate.saveFailed') },
      );
    }
  }

  return (
    <form className="match-video-form" noValidate onSubmit={submit}>
      <label className="config-label" htmlFor={id}>
        {t('matchDate.start')}
      </label>
      <input
        id={id}
        className="match-video-input"
        type="datetime-local"
        value={value}
        onChange={(e) => setValue(e.target.value)}
        aria-invalid={error !== null}
        aria-describedby={`${id}-hint`}
      />
      <p className="match-video-hint" id={`${id}-hint`}>
        {t('matchDate.hint')}
      </p>
      {error && (
        <p className="match-video-error" role="alert">
          {error}
        </p>
      )}
      <div className="dialog-actions">
        <button type="button" className="dialog-btn match-video-plain" onClick={onClose}>
          {t('acc.common.cancel')}
        </button>
        <button type="submit" className="dialog-btn dialog-btn-ok" disabled={pending}>
          {t('acc.common.save')}
        </button>
      </div>
    </form>
  );
}
