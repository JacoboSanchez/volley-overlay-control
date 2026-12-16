import type { TournamentPhase } from '../../api/tournaments';
import { useI18n } from '../../i18n';

/** A phase id that is still one of *phases*, else ``null``. A remembered
 *  choice can outlive its phase (deleted meanwhile) or belong to another
 *  tournament. */
export function knownPhaseId(phases: readonly TournamentPhase[], id: number | null): number | null {
  return id !== null && phases.some((p) => p.id === id) ? id : null;
}

/** Choose one of a tournament's phases, or "No phase" (``null``). */
export default function PhaseSelect({
  phases,
  value,
  onChange,
  className = 'acc-input',
  busy,
  testId,
}: {
  phases: readonly TournamentPhase[];
  value: number | null;
  onChange: (phaseId: number | null) => void;
  className?: string;
  /** A save is in flight: dimmed, but still focusable. */
  busy?: boolean | undefined;
  testId?: string;
}) {
  const { t } = useI18n();
  return (
    <select
      className={className}
      value={knownPhaseId(phases, value) ?? ''}
      aria-disabled={busy}
      onChange={(e) => onChange(e.target.value ? Number(e.target.value) : null)}
      data-testid={testId}
    >
      <option value="">{t('acc.tournaments.phaseNone')}</option>
      {phases.map((p) => (
        <option key={p.id} value={p.id}>
          {p.name}
        </option>
      ))}
    </select>
  );
}
