import { useState, useEffect, useCallback, useLayoutEffect, useMemo, useRef } from 'react';
import { setControlToken, setPublicUser } from './api/http';
import {
  ERROR_TYPES,
  POINT_TYPES,
  type AuditRecord,
  type ErrorType,
  type PointType,
} from './api/board';
import { useI18n } from './i18n';
import { useToast } from './components/Toast';
import { useAppConfig } from './hooks/useAppConfig';
import { useGameState } from './hooks/useGameState';
import { useRecentEvents } from './hooks/useRecentEvents';
import { useSettings } from './hooks/useSettings';
import { useBoardRosters, type TeamPlayer } from './hooks/useBoardRosters';
import { useOrientation } from './hooks/useOrientation';
import { usePreview } from './hooks/usePreview';
import { useSwipeNavigation } from './hooks/useSwipeNavigation';
import { useHaptics } from './hooks/useHaptics';
import { useMatchAlertHaptics } from './hooks/useMatchAlertHaptics';
import { useScreenWakeLock } from './hooks/useScreenWakeLock';
import { useKeyboardShortcuts } from './hooks/useKeyboardShortcuts';
import { useAutoSetSummary } from './hooks/useAutoSetSummary';
import { useOidSession } from './hooks/useOidSession';
import { useHudVisibility } from './hooks/useHudVisibility';
import { useStaleSetPrompt } from './hooks/useStaleSetPrompt';
import { useShareLinks } from './hooks/useShareLinks';
import { useCoachmark } from './hooks/useCoachmark';
import { useOverlayLocaleSync } from './hooks/useOverlayLocaleSync';
import { useScoreActions } from './hooks/useScoreActions';
import { useSetValueDialog } from './hooks/useSetValueDialog';
import { useButtonTheme } from './hooks/useButtonTheme';
import {
  BoardContextProvider,
  type BoardActionsValue,
  type BoardLayoutValue,
  type BoardStateValue,
  type BoardThemeValue,
} from './board/BoardContexts';
import InitScreen from './components/InitScreen';
import ScoreboardView from './components/ScoreboardView';
import ScoreboardSkeleton from './components/ScoreboardSkeleton';
import ConfigPanel from './components/ConfigPanel';
import ConnectionStatus from './components/ConnectionStatus';
import AppDialogs from './components/AppDialogs';
import { runningScore } from './components/RecentAuditDrawer';
import PointTypePicker from './components/PointTypePicker';
import ErrorBoundary from './components/ErrorBoundary';
import { asString } from './utils/coerce';
import { setScopedItem, useStorageScope } from './storage/ScopedStorage';

// Stable identity so the momentum strip's memo doesn't churn while the
// preview is showing and the strip is not rendered at all.
const EMPTY_AUDIT_RECORDS: AuditRecord[] = [];
const EMPTY_PLAYERS: TeamPlayer[] = [];

