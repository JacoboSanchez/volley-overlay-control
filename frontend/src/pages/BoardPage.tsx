import { Suspense, lazy, useEffect } from 'react';
import { useLocation } from 'react-router';
import { useAuth } from '../auth/AuthContext';
import RequireAuth, { RouteLoading } from '../auth/RequireAuth';
import { SettingsProvider } from '../hooks/useSettings';
import { useStorageScope } from '../storage/ScopedStorage';

const App = lazy(() => import('../App'));
const AnalystView = lazy(() => import('../analyst/AnalystView'));

/** The control board or, with ``&view=analyst``, the screen of whoever records
 *  how each point was won. Reachable three ways: owner (?oid= behind a login), an
 *  operator ?c=<control_token> capability link, or a public ?u=<username>&oid=
 *  bookmark. The two capability modes need no login. Kept out of AppRouter so
 *  its tests don't drag every other page into the module graph. */
export default function BoardPage() {
  const params = new URLSearchParams(useLocation().search);
  const controlToken = params.get('c');
  // Trim once at extraction: stray whitespace in a hand-copied bookmark URL
  // would fail the backend's token whitelist on every downstream use (API
  // credential, manifest query) — and a whitespace-only ``u`` is no ``u``.
  const publicUser = params.get('u')?.trim() || null;
  const oid = params.get('oid');
  const analystOid = params.get('view') === 'analyst' ? controlToken || oid : null;
  const { loading, ctx } = useAuth();
  const storageScope = useStorageScope();

  // A ?u=<username>&oid= bookmark opened by its signed-in owner is really an
  // owner visit: the cookie authorizes every board they own, so they get the
  // full owner experience (overlay switcher, sign-out) instead of the reduced
  // no-login one. Usernames are stored lowercased (see
  // app/auth/service.normalize_username), so compare accordingly.
  const ownBookmark =
    !!publicUser &&
    !controlToken &&
    !!ctx?.authenticated &&
    ctx.user?.username === publicUser.toLowerCase();

  // Point the PWA manifest at this specific board so an "Install app" (Chrome /
  // desktop) creates a launcher that reopens THIS board rather than the app
  // root. Covers the operator's ?c= link and the no-login bookmark (username +
  // oid) — both reopen without a login — and the owner board (?oid= behind a
  // login — RequireAuth round-trips through /login and returns here). An
  // installed ?c= link dies with its token: regenerating it means installing
  // the new link again.
  useEffect(() => {
    // An installed launcher opens the control board, which is not what whoever
    // is on the analyst's screen came for.
    if (analystOid) return undefined;
    let query: string;
    if (controlToken) query = `c=${encodeURIComponent(controlToken)}`;
    else if (!oid) return undefined;
    else if (publicUser) {
      query = `u=${encodeURIComponent(publicUser)}&oid=${encodeURIComponent(oid)}`;
    } else query = `oid=${encodeURIComponent(oid)}`;
    const link = document.querySelector<HTMLLinkElement>('link[rel="manifest"]');
    if (!link) return undefined;
    const previous = link.getAttribute('href');
    link.setAttribute('href', `/manifest.webmanifest?${query}`);
    return () => {
      if (previous !== null) link.setAttribute('href', previous);
    };
  }, [publicUser, oid, controlToken, analystOid]);

  // Hold the ?u= board until the auth probe answers: it decides owner vs
  // bookmark mode, and flipping credentials after the board has already
  // initialised would waste the first init round-trip.
  if (publicUser && !controlToken && (loading || !ctx)) return <RouteLoading />;

  const credential = {
    controlToken: controlToken ?? undefined,
    publicUser: ownBookmark ? undefined : (publicUser ?? undefined),
  };
  const board = (
    <SettingsProvider key={storageScope}>
      <Suspense fallback={<RouteLoading />}>
        {analystOid ? (
          <AnalystView key={analystOid} oid={analystOid} {...credential} />
        ) : (
          <App {...credential} />
        )}
      </Suspense>
    </SettingsProvider>
  );
  // A capability link is its own credential — no session cookie required.
  return controlToken || publicUser ? board : <RequireAuth>{board}</RequireAuth>;
}
