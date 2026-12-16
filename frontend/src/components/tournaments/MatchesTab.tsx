import { useRef, useState } from 'react';
import type { MatchSummary } from '../../api/reports';
import { removeTournamentMatches, setTournamentMatchPhase } from '../../api/tournaments';
import type { TournamentPhase } from '../../api/tournaments';
import { useSelection } from '../../hooks/useSelection';
import { useI18n } from '../../i18n';
import { useConfirm } from '../ConfirmProvider';
import MatchTeams from '../MatchTeams';
import BulkActionBar from '../teams/BulkActionBar';
import { useToast } from '../Toast';
import type { TournamentTabProps } from './shared';

interface Section {
  /** ``null`` = the matches that are not filed under any phase. */
  phase: TournamentPhase | null;
  matches: MatchSummary[];
}

/** The tournament's matches, grouped the way the shared page shows them:
 *  one section per phase, latest phase first. Matches are moved between
 *  phases, or taken out, through the selection bar. */
export default function MatchesTab({
  detail,
  busy,
  run,
  reload,
  onAdd,
}: TournamentTabProps & {
  /** Open the match picker, preselecting *phaseId* under "File under". */
  onAdd: (phaseId: number | null) => void;
}) {
  const { t } = useI18n();
  const { toast } = useToast();
  const confirm = useConfirm();
  const sel = useSelection<string>();
  // '' = no phase, otherwise a phase id.
  const [target, setTarget] = useState('');
  const addButton = useRef<HTMLButtonElement>(null);

  const phases = detail.phases;
  const hasPhases = phases.length > 0;
  const known = new Set(phases.map((p) => p.id));
  const unfiled = detail.matches.filter((m) => m.phase_id == null || !known.has(m.phase_id));
  const sections: Section[] = hasPhases
    ? [
        ...(unfiled.length ? [{ phase: null, matches: unfiled }] : []),
        // The shared page lists the latest phase first.
        ...[...phases].reverse().map((phase) => ({
          phase,
          matches: detail.matches.filter((m) => m.phase_id === phase.id),
        })),
      ]
    : [{ phase: null, matches: detail.matches }];
  // A selected match can have left the tournament since (removed elsewhere).
  const selected = sel.selectedAmong(detail.matches.map((m) => m.match_id));
  // The chosen phase can have been deleted in the Phases tab meanwhile.
  const activeTarget = phases.some((p) => String(p.id) === target) ? target : '';

  if (detail.matches.length === 0) {
    return <EmptyTournament detail={detail} onAdd={() => onAdd(null)} />;
  }

  function onMove() {
    if (selected.length === 0) return;
    const phaseId = activeTarget ? Number(activeTarget) : null;
    void run(async () => {
      try {
        await setTournamentMatchPhase(detail.id, selected, phaseId);
        toast(
          phaseId === null
            ? t('acc.tournaments.toastUnfiled', { n: selected.length })
            : t('acc.tournaments.toastMoved', {
                n: selected.length,
                phase: phases.find((p) => p.id === phaseId)?.name ?? '',
              }),
        );
        sel.clear();
      } finally {
        // Sent in chunks: a failure can still have moved some of them.
        await reload();
      }
      addButton.current?.focus();
    });
  }

  async function onRemove() {
    if (busy || selected.length === 0) return;
    const ok = await confirm({
      title: t('acc.tournaments.confirmRemoveTitle', { n: selected.length }),
      message: t('acc.tournaments.confirmRemoveMsg'),
      confirmLabel: t('acc.tournaments.removeFromTournament'),
      danger: true,
    });
    if (!ok) return;
    void run(async () => {
      try {
        const removed = await removeTournamentMatches(detail.id, selected);
        toast(t('acc.tournaments.toastRemoved', { n: removed }));
        sel.clear();
      } finally {
        await reload();
      }
      // The rows and the bar are gone: keep focus inside the tab.
      addButton.current?.focus();
    });
  }

  return (
    <div>
      <div className="acc-trn-toolbar">
        <button ref={addButton} type="button" className="acc-btn" onClick={() => onAdd(null)}>
          {t('acc.tournaments.addMatches')}
        </button>
        {hasPhases && <span className="acc-muted">{t('acc.tournaments.sectionsNote')}</span>}
      </div>
      {sections.map((section) => (
        <MatchSection
          key={section.phase?.id ?? 'none'}
          section={section}
          titled={hasPhases}
          has={sel.has}
          allSelected={sel.allSelected}
          someSelected={sel.someSelected}
          onToggle={sel.toggle}
          onToggleAll={sel.toggleAll}
          onAdd={onAdd}
        />
      ))}
      <BulkActionBar
        count={selected.length}
        onClear={sel.clear}
        label={t('acc.tournaments.bulkBarLabel')}
      >
        {hasPhases && (
          <>
            <label className="acc-filter-inline">
              <span>{t('acc.tournaments.moveTo')}</span>
              <select
                className="acc-input acc-filter-select"
                value={activeTarget}
                onChange={(e) => setTarget(e.target.value)}
                data-testid="tournament-move-target"
              >
                <option value="">{t('acc.tournaments.phaseNone')}</option>
                {phases.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name}
                  </option>
                ))}
              </select>
            </label>
            <button type="button" className="acc-btn" aria-disabled={busy} onClick={onMove}>
              {t('acc.tournaments.move')}
            </button>
          </>
        )}
        <button
          type="button"
          className="acc-btn danger ghost"
          aria-disabled={busy}
          onClick={() => void onRemove()}
        >
          {t('acc.tournaments.removeFromTournament')}
        </button>
      </BulkActionBar>
    </div>
  );
}

