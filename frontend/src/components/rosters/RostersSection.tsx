import { type FormEvent, useCallback, useEffect, useRef, useState } from 'react';
import { Link } from 'react-router';
import * as api from '../../api/rosters';
import type { TeamOut } from '../../api/teams';
import { apiErrorMessage } from '../../hooks/useAsyncAction';
import { useToastAction } from '../../hooks/useToastAction';
import { useI18n } from '../../i18n';
import { useConfirm } from '../ConfirmProvider';
import EmptyState from '../EmptyState';
import RetryError from '../RetryError';
import { useToast } from '../Toast';
import { SwatchBox } from '../teams/TeamSwatch';
import RosterEditor from './RosterEditor';
import TeamSelect from './TeamSelect';
import { CATEGORY_MAX, categoryTaken, rosterLabel } from './rosterUtils';

/** The user's optional player rosters, for their own teams and global ones.
 *  `teams` is every team they can see; a new array (the page reloaded) also
 *  reloads the rosters, whose team may have been renamed or deleted. */
export default function RostersSection({ teams }: { teams: TeamOut[] }) {
  const { t } = useI18n();
  const { toast } = useToast();
  const confirm = useConfirm();
  const [rosters, setRosters] = useState<api.Roster[] | null>(null);
  const [failed, setFailed] = useState(false);
  const [creating, setCreating] = useState(false);
  const [editing, setEditing] = useState<number | null>(null);

  const [saving, setSaving] = useState(false);
  // Bumped by each load and save, so a slow load never undoes what came later.
  const loadSeq = useRef(0);

  const load = useCallback(async () => {
    const seq = ++loadSeq.current;
    try {
      const rows = await api.getMyRosters();
      if (seq === loadSeq.current) setRosters(rows);
      setFailed(false);
    } catch {
      if (seq === loadSeq.current) setFailed(true);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load, teams]);

  async function del(roster: api.Roster) {
    const ok = await confirm({
      title: t('acc.rosters.confirmDeleteTitle'),
      message: t('acc.rosters.confirmDeleteMsg', { name: rosterLabel(roster) }),
      confirmLabel: t('acc.common.delete'),
      danger: true,
    });
    if (!ok) return;
    try {
      await api.deleteRoster(roster.id);
      setEditing(null);
      toast(t('acc.rosters.toastDeleted'));
      await load();
    } catch (err) {
      toast(apiErrorMessage(err, t('acc.rosters.errorGeneric')), 'error');
    }
  }

  return (
    <div className="acc-section" data-testid="rosters-section">
      <h3>{t('acc.rosters.title')}</h3>
      <p className="acc-muted">{t('acc.rosters.desc')}</p>
      {failed && <RetryError message={t('acc.rosters.errorLoad')} onRetry={() => void load()} />}
      {rosters !== null &&
        (creating ? (
          <NewRosterForm
            teams={teams}
            rosters={rosters}
            onCancel={() => setCreating(false)}
            onCreated={(roster) => {
              setCreating(false);
              setRosters([...rosters, roster]);
              setEditing(roster.id);
              void load();
            }}
          />
        ) : (
          <button className="acc-btn" onClick={() => setCreating(true)}>
            {t('acc.rosters.new')}
          </button>
        ))}
      {rosters?.length === 0 && !creating && <EmptyState>{t('acc.rosters.none')}</EmptyState>}
      {rosters !== null && rosters.length > 0 && (
        <div className="acc-tlist" style={{ marginTop: 14 }}>
          {rosters.map((roster) => {
            const team = teams.find((x) => x.id === roster.team_id);
            const open = editing === roster.id;
            return (
              <div key={roster.id} className="acc-tcard" data-testid={`roster-${roster.id}`}>
                <div className="acc-tcard__main">
                  <SwatchBox
                    color={team?.color ?? null}
                    textColor={team?.text_color ?? null}
                    icon={team?.icon ?? null}
                    name={roster.team_name}
                  />
                  <span className="acc-tcard__name">{rosterLabel(roster)}</span>
                  {roster.team_id === null && (
                    <span className="acc-pill is-warn">{t('acc.rosters.badgeDeleted')}</span>
                  )}
                  {!roster.enabled && <span className="acc-pill">{t('acc.rosters.badgeOff')}</span>}
                  <span className="acc-muted acc-gcard__count">
                    {t('acc.rosters.playerCount', { n: roster.players.length })}
                  </span>
                  <Link
                    className="acc-btn ghost"
                    to={`/teams/rosters/${roster.id}`}
                    aria-label={`${t('acc.rstats.title')}: ${rosterLabel(roster)}`}
                  >
                    {t('acc.rstats.title')}
                  </Link>
                  <button
                    className={`acc-btn ghost acc-tcard__edit${open ? ' is-active' : ''}`}
                    aria-expanded={open}
                    disabled={saving}
                    onClick={() => setEditing(open ? null : roster.id)}
                  >
                    {open ? t('acc.common.close') : t('acc.common.edit')}
                  </button>
                </div>
                {open && (
                  <div className="acc-tcard__editor">
                    <RosterEditor
                      roster={roster}
                      rosters={rosters}
                      teams={teams}
                      onBusy={setSaving}
                      onSaved={(saved) => {
                        loadSeq.current += 1;
                        setRosters((rows) =>
                          (rows ?? []).map((r) => (r.id === saved.id ? saved : r)),
                        );
                      }}
                      onDelete={() => void del(roster)}
                    />
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}

function NewRosterForm({
  teams,
  rosters,
  onCreated,
  onCancel,
}: {
  teams: TeamOut[];
  rosters: api.Roster[];
  onCreated: (roster: api.Roster) => void;
  onCancel: () => void;
}) {
  const { t } = useI18n();
  const { toast } = useToast();
  const [picked, setPicked] = useState<number | null>(null);
  const teamId = teams.some((x) => x.id === picked) ? picked : null;
  const [category, setCategory] = useState('');
  const taken = categoryTaken(rosters, teamId, category);
  const { run, pending } = useToastAction(async () => {
    if (teamId === null) return;
    onCreated(await api.createRoster(teamId, category));
    toast(t('acc.rosters.toastCreated'));
  }, t('acc.rosters.errorGeneric'));

  function submit(e: FormEvent) {
    e.preventDefault();
    if (!pending && !taken) void run();
  }

  return (
    <form className="acc-overlay-panel" onSubmit={submit}>
      <div className="acc-roster-head">
        <div className="acc-field">
          <span>{t('acc.rosters.team')}</span>
          <TeamSelect teams={teams} value={teamId} onChange={setPicked} />
        </div>
        <label className="acc-field">
          <span>{t('acc.rosters.category')}</span>
          <input
            className="acc-input"
            value={category}
            maxLength={CATEGORY_MAX}
            placeholder={t('acc.rosters.categoryPlaceholder')}
            onChange={(e) => setCategory(e.target.value)}
          />
        </label>
      </div>
      {taken && (
        <div className="acc-error" role="alert">
          {t('acc.rosters.categoryTaken')}
        </div>
      )}
      <div className="acc-btn-row">
        <button className="acc-btn" type="submit" disabled={teamId === null || taken || pending}>
          {t('acc.rosters.create')}
        </button>
        <button className="acc-btn ghost" type="button" onClick={onCancel}>
          {t('acc.common.cancel')}
        </button>
      </div>
    </form>
  );
}
