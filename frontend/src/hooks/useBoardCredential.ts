import { useLayoutEffect } from 'react';
import { setControlToken, setPublicUser } from '../api/http';

/**
 * Register the board capability (operator token or public username) before any
 * request fires. ``useLayoutEffect`` runs before paint and before the passive
 * session-init effect of the screen, so the credential is set in time.
 */
export function useBoardCredential(
  controlToken: string | undefined,
  publicUser: string | undefined,
): void {
  useLayoutEffect(() => {
    setControlToken(controlToken ?? null);
    setPublicUser(publicUser ?? null);
  }, [controlToken, publicUser]);
}
