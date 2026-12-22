import { useCallback, useState } from 'react';
import type { BoardRosterOption } from '../../api/board';
import { asString } from '../../utils/coerce';
import type { ConfigModel } from '../TeamCard';

type Team = 1 | 2;
export type LinkedRosters = Record<Team, BoardRosterOption | null>;

export interface RosterChoice {
  /** Rosters that fit the team staged on that side. */
  options: Record<Team, BoardRosterOption[]>;
  /** The staged roster of each side. */
  chosen: Record<Team, number | null>;
  /** Whether the operator changed the side's team or its roster. Only those
   *  are saved: another device may have changed the other side meanwhile. */
  touched: Record<Team, boolean>;
  choose: (team: Team, rosterId: number | null) => void;
  isDirty: boolean;
}

/** The team name a model shows (see ``Customization.get_team_name``). */
export function teamName(model: ConfigModel | null | undefined, team: Team): string {
  const key = `Team ${team} Text Name`;
  return asString(model && key in model ? model[key] : model?.[`Team ${team} Name`], '');
}

/**
 * The roster staged for each team. Derived from the staged team rather than
 * kept beside it: a roster belongs to a team, so a side whose team changes
 * starts over — with the new team's roster when it has exactly one.
 */
export function useRosterChoice(
  model: ConfigModel,
  saved: ConfigModel | null | undefined,
  available: BoardRosterOption[],
  linked: LinkedRosters,
): RosterChoice {
  // What the operator picked, and for which team name.
  const [picked, setPicked] = useState<
    Partial<Record<Team, { name: string; rosterId: number | null }>>
  >({});

  const side = (team: Team) => {
    const name = teamName(model, team);
    const current = linked[team];
    const unchanged = name === teamName(saved, team);
    const options = available.filter((r) => name !== '' && r.team_name === name);
    // The roster in use stays listed even if its team was renamed since.
    if (unchanged && current && !options.some((r) => r.id === current.id)) options.push(current);
    const pick = picked[team];
    let chosen: number | null;
    if (pick && pick.name === name) chosen = pick.rosterId;
    else if (unchanged) chosen = current?.id ?? null;
    else chosen = options.length === 1 ? options[0]!.id : null;
    return { options, chosen, touched: !unchanged || chosen !== (current?.id ?? null) };
  };
  const one = side(1);
  const two = side(2);

  const name1 = teamName(model, 1);
  const name2 = teamName(model, 2);
  const choose = useCallback(
    (team: Team, rosterId: number | null) =>
      setPicked((p) => ({ ...p, [team]: { name: team === 1 ? name1 : name2, rosterId } })),
    [name1, name2],
  );

  return {
    options: { 1: one.options, 2: two.options },
    chosen: { 1: one.chosen, 2: two.chosen },
    touched: { 1: one.touched, 2: two.touched },
    choose,
    isDirty: one.chosen !== (linked[1]?.id ?? null) || two.chosen !== (linked[2]?.id ?? null),
  };
}
