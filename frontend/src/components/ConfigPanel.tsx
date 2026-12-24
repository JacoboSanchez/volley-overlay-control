import { useCallback, useState } from 'react';
import { useI18n } from '../i18n';
import { useSettings, type ThemePreference } from '../hooks/useSettings';
import { useOrientation } from '../hooks/useOrientation';
import { useAsyncAction } from '../hooks/useAsyncAction';
import type {
  ActionResponse,
  BoardRosterChoice,
  SetRulesPayload,
  SetSummaryStyle,
} from '../api/board';
import ConfirmDialog from './ConfirmDialog';
import ConfigBottomBar from './config/ConfigBottomBar';
import ConfigErrorBanner from './config/ConfigErrorBanner';
import ConfigSectionBody from './config/ConfigSectionBody';
import ConfigSectionNav from './config/ConfigSectionNav';
import ConfigTopBar from './config/ConfigTopBar';
import { CONFIG_SECTIONS, type SectionId } from './config/sections';
import { useConfigModel } from './config/useConfigModel';
import { useRosterChoice } from './config/useRosterChoice';
import { useConfigOptions } from './config/useConfigOptions';
import { useUnsavedChangesGuard } from './config/useUnsavedChangesGuard';
import type { MatchVideo } from './MatchVideoField';
import type { ConfigModel } from './TeamCard';

export interface ConfigPanelProps {
  oid: string;
  customization: ConfigModel | null | undefined;
  /**
   * Live ``state.config`` from useGameState. Used by the
   * MatchRulesSection; ``null`` while the WebSocket is still
   * connecting.
   */
  gameConfig?: Record<string, unknown> | null;
  /** Live ``state.auto_swap_sides`` — drives the rules-section toggle. */
  autoSwapSides?: boolean | null;
  /** Queued rule writes from ``useGameState`` — see MatchRulesSection. */
  setRules: (payload: SetRulesPayload) => Promise<ActionResponse>;
  setAutoSwapSides: (enabled: boolean) => Promise<ActionResponse>;
  /** The match video, edited in the links section. */
  matchVideo?: MatchVideo;
  /**
   * Persist the staged customization through ``useGameState``'s mutation
   * queue. A direct conditional PUT would share its revision with any
   * display/rule action still in flight and lose one of them to a 409.
   */
  saveCustomization: (data: ConfigModel) => Promise<ActionResponse>;
  /** Queued choice of each team's player roster. */
  setRosters: (choice: BoardRosterChoice) => Promise<ActionResponse>;
  /** Whether the board has players to record points for right now. */
  hasPlayers?: boolean;
  onBack: () => void;
  onLogout: () => void;
  /** Operator (shareable-link) mode: hide the owner-only Sign out control,
   *  which would otherwise drop the board to the OID picker the operator
   *  cannot use. */
  operator?: boolean;
  /**
   * Switch the board to another overlay the signed-in owner owns. When set
   * (owner mode only), the top bar swaps its static title for the
   * OverlaySwitcher, which names the current oid and lists the rest.
   * Capability/public-bookmark credentials cannot enumerate overlays, so
   * operator boards keep the plain title.
   */
  onSwitchOverlay?: ((oid: string) => void) | undefined;
  onCustomizationSaved?: () => void | Promise<void>;
  /**
   * Theme + fullscreen toggles live in this panel — they're
   * once-per-session decisions and don't earn a permanent slot in
   * the in-game HUD. The HUD now owns Start-match / Reset instead.
   */
  darkMode: ThemePreference;
  isFullscreen: boolean;
  onToggleDarkMode: () => void;
  onToggleFullscreen: () => void;
  /**
   * Opens the keyboard shortcuts help modal. Only meaningful while
   * ``settings.keyboardShortcuts`` is on — the GeneralSection
   * surfaces the entry point conditionally.
   */
  onShowShortcuts?: () => void;
  /**
   * Set summary overlay style (forwarded to RecapSection so the
   * operator can pick the default style right next to the enable
   * toggle without having to activate the recap first).
   */
  setSummaryStyle?: SetSummaryStyle;
  onChangeSetSummaryStyle?: (style: SetSummaryStyle) => void;
}

