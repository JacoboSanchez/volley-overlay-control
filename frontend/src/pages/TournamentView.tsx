import { useCallback, useEffect, useRef, useState } from 'react';
import type { OverlayPayload } from '../api/overlays';
import { getTournament } from '../api/tournaments';
import type { TournamentDetail } from '../api/tournaments';
import TabList from '../components/TabList';
import { useToast } from '../components/Toast';
import AddMatchesDialog from '../components/tournaments/AddMatchesDialog';
import MatchesTab from '../components/tournaments/MatchesTab';
import PhasesTab from '../components/tournaments/PhasesTab';
import SettingsTab from '../components/tournaments/SettingsTab';
import type { RunAction } from '../components/tournaments/shared';
import { useI18n } from '../i18n';
import { writeToClipboard } from '../utils/clipboard';

type ViewTab = 'matches' | 'phases' | 'settings';

/** "12 – 13 Dec 2026" for the span the matches were played over (one date
 *  when they all fall on the same day). */
function dateRange(times: number[]): string {
  const fmt = new Intl.DateTimeFormat(undefined, {
    day: 'numeric',
    month: 'short',
    year: 'numeric',
  });
  const first = new Date(Math.min(...times) * 1000);
  const last = new Date(Math.max(...times) * 1000);
  try {
    return fmt.formatRange(first, last);
  } catch {
    return fmt.format(last);
  }
}

/** One tournament, opened from the Reports page: its matches by phase, the
 *  phases and winner, and sharing / settings — each on its own tab. Replaces
 *  the Reports page's own title and tabs while it is open. */
export default function TournamentView({
  id,
  overlays,
  onExit,
}: {
  id: number;
  overlays: OverlayPayload[];
  /** Leave the tournament for the Reports page's given tab. */
  onExit: (tab: 'reports' | 'tournaments') => void;
}) {
  const { t } = useI18n();
  const { toast } = useToast();
  const [detail, setDetail] = useState<TournamentDetail | null>(null);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [tab, setTab] = useState<ViewTab>('matches');
  // ``undefined`` = closed; otherwise the phase to preselect (``null`` = none).
  const [picker, setPicker] = useState<number | null | undefined>(undefined);
  // Only the newest load may write state (a slow earlier response must not
  // undo a fresher one after a mutation).
  const seq = useRef(0);
  const heading = useRef<HTMLHeadingElement>(null);

  const load = useCallback(async () => {
    const mine = ++seq.current;
    setError('');
    try {
      const res = await getTournament(id);
      if (mine === seq.current) setDetail(res);
    } catch {
      if (mine === seq.current) setError(t('acc.tournaments.errorLoad'));
    }
  }, [id, t]);

  useEffect(() => {
    void load();
  }, [load]);

  // The list's "Open" button unmounted with the list: land on the title.
  const loaded = detail !== null;
  useEffect(() => {
    if (loaded) heading.current?.focus();
  }, [loaded]);

  /** Run one mutation with the shared in-flight guard and error toast.
   *
   *  While one is in flight the controls are ``aria-disabled`` rather than
   *  ``disabled``: disabling the focused control would drop keyboard focus
   *  to the top of the page. This guard is what actually blocks a second
   *  action. */
  const run: RunAction = async (action) => {
    if (busy) return false;
    setBusy(true);
    try {
      await action();
      return true;
    } catch {
      toast(t('acc.tournaments.errorSave'), 'error');
      return false;
    } finally {
      setBusy(false);
    }
  };

  const crumbs = (
    <nav className="acc-trn-crumbs" aria-label={t('acc.tournaments.breadcrumb')}>
      <button type="button" onClick={() => onExit('reports')}>
        {t('acc.nav.reports')}
      </button>
      <span aria-hidden="true">›</span>
      <button type="button" onClick={() => onExit('tournaments')}>
        {t('acc.tournaments.tabTournaments')}
      </button>
      {detail && (
        <>
          <span aria-hidden="true">›</span>
          <span aria-current="page">{detail.name}</span>
        </>
      )}
    </nav>
  );
  const retry = (
    <div className="acc-error">
      {error}{' '}
      <button type="button" className="acc-btn ghost" onClick={() => void load()}>
        {t('acc.tournaments.retry')}
      </button>
    </div>
  );

  if (!detail) {
    return (
      <div className="acc-tview">
        {crumbs}
        {error ? retry : <p className="acc-muted">{t('acc.common.loading')}</p>}
      </div>
    );
  }

  const times = detail.matches.map((m) => m.ended_at).filter((x): x is number => x != null);
  const meta = [
    detail.matches.length
      ? t('acc.tournaments.matchCount', { n: detail.matches.length })
      : t('acc.tournaments.startTitle'),
    ...(detail.matches.length
      ? [
          t('acc.tournaments.metaScoreboards', {
            n: new Set(detail.matches.map((m) => m.oid)).size,
          }),
        ]
      : []),
    ...(times.length ? [dateRange(times)] : []),
    ...(detail.auto_add_oids.length
      ? [t('acc.tournaments.metaAuto', { oids: detail.auto_add_oids.join(', ') })]
      : []),
  ].join(' · ');

  const tabs = [
    {
      key: 'matches' as const,
      label: t('acc.tournaments.tabMatchesN', { n: detail.matches.length }),
    },
    {
      key: 'phases' as const,
      label: t('acc.tournaments.tabPhasesN', { n: detail.phases.length }),
    },
    { key: 'settings' as const, label: t('acc.tournaments.tabSettings') },
  ];
  const tabProps = { detail, busy, run, reload: load };

  const shareUrl = detail.share_url;
  async function copyLink() {
    await writeToClipboard(shareUrl);
    toast(t('acc.tournaments.toastLinkCopied'));
  }

  return (
    <div className="acc-tview">
      {crumbs}
      {error && retry}
      <div className="acc-trn-head">
        <div className="acc-trn-head-title">
          <h2 ref={heading} tabIndex={-1}>
            {detail.name}
          </h2>
          <p className="acc-muted">{meta}</p>
        </div>
        <button type="button" className="acc-btn" onClick={() => void copyLink()}>
          {t('acc.tournaments.copyLink')}
        </button>
        <a className="acc-btn ghost" href={shareUrl} target="_blank" rel="noreferrer">
          {t('acc.tournaments.openShared')}
        </a>
      </div>

      <TabList
        tabs={tabs}
        value={tab}
        onChange={setTab}
        idPrefix="tournament-tab"
        panelId="tournament-tabpanel"
        ariaLabel={detail.name}
      />
      <div role="tabpanel" id="tournament-tabpanel" aria-labelledby={`tournament-tab-${tab}`}>
        {tab === 'matches' ? (
          <MatchesTab {...tabProps} onAdd={(phaseId) => setPicker(phaseId)} />
        ) : tab === 'phases' ? (
          <PhasesTab {...tabProps} />
        ) : (
          <SettingsTab {...tabProps} overlays={overlays} onDeleted={() => onExit('tournaments')} />
        )}
      </div>

      <AddMatchesDialog
        open={picker !== undefined}
        tournament={detail}
        overlays={overlays}
        initialPhaseId={picker ?? null}
        onClose={() => {
          setPicker(undefined);
          void load();
        }}
        onAdded={(added) => {
          setPicker(undefined);
          toast(t('acc.tournaments.toastAdded', { n: added, name: detail.name }));
          void load();
        }}
      />
    </div>
  );
}
