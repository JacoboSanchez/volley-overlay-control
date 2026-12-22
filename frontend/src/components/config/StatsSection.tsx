import { useI18n } from '../../i18n';
import type { SetSetting } from '../../hooks/useSettings';
import { analystUrl } from '../../utils/links';
import { ConfigSwitch, InstantHint } from './fields';

const HELP_STYLE = { margin: '0 0 0.5rem', fontSize: '0.85em', opacity: 0.7 };

export interface StatsSettings {
  trackPointTypes: boolean;
  extendedErrorTracking: boolean;
  trackPlayers: boolean;
}

export interface StatsSectionProps {
  settings: StatsSettings;
  setSetting: SetSetting;
  /** Whether the board has players to record points for right now. */
  hasPlayers?: boolean;
  oid?: string;
}

export default function StatsSection({
  settings,
  setSetting,
  hasPlayers = false,
  oid,
}: StatsSectionProps) {
  const { t } = useI18n();
  // The type of a point decides whose player it is, so recording players
  // needs it, whatever this device's own switch says.
  const forced = hasPlayers && settings.trackPlayers;
  return (
    <div className="config-section-stats">
      <InstantHint />
      {hasPlayers && (
        <>
          <ConfigSwitch
            label={t('behavior.trackPlayers')}
            checked={settings.trackPlayers}
            onChange={(v) => setSetting('trackPlayers', v)}
          />
          <p className="config-help-text config-suboption" style={HELP_STYLE}>
            {t('behavior.trackPlayers.description')}
          </p>
          <p className="config-help-text config-suboption" style={HELP_STYLE}>
            {t('behavior.analyst.description')}{' '}
            <a href={analystUrl(window.location.href, oid)} target="_blank" rel="noreferrer">
              {t('behavior.analyst.open')}
            </a>
          </p>
        </>
      )}
      <ConfigSwitch
        label={t('behavior.trackPointTypes')}
        checked={settings.trackPointTypes || forced}
        disabled={forced}
        onChange={(v) => setSetting('trackPointTypes', v)}
      />
      {(settings.trackPointTypes || forced) && (
        <div className="config-suboption">
          <p className="config-help-text" style={HELP_STYLE}>
            {t('behavior.trackPointTypes.description')}
            {forced && ` ${t('behavior.trackPointTypes.forced')}`}
          </p>
          <ConfigSwitch
            label={t('behavior.extendedErrorTracking')}
            checked={settings.extendedErrorTracking}
            onChange={(v) => setSetting('extendedErrorTracking', v)}
          />
        </div>
      )}
    </div>
  );
}
