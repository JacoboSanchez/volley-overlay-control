# Frontend Development Guide

This guide covers the REST + WebSocket API exposed by Volley Overlay Control. Use it to build a custom frontend using any JavaScript framework (React, Vue, Svelte, vanilla JS, etc.) or any HTTP-capable client.

The bundled React control UI (`frontend/`) is a reference implementation that uses this API. You can also build a completely independent frontend.

## Architecture Overview

```
┌───────────────────────────────────────────────────────────────────┐
│  Volley Overlay Control (single process, port 8080)               │
│                                                                   │
│  ┌──────────────────────────────┐                                 │
│  │  React Control UI (SPA)      │  served at /                    │
│  │  frontend/dist/              │  routed, multi-user             │
│  │  account pages + /board      │  (cookie session auth)          │
│  └──────────────────────────────┘                                 │
│                                                                   │
│  ┌──────────────────────────────────────────────────────┐         │
│  │          Game Service Layer (app/api/)                │         │
│  │  REST API  /api/v1/*  │  WS Hub  │  Session Manager  │         │
│  └──────────────────────────────────────────────────────┘         │
│                                                                   │
│  ┌──────────────────────────────────────────────────────┐         │
│  │       Core Business Logic                             │         │
│  │  GameManager  │  State  │  Backend  │  Customization  │         │
│  └──────────────────────────────────────────────────────┘         │
│                        │                                          │
│                        ▼                                          │
│  ┌─────────────────────┐                                          │
│  │  Built-in Overlay    │                                          │
│  │  Engine (app/overlay)│                                          │
│  │  /overlay/* /ws/*    │                                          │
│  └─────────────────────┘                                          │
│           │                                                       │
│           ▼                                                       │
│     OBS browser sources                                           │
└───────────────────────────────────────────────────────────────────┘
```

## Bundled React SPA Structure

The reference UI under `frontend/` is a multi-user, cookie-authenticated
single-page app. It is built with React 19 + Vite and routed with
`react-router-dom` (v7).

### Entry points

`frontend/src/main.tsx` picks one of two roots by URL:

- `/preview` mounts `PreviewApp` — a standalone, **auth-free** OBS preview surface.
- Everything else mounts `AppRouter` (`frontend/src/AppRouter.tsx`), the
  authenticated router that hosts the login/account pages and the control board.

### Routing & guards

`AppRouter.tsx` wraps everything in an `AuthProvider`
(`frontend/src/auth/AuthContext.tsx`), which calls `GET /api/v1/auth/context`
on boot to learn whether the visitor is authenticated. Two guards gate routes:

- `RequireAuth` — redirects unauthenticated visitors to `/login`, and users
  with `must_change_password` to `/change-password`.
- `PublicOnly` — bounces already-authenticated users away from `/login`,
  `/register`, `/claim-admin`.

| Route | Guard | Page (`frontend/src/pages/`) | Purpose |
|-------|-------|------------------------------|---------|
| `/login` | PublicOnly | `LoginPage` | Username + password sign-in |
| `/register` | PublicOnly | `RegisterPage` | Self-service account creation (when registration is open) |
| `/claim-admin` | PublicOnly | `ClaimAdminPage` | First-run admin bootstrap |
| `/change-password` | RequireAuth | `ChangePasswordPage` | Forced/voluntary password change |
| `/board` | RequireAuth | `App` (the scoreboard control screen) | Control a single overlay via `?oid=` |
| `/` | RequireAuth | `AccountHome` | Account dashboard / landing |
| `/overlays` | RequireAuth | `OverlaysPage` | Create overlays, copy OBS output URLs |
| `/board?…&view=analyst` | same as `/board` | `AnalystView` | A second person tags each point's type and player; never changes the score |
| `/teams` | RequireAuth | `TeamsPage` | Manage the caller's team catalog (DB-backed) |
| `/teams/rosters/:rosterId` | RequireAuth | `RosterStatsPage` | A roster's statistics across its finished matches |
| `/presets` | RequireAuth | `PresetsPage` | Manage saved customization presets |
| `/reports` | RequireAuth | `ReportsPage` | Per-overlay match reports |
| `/account` | RequireAuth | `AccountSettingsPage` | Profile (display name, email) |
| `/admin` | RequireAuth | `AdminPage` | User/team/preset administration |

The account routes (`/`, `/overlays`, `/teams`, `/presets`, `/reports`,
`/account`, `/admin`) render inside the `AccountLayout` shell with shared
navigation. A catch-all `*` redirects to `/`.

The **scoreboard control screen** (`frontend/src/App.tsx`) is the old "whole
app", now mounted only at `/board` and scoped to the logged-in user plus the
`?oid=` query parameter. Teams and customization presets are sourced from the
database via the account pages — there is no longer an env-driven team/theme
picker baked into the board.

## Getting Started

### 1. Start the Backend

```bash
# Clone and install
git clone <repo-url>
uv sync --frozen --no-dev

# Build the frontend (optional — backend works without it)
cd frontend && npm ci && npm run build && cd ..

# Start the server
python main.py
```

The server starts on port `8080` by default (`APP_PORT` env var). The control UI is at `http://localhost:8080/`.

### 2. Initialize a Session

Before using any game endpoint, you must initialise a session:

```bash
curl -X POST http://localhost:8080/api/v1/session/init \
  -H "Content-Type: application/json" \
  -d '{"oid": "my-overlay"}'
```

Response:
```json
{
  "success": true,
  "state": {
    "current_set": 1,
    "visible": true,
    "simple_mode": false,
    "match_finished": false,
    "team_1": {
      "sets": 0,
      "timeouts": 0,
      "timeouts_by_set": {"set_1": 0, "set_2": 0, "set_3": 0, "set_4": 0, "set_5": 0},
      "scores": {"set_1": 0, "set_2": 0, "set_3": 0, "set_4": 0, "set_5": 0},
      "serving": false
    },
    "team_2": {
      "sets": 0,
      "timeouts": 0,
      "timeouts_by_set": {"set_1": 0, "set_2": 0, "set_3": 0, "set_4": 0, "set_5": 0},
      "scores": {"set_1": 0, "set_2": 0, "set_3": 0, "set_4": 0, "set_5": 0},
      "serving": false
    },
    "serve": "None",
    "config": {
      "points_limit": 25,
      "points_limit_last_set": 15,
      "sets_limit": 5
    }
  },
  "message": null
}
```

You can also override match rules when initialising:

```json
{
  "oid": "my-overlay",
  "points_limit": 21,
  "points_limit_last_set": 15,
  "sets_limit": 3
}
```

---

## Authentication

The control API is **multi-user**. There is no `Authorization` header and no
API key. Every request resolves to one overlay's storage key
`<user_id>:<oid>`, so a caller can only ever reach the board its credential
authorizes — passing someone else's `oid` resolves to a different, empty key.