export default function App({
  controlToken,
  publicUser,
}: { controlToken?: string | undefined; publicUser?: string | undefined } = {}) {
  // Register the board capability (operator token or public username) before any
  // request fires. ``useLayoutEffect`` runs before paint and before the passive
  // session-init effect below, so the credential is set in time — without the
  // side-effect-in-render smell (and StrictMode double-invoke) of ``useMemo``.
  const isCapabilityMode = !!controlToken || !!publicUser;
  useLayoutEffect(() => {
    setControlToken(controlToken ?? null);
    setPublicUser(publicUser ?? null);
  }, [controlToken, publicUser]);

  const { t, lang } = useI18n();
  const { toast } = useToast();
  const appConfig = useAppConfig();
  const { settings, setSetting } = useSettings();
  const storageScope = useStorageScope();
  const { isPortrait, buttonSize, hasRoomForPersistentControls } = useOrientation();

  const [activeTab, setActiveTab] = useState<'scoreboard' | 'config'>('scoreboard');
  const { oid, setOid, oidInput, setOidInput, handleInit, handleLogout } = useOidSession({
    onLogout: useCallback(() => setActiveTab('scoreboard'), []),
    initialOid: controlToken,
    storageScope,
  });

  // In-place board switch (owner mode, from the config panel's
  // OverlaySwitcher). Changing ``oid`` is all the teardown needed —
  // useGameState aborts the in-flight init and reconnects the WebSocket, and
  // the persist-and-initialize effect below re-inits the session. The URL is
  // kept honest via replaceState because getInitialOid() reads ``?oid=``
  // before localStorage, so a reload must reopen the board just switched to.
  const handleSwitchOverlay = useCallback(
    (newOid: string) => {
      if (!newOid || newOid === oid) return;
      const url = new URL(window.location.href);
      url.searchParams.set('oid', newOid);
      // Switching only exists in owner mode; if this board was reached via an
      // own ?u= bookmark, drop the ``u`` so the URL is the canonical owner
      // link — the switched-to board may not have the public bookmark opted
      // in, so a ?u= reload could be rejected.
      url.searchParams.delete('u');
      window.history.replaceState(window.history.state, '', url);
      setOid(newOid);
      setOidInput(newOid);
      setActiveTab('scoreboard');
    },
    [oid, setOid, setOidInput],
  );
  const swipeHandlers = useSwipeNavigation({
    onSwipeLeft: activeTab === 'scoreboard' ? () => setActiveTab('config') : undefined,
    // Route through history.back() so ConfigPanel's popstate listener can
    // run the unsaved-changes confirmation before tearing down.
    onSwipeRight: activeTab === 'config' ? () => window.history.back() : undefined,
  });
  const [isFullscreen, setIsFullscreen] = useState<boolean>(!!document.fullscreenElement);

  // Recent-audit drawer: a non-modal slide-in panel that surfaces the
  // per-OID action log so the operator can verify what just happened
  // without leaving the scoreboard. Declared up here because it is one of
  // the two things that decide whether the board mirrors the audit log at
  // all (see ``auditEnabled`` below).
  const [historyOpen, setHistoryOpen] = useState(false);
  // Its list of points without a player needs the log of the whole match.
  const [unassignedOnly, setUnassignedOnly] = useState(false);
  // The recorded point being corrected from the drawer.
  const [editedPoint, setEditedPoint] = useState<AuditRecord | null>(null);
  const closeHistory = useCallback(() => {
    setHistoryOpen(false);
    setUnassignedOnly(false);
  }, []);

  // Mirror the action log only while something renders it: the momentum
  // strip (shown in place of a hidden preview) or the history drawer.
  // Arming the feed costs one fetch; after that it rides the board's
  // existing WebSocket.
  const auditEnabled = !settings.showPreview || historyOpen;

  const {
    state,
    confirmedState,
    customization,
    connected,
    controllerCount,
    error,
    errorStatus,
    initialize,
    actions,
    refreshCustomization,
    audit,
  } = useGameState(oid, { auditEnabled, auditFull: historyOpen && unassignedOnly });

  // Persist the chosen OID and (re)create the backend session. Lives
  // here rather than in useOidSession because ``initialize`` comes
  // from ``useGameState(oid)``, which needs the hook's ``oid`` first.
  useEffect(() => {
    if (oid) {
      // Don't persist a capability handle to localStorage in capability-link
      // board mode — it's a shared-device credential and a stale value would
      // hijack a later owner visit to /board.
      if (!isCapabilityMode) {
        try {
          setScopedItem(storageScope, 'oid', oid);
        } catch (e) {
          console.warn('Failed to save OID:', e);
        }
      }
      initialize();
    }
  }, [oid, initialize, isCapabilityMode, storageScope]);

  useOverlayLocaleSync({
    oid,
    lang,
    customization,
    syncLocale: actions.syncOverlayLocale,
    refreshCustomization,
  });

  // The operator just pressed Save in the config panel, so a failed
  // read-back is worth interrupting for: the panel would otherwise keep
  // showing values the server never confirmed. The background locale sync
  // uses the same call and stays quiet on purpose.
  const handleCustomizationSaved = useCallback(async () => {
    if (!(await refreshCustomization())) {
      toast(t('config.refreshFailed'), 'error');
    }
  }, [refreshCustomization, toast, t]);

  const { pulse } = useHaptics();
  // Set / match / finished transitions vibrate via the shared
  // useHaptics throttle so the operator gets a confirmed signal
  // even when the HUD has auto-hidden behind the play.
  useMatchAlertHaptics(state);

  // Hold a Screen Wake Lock for the operator's device while a
  // match is actively in progress, so the phone doesn't dim or
  // lock between rallies. Released on match end, on reset, and
  // when the page is hidden — re-acquired automatically when the
  // operator returns to the tab. No-op on unsupported runtimes
  // (desktop browsers, pre-iOS-16.4 Safari).
  const matchInProgress = !!state && state.match_started_at != null && !state.match_finished;
  useScreenWakeLock(matchInProgress);

  const [resetConfirmOpen, setResetConfirmOpen] = useState(false);

  const { stalePromptOpen, setStalePromptOpen } = useStaleSetPrompt({
    state,
    thresholdMinutes: appConfig.stale_set_threshold_minutes,
  });

  // Auto-trigger the set-summary recap on each set transition (operator
  // opt-in via the Behavior section). The recap waits ``delaySec`` so
  // the broadcast camera has time to linger on the players' reaction
  // before the overlay covers them, then dismisses after ``durationSec``.
  useAutoSetSummary({
    state: confirmedState,
    enabled: settings.setSummaryEnabled && settings.autoShowSetSummary,
    delaySec: settings.autoShowSetSummaryDelay,
    durationSec: settings.autoShowSetSummaryDuration,
    setSetSummary: (v) => actions.setSetSummary(v),
  });

  const { coachmarkOpen, handleCoachmarkDismiss } = useCoachmark({
    state,
    gestureTourSeen: settings.gestureTourSeen,
    setSetting,
  });

  const { shareOpen, setShareOpen, shareLinks, handleOpenShare } = useShareLinks(oid);

  // Keyboard shortcuts help modal — opened with `?`, listed in the
  // Behavior section as a "Show shortcuts" entry.
  const [shortcutsHelpOpen, setShortcutsHelpOpen] = useState(false);

  // Gate preview fetch on session readiness — /api/v1/links returns 404 until
  // initSession has created the session.
  const previewData = usePreview(oid, settings.showPreview, !!state);

  // Landscape phones run with a narrower centre slot; truncate the
  // history strip accordingly so it doesn't overflow.
  const compactLandscape = !isPortrait && !hasRoomForPersistentControls;

  // Filled only while the preview is hidden, so the centre column shows
  // a momentum strip in place of the empty preview gap. A pure projection
  // of the live audit feed — the chips follow the log itself now, so there
  // is no longer a fetch to race against the in-flight POST (which is what
  // the old ``confirmedState`` trigger existed to avoid).
  const recentEvents = useRecentEvents(
    settings.showPreview ? EMPTY_AUDIT_RECORDS : audit.records,
    compactLandscape ? 5 : 8,
  );

  const { showControls, setShowControls } = useHudVisibility({
    hasRoomForPersistentControls,
    activeTab,
    state,
  });

  const setsLimit = (state?.config?.sets_limit as number | undefined) ?? 5;
  const matchFinished = state?.match_finished ?? false;
  const simpleMode = state?.simple_mode ?? false;
  const stateRef = useRef(state);
  const settingsRef = useRef(settings);
  const pulseRef = useRef(pulse);
  stateRef.current = state;
  settingsRef.current = settings;
  pulseRef.current = pulse;

  const computeCurrentSet = useCallback((): number => {
    if (!state) return 1;
    const t1 = state.team_1.sets;
    const t2 = state.team_2.sets;
    let cs = t1 + t2;
    if (!matchFinished) cs += 1;
    return Math.max(1, Math.min(cs, setsLimit));
  }, [state, matchFinished, setsLimit]);

  const [currentSet, setCurrentSet] = useState(1);

  useEffect(() => {
    if (state) {
      setCurrentSet(computeCurrentSet());
    }
  }, [state, computeCurrentSet]);

  // Per-player statistics: on while a team has a roster with players to
  // offer, unless this device opted out.
  const boardPlayers = useBoardRosters(oid, state);
  const players1 = settings.trackPlayers ? boardPlayers[1] : EMPTY_PLAYERS;
  const players2 = settings.trackPlayers ? boardPlayers[2] : EMPTY_PLAYERS;
  const reloadPlayers = boardPlayers.reload;
  const handlePlayerNotRecorded = useCallback(() => {
    toast(t('playerPicker.notRecorded'), 'error');
    reloadPlayers();
  }, [toast, t, reloadPlayers]);
  const classifyPoints = settings.trackPointTypes || players1.length > 0 || players2.length > 0;
  const squads = useMemo(() => ({ 1: players1, 2: players2 }), [players1, players2]);

  const {
    commitPoint,
    handleAddPoint,
    handleAddSet,
    handleAddTimeout,
    handleChangeServe,
    handleDoubleTapScore,
    handleDoubleTapTimeout,
    pointPickerTeam,
    setPointPickerTeam,
  } = useScoreActions({
    actions,
    settings,
    classifyPoints,
    onPlayerNotRecorded: handlePlayerNotRecorded,
    simpleMode,
    matchFinished,
    pulse,
  });

  const handleToggleVisibility = useCallback(() => {
    const currentState = stateRef.current;
    if (currentState) actions.setVisibility(!currentState.visible);
  }, [actions]);

  const handleToggleSimpleMode = useCallback(() => {
    const currentState = stateRef.current;
    if (currentState) actions.setSimpleMode(!currentState.simple_mode);
  }, [actions]);

  const sidesSwapped = state?.sides_swapped ?? false;
  const handleSwapSides = useCallback(() => {
    const currentState = stateRef.current;
    if (currentState) actions.setSwapSides(!currentState.sides_swapped);
  }, [actions]);

  const setSummaryStyle = (state?.set_summary_style ??
    'brand_ledger') as import('./api/board').SetSummaryStyle;

  const handleToggleSetSummary = useCallback(() => {
    const active = stateRef.current?.set_summary ?? false;
    // The setting only gates putting the recap on air. Hiding always works:
    // another device (or its auto-show) may have shown it, and this board
    // must still be able to take it down.
    if (!active && !settingsRef.current.setSummaryEnabled) return;
    actions.setSetSummary(!active);
  }, [actions]);

  const handleChangeSetSummaryStyle = useCallback(
    (style: import('./api/board').SetSummaryStyle) => {
      actions.setSetSummaryStyle(style);
    },
    [actions],
  );

  // Server-side LIFO: ``actions.undoLast()`` posts to /game/undo,
  // which pops from the audit log and reverses the action via the
  // existing per-type ``add_*(undo=True)`` path. The two undo
  // entry points (this and the per-team double-tap) share
  // the same stack on the server and cannot drift.
  const handleUndoLast = useCallback(() => {
    pulseRef.current('confirm');
    actions.undoLast();
  }, [actions]);

  const handleToggleFullscreen = useCallback(() => {
    if (document.fullscreenElement) {
      document.exitFullscreen();
      setIsFullscreen(false);
    } else {
      document.documentElement
        .requestFullscreen()
        .then(() => setIsFullscreen(true))
        .catch(() => setIsFullscreen(false));
    }
  }, []);

  const handleTogglePreview = useCallback(() => {
    setSetting('showPreview', !settingsRef.current.showPreview);
  }, [setSetting]);

  const handleReset = useCallback(() => {
    setResetConfirmOpen(true);
  }, []);

  const confirmReset = useCallback(() => {
    actions.reset();
  }, [actions]);

  const handleStartMatch = useCallback(() => {
    actions.startMatch();
  }, [actions]);

  const handleOpenConfig = useCallback(() => setActiveTab('config'), []);
  const handleOpenHistory = useCallback(() => setHistoryOpen(true), []);
  const handleToggleControls = useCallback(
    () => setShowControls((shown) => !shown),
    [setShowControls],
  );

  const { dialog, handleLongPressScore, handleLongPressSet, handleDialogSubmit, closeDialog } =
    useSetValueDialog({ state, currentSet, setsLimit, actions, t });

  // Keyboard shortcuts. Disabled while any dialog/coachmark is open
  // (those own focus and ESC handling) or on touch-only devices where
  // the operator opted out via ``settings.keyboardShortcuts``.
  const anyModalOpen =
    dialog.open ||
    pointPickerTeam !== null ||
    editedPoint !== null ||
    resetConfirmOpen ||
    stalePromptOpen ||
    coachmarkOpen ||
    shareOpen ||
    shortcutsHelpOpen;
  useKeyboardShortcuts({
    enabled: settings.keyboardShortcuts && !anyModalOpen && !!state && activeTab === 'scoreboard',
    onAddPoint: handleAddPoint,
    onUndoLast: state?.can_undo ? handleUndoLast : undefined,
    onChangeServe: handleChangeServe,
    onAddTimeout: handleAddTimeout,
    onStartMatch: state?.match_started_at == null ? handleStartMatch : undefined,
    onToggleVisibility: handleToggleVisibility,
    onToggleSimpleMode: handleToggleSimpleMode,
    onOpenHelp: () => setShortcutsHelpOpen(true),
  });

  const { btnColorA, btnTextA, btnColorB, btnTextB, iconLogoA, iconLogoB, fontStyle } =
    useButtonTheme({ settings, customization });
  const pickerSides = {
    1: {
      teamName: asString(customization?.['Team 1 Name']) || 'Team 1',
      color: btnColorA,
      textColor: btnTextA,
      players: players1,
    },
    2: {
      teamName: asString(customization?.['Team 2 Name']) || 'Team 2',
      color: btnColorB,
      textColor: btnTextB,
      players: players2,
    },
  };
  const editedTeam =
    editedPoint?.params.team === 1 || editedPoint?.params.team === 2
      ? editedPoint.params.team
      : null;
  const amendPoint = async (
    ts: number,
    team: 1 | 2,
    pointType?: PointType,
    errorType?: ErrorType,
    playerId?: number,
  ) => {
    const side = pointType === 'opp_error' ? 3 - team : team;
    // "Unassigned" takes the player off, but only if the players were
    // offered: otherwise the recorded one stays.
    const offered = squads[side as 1 | 2].length > 0;
    const res = await actions.amendPoint(ts, {
      pointType,
      errorType,
      playerId: offered ? (playerId ?? null) : undefined,
    });
    if (!res.success) {
      toast(t('pointPicker.notAmended'), 'error');
      reloadPlayers();
      audit.refresh();
    }
  };
  const boardState = useMemo<BoardStateValue | null>(() => {
    if (!state) return null;
    return {
      state,
      confirmedState,
      customization,
      currentSet,
      setsLimit,
      simpleMode,
      matchFinished,
      sidesSwapped,
      previewData,
      showPreview: settings.showPreview,
      setSummaryEnabled: settings.setSummaryEnabled,
      showOnAir: settings.showOnAir,
      showReportLink: settings.showReportLink,
      recentEvents,
    };
  }, [
    confirmedState,
    currentSet,
    customization,
    matchFinished,
    previewData,
    recentEvents,
    settings.setSummaryEnabled,
    settings.showOnAir,
    settings.showPreview,
    settings.showReportLink,
    sidesSwapped,
    simpleMode,
    state,
    setsLimit,
  ]);
  const boardActions = useMemo<BoardActionsValue>(
    () => ({
      onAddPoint: handleAddPoint,
      onAddSet: handleAddSet,
      onAddTimeout: handleAddTimeout,
      onChangeServe: handleChangeServe,
      onDoubleTapScore: handleDoubleTapScore,
      onDoubleTapTimeout: handleDoubleTapTimeout,
      onLongPressScore: handleLongPressScore,
      onLongPressSet: handleLongPressSet,
      onSwapSides: handleSwapSides,
      onToggleVisibility: handleToggleVisibility,
      onToggleSimpleMode: handleToggleSimpleMode,
      onUndoLast: handleUndoLast,
      onTogglePreview: handleTogglePreview,
      onToggleSetSummary: handleToggleSetSummary,
      onStartMatch: handleStartMatch,
      onReset: handleReset,
      onOpenConfig: handleOpenConfig,
      onOpenShare: handleOpenShare,
      onOpenHistory: handleOpenHistory,
      onToggleControls: handleToggleControls,
    }),
    [
      handleAddPoint,
      handleAddSet,
      handleAddTimeout,
      handleChangeServe,
      handleDoubleTapScore,
      handleDoubleTapTimeout,
      handleLongPressScore,
      handleLongPressSet,
      handleOpenConfig,
      handleOpenHistory,
      handleOpenShare,
      handleReset,
      handleStartMatch,
      handleSwapSides,
      handleToggleControls,
      handleTogglePreview,
      handleToggleSetSummary,
      handleToggleSimpleMode,
      handleToggleVisibility,
      handleUndoLast,
    ],
  );
  const boardTheme = useMemo<BoardThemeValue>(
    () => ({
      btnColorA,
      btnTextA,
      btnColorB,
      btnTextB,
      iconLogoA,
      iconLogoB,
      iconOpacity: settings.iconOpacity,
      fontStyle,
    }),
    [
      btnColorA,
      btnColorB,
      btnTextA,
      btnTextB,
      fontStyle,
      iconLogoA,
      iconLogoB,
      settings.iconOpacity,
    ],
  );
  const boardLayout = useMemo<BoardLayoutValue>(
    () => ({ isPortrait, buttonSize, compactLandscape, showControls }),
    [buttonSize, compactLandscape, isPortrait, showControls],
  );

  if (!oid || (error && !state)) {
    // A failed capability link (revoked ?c= token, disabled ?u= bookmark)
    // must not fall back to the owner-only InitScreen: its overlay picker
    // calls the cookie-gated /overlays route, which just 401s for a
    // no-login operator. Explain the failure and who can fix it instead —
    // but only claim the link is dead when the server rejected the
    // credential (401/403/404). A network failure or 5xx is a transient
    // outage, where "ask the owner for a new link" would be wrong advice.
    if (isCapabilityMode && error) {
      const linkRejected = errorStatus === 401 || errorStatus === 403 || errorStatus === 404;
      return (
        <div className="init-screen" role="alert">
          <h1 className="init-title">{appConfig.title}</h1>
          <h2 className="init-label" style={{ fontSize: '1.1rem' }}>
            {linkRejected ? t('board.invalidLink.title') : t('board.loadError.title')}
          </h2>
          <p className="init-error">{error}</p>
          <p className="init-label">
            {linkRejected ? t('board.invalidLink.body') : t('board.loadError.body')}
          </p>
        </div>
      );
    }
    return (
      <InitScreen
        oidInput={oidInput}
        setOidInput={setOidInput}
        onSubmit={handleInit}
        onSelect={setOid}
        error={error}
        title={appConfig.title}
      />
    );
  }
  // OID is set, no error, but the first authoritative state hasn't
  // arrived yet — show a structurally-matched skeleton instead of the
  // InitScreen so the next render swap doesn't flash unrelated UI.
  if (!state || !boardState) {
    return (
      <div className="app-container">
        <ConnectionStatus connected={connected} controllerCount={controllerCount} />
        <ScoreboardSkeleton isPortrait={isPortrait} />
      </div>
    );
  }

  return (
    <div className="app-container" {...swipeHandlers}>
      <ConnectionStatus connected={connected} controllerCount={controllerCount} />
      {activeTab === 'scoreboard' && (
        <ErrorBoundary>
          <BoardContextProvider
            state={boardState}
            actions={boardActions}
            theme={boardTheme}
            layout={boardLayout}
          >
            <ScoreboardView />
          </BoardContextProvider>
        </ErrorBoundary>
      )}

      {activeTab === 'config' && (
        <ErrorBoundary>
          <ConfigPanel
            oid={oid}
            customization={customization}
            gameConfig={state?.config ?? null}
            autoSwapSides={state?.auto_swap_sides ?? null}
            setRules={actions.setRules}
            setAutoSwapSides={actions.setAutoSwapSides}
            saveCustomization={actions.saveCustomization}
            setRosters={actions.setRosters}
            hasPlayers={boardPlayers[1].length > 0 || boardPlayers[2].length > 0}
            onBack={() => setActiveTab('scoreboard')}
            onLogout={handleLogout}
            operator={isCapabilityMode}
            onSwitchOverlay={isCapabilityMode ? undefined : handleSwitchOverlay}
            onCustomizationSaved={handleCustomizationSaved}
            darkMode={settings.darkMode}
            isFullscreen={isFullscreen}
            onToggleDarkMode={() => {
              // Cycle: auto → dark → light → auto
              const current = settings.darkMode;
              const next = current === 'auto' ? true : current === true ? false : 'auto';
              setSetting('darkMode', next);
            }}
            onToggleFullscreen={handleToggleFullscreen}
            onShowShortcuts={() => setShortcutsHelpOpen(true)}
            setSummaryStyle={setSummaryStyle}
            onChangeSetSummaryStyle={handleChangeSetSummaryStyle}
          />
        </ErrorBoundary>
      )}

      <AppDialogs
        dialog={dialog}
        onDialogSubmit={handleDialogSubmit}
        onDialogClose={closeDialog}
        resetConfirmOpen={resetConfirmOpen}
        onResetConfirm={() => {
          confirmReset();
          setResetConfirmOpen(false);
        }}
        onResetConfirmClose={() => setResetConfirmOpen(false)}
        stalePromptOpen={stalePromptOpen}
        onStaleReset={() => {
          confirmReset();
          setStalePromptOpen(false);
        }}
        onStaleClose={() => setStalePromptOpen(false)}
        shareOpen={shareOpen}
        shareLinks={shareLinks}
        reportsUrl={
          // Only the signed-in owner (cookie session — never an operator
          // token or public bookmark) gets the full reports page, deep-linked
          // to this board's overlay. Spectators fall back to the read-only
          // public report links the backend includes in ``shareLinks``.
          isCapabilityMode || !oid ? null : `/reports?oid=${encodeURIComponent(oid)}`
        }
        onShareClose={() => setShareOpen(false)}
        historyOpen={historyOpen}
        audit={audit}
        onHistoryClose={closeHistory}
        historyEditing={{
          onEditPoint: classifyPoints ? setEditedPoint : undefined,
          editing: editedPoint !== null,
          squads,
          unassignedOnly,
          onUnassignedOnlyChange: setUnassignedOnly,
        }}
        coachmarkOpen={coachmarkOpen}
        onCoachmarkDismiss={handleCoachmarkDismiss}
        shortcutsHelpOpen={shortcutsHelpOpen}
        onShortcutsHelpClose={() => setShortcutsHelpOpen(false)}
      />

      {pointPickerTeam !== null && (
        <PointTypePicker
          team={pointPickerTeam}
          {...pickerSides[pointPickerTeam]}
          rival={pickerSides[pointPickerTeam === 1 ? 2 : 1]}
          extendedErrors={settings.extendedErrorTracking}
          onPick={(pt, et, playerId) => {
            commitPoint(pointPickerTeam, pt, et, playerId);
            setPointPickerTeam(null);
          }}
          onClose={() => setPointPickerTeam(null)}
        />
      )}

      {editedPoint !== null && editedTeam !== null && (
        <PointTypePicker
          key={editedPoint.ts}
          team={editedTeam}
          {...pickerSides[editedTeam]}
          rival={pickerSides[editedTeam === 1 ? 2 : 1]}
          extendedErrors={settings.extendedErrorTracking}
          current={{
            label: t('pointPicker.amending', { score: runningScore(editedPoint) ?? '' }),
            pointType: POINT_TYPES.find((v) => v === editedPoint.params.point_type),
            errorType: ERROR_TYPES.find((v) => v === editedPoint.params.error_type),
            playerId: (editedPoint.params.player as { id?: number } | undefined)?.id,
          }}
          onPick={(pt, et, playerId) => {
            void amendPoint(editedPoint.ts, editedTeam, pt, et, playerId);
            setEditedPoint(null);
          }}
          onClose={() => setEditedPoint(null)}
        />
      )}
    </div>
  );
}
