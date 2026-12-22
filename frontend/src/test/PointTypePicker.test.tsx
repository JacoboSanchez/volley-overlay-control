import { describe, it, expect, vi } from 'vitest';
import { screen, fireEvent } from '@testing-library/react';
import PointTypePicker, { type PickerCurrent } from '../components/PointTypePicker';
import { renderWithI18n } from './helpers';

function setup(extendedErrors: boolean, onPick = vi.fn(), onClose = vi.fn()) {
  renderWithI18n(
    <PointTypePicker
      team={1}
      teamName="Home"
      color="#0000ff"
      textColor="#ffffff"
      extendedErrors={extendedErrors}
      onPick={onPick}
      onClose={onClose}
    />,
  );
  return { onPick, onClose };
}

describe('PointTypePicker', () => {
  it('scores a tagged point on a type choice', () => {
    const { onPick } = setup(false);
    fireEvent.click(screen.getByTestId('point-picker-ace'));
    expect(onPick).toHaveBeenCalledWith('ace');
  });

  it('"Quick point" scores untyped', () => {
    const { onPick } = setup(false);
    fireEvent.click(screen.getByTestId('point-picker-quick'));
    // No point type → untyped point (no args).
    expect(onPick).toHaveBeenCalledWith();
  });

  it('sends opp_error directly when extended errors are off', () => {
    const { onPick } = setup(false);
    fireEvent.click(screen.getByTestId('point-picker-opp_error'));
    expect(onPick).toHaveBeenCalledWith('opp_error');
    // No second step shown.
    expect(screen.queryByTestId('point-picker-error-serve_error')).toBeNull();
  });

  it('opens the error-cause step when extended errors are on', () => {
    const { onPick } = setup(true);
    fireEvent.click(screen.getByTestId('point-picker-opp_error'));
    // The main step did not score yet — it revealed the cause picker.
    expect(onPick).not.toHaveBeenCalled();
    fireEvent.click(screen.getByTestId('point-picker-error-serve_error'));
    expect(onPick).toHaveBeenCalledWith('opp_error', 'serve_error');
  });

  it.each(['set_error', 'defense_error'])('offers %s as a cause', (cause) => {
    const { onPick } = setup(true);
    fireEvent.click(screen.getByTestId('point-picker-opp_error'));
    expect(screen.getByText(/record an ace instead/)).toBeInTheDocument();
    fireEvent.click(screen.getByTestId(`point-picker-error-${cause}`));
    expect(onPick).toHaveBeenCalledWith('opp_error', cause);
  });

  it('"Other" covers the no-specific-cause case', () => {
    const { onPick } = setup(true);
    fireEvent.click(screen.getByTestId('point-picker-opp_error'));
    // The generic-error button was removed; "Other" is the catch-all.
    expect(screen.queryByTestId('point-picker-error-generic')).toBeNull();
    fireEvent.click(screen.getByTestId('point-picker-error-other'));
    expect(onPick).toHaveBeenCalledWith('opp_error', 'other');
  });
});

