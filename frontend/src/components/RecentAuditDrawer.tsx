import { useEffect, useMemo, useRef } from 'react';
import { useI18n, type Translate } from '../i18n';
import type { AuditFeed } from '../hooks/useAuditFeed';
import { POINT_TYPES, type AuditRecord } from '../api/board';
import type { TeamPlayer } from '../hooks/useBoardRosters';
import ActionChip from './ActionChip';
import { classifyChip } from '../utils/chipCatalogue';

export interface RecentAuditDrawerProps {
  open: boolean;
  /**
   * The board's live audit feed. The drawer projects from it rather than
   * fetching: the records are already maintained by the board's WebSocket,
   * so opening the drawer mid-match shows current history with no request
   * of its own, and it stays live while open.
   */
  audit: AuditFeed;
  /** Maximum records shown in the drawer. */
  limit?: number | undefined;
  onClose: () => void;
  /** Correct a recorded point. Without it the rows are plain text. */
  onEditPoint?: ((record: AuditRecord) => void) | undefined;
  /** Whether a point is being corrected in a dialog over the drawer. */
  editing?: boolean | undefined;
  /** The players each team can record points for. */
  squads?: { 1: TeamPlayer[]; 2: TeamPlayer[] } | undefined;
  /** Show the points of the match that miss their player instead. */
  unassignedOnly?: boolean | undefined;
  onUnassignedOnlyChange?: ((on: boolean) => void) | undefined;
}

function isPoint(record: AuditRecord): boolean {
  const { team, undo } = record.params ?? {};
  return record.action === 'add_point' && undo !== true && (team === 1 || team === 2);
}

/** Whether a point misses a player that one of the teams could give it. */
function missesPlayer(record: AuditRecord, squads: { 1: TeamPlayer[]; 2: TeamPlayer[] }): boolean {
  if (!isPoint(record)) return false;
  const params = record.params as Record<string, unknown>;
  if (params.player) return false;
  if (!params.point_type) return squads[1].length > 0 || squads[2].length > 0;
  const own = params.point_type !== 'opp_error';
  return squads[(params.team === 1) === own ? 1 : 2].length > 0;
}

function formatRelative(now: number, ts: number, t: Translate): string {
  const elapsed = Math.max(0, now - ts);
  if (elapsed < 5) return t('history.relative.justNow');
  if (elapsed < 60) {
    return t('history.relative.seconds', { n: Math.floor(elapsed) });
  }
  if (elapsed < 3600) {
    const m = Math.floor(elapsed / 60);
    return t('history.relative.minutes', { n: m });
  }
  const h = Math.floor(elapsed / 3600);
  return t('history.relative.hours', { n: h });
}

function teamLabel(team: unknown): string | number {
  if (team === 1 || team === 2) return team;
  return '?';
}

function safeNumber(value: unknown, fallback: string | number = '?'): string | number {
  if (typeof value === 'number') return value;
  if (typeof value === 'string' && value.trim() !== '') return value;
  return fallback;
}

/** How a point was won and the player saved with it. The type goes first:
 *  for an opponent error it is a player of the other team. */
function tagSuffix(params: Record<string, unknown>, t: Translate): string {
  const player = params.player as { number?: unknown; name?: unknown } | undefined;
  const type = POINT_TYPES.find((pt) => pt === params.point_type);
  const who = typeof player?.name === 'string' ? `${safeNumber(player.number)} ${player.name}` : '';
  const how = type ? t(`pointType.${type}`) : '';
  return how || who ? ` · ${[how, who].filter(Boolean).join(': ')}` : '';
}

function actionLabel(record: AuditRecord, t: Translate): string {
  const params = record.params ?? {};
  const team = teamLabel((params as Record<string, unknown>).team);
  const undo = (params as Record<string, unknown>).undo === true;
  const undoSuffix = undo ? t('history.action.undoSuffix') : '';
  // Every branch appends ``undoSuffix`` so the row label stays
  // consistent with the visual strikethrough — without it, an
  // undone change_serve / set_score / reset would render struck-
  // through but read as if it were a fresh action.
  switch (record.action) {
    case 'add_point':
      return t('history.action.point', { team }) + tagSuffix(params, t) + undoSuffix;
    case 'add_set':
      return t('history.action.set', { team }) + undoSuffix;
    case 'add_timeout':
      return t('history.action.timeout', { team }) + undoSuffix;
    case 'change_serve':
      return t('history.action.serve', { team }) + undoSuffix;
    case 'set_score': {
      const setNum = safeNumber((params as Record<string, unknown>).set_number);
      const value = safeNumber((params as Record<string, unknown>).value);
      return t('history.action.edit', { team, set: setNum, value }) + undoSuffix;
    }
    case 'reset':
      return t('history.action.reset') + undoSuffix;
    default:
      return (record.action || t('history.action.unknown')) + undoSuffix;
  }
}