> This section covers **how to authenticate a client**. The model itself —
> every credential, which routes accept it, what each failure returns, and the
> security trade-offs — is in [AUTHENTICATION.md](AUTHENTICATION.md) (§1.2 for
> the credentials, §2 for the per-route inventory). Read that before assuming
> a route needs a login.

Two options for a client that drives a board:

**1. Log in as the owner (cookie session).** Needed for account-level routes
(overlay CRUD, teams, presets, matches, admin).

1. `POST /api/v1/auth/login` with `{username, password}` — the server replies
   with the user record and sets an **HttpOnly** `vsession` cookie.
2. Subsequent requests authenticate automatically: the browser sends that
   cookie on same-origin requests.
3. `POST /api/v1/auth/logout` clears the session.

```bash
# Log in (stores the session cookie in cookies.txt)
curl -c cookies.txt -X POST http://localhost:8080/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d '{"username": "alice", "password": "<password>"}'

# Use the cookie on subsequent calls
curl -b cookies.txt -X POST "http://localhost:8080/api/v1/game/add-point?oid=my-overlay" \
  -H "Content-Type: application/json" \
  -d '{"team": 1}'
```

**2. Use the overlay's control token (no login).** An owner can hand out a
per-overlay token; a client that holds one drives that single board and needs
no account. Pass it as `?c=<token>` or the `X-Control-Token` header. The owner
reads it from `GET /api/v1/overlays` and revokes it with
`POST /api/v1/overlays/{oid}/regenerate-control-token`.

```bash
# No cookie — the token is the credential. `oid` is not needed: the token
# identifies the board.
curl -X POST "http://localhost:8080/api/v1/game/add-point?c=<control-token>" \
  -H "Content-Type: application/json" \
  -d '{"team": 1}'
```

This is the right option for a scoreboard tablet, a stream-deck integration, or
any headless client — it avoids storing an account password. It reaches the
board surface only (scoring, display, customization, rules); account routes
still return `401`.

In the bundled SPA, the API transport (`frontend/src/api/http.ts`, shared by the
per-domain clients beside it) sends every request with `credentials: 'include'`,
so the cookie travels automatically, and forwards a `?c=` token from the page URL
when the board was opened from a control link. It exposes an `ApiError` class
(carrying the HTTP status);
a `401` routes the user back to `/login`, while a `403` on a board route means
the control link is invalid or was revoked.

### Concurrency-safe board mutations

Every game-state response includes a monotonic `revision`. The bundled client
sends the last revision it rendered in `X-Expected-State-Revision` when it
calls a game, display, rules, or customization mutation. If another controller
has already advanced the board, the server rejects the stale request with
`409`, `{"detail":"state_revision_conflict"}`, and the current revision in
`X-State-Revision`; re-read `GET /api/v1/state` before offering the action
again. A client that omits the expected-revision header keeps the legacy
last-write-wins behaviour.

The SPA also supplies a tab-scoped `X-Client-ID` (8–64 safe characters) and an
optional `X-Client-Label` (up to 40 characters). Audited actions copy this
non-sensitive attribution into `record.params`. These headers are not
credentials, never grant access, and are never derived from the owner's
account identity.

Related endpoints used by the SPA's auth screens:

- `GET /api/v1/auth/context` — bootstrap call on app load; reports
  `authenticated`, the current `user`, `registration_open`, and
  `needs_admin_bootstrap`.
- `POST /api/v1/auth/register` — self-service account creation.
- `POST /api/v1/auth/claim-admin` — first-run admin bootstrap.
- `POST /api/v1/auth/change-password`, `PATCH /api/v1/auth/me`,
  `DELETE /api/v1/auth/me` — account management.

---

## REST API Reference

All endpoints are under the `/api/v1/` prefix. State-changing endpoints require `oid` as a query parameter.

### Paging the list endpoints

Every listing whose size grows with usage takes `limit` and `offset`:
`GET /teams/catalog`, `/my/groups`, `/my/rosters`, `/overlays`, `/icons`,
`/customization/presets`, `/admin/team-groups`, `/admin/presets` and
`/admin/users`.

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `limit` | int | `LIST_DEFAULT_LIMIT` | Page size, from `1` to `LIST_MAX_LIMIT`; outside that range the request is rejected with 422. |
| `offset` | int | `0` | Rows to skip. Negative values are rejected with 422. |