function MatchSection({
  section,
  titled,
  has,
  allSelected,
  someSelected,
  onToggle,
  onToggleAll,
  onAdd,
}: {
  section: Section;
  /** False for a tournament without phases: one untitled list. */
  titled: boolean;
  has: (id: string) => boolean;
  allSelected: (ids: readonly string[]) => boolean;
  someSelected: (ids: readonly string[]) => boolean;
  onToggle: (id: string) => void;
  onToggleAll: (ids: readonly string[]) => void;
  onAdd: (phaseId: number | null) => void;
}) {
  const { t } = useI18n();
  const { phase, matches } = section;
  const name = phase ? phase.name : t('acc.tournaments.noPhaseYet');
  const ids = matches.map((m) => m.match_id);
  const all = allSelected(ids);
  const selectAllLabel = titled
    ? t(all ? 'acc.tournaments.deselectSection' : 'acc.tournaments.selectSection', { name })
    : t(all ? 'acc.common.deselectAll' : 'acc.common.selectAll');

  return (
    <section className="acc-trn-section">
      {titled && (
        <div className="acc-trn-section-head">
          <h3>{name}</h3>
          <span className="acc-muted">
            {matches.length
              ? t('acc.tournaments.matchCount', { n: matches.length })
              : t('acc.tournaments.emptyMatches')}
          </span>
          {!phase && <span className="acc-pill is-warn">{t('acc.tournaments.needsPhase')}</span>}
          {phase?.decides_winner && (
            <span className="acc-pill is-on">{t('acc.tournaments.phaseDecides')}</span>
          )}
          {phase?.is_group && (
            <span className="acc-pill is-info">{t('acc.tournaments.standings')}</span>
          )}
          {phase && (
            <button
              type="button"
              className="acc-btn ghost acc-trn-section-add"
              aria-label={t('acc.tournaments.addMatchesTo', { name })}
              onClick={() => onAdd(phase.id)}
            >
              {t('acc.tournaments.addMatches')}
            </button>
          )}
        </div>
      )}
      {titled && !phase && <p className="acc-muted">{t('acc.tournaments.noPhaseHint')}</p>}
      {matches.length === 0 ? (
        <p className="acc-trn-empty">{t('acc.tournaments.emptyMatches')}</p>
      ) : (
        <table className="acc-table acc-trn-matches" aria-label={titled ? name : undefined}>
          <thead>
            <tr>
              <th scope="col" style={{ width: 32 }}>
                <input
                  type="checkbox"
                  aria-label={selectAllLabel}
                  title={selectAllLabel}
                  checked={all}
                  ref={(el) => {
                    if (el) el.indeterminate = someSelected(ids) && !all;
                  }}
                  onChange={() => onToggleAll(ids)}
                />
              </th>
              <th scope="col">{t('acc.reports.colEnded')}</th>
              <th scope="col">{t('acc.reports.scoreboard')}</th>
              <th scope="col">{t('acc.reports.colMatch')}</th>
              <th scope="col">{t('acc.reports.colDuration')}</th>
              <th scope="col"></th>
            </tr>
          </thead>
          <tbody>
            {matches.map((m) => (
              <tr key={m.match_id}>
                <td>
                  <input
                    type="checkbox"
                    aria-label={t('acc.reports.selectMatch')}
                    checked={has(m.match_id)}
                    onChange={() => onToggle(m.match_id)}
                  />
                </td>
                <td data-label={t('acc.reports.colEnded')}>
                  {m.ended_at ? new Date(m.ended_at * 1000).toLocaleString() : '—'}
                </td>
                <td data-label={t('acc.reports.scoreboard')}>
                  <span className="acc-pill">{m.oid}</span>
                </td>
                <td data-label={t('acc.reports.colMatch')}>
                  <MatchTeams m={m} />
                </td>
                <td data-label={t('acc.reports.colDuration')}>
                  {m.duration_s
                    ? t('acc.reports.minutes', { n: Math.round(m.duration_s / 60) })
                    : '—'}
                </td>
                <td>
                  <div className="acc-row" style={{ justifyContent: 'flex-end' }}>
                    <a
                      className="acc-btn ghost"
                      href={`/match/${m.match_id}/report`}
                      target="_blank"
                      rel="noreferrer"
                    >
                      {t('acc.reports.openReport')}
                    </a>
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
  );
}

/** A tournament with no matches yet: the one obvious next step, and the
 *  three things there are to do. */
function EmptyTournament({
  detail,
  onAdd,
}: {
  detail: TournamentTabProps['detail'];
  onAdd: () => void;
}) {
  const { t } = useI18n();
  const auto = detail.auto_add_oids;
  const autoPhase = detail.phases.find((p) => p.id === detail.auto_add_phase_id);
  const steps = [
    { title: t('acc.tournaments.addMatches'), text: t('acc.tournaments.step1Text') },
    {
      title: t('acc.tournaments.step2Title'),
      text: detail.phases.length
        ? t('acc.tournaments.step2With', { phases: detail.phases.map((p) => p.name).join(', ') })
        : t('acc.tournaments.step2Without'),
    },
    { title: t('acc.tournaments.step3Title'), text: t('acc.tournaments.step3Text') },
  ];
  return (
    <section className="acc-overlay-panel acc-trn-start">
      <div className="acc-trn-start-main">
        <h3>{t('acc.tournaments.startTitle')}</h3>
        <p className="acc-muted">
          {t('acc.tournaments.startHint')}
          {auto.length > 0 &&
            ` ${
              autoPhase
                ? t('acc.tournaments.startAutoFiled', {
                    oids: auto.join(', '),
                    phase: autoPhase.name,
                  })
                : t('acc.tournaments.startAuto', { oids: auto.join(', ') })
            }`}
        </p>
        <button type="button" className="acc-btn" onClick={onAdd}>
          {t('acc.tournaments.addMatches')}
        </button>
      </div>
      <ol className="acc-trn-steps">
        {steps.map((step, i) => (
          <li key={step.title}>
            <span className="acc-trn-step-n" aria-hidden="true">
              {i + 1}
            </span>
            <span>
              <strong>{step.title}</strong>
              <span className="acc-muted">{step.text}</span>
            </span>
          </li>
        ))}
      </ol>
    </section>
  );
}