export function runningScore(record: AuditRecord): string | null {
  const result = record.result as Record<string, unknown> | undefined;
  if (!result) return null;
  const t1 = (result.team_1 as Record<string, unknown> | undefined)?.score;
  const t2 = (result.team_2 as Record<string, unknown> | undefined)?.score;
  if (typeof t1 === 'number' && typeof t2 === 'number') {
    return `${t1}–${t2}`;
  }
  return null;
}

/**
 * Slide-in drawer that shows the most recent audit entries for the
 * current OID. Intentionally **not** a modal — the operator can
 * keep tapping team panels behind the drawer to react to live
 * play. Dismiss via the close button, ESC, or tapping the
 * transparent backdrop.
 *
 * Reuses ``ActionChip`` so the colour palette matches the post-
 * match HTML report; the kind→glyph catalogue is the shared
 * ``frontend/src/utils/chipCatalogue.ts``.
 */
export default function RecentAuditDrawer({
  open,
  audit,
  limit = 20,
  onClose,
  onEditPoint,
  editing = false,
  squads,
  unassignedOnly = false,
  onUnassignedOnlyChange,
}: RecentAuditDrawerProps) {
  const { t } = useI18n();
  const { loading, error, refresh } = audit;
  // The feed keeps records oldest-first, as the API returns them; the
  // drawer reads newest-at-the-top. ``reverse`` on a copy is O(n) against
  // an already-ordered page, where a sort would be O(n log n).
  const canAssign = !!onEditPoint && !!squads && (squads[1].length > 0 || squads[2].length > 0);
  const showUnassigned = canAssign && unassignedOnly;
  const records = useMemo(
    () =>
      showUnassigned && squads
        ? audit.records.filter((r) => missesPlayer(r, squads)).reverse()
        : [...audit.records].reverse().slice(0, limit),
    [audit.records, limit, showUnassigned, squads],
  );
  const listRef = useRef<HTMLOListElement | null>(null);
  const closeBtnRef = useRef<HTMLButtonElement | null>(null);

  // Computed each render — formatRelative runs once per row and the
  // operator never has more than 20 rows visible. Snapshotting via
  // useMemo would either thrash on every state push or stale the
  // relative labels until the next refetch; neither beats the
  // straight read.
  const now = Date.now() / 1000;

  useEffect(() => {
    if (!open) return undefined;
    const onKey = (e: KeyboardEvent) => {
      // The dialog over the drawer answers its own Escape.
      if (e.key === 'Escape' && !editing) {
        e.stopPropagation();
        onClose();
      }
    };
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [open, onClose, editing]);

  // Apart from the effect above, which runs again on every render of the
  // board: that would take the focus from a row or from the dialog.
  useEffect(() => {
    if (!open) return undefined;
    const timer = window.setTimeout(() => closeBtnRef.current?.focus(), 30);
    return () => window.clearTimeout(timer);
  }, [open]);

  // Give the focus back after a correction: to its row or, once the row
  // left the list, to the next one.
  const editedTsRef = useRef<number | null>(null);
  useEffect(() => {
    const ts = editedTsRef.current;
    if (!open || editing || ts === null || document.activeElement !== document.body) return;
    const rows = [
      ...(listRef.current?.querySelectorAll<HTMLButtonElement>('button[data-ts]') ?? []),
    ];
    const row = rows.find((b) => Number(b.dataset.ts) <= ts) ?? rows.at(-1);
    (row ?? closeBtnRef.current)?.focus();
    if (Number(row?.dataset.ts) !== ts) editedTsRef.current = null;
  }, [open, editing, records]);
  // From the next tap or key on, the focus is the user's again.
  useEffect(() => {
    const disarm = () => {
      editedTsRef.current = null;
    };
    if (!open) disarm();
    if (!open || editing) return undefined;
    document.addEventListener('pointerdown', disarm, true);
    document.addEventListener('keydown', disarm, true);
    return () => {
      document.removeEventListener('pointerdown', disarm, true);
      document.removeEventListener('keydown', disarm, true);
    };
  }, [open, editing]);

  if (!open) return null;

  return (
    <div
      className="recent-audit-drawer"
      role="region"
      aria-label={t('history.title')}
      data-testid="recent-audit-drawer"
    >
      <button
        type="button"
        className="recent-audit-backdrop"
        onClick={onClose}
        aria-label={t('history.close')}
        tabIndex={-1}
      />
      <div className="recent-audit-card">
        <header className="recent-audit-header">
          <h3 className="recent-audit-title">{t('history.title')}</h3>
          <div className="recent-audit-toolbar">
            <button
              type="button"
              className="recent-audit-btn"
              onClick={refresh}
              title={t('history.refresh')}
              aria-label={t('history.refresh')}
              data-testid="recent-audit-refresh"
            >
              <span className="material-icons" aria-hidden="true">
                refresh
              </span>
            </button>
            <button
              ref={closeBtnRef}
              type="button"
              className="recent-audit-btn recent-audit-close"
              onClick={onClose}
              title={t('history.close')}
              aria-label={t('history.close')}
              data-testid="recent-audit-close"
            >
              <span className="material-icons" aria-hidden="true">
                close
              </span>
            </button>
          </div>
        </header>

        <div className="recent-audit-body">
          {canAssign && (
            <button
              type="button"
              className="recent-audit-filter"
              aria-pressed={showUnassigned}
              onClick={() => onUnassignedOnlyChange?.(!showUnassigned)}
              data-testid="recent-audit-unassigned"
            >
              {t('history.unassigned')}
              {showUnassigned && !loading && ` (${records.length})`}
            </button>
          )}
          {error && (
            <div className="recent-audit-error" role="alert">
              {error}
            </div>
          )}
          {loading && records.length === 0 && (
            <div className="recent-audit-empty">{t('history.loading')}</div>
          )}
          {!loading && !error && records.length === 0 && (
            <div className="recent-audit-empty">
              {t(showUnassigned ? 'history.unassignedEmpty' : 'history.empty')}
            </div>
          )}
          {records.length > 0 && (
            <ol ref={listRef} className="recent-audit-list" data-testid="recent-audit-list">
              {records.map((record) => {
                const params = record.params ?? {};
                const team = params.team === 1 || params.team === 2 ? params.team : undefined;
                const isUndo = params.undo === true;
                const kind = classifyChip(record.action, team, isUndo);
                const label = actionLabel(record, t);
                const score = runningScore(record);
                const rel = formatRelative(now, record.ts, t);
                const set = record.result?.score_set;
                const content = (
                  <>
                    <ActionChip kind={kind} glyphOnly />
                    <span className="recent-audit-row-label">{label}</span>
                    {score && (
                      <span className="recent-audit-row-score">
                        {showUnassigned && typeof set === 'number'
                          ? `${t('history.inSet', { set })} · ${score}`
                          : score}
                      </span>
                    )}
                    <span className="recent-audit-row-ts">{rel}</span>
                  </>
                );
                const rowClass = `recent-audit-row recent-audit-row-${kind}${isUndo ? ' recent-audit-row-undo' : ''}`;
                return (
                  <li
                    key={`${record.ts}:${record.action}:${team ?? '_'}`}
                    className={onEditPoint && isPoint(record) ? undefined : rowClass}
                  >
                    {onEditPoint && isPoint(record) ? (
                      <button
                        type="button"
                        className={`${rowClass} recent-audit-row-btn`}
                        title={t('history.editPoint')}
                        data-ts={record.ts}
                        onClick={() => {
                          editedTsRef.current = record.ts;
                          onEditPoint(record);
                        }}
                      >
                        {content}
                        <span className="material-icons" aria-hidden="true">
                          edit
                        </span>
                      </button>
                    ) : (
                      content
                    )}
                  </li>
                );
              })}
            </ol>
          )}
        </div>
      </div>
    </div>
  );
}