Both bounds are operator-configurable; their values live with every other
env var default in [`.env.example`](.env.example) (**Advanced tuning**),
indexed from the [README](README.md#configuration) table. Don't hard-code
them in a client — read `X-Total-Count` and page until you have everything.

**The response body shape is the same with or without them** — a listing that
returned a JSON array still returns a JSON array. The full in-scope total is
reported in the `X-Total-Count` response header instead, so a client knows
whether it has everything:

```js
const rows = [];

// Sending no `limit` lets the server apply its own default, which is always
// within its own configured ceiling — a hard-coded page size could exceed a
// lowered LIST_MAX_LIMIT and 422 every request.
for (let offset = 0; ; ) {
  const res = await fetch(`/api/v1/teams/catalog?offset=${offset}`, {
    credentials: 'include',
  });
  const total = Number(res.headers.get('X-Total-Count'));
  const page = await res.json();
  rows.push(...page);
  offset += page.length; // advance by what actually came back

  // Compare the *accumulated* count with the total — never one page's length,
  // which is < total on every page and would loop forever. The empty-page test
  // is the belt-and-braces exit if rows are deleted mid-walk.
  if (rows.length >= total || page.length === 0) break;
}
```

Cross-origin callers need `CORS_ALLOWED_ORIGINS` set for the header to be
readable; the app already lists `X-Total-Count` in `expose_headers`.

Two endpoint-specific notes:

- `GET /icons` pages the **global** library (which is uncapped) and reports
  its total. The `mine` array comes back whole — it is already bounded by
  `ICONS_MAX_PER_USER`.
- `GET /my/groups` pages the *groups*, and the synthetic "All teams" entry is
  row 0 of that sequence — so `X-Total-Count` is one more than the number of
  real groups, and `offset=1` starts at the first real group. Because the
  window applies to groups, it cannot also describe each group's nested
  `teams`; the "All teams" roster is the one that grows with the whole
  catalog, so it is capped there. Page it in full from
  `GET /teams/catalog?scope=all`, which covers the same set (every global team
  plus the caller's own custom teams) and reports its own `X-Total-Count`.
  `scope=global` (the default) is the admin catalog alone.

The export endpoints `GET /admin/teams/export`,
`GET /admin/teams/transfer/export`, and `GET /admin/presets/export` are
intentionally **not** paged: they are backup/round-trip surfaces where a
silently truncated page would lose data on the next import.

### Session Management

#### `POST /api/v1/session/init`

Initialise or re-use a game session.

| Field | Type | Required | Default | Description |
|-------|------|----------|---------|-------------|
| `oid` | string | yes | — | Overlay control ID |
| `points_limit` | int | no | 25 | Points to win a set |
| `points_limit_last_set` | int | no | 15 | Points to win the last set |
| `sets_limit` | int | no | 5 | Total sets in the match |

### State Queries

#### `GET /api/v1/state?oid=<OID>`

Returns the full game state. See the [State Model Reference](#state-model-reference) section for the response structure.

#### `GET /api/v1/config?oid=<OID>`

Returns match configuration:
```json
{
  "points_limit": 25,
  "points_limit_last_set": 15,
  "sets_limit": 5
}
```

#### `GET /api/v1/customization?oid=<OID>`

Returns the overlay customization data (team names, colors, logos, geometry).

### Game Actions

All game actions return an `ActionResponse`:
```json
{
  "success": true,
  "state": { ... },   // Full GameStateResponse
  "message": null      // Error message if success=false; on add-point it can also be a notice with success=true
}
```

#### `POST /api/v1/game/add-point?oid=<OID>`

Add or undo a point.

```json
{"team": 1, "undo": false}
```

- Automatically handles set wins (when a team reaches the point limit with 2+ point lead)
- Automatically advances the serve
- Returns `success: false` when match is already finished (unless `undo: true`)
- With `undo: true`, when the current set has no score for the requested team (typically right after a set-winning point advanced the session to the next set), the undo falls back to the prior set so that the score *and* the set win are reverted together
- **Optional point classification** (ignored on undo): pass `point_type`
  (`ace` \| `kill` \| `block` \| `opp_error`) to tag how the rally was won. For
  opponent errors you may additionally pass `error_type` (`serve_error` \|
  `attack_error` \| `reception_error` \| `set_error` \| `defense_error` \|
  `ball_handling` \| `net_fault` \|
  `position_fault` \| `other`) — rejected with `422` unless `point_type` is
  `opp_error`. Both are optional; omitting them records an untyped point. The
  tags are aggregated per team in `/api/v1/matches/live/stats`
  (`point_types` / `error_types`) and in the printed match report.

  ```json
  {"team": 1, "point_type": "opp_error", "error_type": "serve_error"}
  ```

- **Optional player** (ignored on undo): with a `point_type`, pass
  `player_id`, a player of the roster in use (`GET /board/rosters`). For
  `ace`, `kill` and `block` it is a player of `team`; for `opp_error`, the
  player of the **other** team who made the error. `422` without a
  `point_type`. If the player is not in that roster the point is recorded
  without one and the successful response carries a `message`. The audit
  record's params hold `player: {id, number, name, roster_id}`. Player data never
  reaches the overlay or spectator output, but the match report and its CSV
  name the players to whoever can open them.

#### `POST /api/v1/game/amend-point?oid=<OID>`

Correct how a recorded point was won, or by whom. The score does not change.

```json
{"ts": 1714508400.123, "point_type": "kill", "player_id": 12}
```

- `ts` is the `ts` of the point's `add_point` record in `GET /audit`.
- `point_type` and `error_type` replace the recorded ones; left out, they are
  cleared. The rules of `add-point` apply (`422` otherwise).
- `player_id` works as in `add-point`; `null` unassigns the player. Left out,
  the recorded player stays if the correction still concerns the same team.
- `success: false` with a `message`, and nothing changed, when the point was
  undone or the player is not in the roster in use.
- It works until the board is reset. Once the match is over, its archived
  report is corrected too.
- `GET /audit` returns the point with the corrected tags, and clients get an
  `audit_invalidate`.

#### `POST /api/v1/game/add-set?oid=<OID>`

Add or undo a set win.

```json
{"team": 2, "undo": false}
```

- Timeouts are tracked per-set, so a new set's counter naturally starts at 0 while the prior set's history is preserved — undoing a set-winning point across the boundary restores the previous set's timeouts.
- Resets serve on new set

#### `POST /api/v1/game/add-timeout?oid=<OID>`

Add or undo a timeout (max 2 per team).

```json
{"team": 1, "undo": false}
```

#### `POST /api/v1/game/change-serve?oid=<OID>`

Change the serving team.

```json
{"team": 1}
```

- Toggles serve: if the team already has serve, it's cleared

#### `POST /api/v1/game/set-score?oid=<OID>`

Set an exact score value.

```json
{"team": 1, "set_number": 2, "value": 15}
```

- `set_number` must be `>= 1` (no hard upper bound — the match's `sets_limit` is enforced by the service layer)
- Automatically detects set wins after setting the score

#### `POST /api/v1/game/set-sets?oid=<OID>`

Set exact sets won.

```json
{"team": 1, "value": 2}
```

#### `POST /api/v1/game/undo?oid=<OID>`

Reverse the most recent undoable forward action (`add_point`,
`add_set`, or `add_timeout`) on the server-side LIFO stack. No
body required.

```json
{"success": true, "state": { /* GameStateResponse */ }}
```

- Returns `success: false` with `message: "Nothing to undo."` when
  no undoable forward record exists for this OID.
- A forward a manual correction left with nothing to undo (e.g.
  `set-score` zeroed that point, or `set-sets` moved the match past the
  set of that timeout) is skipped, not removed from the history, and the
  undo applies to the newest action it can reverse. Such entries can still
  make `can_undo` read `true` when nothing is reversible; the undo then
  answers `"Nothing to undo."`.
- The stack is sourced from the per-OID audit log
  (the `runtime_audit_events` table), so it survives reload, is shared
  between concurrent clients, and skips past non-undoable actions
  (`change_serve`, `set_score`, `set_sets_value`, `reset`) that
  remain in the log untouched.

##### Two undo APIs, one stack

Both `POST /game/undo` and the per-type `add_*(undo=true)` flag
share the same audit-log stack:

* `POST /game/undo` pops the most recent undoable forward,
  regardless of action type or team.
* `POST /game/add-point` (or `add-set` / `add-timeout`) with
  `undo: true` pops the most recent forward of *that specific
  action and team*. Useful for team-scoped undo gestures
  (e.g. a Stream Deck button that says "undo last point for
  Team 1"). A point or timeout undo pops only a forward from the
  set it actually changes (a point undo falls back to the previous
  set when the current one has no score for that team), and pops
  nothing when there is nothing to undo — so the log never hides a
  point or timeout that is still on the board.

Pick whichever ergonomics fit your client; mixing them is safe
because both code paths consume from the same log.

`GameStateResponse.can_undo` reflects the audit-log truth (any
pending undoable forward in the log), not the raw scoreboard
state. So if you mutate state via `set-score` without a matching
`add-point` history, `can_undo` will not flip — but
`add-point(undo=true)` still falls through to the state-level
inverse for backward compatibility.

#### `POST /api/v1/game/reset?oid=<OID>`

Reset the match to initial state. No body required.

#### `GET /api/v1/audit/consistency?oid=<OID>`

Rebuild the match from the audit log and compare it with the live
state. Every mutation records a post-state snapshot, so folding the
visible (undo-filtered) history reproduces the scoreboard; any
disagreement means an audit write failed or a mutation skipped the
log. Same board credentials as `GET /audit`; returns **503** when the
log cannot be read.

```json
{
  "consistent": false,
  "records": 57,
  "skipped": 0,
  "starts_at_reset": true,
  "covered_sets": [1, 2],
  "divergences": [
    {"field": "score", "set_number": 2, "team": 1, "replayed": 11, "live": 12}
  ]
}
```

- `field` is one of `current_set`, `serve`, `sets`, `score`,
  `timeouts`; `set_number` / `team` locate it where relevant.
- Only sets the surviving history scored in (`covered_sets`) are
  compared, so retention pruning of a very long match never reads as
  drift. In table-tennis mode the serve is derived rather than recorded,
  so it is not compared there. The check is a drift detector: each
  snapshot is the last word on its set, so an inconsistency is reported
  while it is still the newest thing the history says about that set. `starts_at_reset: true` means the history covers the whole
  match.
- Normal play (points, timeouts, serve, and their undos) always
  replays exactly. Manual corrections (`set-score`, `set-sets`,
  rules) replay exactly too, but can leave the board in a state the
  scoring rules never produce (a won set left current); an undo
  across such a correction may then be flagged — which is what this
  check is for.

### Display Controls

#### `POST /api/v1/display/visibility?oid=<OID>`

Toggle overlay visibility on the output display.

```json
{"visible": true}
```

#### `POST /api/v1/display/simple-mode?oid=<OID>`

Toggle simple mode (shows only current set scores).

```json
{"enabled": true}
```

### Customization

#### `PUT /api/v1/customization?oid=<OID>`

Update overlay customization. Send the full customization object:

```json
{
  "Team 1 Text Name": "Eagles",
  "Team 2 Text Name": "Hawks",
  "Team 1 Color": "#0000ff",
  "Team 2 Color": "#ff0000",
  "Team 1 Text Color": "#ffffff",
  "Team 2 Text Color": "#ffffff",
  "Team 1 Logo": "https://example.com/eagles.png",
  "Team 2 Logo": "https://example.com/hawks.png"
}
```

> **Note:** Team names may appear under the legacy key `"Team N Text Name"` or the
> newer key `"Team N Name"` depending on the overlay. The backend accepts both
> formats. When reading the customization model, check for both keys (the old key
> takes precedence when present).

### Overlay Info

#### `GET /api/v1/links?oid=<OID>`

Returns overlay-related URLs for the session.

```json
{
  "overlay": "http://localhost:8080/overlay/<public_token>",
  "preview": "http://localhost:8080/preview?output=...&layout_id=auto"
}
```

- `overlay` — The URL to paste into OBS/vMix as a browser source. This is the
  unauthenticated `/overlay/<public_token>` capability URL — the per-overlay
  `public_token` is what lets a browser source connect without logging in. The
  same per-overlay URL is surfaced (and copyable) on the SPA's `/overlays` page.
- `preview` — Points at the standalone SPA `/preview` route; used by the frontend
  to render a live preview card. The query string also carries a
  `styles=<comma-separated>` list when the backend advertises more than one style,
  so the standalone `/preview` page can offer a per-viewer style selector (applied
  via `?style=` on the overlay iframe) without mutating the session's saved
  `preferredStyle`.

#### `GET /api/v1/styles?oid=<OID>`

Returns available overlay style names for the session's overlay backend.

```json
["default", "esports", "glass", "compact", "ribbon", ...]
```

The built-in engine returns the 31 selectable templates (the dynamic list from `get_available_styles_list`). The `mosaic` meta-style is intentionally excluded from this list — it can only be rendered via the explicit `?style=mosaic` query parameter on `/overlay/{public_token}`.

### SPA Bootstrap

#### Style gallery examples

`GET /overlay-preview/{style}` returns an isolated HTML example. `style` must
be a selectable template; optional `summary` chooses one of the seven recap
designs, `lang` sets the language and `theme=light|dark` overrides the palette
(the recap always follows it; scoreboards only when the style supports it).
Invalid styles return 404. The example uses invented match data and never
subscribes to a live overlay WebSocket.

The SPA sends an appearance-only snapshot of its current configuration to the
example via `postMessage`, including unsaved edits. The child accepts messages
only from its same-origin parent and applies only team appearance, scoreboard
colours and logo visibility; scores and history stay illustrative. Credentials
and team details are never appended to the example URL. Visible thumbnails use
the same renderer and release their iframe when scrolled off-screen. Bundled
images with neutral teams A and B serve as loading/compatibility fallbacks.

Browsing a gallery changes only its local candidate. Confirming a scoreboard
stages `preferredStyle` for the existing configuration Save flow; confirming a
recap uses the existing set-summary-style action. See
[AUTHENTICATION.md](AUTHENTICATION.md) for the access policy.

#### `GET /api/v1/app-config`

Runtime configuration consumed by the SPA on load. Unauthenticated.

```json
{ "title": "Volley Scoreboard" }
```

Drives the browser tab title, init-screen heading and PWA manifest name. Set `APP_TITLE` to change it.

#### `POST /api/v1/_log`

Accepts a single error/warn record from the SPA. Rate-limited per peer IP (30 records / 60 s); unauthenticated by design, so the body caps and PII redaction do the safety work.

```json
{
  "level": "error",
  "message": "TypeError: cannot read properties of null",
  "stack": "...",
  "href": "https://host/?oid=abc",
  "user_agent": "Mozilla/5.0 ...",
  "oid": "abc"
}
```

Responses:
- `204 No Content` — accepted.
- `429 Too Many Requests` — rate limit hit; well-behaved clients should back off. Response body is empty so `navigator.sendBeacon` does not surface a JSON error payload.

`X-Forwarded-For` is honoured for rate-limit bucketing when the app sits behind a reverse proxy. Configure uvicorn with `--proxy-headers` to also rewrite `request.client.host`.

### Player rosters

Owner-only (`vsession` cookie). A roster is a private list of players for a
team: a global one or one of the caller's custom teams.

| Method | Path | Body | Returns |
|--------|------|------|---------|
| `GET` | `/api/v1/my/rosters` | — | `Roster[]` (paged) |
| `POST` | `/api/v1/my/rosters` | `{team_id, category?, enabled?, players?}` | `201` `Roster` |
| `PATCH` | `/api/v1/my/rosters/{id}` | `{team_id?, category?, enabled?, players?}` | `Roster` |
| `DELETE` | `/api/v1/my/rosters/{id}` | — | `{ok: true}` |
| `GET` | `/api/v1/my/rosters/{id}/stats` | — | `RosterStats` |

`Roster` is `{id, team_id, team_name, category, enabled, players: [{id,
number, name, position, available}]}`, players sorted by number. `position`
is `setter`, `outside`, `opposite`, `middle`, `libero` or `null`. `team_id`
is `null` once the team was deleted; `team_name` is then its last name, and
`PATCH` with a `team_id` moves the roster to another team. `PATCH`'s
`players` is the **complete list** (≤60): an entry with an `id` edits that
player, one without adds a player, and a player left out is removed. A
repeated number is a `400`; a second roster for the same team with the same
category (case-insensitive) is a `409`.

`RosterStats` is `{team_name, category, players, matches, omitted,
tournaments}`: the archived matches the roster was used in, newest first (at
most 500; `omitted` counts the older ones). Each match has its result from
the roster's side and one line per player (`kill`, `ace`, `block`, `error`);
the line with `player_id: null` is what nobody was given, and `untyped` the
team's points without a type. Nothing is added up, so a client can filter by
date or tournament without asking again. `players` also names those who left
the roster since (`in_roster: false`). A match counts for the roster its team
had when the match was archived; points of a player of another roster count
as nobody's. A match with the roster on both sides is listed once per `team`.

A board uses at most one roster per team, always of the board's owner:

- `GET /api/v1/board/rosters?oid=<OID>` returns `{options: [{id, team_name,
  category}], team_1: Roster | null, team_2: Roster | null}`. `options` are
  the rosters with statistics on; `team_1` / `team_2` are the chosen ones,
  with their players.
- `PUT /api/v1/board/rosters?oid=<OID>` with `{team_1?, team_2?}` (a roster id
  or `null`) changes the teams sent and returns an `ActionResponse`. It is a
  board mutation, so it takes `X-Expected-State-Revision`.

Changing a team's name through `PUT /customization` takes its roster off.
`team_1.roster_id` / `team_2.roster_id` in the state tell every control client
that another roster was chosen. They do not change when the owner edits,
deletes or switches off the chosen one; `GET /board/rosters` then returns
`null` for it.

### Match video

A match can have a public link to its video, and settings that open it at each
point.

- `POST /session/video?oid=<OID>` sets the link before or during the match
  (`components/MatchVideoField.tsx`, in **Links**). Once the match has a
  report, its owner uses `PATCH /matches/{id}`.
- `GET /matches/{id}/video` returns what the form needs: the link, its
  `video_timing`, the `last_format` used, the `moments` that can be lined up,
  a point to `check` and `player_default` (from `MATCH_VIDEO_PLAYER`).
- `components/MatchVideoForm.tsx` is the form, with `MatchVideoTiming.tsx` for
  the site and the time, and `MatchVideoPlayer.tsx` for the player.
  `/reports?video=<match>` opens it, and `return` leads back to the report.
- The server detects no platform. The presets are in `utils/videoTiming.ts`,
  whose links must match those of `app/video_timing.py`: both are tested with
  `test/fixtures/videoLinks.json`. `utils/videoPlayer.ts` works out the
  address of the player, or takes the one the owner pastes.
- In a `PATCH`, `video_timing.player: null` means the owner turned the player
  off. Leave the key out if they have not chosen: the server then keeps what
  is stored while the link stays the same.
- The report itself is not part of the SPA. Its player is in
  `app/match_report/video_player.py`.

### Tournaments

Owner-only (`vsession` cookie). A tournament — an **Event** in the UI
strings — is a named set of the caller's
archived matches with one permanent public link.

| Method | Path | Body | Returns |
|--------|------|------|---------|
| `GET` | `/api/v1/tournaments` | — | `Tournament[]` |
| `POST` | `/api/v1/tournaments` | `{name, match_ids?, auto_add_oids?, phases?}` | `201` `TournamentDetail` |
| `GET` | `/api/v1/tournaments/{id}` | — | `TournamentDetail` |
| `PATCH` | `/api/v1/tournaments/{id}` | `{name?, auto_add_oids?, phases?}` | `Tournament` |
| `DELETE` | `/api/v1/tournaments/{id}` | — | `204` |
| `POST` | `/api/v1/tournaments/{id}/matches` | `{match_ids, phase_id?}` (≤100) | `{requested, changed, match_count}` |
| `POST` | `/api/v1/tournaments/{id}/matches/remove` | `{match_ids}` | same |
| `POST` | `/api/v1/tournaments/{id}/matches/phase` | `{match_ids, phase_id \| null}` | same |
| `POST` | `/api/v1/tournaments/{id}/regenerate-token` | — | `Tournament` (new `share_url`) |

`Tournament` is `{id, name, share_token, share_url, match_count,
auto_add_oids, phases: [{id, name, is_group, decides_winner, auto_add_target}], created_at}`; `TournamentDetail` adds
`matches` — the same summaries as `GET /api/v1/matches`, each with its
`phase_id`. `PATCH`'s `phases` is the **complete ordered list**: an entry with
an `id` keeps (and may rename / reorder) that phase, one without creates it,
and a phase left out is deleted (its matches stay, unassigned). Each entry
may carry three flags: `is_group` (the shared page shows standings for it),
`decides_winner` (its winner — or standings leader, for a group stage — is
named on the shared page) and `auto_add_target` (automatically added matches
are filed under it; with none they arrive unfiled). Omitting a flag keeps
the phase's current value, and more than one `decides_winner: true` or
`auto_add_target: true` is a `400`. `POST` takes the same phase entries
(without ids) to create the phases with the tournament. Adding matches
with a `phase_id` files only the newly added ones under
that phase; a phase of another tournament is a `400`. Match ids that
are unknown or belong to another account are skipped, not rejected.
`GET /api/v1/matches` summaries carry `tournaments: [{id, name}]`, and
`GET /api/v1/matches` and `GET /api/v1/matches/days` accept
`not_in_tournament=<id>` (one of the caller's tournaments, `404` otherwise)
to leave out the matches it already holds.

The owner UI lives in `src/pages/TournamentsPanel.tsx` (the list),
`src/pages/TournamentView.tsx` (an opened tournament, which replaces the
Reports page content) and `src/components/tournaments/` (the new-tournament
dialog, the match picker and the three tabs).

The public page is `GET /event/{share_token}` (server-rendered HTML;
`?day=YYYY-MM-DD`, `?phase=<id>`, `?sort=ended|duration`, `?dir=`, `?page=`,
`?lang=`). Its report links are `/match/{id}/report?t=<share_token>`.

### Admin

The `/api/v1/admin/*` surface backs the SPA admin page at `/admin`
(`frontend/src/pages/AdminPage.tsx`). It is gated by the **cookie session plus
the `admin` role** — there is no separate admin password. Non-admin users are
redirected away client-side, and the backend enforces the role on every route.

- `GET /api/v1/admin/users`, `POST /api/v1/admin/users` — list / create users.
- `PATCH /api/v1/admin/users/{user_id}` — update role, active flag, profile.
- `DELETE /api/v1/admin/users/{user_id}` — delete a user.
- `POST /api/v1/admin/users/{user_id}/reset-password` — issue a temp password.
- `GET` / `PUT /api/v1/admin/registration` — read / toggle whether self-service
  registration is open.
- `/api/v1/admin/teams*` and `/api/v1/admin/team-groups*` — manage the global
  team catalog and groups (including JSON import/export).
- `/api/v1/admin/presets*` — manage global customization presets (active flag,
  JSON import/export).

#### Portable team catalog transfer

The legacy `GET /api/v1/admin/teams/export` and
`POST /api/v1/admin/teams/import` endpoints retain the `APP_TEAMS` map contract.
The Team catalog page uses the versioned transfer endpoints instead:

- `GET /api/v1/admin/teams/transfer/export?include_logos=false` returns
  `{"format":"volley-overlay-team-catalog","version":1,"teams":[],"logos":{}}`.
  Every team has an export-local `key`; when `include_logos=true`, hosted global
  WebP files are base64 assets referenced by `logo_asset`. External logo URLs
  remain in `icon` and are not downloaded by this endpoint.
- `GET /api/teams/{public_token}` (public, outside `/api/v1`) returns the
  same package shape for the teams of an overlay's owner, so another tool can
  keep its team list in step with the scoreboard. It is addressed by the
  overlay's read-only output token and takes an optional `group`: the name
  (case-insensitive) or id of a shared or private group the owner sees;
  omitted or `all` means every team. A name wins over an id and the owner's
  private group over a shared one of the same name; an unknown group is a
  `404`. `logos` is always empty: a logo hosted here is an absolute URL in
  `icon`, built from `OVERLAY_PUBLIC_URL` or the request's own base URL.
- `POST /api/v1/admin/teams/transfer/preview` accepts that package and returns
  `{"teams":N,"conflicts":[...]}`. A conflict identifies its package `key`,
  incoming/existing names, `kind` (`catalog` or `file`), and the existing team
  ID for catalog conflicts.
- `POST /api/v1/admin/teams/transfer/import` accepts
  `{"catalog":package,"resolutions":[...]}`. A resolution is either
  `{"key":"...","action":"rename","name":"..."}` or
  `{"key":"...","action":"replace","expected_team_id":123}`. The ID pins
  the previewed target against concurrent catalog changes. The response reports
  `imported`, `created`, and `replaced` counts.

Replacement updates the existing row in place, preserving its group
memberships. Embedded logos pass through the normal image validation, resize,
and WebP storage pipeline. The whole import is transactional; unsupported
versions, missing assets, unsafe icon URLs, stale resolutions, and packages too
large for the request limit are rejected.

The SPA downloads this JSON package as `team-catalog.json.gz` using gzip. It
accepts that compressed file or an uncompressed `.json` during import,
decompresses it with an 8 MiB output cap, and then sends the unchanged JSON
package to the preview/import endpoints above.

---

## WebSocket — Real-Time Updates

Connect to `ws://localhost:8080/api/v1/ws?oid=<OID>` to receive live state updates.

### Connection

```javascript
const clientId = `tab-${crypto.randomUUID()}`;
const ws = new WebSocket(
  `ws://localhost:8080/api/v1/ws?oid=my-overlay&client_id=${encodeURIComponent(clientId)}`,
);

ws.onopen = () => {
  console.log('Connected! Initial state will arrive automatically.');
};
```

The control WebSocket accepts **all three board credentials, same as the REST
control surface** — bookmark-mode clients get real-time updates too. Listed in
the order the server tries them, which matters when a client has more than one:

| # | Credential | On the WS URL |
| :-- | :--- | :--- |
| 1 | Control token | `?c=<token>`. The `X-Control-Token` header form is *not* available: a browser `WebSocket` cannot set request headers |
| 2 | Public bookmark | `?u=<username>&oid=<oid>` |
| 3 | Owner session | nothing to add — browsers send the cookie automatically on same-origin upgrades |

Each resolves to the board's storage key. **A `?c=` token wins over a logged-in
cookie**, so a signed-in owner who opens someone else's control link streams
*that* board, not their own. The bundled client applies the same order
(`createWebSocket` in `frontend/src/api/websocket.ts`), and it matches
`resolve_board_skey` on the REST side.

Close codes: `4400` when neither `oid` nor `c` was supplied, `4003` when the
credential does not resolve, `4004` when the board has no session yet. There is
no `bearer` subprotocol.

This applies only to the control WS (`/api/v1/ws`). The built-in overlay
**output** server's `/ws/{public_token}` is a separate, **unauthenticated
capability URL** — the per-overlay `public_token` is the only credential, which
is what lets OBS/vMix browser sources connect without a login. See
[AUTHENTICATION.md](AUTHENTICATION.md) for the full dependency inventory.

### Message Format

All messages from the server are JSON with a `type` field:

```json
{
  "type": "state_update",
  "data": {
    "revision": 12,
    "current_set": 1,
    "visible": true,
    "simple_mode": false,
    "match_finished": false,
    "team_1": { "sets": 0, "timeouts": 0, "timeouts_by_set": {...}, "scores": {...}, "serving": true },
    "team_2": { "sets": 0, "timeouts": 0, "timeouts_by_set": {...}, "scores": {...}, "serving": false },
    "serve": "A",
    "config": { "points_limit": 25, "points_limit_last_set": 15, "sets_limit": 5 },
    "controller_count": 2
  }
}
```

Clients may add `client_id` and an optional `client_label` to the WebSocket
query. They identify a browser tab for presence only and do not participate in
authentication. If omitted, the server assigns a connection-local anonymous
id.

When controllers join, leave, or expire through the heartbeat, existing
clients receive an aggregate presence frame:

```json
{
  "type": "presence_update",
  "data": {
    "controller_count": 2,
    "clients": [
      { "client_id": "tab-…", "label": null },
      { "client_id": "tab-…", "label": "Mesa auxiliar" }
    ]
  }
}
```

Presence never contains usernames, user ids, or owner-account profile data.

`customization_update` carries the same shape as
`GET /api/v1/customization` and is pushed when team names, colours or layout
change.

#### Audit-log messages

The server also streams the per-board action log, so a client that shows
recent activity does not have to poll `GET /api/v1/audit` after every point.
Two message types, both carrying the log's mutation counter in
`data.version`:

```json
{ "type": "audit_append",     "data": { "version": 42, "record": { "ts": 1714508400.1, "action": "add_point", "params": {...}, "result": {...} } } }
{ "type": "audit_invalidate", "data": { "version": 43, "record": null } }
```

- **`audit_append`** — one new record was written. `record` is exactly what
  `GET /audit` would return for it.
- **`audit_invalidate`** — something changed that is not a simple append:
  an undo tombstone hid an earlier record, a rapid-pair recovery restored
  one, a point was corrected, the log was cleared at match reset, or rotation discarded history.
  Re-read `GET /audit`.

**How a client is expected to consume this.** Hold the records you last
read plus the `version` they came from. On `audit_append`, apply the record
only when `data.version === yourVersion + 1`; on any other value you missed
a message, so re-read. On `audit_invalidate`, and on every (re)connect,
re-read.

That version check is the whole safety property: `GET /audit` stays
authoritative, and a dropped, duplicated or reordered frame costs one extra
fetch rather than a wrong history. Do not treat the stream as a durable
event log — it is a cache-coherency hint for clients that already hold the
socket.

Note that a scored point puts **two** frames on the wire (the audit row and
the state update). Their relative order follows the server's internal
sequencing and is not part of the contract; handle each independently.

### Keepalive

Send `ping` to receive `pong`:

```javascript
setInterval(() => ws.send('ping'), 25000);
```

### Reconnection

The WebSocket will close if the session doesn't exist. Handle reconnection:

```javascript
ws.onclose = (event) => {
  if (event.code === 4004) {
    console.error('Session not found. Call /api/v1/session/init first.');
  } else {
    setTimeout(() => connectWebSocket(), 3000); // Reconnect after 3s
  }
};
```

---

## State Model Reference

This is the shape exposed by `/api/v1/state` and the WebSocket stream. It is **not** the same as the payload the backend pushes to the in-process overlay engine (which uses a different, human-readable schema like `"Serve": "A"`, `"Team 1 Sets": 0`). That translation lives inside the backend and alternate frontends never need to deal with it.

### GameStateResponse

| Field | Type | Description |
|-------|------|-------------|
| `revision` | int | Monotonic board-state revision for conditional mutations |
| `current_set` | int (1–5) | Currently active set number |
| `visible` | bool | Whether the overlay is shown on output |
| `simple_mode` | bool | Whether only current set scores are shown |
| `match_finished` | bool | Whether a team has won the required number of sets |
| `team_1` | TeamState | Home team state |
| `team_2` | TeamState | Away team state |
| `serve` | string | `"A"` (team 1), `"B"` (team 2), or `"None"` |
| `config` | object | Match rules configuration |
| `controller_count` | int | Distinct control tabs currently connected |

### TeamState

| Field | Type | Description |
|-------|------|-------------|
| `sets` | int | Number of sets won (0–3) |
| `timeouts` | int | Timeouts taken in current set (0–2) |
| `timeouts_by_set` | object | Per-set timeout history: `{"set_1": 2, "set_2": 0, ...}`. The `timeouts` field above mirrors the current-set entry. |
| `scores` | object | Per-set scores: `{"set_1": 5, "set_2": 0, ...}` |
| `serving` | bool | Whether this team currently has serve |
| `roster_id` | int \| null | The player roster chosen for this team |

### Customization Model

| Key | Type | Description |
|-----|------|-------------|
| `Team 1 Text Name` | string | Home team display name |
| `Team 2 Text Name` | string | Away team display name |
| `Team 1 Color` | string | Home team primary color (hex) |
| `Team 2 Color` | string | Away team primary color (hex) |
| `Team 1 Text Color` | string | Home team text color (hex) |
| `Team 2 Text Color` | string | Away team text color (hex) |
| `Team 1 Logo` | string | Home team logo URL |
| `Team 2 Logo` | string | Away team logo URL |
| `Logos` | string | `"true"` or `"false"` — show logos |
| `Width` | float | Overlay width percentage |
| `Height` | float | Overlay height percentage |
| `Left-Right` | float | Horizontal position offset |
| `Up-Down` | float | Vertical position offset |
| `Color 1` | string | Set indicator background color |
| `Text Color 1` | string | Set indicator text color |
| `Color 2` | string | Score background color |
| `Text Color 2` | string | Score text color |
| `preferredStyle` | string | Overlay rendering style name |

---

## Complete Example: Vanilla JavaScript Frontend

```html
<!DOCTYPE html>
<html>
<head>
  <title>Volley Scoreboard</title>
  <style>
    body { font-family: sans-serif; text-align: center; padding: 20px; }
    .score { font-size: 64px; font-weight: bold; }
    .sets { font-size: 24px; color: #666; }
    button { font-size: 18px; padding: 10px 20px; margin: 5px; cursor: pointer; }
    .team { display: inline-block; width: 45%; vertical-align: top; }
    .serve { color: green; font-size: 14px; }
    #status { color: #999; font-size: 12px; }
  </style>
</head>
<body>
  <h1>Volleyball Scoreboard</h1>
  <div id="status">Connecting...</div>

  <div class="team">
    <h2 id="team1-name">Team 1</h2>
    <div class="score" id="team1-score">00</div>
    <div class="sets">Sets: <span id="team1-sets">0</span></div>
    <div class="serve" id="team1-serve"></div>
    <button onclick="addPoint(1)">+ Point</button>
    <button onclick="addPoint(1, true)">- Point</button>
  </div>

  <div class="team">
    <h2 id="team2-name">Team 2</h2>
    <div class="score" id="team2-score">00</div>
    <div class="sets">Sets: <span id="team2-sets">0</span></div>
    <div class="serve" id="team2-serve"></div>
    <button onclick="addPoint(2)">+ Point</button>
    <button onclick="addPoint(2, true)">- Point</button>
  </div>

  <div style="margin-top: 20px;">
    <button onclick="resetMatch()">Reset Match</button>
    <button onclick="toggleVisibility()">Toggle Overlay</button>
  </div>

  <script>
    const BASE = 'http://localhost:8080';
    const OID = 'my-overlay';

    // Auth is cookie-based. Log in once; the HttpOnly session cookie is then
    // sent automatically on every same-origin request that uses
    // `credentials: 'include'`.
    async function login(username, password) {
      await fetch(`${BASE}/api/v1/auth/login`, {
        method: 'POST',
        credentials: 'include',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ username, password }),
      });
    }

    function opts(body) {
      const o = {
        method: 'POST',
        credentials: 'include',
        headers: { 'Content-Type': 'application/json' },
      };
      if (body !== undefined) o.body = JSON.stringify(body);
      return o;
    }

    // Initialize session on load
    async function init() {
      // await login('alice', 'my-password');  // if not already signed in
      const res = await fetch(`${BASE}/api/v1/session/init`, opts({ oid: OID }));
      const data = await res.json();
      if (data.success) {
        updateUI(data.state);
        connectWebSocket();
      }
    }

    // WebSocket for real-time updates
    function connectWebSocket() {
      const ws = new WebSocket(`ws://localhost:8080/api/v1/ws?oid=${OID}`);
      ws.onmessage = (event) => {
        const msg = JSON.parse(event.data);
        if (msg.type === 'state_update') updateUI(msg.data);
      };
      ws.onopen = () => {
        document.getElementById('status').textContent = 'Connected (live)';
        setInterval(() => ws.send('ping'), 25000);
      };
      ws.onclose = () => {
        document.getElementById('status').textContent = 'Disconnected. Reconnecting...';
        setTimeout(connectWebSocket, 3000);
      };
    }

    // Track last known state from WebSocket for use in API calls
    let latestState = {};

    // Update the UI from state
    function updateUI(state) {
      latestState = state;
      const set = state.current_set;
      document.getElementById('team1-score').textContent =
        String(state.team_1.scores[`set_${set}`]).padStart(2, '0');
      document.getElementById('team2-score').textContent =
        String(state.team_2.scores[`set_${set}`]).padStart(2, '0');
      document.getElementById('team1-sets').textContent = state.team_1.sets;
      document.getElementById('team2-sets').textContent = state.team_2.sets;
      document.getElementById('team1-serve').textContent =
        state.team_1.serving ? 'SERVING' : '';
      document.getElementById('team2-serve').textContent =
        state.team_2.serving ? 'SERVING' : '';
    }

    // API calls
    async function addPoint(team, undo = false) {
      await fetch(`${BASE}/api/v1/game/add-point?oid=${OID}`, opts({ team, undo }));
    }

    async function resetMatch() {
      await fetch(`${BASE}/api/v1/game/reset?oid=${OID}`, opts());
    }

    async function toggleVisibility() {
      // Use the last known state from WebSocket instead of fetching,
      // to avoid a race condition between GET and POST.
      await fetch(`${BASE}/api/v1/display/visibility?oid=${OID}`,
        opts({ visible: !latestState.visible }));
    }

    init();
  </script>
</body>
</html>
```

---

## CORS Considerations

The bundled React frontend is served from the same origin, so CORS is not needed. If you build an external frontend served from a different origin (e.g., `http://localhost:3000`), configure CORS via standard FastAPI middleware — and because auth is cookie-based, enable credentialed CORS (`allow_credentials=True` with explicit origins, plus `fetch(..., { credentials: 'include' })` on the client) so the session cookie crosses origins.

---

## Development Workflow

### Using the bundled React frontend

```bash
# Terminal 1: Start the backend
python main.py

# Terminal 2: Start the Vite dev server (hot-reload)
cd frontend && npm run dev
```

Vite serves on port 3000 and proxies `/api` requests (including WebSocket upgrades) to the backend on port 8080.

### Regenerating API types

The client's request/response types are derived from the backend's OpenAPI
schema. After any backend schema change, regenerate them:

```bash
# 1. Snapshot the backend schema to frontend/schema/openapi.json
python scripts/generate_openapi.py

# 2. Emit the typed bindings to frontend/src/api/schema.d.ts
cd frontend && npm run gen:types
```

### Gates

Before pushing frontend changes, both must pass from `frontend/`:

```bash
npm test          # vitest
npx tsc --noEmit  # type-check
```

### Building a custom frontend

1. **Start the backend** on port 8080
2. **Authenticate** via `POST /api/v1/auth/login` and keep the session cookie (`credentials: 'include'`)
3. **Initialise a session** via `POST /api/v1/session/init`
4. **Connect WebSocket** for live updates (the same cookie authenticates the upgrade)
5. **Build your UI** — call REST endpoints for actions, render state from WebSocket messages
6. **Test** — the backend validates all game rules (point limits, set wins, match completion)

### Tips

- The backend enforces all volleyball rules. Your frontend only needs to display state and send actions.
- Use the WebSocket for reactivity — don't poll the REST API.
- The `match_finished` field tells you when to disable scoring buttons.
- The `serve` field changes automatically when points are added.
- Set wins are detected automatically when a team reaches the point limit with a 2-point lead.
- Timeouts are capped at 2 per team. The backend silently ignores additional timeout requests.

### UX conventions in the bundled React UI

These behaviours are not part of the API contract — document them here so alternate frontends can match them intentionally.

- **HUD auto-hide** — the overlay controls fade out after 5 s of pointer inactivity (`resetHideTimer` in `frontend/src/hooks/useHudVisibility.ts`). Any `pointerdown` resets the timer. Useful on touch devices where an always-visible toolbar occludes the scoreboard.
- **Score button gestures** — each side of the scoreboard uses a multi-gesture button (`frontend/src/components/ScoreButton.tsx`, backed by the shared `frontend/src/hooks/useDoubleTap.ts` hook). Priority is **long-press > double-tap > single-tap**:
  - *Single tap*: `POST /api/v1/game/add-point`.
  - *Double tap*: undo the last point on that team (`add-point` with `undo: true`).
  - *Long press*: open a numeric dialog that calls `POST /api/v1/game/set-score` to pick an exact value.
  Long-press cancels the pending single/double-tap timers so only the long-press handler fires.
- **Timeout button gestures** — the timeout button on each side of the scoreboard uses the same `useDoubleTap` hook. Single tap calls `POST /api/v1/game/add-timeout`; double tap calls it with `undo: true` to revert the most recent timeout for that team.
- **Undo button** — the bottom-bar undo button maintains a bounded action history (200 entries) of points, sets, and timeouts the user has performed in this browser session. Each click pops the most recent entry and dispatches the matching `add-*` call with `undo: true`; the button is disabled when the history is empty. Reset and logout clear the history. The history is local to the React UI and is not synced across clients.
- **Set-cell long press** — long-pressing a set counter in the centre panel opens the same dialog against `POST /api/v1/game/set-sets`.
- **Swipe between scoreboard and config** — `frontend/src/hooks/useSwipeNavigation.ts` attaches touch handlers to `.app-container`. A horizontal swipe of ≥80 px with `|dy|/|dx| ≤ 0.5` switches tabs: left-swipe goes scoreboard → config, right-swipe goes config → scoreboard. Gestures whose `touchstart` target matches `DEFAULT_IGNORE_SELECTORS` (`button`, `input`, `select`, `textarea`, `a`, `label`, ARIA `button|slider|checkbox|switch|tab|menuitem`, `[contenteditable="true"]`) are skipped so taps, long-presses on `ScoreButton`, and slider drags work unchanged. `.app-container` declares `touch-action: pan-y` so the browser keeps native vertical scrolling and yields horizontal motion to us. When the overlay preview is rendered inside `.app-container`, `pointer-events: none` is applied to the iframe via `.app-container .preview-container iframe` because cross-document touch events do not bubble out of an iframe — without it, swipes that begin over the preview never reach the parent handler. The standalone `/preview` page is unaffected and keeps its iframe interactive.
- **Pre-select OID via URL** — the bundled UI resolves the initial OID from `?oid=<OID>` first, falling back to the `volley_oid` key in `localStorage`. Providing a `?oid=` value auto-connects the session (skipping the picker) and replaces any previously stored OID, so external links can force-switch which overlay this tab is controlling.
- **WebSocket reconnect** — after a non-application close, the bundled UI
  reconnects with exponential backoff plus jitter and reapplies the active
  board mode (`?c=`, `?u=&oid=`, or owner `?oid=` plus the automatically sent
  session cookie). Any `4xxx` close is terminal because retrying a bad request,
  invalid/revoked credential, or missing session cannot recover by itself.
- **Client error reporting** — uncaught errors and `window.onerror` traces are posted to `/api/v1/_log`, rate-limited and PII-redacted server-side.
