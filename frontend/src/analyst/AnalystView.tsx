import { type MouseEvent, useEffect, useMemo, useRef, useState } from 'react';
import type { AuditRecord } from '../api/board';
import BoardLinkError from '../components/BoardLinkError';
import ConnectionStatus from '../components/ConnectionStatus';
import { useToast } from '../components/Toast';
import { useAppConfig } from '../hooks/useAppConfig';
import { useBoardCredential } from '../hooks/useBoardCredential';
import { useBoardRosters } from '../hooks/useBoardRosters';
import { useButtonTheme } from '../hooks/useButtonTheme';
import { useGameState } from '../hooks/useGameState';
import { useScreenWakeLock } from '../hooks/useScreenWakeLock';
import { useSettings } from '../hooks/useSettings';
import { useI18n } from '../i18n';
import { isPoint, missesPlayer, runningScore, tagLabel } from '../utils/auditPoints';
import { asString } from '../utils/coerce';
import PointForm, { type AnalystSide, type PointTagsChoice } from './PointForm';
import './analyst.css';

const RECENT = 10;
/** A tap this soon after leaving a point is the second half of a double one. */
const DOUBLE_TAP_MS = 350;

/**
 * The board seen by a second person, who says how each point was won and by
 * whom while someone else keeps the score. Nothing here changes the score.
 *
 * One point is asked about at a time, the newest first. It stays until it is
 * answered or skipped, however many are scored meanwhile: those wait below.
 */
