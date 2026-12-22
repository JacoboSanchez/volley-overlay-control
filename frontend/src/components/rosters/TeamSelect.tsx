import { useState } from 'react';
import type { TeamOut } from '../../api/teams';
import { useI18n } from '../../i18n';
import { FILTER_THRESHOLD, filterTeams, withPinnedEdit } from '../teams/teamUtils';

/** Team dropdown split into the user's own teams and the global ones, with a
 *  search box when the list is long. */
export default function TeamSelect({
  teams,
  value,
  onChange,
}: {
  teams: TeamOut[];
  value: number | null;
  onChange: (teamId: number) => void;
}) {
  const { t } = useI18n();
  const [query, setQuery] = useState('');
  // The chosen team stays listed whatever the search says.
  const shown = withPinnedEdit(filterTeams(teams, query), teams, value);
  const groups = [
    { label: t('acc.rosters.yourTeams'), teams: shown.filter((x) => !x.is_global) },
    { label: t('acc.rosters.globalTeams'), teams: shown.filter((x) => x.is_global) },
  ];
  return (
    <div className="acc-roster-team">
      {teams.length > FILTER_THRESHOLD && (
        <input
          className="acc-input"
          type="search"
          value={query}
          placeholder={t('acc.rosters.searchTeam')}
          aria-label={t('acc.rosters.searchTeam')}
          onChange={(e) => setQuery(e.target.value)}
          // Searching must not submit the form around it.
          onKeyDown={(e) => e.key === 'Enter' && e.preventDefault()}
        />
      )}
      <select
        className="acc-input"
        aria-label={t('acc.rosters.team')}
        value={value ?? ''}
        onChange={(e) => onChange(Number(e.target.value))}
      >
        <option value="" disabled>
          {t('acc.rosters.pickTeam')}
        </option>
        {groups
          .filter((g) => g.teams.length > 0)
          .map((g) => (
            <optgroup key={g.label} label={g.label}>
              {g.teams.map((team) => (
                <option key={team.id} value={team.id}>
                  {team.name}
                </option>
              ))}
            </optgroup>
          ))}
      </select>
    </div>
  );
}
