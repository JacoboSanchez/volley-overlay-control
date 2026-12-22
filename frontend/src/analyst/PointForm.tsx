import { useState } from 'react';
import {
  ERROR_TYPES,
  POINT_TYPES,
  type AuditRecord,
  type ErrorType,
  type PointType,
} from '../api/board';
import type { TeamPlayer } from '../hooks/useBoardRosters';
import { useI18n } from '../i18n';

export interface AnalystSide {
  name: string;
  color: string;
  textColor: string;
  players: TeamPlayer[];
  /** It has a roster, whose players are still on their way. */
  loading: boolean;
}

export interface PointTagsChoice {
  pointType?: PointType | undefined;
  errorType?: ErrorType | undefined;
  /** `null` = nobody; missing = the team has no players to choose from. */
  playerId?: number | null | undefined;
}

/** Whether there is no player to ask for, now or in a moment. */
const hasNobody = (side: AnalystSide) => side.players.length === 0 && !side.loading;

/**
 * How one recorded point was won and by whom, all on one screen. The last
 * thing there is to say saves it: the player or, for a team without a roster,
 * the type.
 */
export default function PointForm({
  record,
  sides,
  onSave,
}: {
  record: AuditRecord;
  sides: { 1: AnalystSide; 2: AnalystSide };
  onSave: (choice: PointTagsChoice) => void;
}) {
  const { t } = useI18n();
  const { params } = record;
  const team = params.team === 2 ? 2 : 1;
  const savedType = POINT_TYPES.find((v) => v === params.point_type);
  const savedPlayer = (params.player as { id?: number } | undefined)?.id;
  const [pointType, setPointType] = useState(savedType);
  const [errorType, setErrorType] = useState(ERROR_TYPES.find((v) => v === params.error_type));

  const erred = pointType === 'opp_error';
  const squadOf = (pt: PointType) => sides[pt === 'opp_error' ? (team === 1 ? 2 : 1) : team];
  const concerned = pointType && squadOf(pointType);

  function pickType(pt: PointType) {
    setPointType(pt);
    if (pt === 'opp_error') return;
    setErrorType(undefined);
    if (hasNobody(squadOf(pt))) onSave({ pointType: pt });
  }

  function pickError(et: ErrorType) {
    const cause = et === errorType ? undefined : et;
    setErrorType(cause);
    if (cause && concerned && hasNobody(concerned)) onSave({ pointType, errorType: cause });
  }

  return (
    <div className="analyst-form">
      <p className="analyst-question">{t('pointPicker.title')}</p>
      <div className="analyst-types">
        {POINT_TYPES.map((pt) => (
          <button
            key={pt}
            type="button"
            className="dialog-btn point-picker-btn"
            data-testid={`analyst-type-${pt}`}
            aria-pressed={pt === pointType}
            onClick={() => pickType(pt)}
          >
            {t(`pointType.${pt}`)}
          </button>
        ))}
      </div>
      {erred && (
        <>
          <p className="analyst-question">
            {t('analyst.cause')}
            <small className="point-picker-hint">{t('errorPicker.aceHint')}</small>
          </p>
          <div className="analyst-causes">
            {ERROR_TYPES.map((et) => (
              <button
                key={et}
                type="button"
                className="dialog-btn point-picker-btn"
                data-testid={`analyst-error-${et}`}
                aria-pressed={et === errorType}
                onClick={() => pickError(et)}
              >
                {t(`errorType.${et}`)}
              </button>
            ))}
          </div>
        </>
      )}
      {concerned && concerned.players.length > 0 && (
        <>
          <p className="analyst-question">
            {t(erred ? 'playerPicker.erred' : 'playerPicker.scored')}
            <span className="analyst-team">
              <span
                className="point-picker-team-dot"
                style={{ backgroundColor: concerned.color }}
              />
              {concerned.name}
            </span>
          </p>
          <div className="analyst-players">
            {concerned.players.map((p) => (
              <button
                key={p.id}
                type="button"
                className="dialog-btn point-picker-player"
                data-testid={`analyst-player-${p.number}`}
                aria-label={`${p.number} ${p.name}`}
                aria-current={(p.id === savedPlayer && pointType === savedType) || undefined}
                onClick={() => onSave({ pointType, errorType, playerId: p.id })}
              >
                <b>{p.number}</b>
                <span>{p.name}</span>
              </button>
            ))}
          </div>
          <button
            type="button"
            className="dialog-btn dialog-btn-cancel"
            data-testid="analyst-unassigned"
            onClick={() => onSave({ pointType, errorType, playerId: null })}
          >
            {t('analyst.noPlayer')}
          </button>
        </>
      )}
      {concerned?.players.length === 0 && (
        <button
          type="button"
          className="dialog-btn dialog-btn-cancel"
          onClick={() => onSave({ pointType, errorType })}
        >
          {t(erred ? 'analyst.noCause' : 'analyst.noPlayer')}
        </button>
      )}
    </div>
  );
}