describe('PointTypePicker with player rosters', () => {
  const squad = [
    { id: 11, number: 7, name: 'Marta Ruiz' },
    { id: 12, number: 4, name: 'Ana Gil' },
    { id: 13, number: 9, name: 'Ana Sanz' },
  ];
  const rivals = [{ id: 21, number: 3, name: 'Zoe Vidal' }];

  function renderPicker({ players = squad, rival = rivals, extendedErrors = false } = {}) {
    const onPick = vi.fn();
    renderWithI18n(
      <PointTypePicker
        team={1}
        teamName="Home"
        color="#0000ff"
        textColor="#ffffff"
        players={players}
        rival={{ teamName: 'Away', color: '#ff0000', textColor: '#ffffff', players: rival }}
        extendedErrors={extendedErrors}
        onPick={onPick}
        onClose={vi.fn()}
      />,
    );
    return onPick;
  }

  it('asks which player of the scoring team won the point', () => {
    const onPick = renderPicker();
    fireEvent.click(screen.getByTestId('point-picker-kill'));
    expect(onPick).not.toHaveBeenCalled();
    expect(screen.getByRole('heading')).toHaveTextContent('Home');
    // First names, unless two players share one.
    expect(screen.getByText('Marta')).toBeInTheDocument();
    expect(screen.getByText('Ana Gil')).toBeInTheDocument();
    fireEvent.click(screen.getByTestId('point-picker-player-7'));
    expect(onPick).toHaveBeenCalledWith('kill', undefined, 11);
  });

  it('asks the rival for an opponent error, after its cause', () => {
    const onPick = renderPicker({ extendedErrors: true });
    fireEvent.click(screen.getByTestId('point-picker-opp_error'));
    fireEvent.click(screen.getByTestId('point-picker-error-net_fault'));
    expect(screen.getByRole('heading')).toHaveTextContent('Away');
    expect(screen.queryByTestId('point-picker-player-7')).toBeNull();
    fireEvent.click(screen.getByTestId('point-picker-player-3'));
    expect(onPick).toHaveBeenCalledWith('opp_error', 'net_fault', 21);
  });

  it('can leave the player unassigned, go back or stay quick', () => {
    const onPick = renderPicker();
    fireEvent.click(screen.getByTestId('point-picker-ace'));
    fireEvent.click(screen.getByText('Back'));
    fireEvent.click(screen.getByTestId('point-picker-block'));
    fireEvent.click(screen.getByTestId('point-picker-unassigned'));
    expect(onPick).toHaveBeenCalledWith('block', undefined);
  });

  it('skips the step for a team without players', () => {
    const onPick = renderPicker({ rival: [] });
    fireEvent.click(screen.getByTestId('point-picker-opp_error'));
    expect(onPick).toHaveBeenCalledWith('opp_error');
  });
});

describe('PointTypePicker correcting a point', () => {
  const squad = [
    { id: 11, number: 7, name: 'Emma Clark' },
    { id: 12, number: 4, name: 'Olivia Reed' },
  ];
  function correct(current: Partial<PickerCurrent>, extendedErrors = false, players = squad) {
    const onPick = vi.fn();
    renderWithI18n(
      <PointTypePicker
        team={1}
        teamName="Home"
        color="#0000ff"
        textColor="#ffffff"
        extendedErrors={extendedErrors}
        players={players}
        rival={{ teamName: 'Away', color: '#f00', textColor: '#fff', players: [] }}
        current={{ label: 'Correcting 3–2', ...current }}
        onPick={onPick}
        onClose={vi.fn()}
      />,
    );
    return onPick;
  }

  it('asks a typed point only for its player, marking the recorded one', () => {
    const onPick = correct({ pointType: 'kill', playerId: 11 });
    expect(screen.getByText('Correcting 3–2')).toBeInTheDocument();
    expect(screen.getByTestId('point-picker-player-7')).toHaveAttribute('aria-current', 'true');
    fireEvent.click(screen.getByTestId('point-picker-player-4'));
    expect(onPick).toHaveBeenCalledWith('kill', undefined, 12);
  });

  it('goes back to change the type', () => {
    const onPick = correct({ pointType: 'kill', playerId: 11 });
    fireEvent.click(screen.getByText('Back'));
    expect(screen.getByTestId('point-picker-kill')).toHaveAttribute('aria-current', 'true');
    fireEvent.click(screen.getByTestId('point-picker-ace'));
    fireEvent.click(screen.getByTestId('point-picker-player-7'));
    expect(onPick).toHaveBeenCalledWith('ace', undefined, 11);
  });

  it('keeps the cause of an error this device does not ask for', () => {
    const onPick = correct({ pointType: 'opp_error', errorType: 'net_fault' });
    fireEvent.click(screen.getByTestId('point-picker-opp_error'));
    expect(onPick).toHaveBeenCalledWith('opp_error', 'net_fault');
  });
});
