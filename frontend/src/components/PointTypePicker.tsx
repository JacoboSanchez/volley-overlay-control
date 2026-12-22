import { useState } from 'react';
import Dialog from './Dialog';
import { useI18n } from '../i18n';
import { POINT_TYPES, ERROR_TYPES } from '../api/board';
import type { Team, PointType, ErrorType } from '../api/board';
import type { TeamPlayer } from '../hooks/useBoardRosters';

const NO_PLAYERS: TeamPlayer[] = [];

/** The other team, whose player made an opponent error. */
export interface PickerRival {
  teamName: string;
  color: string;
  textColor: string;
  players: TeamPlayer[];
}

export interface PointTypePickerProps {
  team: Team;
  teamName: string;
  color: string;
  textColor: string;
  /** When true, "opponent error" opens a second step to pick the cause. */
  extendedErrors: boolean;
  /** Players of the scoring team, when points are recorded per player. */
  players?: TeamPlayer[];
  rival?: PickerRival;
  /**
   * Commit the point. ``pointType`` omitted ⇒ untyped "quick point";
   * ``errorType`` is only passed alongside ``opp_error``, and ``playerId``
   * only when a player was chosen.
   */
  onPick: (pointType?: PointType, errorType?: ErrorType, playerId?: number) => void;
  onClose: () => void;
}

/**
 * Opt-in scouting picker shown on a score tap when
 * ``settings.trackPointTypes`` is on or a team has a player roster. The
 * main point-type choices, then (when extended-error tracking is enabled)
 * an opponent-error cause breakdown, then the player, if the team it
 * concerns has a roster: the scoring team, or the rival for its error. "Quick point" scores untyped so the
 * operator can still record a fast point without classifying it.
 */
export default function PointTypePicker({
  teamName,
  color,
  textColor,
  extendedErrors,
  players = NO_PLAYERS,
  rival,
  onPick,
  onClose,
}: PointTypePickerProps) {
  const { t } = useI18n();
  const [step, setStep] = useState<'main' | 'error' | 'player'>('main');
  const [pointType, setPointType] = useState<PointType>('ace');
  const [errorType, setErrorType] = useState<ErrorType | undefined>();
  const titleId = 'point-type-picker-title';

  const erred = pointType === 'opp_error';
  const concerned =
    step === 'player' && erred && rival ? rival : { teamName, color, textColor, players };

  function classified(pt: PointType, et?: ErrorType) {
    const squad = pt === 'opp_error' ? rival?.players : players;
    if (squad && squad.length > 0) {
      setPointType(pt);
      setErrorType(et);
      setStep('player');
    } else if (et) {
      onPick(pt, et);
    } else {
      onPick(pt);
    }
  }

  return (
    <Dialog open onClose={onClose} ariaLabelledBy={titleId}>
      <h3 className="dialog-title" id={titleId}>
        <span
          className="point-picker-team-dot"
          style={{ backgroundColor: concerned.color, color: concerned.textColor }}
          aria-hidden="true"
        />
        {concerned.teamName}
      </h3>

      {step === 'main' ? (
        <>
          <p className="dialog-message">{t('pointPicker.title')}</p>
          <div className="point-picker-grid">
            {POINT_TYPES.map((pt) => (
              <button
                key={pt}
                type="button"
                className="dialog-btn point-picker-btn"
                data-testid={`point-picker-${pt}`}
                onClick={() =>
                  pt === 'opp_error' && extendedErrors ? setStep('error') : classified(pt)
                }
              >
                {t(`pointType.${pt}`)}
              </button>
            ))}
          </div>
          <div className="dialog-actions">
            <button
              type="button"
              className="dialog-btn dialog-btn-cancel"
              data-testid="point-picker-quick"
              onClick={() => onPick()}
            >
              {t('pointPicker.quick')}
            </button>
          </div>
        </>
      ) : step === 'player' ? (
        <>
          <p className="dialog-message">
            {t(erred ? 'playerPicker.erred' : 'playerPicker.scored')}
          </p>
          <div className="point-picker-players">
            {concerned.players.map((p) => (
              <button
                key={p.id}
                type="button"
                className="dialog-btn point-picker-player"
                data-testid={`point-picker-player-${p.number}`}
                aria-label={`${p.number} ${p.name}`}
                title={p.name}
                onClick={() => onPick(pointType, errorType, p.id)}
              >
                <b>{p.number}</b>
                <span>{shortName(p, concerned.players)}</span>
              </button>
            ))}
          </div>
          <div className="dialog-actions">
            <button
              type="button"
              className="dialog-btn dialog-btn-cancel"
              onClick={() => setStep(errorType ? 'error' : 'main')}
            >
              {t('pointPicker.back')}
            </button>
            <button
              type="button"
              className="dialog-btn dialog-btn-cancel"
              data-testid="point-picker-unassigned"
              onClick={() => onPick(pointType, errorType)}
            >
              {t('playerPicker.unassigned')}
            </button>
          </div>
        </>
      ) : (
        <>
          <p className="dialog-message">{t('errorPicker.title')}</p>
          <div className="point-picker-grid">
            {ERROR_TYPES.map((et) => (
              <button
                key={et}
                type="button"
                className="dialog-btn point-picker-btn"
                data-testid={`point-picker-error-${et}`}
                onClick={() => classified('opp_error', et)}
              >
                {t(`errorType.${et}`)}
              </button>
            ))}
          </div>
          <div className="dialog-actions">
            <button
              type="button"
              className="dialog-btn dialog-btn-cancel"
              onClick={() => setStep('main')}
            >
              {t('pointPicker.back')}
            </button>
          </div>
        </>
      )}
    </Dialog>
  );
}

/** The first name, or the whole one when a team-mate shares it. */
function shortName(player: TeamPlayer, squad: TeamPlayer[]): string {
  const first = (name: string) => name.split(' ')[0] ?? name;
  const mine = first(player.name);
  return squad.some((p) => p.id !== player.id && first(p.name) === mine) ? player.name : mine;
}