export default function AnalystView({
  oid,
  controlToken,
  publicUser,
}: {
  oid: string;
  controlToken?: string | undefined;
  publicUser?: string | undefined;
}) {
  useBoardCredential(controlToken, publicUser);
  const { t } = useI18n();
  const { toast } = useToast();
  const appConfig = useAppConfig();
  const { settings } = useSettings();
  const { state, customization, connected, error, errorStatus, initialize, actions, audit } =
    useGameState(oid, { auditEnabled: true, auditFull: true });
  useEffect(() => {
    void initialize();
  }, [initialize]);
  useScreenWakeLock(!!state && state.match_started_at != null && !state.match_finished);

  const squads = useBoardRosters(oid, state);
  const theme = useButtonTheme({ settings, customization });
  const sides: { 1: AnalystSide; 2: AnalystSide } = {
    1: {
      name: asString(customization?.['Team 1 Name']) || 'Team 1',
      color: theme.btnColorA,
      textColor: theme.btnTextA,
      players: squads[1],
      loading: squads.loading && state?.team_1.roster_id != null,
    },
    2: {
      name: asString(customization?.['Team 2 Name']) || 'Team 2',
      color: theme.btnColorB,
      textColor: theme.btnTextB,
      players: squads[2],
      loading: squads.loading && state?.team_2.roster_id != null,
    },
  };

  // Newest first.
  const points = useMemo(() => audit.records.filter(isPoint).reverse(), [audit.records]);
  const waits = (r: AuditRecord) => !r.params.point_type || missesPlayer(r, squads);
  // Answered or skipped here: not asked again, but still in the lists.
  const [handled, setHandled] = useState<ReadonlySet<number>>(new Set());
  const [asked, setAsked] = useState<{ ts: number; chosen: boolean } | null>(null);
  const held = asked && points.find((r) => r.ts === asked.ts);
  // Somebody else may answer or undo the one asked about.
  const keep = held && asked && (asked.chosen || waits(held)) ? held : undefined;
  const current = keep ?? points.find((r) => waits(r) && !handled.has(r.ts));
  const currentTs = current?.ts ?? null;
  useEffect(() => {
    // Hold on to it when more points are scored.
    if (currentTs !== null) {
      setAsked((a) => (a?.ts === currentTs ? a : { ts: currentTs, chosen: false }));
    }
  }, [currentTs]);

  const screenRef = useRef<HTMLDivElement>(null);
  const headingRef = useRef<HTMLHeadingElement>(null);
  useEffect(() => {
    // The button that was used left with its point: read out the next one.
    if (document.activeElement === document.body) {
      headingRef.current?.focus({ preventScroll: true });
    }
  }, [currentTs]);
  const choose = (ts: number) => {
    setAsked({ ts, chosen: true });
    if (screenRef.current) screenRef.current.scrollTop = 0;
  };

  const leftAtRef = useRef(-Infinity);
  // The next point shows the same buttons in the same place.
  const dropDoubleTap = (e: MouseEvent) => {
    if (performance.now() - leftAtRef.current < DOUBLE_TAP_MS) e.stopPropagation();
  };
  const leave = (ts: number) => {
    leftAtRef.current = performance.now();
    setHandled((prev) => new Set(prev).add(ts));
    setAsked(null);
  };
  const save = async (ts: number, choice: PointTagsChoice) => {
    leave(ts);
    const res = await actions.amendPoint(ts, choice);
    if (res.success) return;
    setHandled((prev) => new Set([...prev].filter((x) => x !== ts)));
    toast(t('pointPicker.notAmended'), 'error');
    squads.reload();
    audit.refresh();
  };

  if (!state) {
    if (error) return <BoardLinkError title={appConfig.title} error={error} status={errorStatus} />;
    return (
      <div className="analyst" role="status">
        {t('history.loading')}
      </div>
    );
  }

  const others = points.filter((r) => r !== current);
  const waiting = others.filter(waits);
  const done = others.filter((r) => !waits(r)).slice(0, RECENT);
  const setNumber = state.current_set || 1;
  const order: (1 | 2)[] = state.sides_swapped ? [2, 1] : [1, 2];
  const score = (team: 1 | 2) =>
    Number((state[`team_${team}`].scores as Record<string, unknown>)[`set_${setNumber}`]) || 0;
  const describe = (r: AuditRecord) => {
    const set = r.result?.score_set;
    return [typeof set === 'number' ? t('history.inSet', { set }) : '', runningScore(r)]
      .filter(Boolean)
      .join(' · ');
  };
  const winner = (r: AuditRecord) => sides[r.params.team === 2 ? 2 : 1];
  const list = (title: string, rows: AuditRecord[], testId: string) =>
    rows.length > 0 && (
      <section>
        <h2>{title}</h2>
        <ul className="analyst-list" data-testid={testId}>
          {rows.map((r) => (
            <li key={r.ts}>
              <button type="button" title={t('history.editPoint')} onClick={() => choose(r.ts)}>
                <span
                  className="point-picker-team-dot"
                  style={{ backgroundColor: winner(r).color }}
                  aria-hidden="true"
                />
                <span className="analyst-what">
                  {winner(r).name}
                  <small>{tagLabel(r.params, t) || t('pointPicker.untyped')}</small>
                </span>
                <span className="analyst-when">{describe(r)}</span>
              </button>
            </li>
          ))}
        </ul>
      </section>
    );

  return (
    <div className="analyst" ref={screenRef}>
      <ConnectionStatus connected={connected} />
      <header className="analyst-score" aria-label={t('analyst.title')} role="group">
        {order.map((team) => (
          <div
            key={team}
            className="analyst-score-team"
            style={{ backgroundColor: sides[team].color, color: sides[team].textColor }}
          >
            <span>{sides[team].name}</span>
            <b data-testid={`analyst-score-${team}`}>{score(team)}</b>
            <small>
              {t('analyst.sets')} {state[`team_${team}`].sets}
            </small>
          </div>
        ))}
      </header>

      <main onClickCapture={dropDoubleTap}>
        {error && !connected && (
          <div className="recent-audit-error" role="alert">
            {error}
          </div>
        )}
        {audit.error && (
          <div className="recent-audit-error" role="alert">
            {audit.error}{' '}
            <button type="button" className="dialog-btn dialog-btn-cancel" onClick={audit.refresh}>
              {t('history.refresh')}
            </button>
          </div>
        )}
        {current ? (
          <section className="analyst-current" data-testid="analyst-current">
            <div className="analyst-current-head">
              <h1 ref={headingRef} tabIndex={-1}>
                <span
                  className="point-picker-team-dot"
                  style={{ backgroundColor: winner(current).color }}
                  aria-hidden="true"
                />
                {t('analyst.pointFor', { team: winner(current).name })}
                <small>{describe(current)}</small>
              </h1>
              <button
                type="button"
                className="dialog-btn dialog-btn-cancel"
                onClick={() => leave(current.ts)}
              >
                {t('analyst.skip')}
              </button>
            </div>
            <PointForm
              key={current.ts}
              record={current}
              sides={sides}
              onSave={(choice) => void save(current.ts, choice)}
            />
          </section>
        ) : audit.error ? null : (
          <p className="analyst-idle" role="status">
            {t(
              audit.loading && points.length === 0
                ? 'history.loading'
                : state.match_finished
                  ? 'analyst.finished'
                  : 'analyst.idle',
            )}
          </p>
        )}
        {!squads.loading && squads[1].length === 0 && squads[2].length === 0 && (
          <p className="analyst-hint">{t('analyst.noRoster')}</p>
        )}
        {list(t('analyst.waiting', { n: waiting.length }), waiting, 'analyst-waiting')}
        {list(t('analyst.done'), done, 'analyst-done')}
      </main>
    </div>
  );
}
