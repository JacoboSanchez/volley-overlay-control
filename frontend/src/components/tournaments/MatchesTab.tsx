import { useEffect, useRef, useState, type RefObject } from 'react';
import type { OverlayPayload } from '../../api/overlays';
import type { MatchSummary } from '../../api/reports';
import { removeTournamentMatches, setTournamentMatchPhase } from '../../api/tournaments';
import type { TournamentPhase } from '../../api/tournaments';
import { useSelection, type Selection } from '../../hooks/useSelection';
import { useI18n } from '../../i18n';
import { useConfirm } from '../ConfirmProvider';
import BulkActionBar from '../teams/BulkActionBar';
import { useToast } from '../Toast';
import MatchTable from './MatchTable';
import PhaseSelect, { knownPhaseId } from './PhaseSelect';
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
  overlays,
  onAdd,
}: TournamentTabProps & {
  overlays: readonly OverlayPayload[];
  /** Open the match picker — the one way into adding matches. */
  onAdd: () => void;
}) {
  const { t } = useI18n();
  const { toast } = useToast();
  const confirm = useConfirm();
  const sel = useSelection<string>();
  // The phase the selection is moved to (``null`` = out of every phase).
  const [target, setTarget] = useState<number | null>(null);
  // "Add matches" — in the toolbar, or in the empty state once the last
  // match is gone. Focus lands there after a move / removal, whose rows and
  // selection bar unmount; an effect, so that it runs after the re-render.
  const addButton = useRef<HTMLButtonElement>(null);
  const focusAdd = useRef(false);
  useEffect(() => {
    if (busy || !focusAdd.current) return;
    focusAdd.current = false;
    addButton.current?.focus();
  });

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
  const phaseId = knownPhaseId(phases, target);

  if (detail.matches.length === 0) {
    return <EmptyTournament detail={detail} onAdd={onAdd} addButton={addButton} />;
  }

  function onMove() {
    if (selected.length === 0) return;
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
      focusAdd.current = true;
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
      focusAdd.current = true;
    });
  }

  return (
    <div>
      <div className="acc-trn-toolbar">
        <button ref={addButton} type="button" className="acc-btn" onClick={onAdd}>
          {t('acc.tournaments.addMatches')}
        </button>
        {hasPhases && <span className="acc-muted">{t('acc.tournaments.sectionsNote')}</span>}
      </div>
      {sections.map((section) => (
        <MatchSection
          key={section.phase?.id ?? 'none'}
          section={section}
          titled={hasPhases}
          overlays={overlays}
          sel={sel}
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
              <PhaseSelect
                className="acc-input acc-filter-select"
                phases={phases}
                value={phaseId}
                onChange={setTarget}
                testId="tournament-move-target"
              />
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
  overlays,
  sel,
}: {
  section: Section;
  overlays: readonly OverlayPayload[];
  /** False for a tournament without phases: one untitled list. */
  titled: boolean;
  sel: Selection<string>;
}) {
  const { t } = useI18n();
  const { phase, matches } = section;
  const name = phase ? phase.name : t('acc.tournaments.noPhaseYet');
  const selectAllLabel = (all: boolean) =>
    titled
      ? t(all ? 'acc.tournaments.deselectSection' : 'acc.tournaments.selectSection', { name })
      : t(all ? 'acc.common.deselectAll' : 'acc.common.selectAll');

  return (
    <section className="acc-trn-section">
      {titled && (
        <div className="acc-trn-section-head">
          <h3>{name}</h3>
          <span className="acc-muted">
            {t('acc.tournaments.matchCount', { n: matches.length })}
          </span>
          {!phase && <span className="acc-pill is-warn">{t('acc.tournaments.needsPhase')}</span>}
          {phase?.decides_winner && (
            <span className="acc-pill is-on">{t('acc.tournaments.phaseDecides')}</span>
          )}
          {phase?.is_group && (
            <span className="acc-pill is-info">{t('acc.tournaments.standings')}</span>
          )}
        </div>
      )}
      {titled && !phase && <p className="acc-muted">{t('acc.tournaments.noPhaseHint')}</p>}
      {matches.length === 0 ? (
        <p className="acc-trn-empty">{t('acc.tournaments.emptyMatches')}</p>
      ) : (
        <MatchTable
          matches={matches}
          overlays={overlays}
          sel={sel}
          selectAllLabel={selectAllLabel}
          ariaLabel={titled ? name : undefined}
          reportLinks
        />
      )}
    </section>
  );
}

/** A tournament with no matches yet: the one obvious next step, and the
 *  three things there are to do. */
function EmptyTournament({
  detail,
  onAdd,
  addButton,
}: {
  detail: TournamentTabProps['detail'];
  onAdd: () => void;
  addButton: RefObject<HTMLButtonElement | null>;
}) {
  const { t } = useI18n();
  const auto = detail.auto_add_oids;
  const autoPhase = detail.phases.find((p) => p.auto_add_target);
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
        <button ref={addButton} type="button" className="acc-btn" onClick={onAdd}>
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
