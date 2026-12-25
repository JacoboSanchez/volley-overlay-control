import { useCallback, useEffect, useId, useRef, useState } from 'react';
import type { ActionResponse } from '../api/board';
import { setMatchVideo } from '../api/reports';
import { useI18n } from '../i18n';
import { isVideoUrl, MAX_VIDEO_URL_LENGTH } from '../utils/videoUrl';
import MatchVideoForm from './MatchVideoForm';

/** The video link of the match on the board, and what may be done with it. */
export interface MatchVideo {
  url: string | null;
  /** The finished match's report, which keeps the link from then on. */
  reportId: string | null;
  /** When the match started, ``null`` before that and again after a reset. */
  startedAt: number | null;
  /** Whether the viewer owns the reports, so can still edit that link. */
  owner: boolean;
  /** Whether the viewer may set the link at all: not from the board's public
   *  bookmark, whose address can be guessed. */
  editable: boolean;
  /** Set the link of a match that has no report yet (``null`` removes it). */
  save: (url: string | null) => Promise<ActionResponse>;
}

/** The match video at the top of the board's links: a field for the owner
 *  and the control link, then a card once the link is in the match report. */
export default function MatchVideoField({ video }: { video: MatchVideo }) {
  const { t } = useI18n();
  // A link still in the field when the match ended elsewhere, which the
  // board no longer takes. It must not vanish without a word.
  const [unsent, setUnsent] = useState<string | null>(null);
  const { reportId } = video;
  useEffect(() => {
    if (!reportId) setUnsent(null);
  }, [reportId]);

  if (!video.editable && !video.url) return null;

  return (
    <>
      <div className="match-video">
        {video.reportId ? (
          <SavedVideo
            key={video.reportId}
            video={video}
            reportId={video.reportId}
            unsent={unsent}
            onDone={() => setUnsent(null)}
          />
        ) : video.editable ? (
          <VideoInput video={video} onUnsent={setUnsent} />
        ) : (
          <>
            <p className="match-video-label">{t('video.title')}</p>
            <a
              className="link-text"
              href={video.url ?? undefined}
              target="_blank"
              rel="noopener noreferrer"
            >
              {video.url}
            </a>
          </>
        )}
      </div>
      <p className="match-video-heading">{t('video.shareLinks')}</p>
    </>
  );
}

interface VideoInputProps {
  video: MatchVideo;
  /** The field is gone and its last link was refused. */
  onUnsent: (url: string) => void;
}

