import { useCallback, useEffect, useRef, useState } from 'react';
import type { OverlayPayload } from '../api/overlays';
import { getTournament, updateTournament } from '../api/tournaments';
import type { Tournament, TournamentDetail } from '../api/tournaments';
import RetryError from '../components/RetryError';
import TabList, { TabPanel } from '../components/TabList';
import { useToast } from '../components/Toast';
import AddMatchesDialog from '../components/tournaments/AddMatchesDialog';
import MatchesTab from '../components/tournaments/MatchesTab';
import PhasesTab from '../components/tournaments/PhasesTab';
import SettingsTab from '../components/tournaments/SettingsTab';
import { useToastRunner, type ToastRunner } from '../hooks/useToastAction';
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
  // One guard for every mutation on the three tabs.
  const { run: runGuarded, pending: busy } = useToastRunner(t('acc.tournaments.errorSave'));
  const [tab, setTab] = useState<ViewTab>('matches');
  const [picker, setPicker] = useState(false);
  // Only the newest load may write state (a slow earlier response must not
  // undo a fresher one after a mutation).
  const seq = useRef(0);
  // The last re-read failed: what is on screen may be out of date.
  const stale = useRef(false);
  const heading = useRef<HTMLHeadingElement>(null);

  const load = useCallback(async () => {
    const mine = ++seq.current;
    setError('');
    try {
      const res = await getTournament(id);
      if (mine !== seq.current) return;
      stale.current = false;
      setDetail(res);
    } catch {
      if (mine !== seq.current) return;
      stale.current = true;
      setError(t('acc.tournaments.errorLoad'));
    }
  }, [id, t]);

  /** Show what a mutation answered straight away, so the view never keeps
   *  older phases or scoreboards than the server has when the re-read fails. */
  const apply = useCallback((saved: Tournament) => {
    seq.current++; // an in-flight read started before the change is outdated
    setDetail((prev) => (prev ? { ...prev, ...saved } : prev));
  }, []);

  const update = useCallback(
    async (body: Parameters<typeof updateTournament>[1]) => {
      apply(await updateTournament(id, body));
      await load();
    },
    [id, apply, load],
  );

  /** No change is made from a stale view: phases and scoreboards are saved
   *  as complete lists, so one built from old data would delete what was
   *  added since. Re-read instead, and let the user repeat the action. */
  const run = useCallback<ToastRunner['run']>(
    (fn) => {
      if (stale.current) {
        toast(t('acc.tournaments.errorStale'), 'error');
        void load();
        return Promise.resolve(false);
      }
      return runGuarded(fn);
    },
    [runGuarded, load, toast, t],
  );

  useEffect(() => {
    void load();
  }, [load]);

  // The list's "Open" button unmounted with the list: land on the title.
  const loaded = detail !== null;
  useEffect(() => {
    if (loaded) heading.current?.focus();
  }, [loaded]);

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
  const retry = <RetryError message={error} onRetry={() => void load()} />;

  if (!detail) {
    return (
      <div className="acc-tview">
        {crumbs}
        {error ? retry : <p className="acc-muted">{t('acc.common.loading')}</p>}
      </div>
    );
  }

  const times = detail.matches.map((m) => m.ended_at).filter((x): x is number => x != null);
  const count = detail.matches.length;
  const meta = [
    count ? t('acc.tournaments.matchCount', { n: count }) : t('acc.tournaments.startTitle'),
    count > 0 &&
      t('acc.tournaments.metaScoreboards', { n: new Set(detail.matches.map((m) => m.oid)).size }),
    times.length > 0 && dateRange(times),
    detail.auto_add_oids.length > 0 &&
      t('acc.tournaments.metaAuto', { oids: detail.auto_add_oids.join(', ') }),
  ]
    .filter(Boolean)
    .join(' · ');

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
  const tabProps = { detail, busy, run, reload: load, update, apply };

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
      <TabPanel idPrefix="tournament-tab" panelId="tournament-tabpanel" value={tab}>
        {tab === 'matches' ? (
          <MatchesTab {...tabProps} overlays={overlays} onAdd={() => setPicker(true)} />
        ) : tab === 'phases' ? (
          <PhasesTab {...tabProps} />
        ) : (
          <SettingsTab {...tabProps} overlays={overlays} onDeleted={() => onExit('tournaments')} />
        )}
      </TabPanel>

      <AddMatchesDialog
        open={picker}
        tournament={detail}
        overlays={overlays}
        onClose={() => {
          setPicker(false);
          void load();
        }}
        onAdded={(added) => {
          setPicker(false);
          toast(t('acc.tournaments.toastAdded', { n: added, name: detail.name }));
          void load();
        }}
      />
    </div>
  );
}