/**
 * The board's settings surface. This component owns the composition only —
 * the form model, the remote option lookups, the unsaved-changes guard, the
 * section registry and the two alternate layouts each live in their own
 * module under ``./config``.
 */
export default function ConfigPanel({
  oid,
  customization,
  gameConfig,
  autoSwapSides = null,
  setRules,
  setAutoSwapSides,
  matchVideo,
  saveCustomization,
  setRosters,
  hasPlayers = false,
  onBack,
  onLogout,
  operator = false,
  onSwitchOverlay,
  onCustomizationSaved,
  darkMode,
  isFullscreen,
  onToggleDarkMode,
  onToggleFullscreen,
  onShowShortcuts,
  setSummaryStyle,
  onChangeSetSummaryStyle,
}: ConfigPanelProps) {
  const { t } = useI18n();
  const { settings, setSetting } = useSettings();
  const { isPortrait } = useOrientation();

  const {
    model,
    isDirty: modelDirty,
    justSaved,
    updateField,
    applyPatch,
    markSaved,
  } = useConfigModel(customization);
  const options = useConfigOptions(oid);
  const rosters = useRosterChoice(model, customization, options.rosters, options.linkedRosters);
  const isDirty = modelDirty || rosters.isDirty;
  const guardExit = useUnsavedChangesGuard(isDirty, onBack);

  // ``teams`` matches the deliberate CONFIG_SECTIONS ordering — the team
  // setup is what the operator should see first.
  const [activeSection, setActiveSection] = useState<SectionId | null>(CONFIG_SECTIONS[0].id);
  const [logoutConfirmOpen, setLogoutConfirmOpen] = useState(false);

  // Switching boards discards the staged (unsaved) model just like leaving
  // the panel does, so it goes through the same dirty-check as the back
  // button and the dashboard link.
  const handleSwitchOverlay = useCallback(
    (newOid: string) => {
      if (!onSwitchOverlay) return;
      guardExit(() => onSwitchOverlay(newOid));
    },
    [onSwitchOverlay, guardExit],
  );

  // Funnel both the explicit back button and a swipe-back gesture through
  // history.back() so the guard's popstate listener is the single exit point.
  // That keeps the pushed history entry consistently cleaned up regardless of
  // which one the operator used.
  const handleBack = useCallback(() => {
    window.history.back();
  }, []);

  /** Save the roster of the sides the operator changed. It goes after the
   *  customization, because the server takes a roster off with its team. */
  const saveRosters = async (state: ActionResponse['state']) => {
    const { linkedRosters, setLinkedRosters, reload } = options;
    const inUse = (team: 1 | 2): number | null =>
      state
        ? ((team === 1 ? state.team_1 : state.team_2).roster_id ?? null)
        : (linkedRosters[team]?.id ?? null);

    const choice: BoardRosterChoice = {};
    if (rosters.touched[1] && rosters.chosen[1] !== inUse(1)) choice.team_1 = rosters.chosen[1];
    if (rosters.touched[2] && rosters.chosen[2] !== inUse(2)) choice.team_2 = rosters.chosen[2];
    // Boards that use no rosters send nothing.
    if (Object.keys(choice).length > 0) {
      const res = await setRosters(choice);
      if (!res.success) {
        // The roster may be gone: offer the ones there are now.
        reload();
        throw new Error(res.message || t('config.failedToSave'));
      }
    }

    const now = (team: 1 | 2) =>
      rosters.touched[team]
        ? (rosters.options[team].find((r) => r.id === rosters.chosen[team]) ?? null)
        : linkedRosters[team];
    setLinkedRosters({ 1: now(1), 2: now(2) });
    // Another device changed a side this one left alone: show what it has.
    const stale = (team: 1 | 2) =>
      !rosters.touched[team] && linkedRosters[team] && linkedRosters[team].id !== inUse(team);
    if (stale(1) || stale(2)) reload();
  };

  const {
    run: handleSave,
    pending: saving,
    error: saveError,
    clearError: clearSaveError,
  } = useAsyncAction(
    async () => {
      const res = await saveCustomization(model);
      // The queue reports a rejected conditional write instead of throwing;
      // surface it rather than marking the panel clean on a save the server
      // never applied.
      if (!res.success) throw new Error(res.message || t('config.failedToSave'));
      await saveRosters(res.state);
      // Before awaiting the refresh below: the panel must commit clean as
      // early as possible so an immediate Back press doesn't prompt.
      // Staying in the panel is deliberate — the "Saved ✓" status is the
      // confirmation, and leaving remains an explicit back action.
      markSaved();
      if (onCustomizationSaved) await onCustomizationSaved();
    },
    {
      formatError: (e) => (e instanceof Error ? e.message : t('config.failedToSave')),
    },
  );

  const renderSection = useCallback(
    (section: SectionId | null) => (
      <ConfigSectionBody
        section={section}
        model={model}
        updateField={updateField}
        onApplyPatch={applyPatch}
        options={options}
        rosters={rosters}
        hasPlayers={hasPlayers}
        oid={oid}
        operator={operator}
        settings={settings}
        setSetting={setSetting}
        gameConfig={gameConfig}
        autoSwapSides={autoSwapSides}
        setRules={setRules}
        setAutoSwapSides={setAutoSwapSides}
        matchVideo={matchVideo}
        onShowShortcuts={onShowShortcuts}
        setSummaryStyle={setSummaryStyle}
        onChangeSetSummaryStyle={onChangeSetSummaryStyle}
      />
    ),
    [
      model,
      updateField,
      applyPatch,
      options,
      rosters,
      hasPlayers,
      oid,
      operator,
      settings,
      setSetting,
      gameConfig,
      autoSwapSides,
      setRules,
      setAutoSwapSides,
      matchVideo,
      onShowShortcuts,
      setSummaryStyle,
      onChangeSetSummaryStyle,
    ],
  );

  return (
    <div className="config-panel">
      <ConfigTopBar
        oid={oid}
        onBack={handleBack}
        onSwitchOverlay={onSwitchOverlay ? handleSwitchOverlay : undefined}
        operator={operator}
        isDirty={isDirty}
        guardExit={guardExit}
      />

      {options.failed && (
        <ConfigErrorBanner
          message={t('config.optionsLoadFailed')}
          onRetry={options.reload}
          retryDisabled={options.loading}
          testId="options-error-banner"
        />
      )}

      <div
        className={`config-body ${isPortrait ? 'config-body-portrait' : 'config-body-landscape'}`}
      >
        <ConfigSectionNav
          isPortrait={isPortrait}
          activeSection={activeSection}
          onSelect={setActiveSection}
          renderSection={renderSection}
        />
      </div>

      <ConfigBottomBar
        onSave={handleSave}
        saving={saving}
        canSave={isDirty}
        justSaved={justSaved}
        darkMode={darkMode}
        isFullscreen={isFullscreen}
        onToggleDarkMode={onToggleDarkMode}
        onToggleFullscreen={onToggleFullscreen}
        operator={operator}
        onLogout={() => setLogoutConfirmOpen(true)}
      />

      {saveError && (
        <ConfigErrorBanner
          message={saveError}
          onRetry={handleSave}
          retryDisabled={saving}
          onDismiss={clearSaveError}
          testId="save-error-banner"
        />
      )}

      <ConfirmDialog
        open={logoutConfirmOpen}
        message={t('config.logoutConfirm')}
        confirmLabel={t('config.logout')}
        danger
        onConfirm={() => {
          onLogout();
          setLogoutConfirmOpen(false);
        }}
        onClose={() => setLogoutConfirmOpen(false)}
      />
    </div>
  );
}