function VideoInput({ video: { url, startedAt, save }, onUnsent }: VideoInputProps) {
  const { t } = useI18n();
  const id = useId();
  const inputRef = useRef<HTMLInputElement>(null);
  const [draft, setDraft] = useState(url ?? '');
  const [error, setError] = useState<'video.invalid' | 'video.saveFailed' | null>(null);
  // Typed text that was not sent yet: an update from the board must not
  // replace it.
  const edited = useRef(false);
  // The link on its way to the server: until the answer, what the board
  // shows is older than this.
  const inFlight = useRef<string | null>(null);
  const mounted = useRef(true);

  const wasStarted = useRef(startedAt !== null);
  useEffect(() => {
    // A reset is another match: text meant for the last one goes with it.
    if (wasStarted.current && startedAt === null) {
      edited.current = false;
      setError(null);
    }
    wasStarted.current = startedAt !== null;
    if (!edited.current) setDraft(url ?? '');
  }, [url, startedAt]);

  const commit = useCallback(
    async (text: string) => {
      const next = text.trim();
      if (next && !isVideoUrl(next)) {
        setError('video.invalid');
        return;
      }
      if (!edited.current) return;
      edited.current = false;
      setError(null);
      setDraft(next);
      if (next === (inFlight.current ?? url ?? '')) return;
      inFlight.current = next;
      const res = await save(next || null);
      if (inFlight.current === next) inFlight.current = null;
      if (res.success) return;
      if (!mounted.current) {
        if (next) onUnsent(next);
      } else if (!edited.current) {
        // Still unsent, so leaving the field tries again.
        edited.current = true;
        setError('video.saveFailed');
      }
    },
    [onUnsent, save, url],
  );

  // Closing the dialog or the panel without leaving the field first (Escape,
  // a swipe back) must not lose the link.
  const latest = useRef({ draft, commit });
  latest.current = { draft, commit };
  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
      void latest.current.commit(latest.current.draft);
    };
  }, []);

  const change = (text: string) => {
    edited.current = true;
    setDraft(text);
    setError(null);
  };

  return (
    <>
      <label className="match-video-label" htmlFor={id}>
        {t('video.title')}
      </label>
      <div className="match-video-box">
        <input
          ref={inputRef}
          id={id}
          className="match-video-input"
          type="url"
          autoComplete="off"
          placeholder="https://"
          maxLength={MAX_VIDEO_URL_LENGTH}
          value={draft}
          onChange={(e) => change(e.target.value)}
          onBlur={() => void commit(draft)}
          onKeyDown={(e) => {
            if (e.key === 'Enter') void commit(draft);
          }}
          aria-invalid={error === 'video.invalid'}
          aria-describedby={`${id}-hint`}
        />
        {draft && (
          <button
            type="button"
            className="match-video-clear"
            aria-label={t('video.clear')}
            title={t('video.clear')}
            // Keep the focus in the field: its blur would send the old text.
            onMouseDown={(e) => e.preventDefault()}
            onClick={() => {
              change('');
              void commit('');
              inputRef.current?.focus();
            }}
          >
            <span className="material-icons">close</span>
          </button>
        )}
      </div>
      {error && (
        <p className="match-video-error" role="alert">
          {t(error)}
        </p>
      )}
      <p className="match-video-hint" id={`${id}-hint`}>
        {t(url ? 'video.hint' : 'video.hintEmpty')}
      </p>
    </>
  );
}

interface SavedVideoProps {
  video: MatchVideo;
  reportId: string;
  /** A link that came too late for the board, offered for the report. */
  unsent: string | null;
  onDone: () => void;
}

function SavedVideo({ video: { url, owner }, reportId, unsent, onDone }: SavedVideoProps) {
  const { t } = useI18n();
  const [editing, setEditing] = useState(false);
  const formOpen = editing || (owner && unsent !== null);
  // Closing the form hands the focus back to the button that opened it.
  const editRef = useRef<HTMLButtonElement>(null);
  const wasOpen = useRef(false);
  useEffect(() => {
    if (wasOpen.current && !formOpen) editRef.current?.focus();
    wasOpen.current = formOpen;
  }, [formOpen]);
  // Nothing to show or to do: an operator, and a match without a link.
  const empty = !url && !owner;

  return (
    <>
      <p className="match-video-label">{t('video.title')}</p>
      {formOpen ? (
        <MatchVideoForm
          // Remounted if a late link arrives, to start from it.
          key={unsent ?? ''}
          url={url}
          initialDraft={unsent ?? undefined}
          onSave={(next) => setMatchVideo(reportId, next)}
          onClose={() => {
            setEditing(false);
            onDone();
          }}
        />
      ) : (
        !empty && (
          <div className="match-video-card">
            <div className="match-video-saved">
              {url ? (
                <>
                  <span className="match-video-status">
                    <span className="material-icons" aria-hidden="true">
                      check_circle
                    </span>
                    {t('video.saved')}
                  </span>
                  <a className="link-text" href={url} target="_blank" rel="noopener noreferrer">
                    {url}
                  </a>
                </>
              ) : (
                t('video.none')
              )}
            </div>
            {owner && (
              <button
                ref={editRef}
                type="button"
                className="dialog-btn match-video-plain"
                onClick={() => setEditing(true)}
              >
                {t(url ? 'acc.common.edit' : 'video.add')}
              </button>
            )}
          </div>
        )
      )}
      {unsent !== null && (
        <p className="match-video-error" role="alert">
          {t(owner ? 'video.notSavedYet' : 'video.tooLate', { url: unsent })}
        </p>
      )}
      <p className="match-video-hint">{t('video.nextMatch')}</p>
    </>
  );
}
