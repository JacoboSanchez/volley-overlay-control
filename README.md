# Volley Overlay Control

[![License](https://img.shields.io/github/license/jacobosanchez/volley-overlay-control)](https://github.com/jacobosanchez/volley-overlay-control)
![Python](https://img.shields.io/badge/python-3.14%2B-blue.svg)
[![CI](https://github.com/jacobosanchez/volley-overlay-control/actions/workflows/ci.yml/badge.svg)](https://github.com/jacobosanchez/volley-overlay-control/actions/workflows/ci.yml)
![Docker](https://img.shields.io/badge/docker-available-2496ED?logo=docker&logoColor=white)
![FastAPI](https://img.shields.io/badge/built%20with-FastAPI-009688.svg)
![React](https://img.shields.io/badge/react-19-61DAFB?logo=react&logoColor=black)
![TypeScript](https://img.shields.io/badge/typescript-5.x-3178C6?logo=typescript&logoColor=white)

**Volley Overlay Control** is a powerful, self-hostable application for controlling volleyball scoreboards. It bundles a touch-friendly React frontend, a FastAPI backend, and a **built-in overlay engine** into a single deployable service.

It includes 31 overlay style templates served **in-process** directly to OBS browser sources — no external overlay server or cloud account required. Complete match control — scores, sets, timeouts, and serving teams. Highly customizable and built for versatility, it is a **multi-user** app: each account signs in, manages its own scoreboards/overlays, teams, presets and match reports, while admins curate a shared global catalog of teams and presets.

---

## Screenshots

| Control UI (phone, landscape) | Control UI (phone, portrait) |
|---|---|
| ![Scoreboard control UI in landscape](docs/screenshots/02-scoreboard.png) | ![Scoreboard control UI in portrait](docs/screenshots/03-scoreboard-phone.png) |

| Sign-in page | Configuration panel |
|---|---|
| ![Sign-in page](docs/screenshots/01-init-screen.png) | ![Config panel — teams, colors, layout](docs/screenshots/04-config-panel.png) |

| Per-point classification picker (opt-in) | Cause of an opponent error (opt-in) |
|---|---|
| <p align="center"><img src="docs/screenshots/11-point-type-picker.png" alt="Scoreboard with the opt-in point-type picker open — ace, kill, block, opponent error, or quick point" width="100%"></p> | <p align="center"><img src="docs/screenshots/20-error-cause-picker.png" alt="Second step of the point-type picker, asking for the cause of an opponent error — serve, attack, reception, setting, defense, ball handling, net fault, position fault or other" width="100%"></p> |

| My overlays (`/overlays`) | Match report (`/match/{id}/report`) |
|---|---|
| ![Account overlays page listing the signed-in user's overlays with copyable OBS output URLs](docs/screenshots/05-manage-page.png) | <p align="center"><img src="docs/screenshots/08-match-report.png" alt="Match result, per-set scores, team comparison and lead chart for the selected set" width="65%"></p> |

**Match video inside the report:** when a match has a video, its report plays it at any point or timeout (see `MATCH_VIDEO_PLAYER`). The video shown here is simulated.

<p align="center"><img src="docs/screenshots/21-match-video.png" alt="Match report with the video player under the result and, beside it, the points of the set, each with its time in the video" width="85%"></p>

| Season statistics of a roster (`/teams/rosters/{id}`) | Analyst screen, for a second person |
|---|---|
| ![Statistics of a team's players across its finished matches, with a chart by match](docs/screenshots/18-roster-statistics.png) | <p align="center"><img src="docs/screenshots/19-analyst-screen.png" alt="Analyst screen on a phone: how the point was won, which player scored it, and the points still to fill in" width="60%"></p> |

| Hosted icon library (`/teams`) | Batch logo import |
|---|---|
| ![Icon library picker open over the teams page — global and personal hosted team logos with search, quota and inline upload](docs/screenshots/13-icon-library.png) | ![Import team logos dialog listing teams with external logo URLs, pre-selected for conversion into hosted library icons](docs/screenshots/14-icon-batch-import.png) |

| Public spectator page (`/follow/{public_token}`) | Admin — global configuration (`/admin`) |
|---|---|
| <p align="center"><img src="docs/screenshots/09-spectator-page.png" alt="Mobile-first spectator page with scoreboard, set chart, history and live stats" width="40%"></p> | ![Admin Administration page: the self-registration toggle and user management table](docs/screenshots/12-admin-page.png) |

**Built-in overlay styles** rendered live to OBS browser sources via `/overlay/{public_token}`. All 31 selectable styles laid out side-by-side in a single preview grid via `/overlay/{public_token}?style=mosaic`. The pair below doubles as the theme demo — full data is captured with the forced light theme (`?theme=light`), simple mode with the forced dark one (`?theme=dark`); styles without the matching palette keep their native look:

| Full match data | Simple mode (current set only) |
|---|---|
| ![Mosaic preview grid showing every overlay style with full match data](docs/screenshots/06-overlay-mosaic-full.png) | ![Mosaic preview grid showing every overlay style in simple mode](docs/screenshots/07-overlay-mosaic-simple.png) |

**Duna beach scoreboard:** a horizontal graphite bar with amber accents,
central points, pair names, sets won and a serving indicator. Select **Duna**
in the **Beach** gallery; use the bottom-centre position preset for a lower-third
placement and adjust the offset to leave a safe margin.

![Duna beach scoreboard with fictional pair names and an 18–16 score](docs/screenshots/17-overlay-duna.png)

**Set-summary recap overlay** (opt-in) fades in over the scoreboard between sets to surface the just-played set's score, point-progression chart and key stats. Ships in seven visual variants — the `brand_columns` example below pairs each team's brand-coloured column with a centre chart panel. An optional "auto-show" mode triggers the recap automatically after each set, with a configurable pre-show delay so the broadcast camera can stay on the players' reaction first.

<p align="center"><img src="docs/screenshots/10-overlay-set-summary.png" alt="Set-summary recap overlay (brand_columns variant) — Thunder Wolves 22 vs Solar Hawks 25 with point-progression chart and per-set stats" width="65%"></p>

> Captured with invented "Thunder Wolves" / "Solar Hawks" demo data — see [scripts/screenshots/](scripts/screenshots/) to regenerate.

---

## Features

### Complete Match Control
*   **Score Management**: Manage points, sets, and timeouts for both teams via REST API.
*   **Service Indicator**: Track the serving team.
*   **Side Switching**: A swap button in the scoreboard centre column mirrors the operator UI, all 31 OBS overlay styles (behind a quick fold transition) and the public spectator page — team identity, stats and the audit log never change, only the presentation. An optional auto mode (Match Rules section) follows the physical court: switch on every set change, every 7/5 combined points in beach mode, and at the deciding-set midpoint indoors; the manual button stays usable as a correction, and an undo rewinds the orientation automatically since it's derived from the live score.
*   **Undo Capability**: Step back through recent scoring actions one at a time, including set-winning points. The bottom-bar Undo button uses the server-side LIFO stack (`POST /api/v1/game/undo`) so it survives reload and is shared between concurrent clients. Double-tap a score or timeout button on the React UI for an instant team-specific undo — both paths share the same audit-log stack.
*   **Safe Multi-Operator Control**: Every state carries a monotonic revision, so the bundled UI rejects and reconciles stale concurrent writes instead of overwriting another operator's newer action. A quiet aggregate indicator appears when multiple control tabs are connected; ephemeral tab attribution never exposes the owner's account identity.
*   **Game Modes**: Support for both **Indoor** (25 points, 5 sets) and **Beach Volleyball** (21 points, 3 sets), switchable per-session from a dedicated "Match rules" config-panel section. Beach matches surface a side-switch indicator below the set pagination ("Switch sides now" pulse on the boundary point).
*   **Match Rules Editor**: Per-session, persisted across restarts. Pick best-of-1/3/5, set custom points-per-set and points-per-final-set (best-of-1 collapses both into a single input), or reset to the indoor/beach preset.
*   **Points History Strip**: When the overlay preview is hidden, the centre column shows a two-row action timeline (one row per team) sourced from the audit log. Each rally, set win, match win, timeout and manual correction renders as a chip on its team's row only — `+1`/`−1` for points and undos, a star (or struck star on undo) when a set is won, a trophy (or struck trophy on undo) when the match ends, a clock (or struck clock on undo) for timeouts, and a pencil with the new score for manual corrections. Non-adjacent timeout undoes also reconstruct the original forward chip from the post-state diff so the timeline matches what the operator saw before clicking undo. Logo + colour markers anchor each row; honours `followTeamColors` and per-team customisation overrides. Window auto-shrinks on narrow landscape phones so it never overflows the centre slot.
*   **Player Statistics (optional)**: On the **Teams** page, give a team a private player roster — one per category if you like — and choose it in the board's team settings. From then on the board asks who won each point, or whose error it was, and the match report gets a **Players** table with points, kills, aces, blocks, errors and balance, for the match or per set, and a **Top players** section with cards and charts. No time during the rally? Leave the player out and add it later from **History**, which lists the points still without one; the same list corrects mistakes, also after the match until the board is reset. To leave it to a second person, open the **analyst screen** on another device (share its link or QR code from the board's **Statistics** settings, or copy the **Analyst link** in **My overlays → Advanced**): it asks about each point while you keep the score. Each roster's **Statistics** page adds up the season: every player's totals across the finished matches, by event or dates, and match by match. It works for one team or for both. The names appear in the report for everyone who can open it; they never reach the overlay or the spectator page. Boards without a roster do not change.

### Match History
*   **Auto-archive on match end**: Every finished match is recorded as a row in the `match_reports` table (DB-backed, scoped to the owning user) with the final state, customization, audit log, and config — frozen so cosmetic edits made afterwards do not retroactively rewrite history. Browse your own reports from the account area via the server-filtered and paginated `GET /api/v1/matches`, fetch or delete one via `GET`/`DELETE /api/v1/matches/{id}`, or delete a selected group transactionally via `POST /api/v1/matches/bulk-delete`.
*   **Finding reports**: The account **Reports** page lists matches from **All scoreboards** (with a Scoreboard column) or from one. Filter by **Days** — a calendar where a click picks one day, a second click (or Shift-click) a range, and Ctrl/⌘-click adds single days (**Pick several days** on a phone) — by **Event**, by **Team** (either side, ignoring case and accents, with suggestions from your archive) and, when the listed matches are of more than one type, by **Type**. Each active filter shows as a removable chip, with **Clear filters** beside them. The event **Add matches** picker has the same filters.
*   **Print-friendly per-match report** at `/match/{match_id}/report` (designed for the browser's "Save as PDF" workflow). The summary compares the teams and shows the lead and last ten points of the selected set. Expand the details for match and set charts, key moments and errors by cause. When players are recorded, a separate section shows their statistics and lists each error with the set and score. The timeline includes the point type, error cause and player whenever recorded. Matches archived with only a result keep a compact score comparison. A match with a video link (any http/https address, set on the board's **Links** or by the owner afterwards) shows a **Watch video** button. The owner can also line the video up with the match, and then every point and timeout in the timeline opens it at that moment, on any site that accepts a time in its links. If the site can be embedded, they play in a **Match video** section right under the result instead, with the points beside the player (see `MATCH_VIDEO_PLAYER`); nothing is loaded from the video site until someone plays it. The owner can also change when the match was played (**Change date**), for a match scored later from its video. **Copy link** copies a full address (based on `OVERLAY_PUBLIC_URL` when set, otherwise the address the report was opened on), and **Print** asks whether to include the action timeline, with **Yes** and **No**. The route is gated: the owner's session cookie, an owner-minted signed share URL (`POST /api/v1/matches/{match_id}/sign-url`, HMAC-keyed by the separately persisted `MATCH_REPORT_SIGNING_SECRET`), a tournament share link (below), or fully open when `MATCH_REPORT_PUBLIC=true`.
*   **Events — one link for a chosen set of reports**: On the account **Reports** page, open the **Events** tab and choose **New event**: give it a name and tick the scoreboards whose finished matches should join on their own. Each event has one permanent share link (`/event/<token>`) that lists just its matches and opens their reports without a login — nothing else in your account is exposed, and `MATCH_REPORT_PUBLIC` is not needed. Inside an event, **Add matches** picks finished matches from all your scoreboards at once and files them under a phase in the same step (selecting matches in the report list and choosing **Add to event…** works too); the **Matches** tab shows them in the sections of the shared page, and a selection bar moves them between phases or takes them out. On the **Phases** tab, list the phases in playing order (an event without phases is a plain list; common sets such as **Group stage · Semi-finals · Final** are offered as a one-click start), mark a phase as a **Group stage, with standings** to get its standings table, and choose under **The event is won by** the phase that names the winner (the winner of its latest match, or the standings leader when it is a group stage). The shared page groups matches by phase (latest first) and can be filtered by phase, day and team; with a filter on, the header counts only the matches listed ("6 of 9 matches"), and dates follow the visitor's own date format. **Sharing and settings** holds the share link, **Add new matches automatically** (with the phase those matches are filed under) and the name. **Regenerate link** revokes the old link; deleting an event keeps its reports.
*   **Per-OID action audit log** capturing every state mutation with a compact post-state snapshot, stored as append-only database rows keyed by the per-user storage key. Exposed read-only via `GET /api/v1/audit?oid=...`.
*   **Outbound webhooks** on `set_end`, `match_end`, `timeout`, and `serve_change` events. Configure via `WEBHOOKS_URL` (single endpoint) or `WEBHOOKS_JSON` (multi-target with per-event filtering); bodies are HMAC-SHA256-signed when a secret is set.

### Advanced Customization
*   **Team Identity**: Customize team names, logos, and colors.
*   **Scoreboard Layout**: Adjust dimensions (height, width) and position (horizontal, vertical).
*   **Style-aware overlay knobs**: The Overlay section's **default / dark / light theme** control sits on its own row under the style picker and is always available, because it also drives the set-summary recap; its hint says whether the selected scoreboard style follows it too. For edge-pinned styles (`pylons`, `pylons_gradient`) that dock to the screen edges instead of following the free x/y geometry, the Position section's anchor grid becomes a **top / center / bottom** selector.
*   **Visual Effects**: Apply glossy/gradient effects.
*   **Presets**: Create, save, and load customization presets. Your own presets follow you across every scoreboard you own; admins can additionally activate global presets that all users see.

### Accounts and Overlay Management
*   **Multi-User Accounts**: Each user registers, signs in, and owns an isolated set of scoreboards, overlays, teams, presets and match reports. Sessions are HttpOnly cookies — there is no shared password or API key.
*   **Roles**: `user` and `admin`. Admins manage users, the registration toggle, the global team catalog and global presets from the in-app `/admin` page.
*   **Multi-Overlay Control**: Each account manages multiple overlays from a single instance. Overlays are keyed per user, so two accounts can independently own the same `oid`.
*   **OBS Output Tokens**: Each overlay carries an unguessable `public_token`; OBS loads `/overlay/{public_token}`, `/follow/{public_token}` and `/ws/{public_token}` — no cookie or account leaked into the URL.
*   **Internationalization**: Control UI available in **English**, **Spanish**, **Portuguese**, **Italian**, **French** and **German**, with volleyball-specific terminology per locale.

### REST + WebSocket API
*   **Session management** — initialise sessions, update match rules (`POST /api/v1/session/rules`)
*   **Game actions** — add points, sets, timeouts, change serve, reset matches; server-side undo stack (`POST /api/v1/game/undo`)
*   **Display controls** — toggle overlay visibility and simple mode
*   **Customization** — read and update team names, colors, logos
*   **History** — `GET /api/v1/matches[/{id}]` for archived match snapshots; `GET /api/v1/audit?oid=...` for the action log
*   **Real-time WebSocket** — receive instant state updates at `ws://<host>/api/v1/ws?oid=<OID>`

Every `/api/v1/*` scoreboard/control route is gated by the session cookie and per-user ownership of the `oid` — there is no Bearer path for these user routes. Auth lives under `/api/v1/auth` (register, login, logout, `GET /context`, change-password, `PATCH`/`DELETE me`, claim-admin).

For the full endpoint reference, request/response schemas, and WebSocket protocol, see [**FRONTEND_DEVELOPMENT.md**](FRONTEND_DEVELOPMENT.md).
Planned usability, functionality, and performance work is tracked in the
[improvement roadmap](docs/USABILITY_FUNCTIONALITY_PERFORMANCE_ROADMAP.md).

### Built-In Overlay Engine
*   **31 Selectable Overlay Styles**: Pre-built HTML templates rendered via Jinja2 and served directly to OBS/vMix browser sources. Available styles: `default`, `anillos`, `baseline`, `beach`, `beach_twoline`, `broadcast`, `clear_jersey`, `compact`, `corner_gradient`, `corner_jersey`, `corner_tags`, `corner_wedge`, `diagonal`, `duna`, `esports`, `glass`, `led`, `micro`, `momentum`, `neo_jersey`, `neon`, `original`, `pill`, `pylons`, `pylons_gradient`, `ribbon`, `shield`, `split`, `split_jersey`, `tablero`, `vertical`. The `corner_*` styles form the **corners** family — horizontal, corner-docked cousins of `pylons`: one chip per team pinned to a top or bottom corner (sets-won pips by the score; serve lamp and timeout bars by the team icon), with `corner_jersey` leading on a team-kit jersey icon. A meta-style `mosaic` renders every selectable style in a single preview grid via `/overlay/{public_token}?style=mosaic`.
*   **Dark/Light Overlay Theme**: A three-state appearance setting (default / dark / light) flips the card surface on styles that support it (`broadcast`, `baseline`, `neon`, `pylons`, `micro`, `led`, `momentum`, `tablero`, `anillos`, a sand variant of the graphite `duna`, and dark variants for the light-native `neo_jersey`, `clear_jersey`, `split_jersey`); "default" keeps each style's native palette. Styles whose surface *is* the team colour (e.g. `glass`) intentionally ignore the toggle on the scoreboard, but an explicit dark or light choice still themes the set-summary recap on every style. A `?theme=` query on the overlay URL (or the mosaic) pins a theme per browser source. Team accents are contrast-corrected automatically against the active surface, so a dark team colour stays legible on a dark card and vice versa.
*   **Real-Time Updates**: OBS browser sources connect via WebSocket (`/ws/{public_token}`) and receive 50ms-debounced state pushes — no polling needed.
*   **Manage Overlays From Your Account**: Create and delete overlays via `/api/v1/overlays`, surfaced in the account dashboard. Each overlay exposes an unguessable `public_token` for its OBS output; render state is persisted to disk and served immediately.
*   **Preset Themes**: Apply dark, light, esports, neo_jersey, split_jersey, or clear_jersey themes with one click.

### Single-App Deployment
*   **All-in-one**: The React control UI, Python backend, and overlay engine run as a single process from a single Docker image.
*   **Local Execution**: Run locally as a standard Python application (with optional Vite dev server for frontend hot-reload).
*   **Docker Support**: Deploy easily using a single Docker container — no nginx or reverse proxy required.

---

## Getting Started

> **Multi-user application.** This is now a full multi-user app with a
> database. The landing page is a **login** screen, and every user manages
> their own scoreboards/overlays, teams, presets and match reports.
>
> **First run:** on first start, no administrator exists yet, so the service
> logs a one-time **admin bootstrap token** (visible in `docker logs`). Open
> `/claim-admin`, paste the token, and create the first administrator. After
> that, users self-register at `/register` (an admin can disable registration
> in the admin panel), and admins manage users, the global team catalog and
> global presets.
>
> **Persistence:** SQLAlchemy + Alembic via `DATABASE_URL` — SQLite by default
> (`data/app.db`), PostgreSQL supported (`postgresql+psycopg://…`). The schema
> migrates to head automatically on startup; nothing to run by hand.
>
> **User sessions:** HttpOnly cookies — no API keys or Bearer tokens are used
> for account authentication. The session-related env vars are in the
> *Configuration* table below
> (`SESSION_SECRET`, `SESSION_TTL_HOURS`, `REGISTRATION_OPEN`,
> `ADMIN_BOOTSTRAP_TOKEN`, …). A login is not the only way to reach a board;
> see *[Sharing board control](#sharing-board-control)* below, and
> [AUTHENTICATION.md](AUTHENTICATION.md) for the full model.

### Prerequisites

*   **Python 3.14+**
*   **Node.js 22.22+** and **npm** (for building the frontend)

### Creating an Overlay

Overlays are served **in-process** — there is no external overlay server or
cloud account. Once signed in, create an overlay from your account dashboard
(or via `POST /api/v1/overlays`) — say, `mybroadcast`. Each overlay is handed
an unguessable `public_token`: point OBS at `/overlay/{public_token}` (plus the
`mosaic` preview grid via `?style=mosaic`) and it receives state updates over
WebSocket at `/ws/{public_token}`.

### Sharing board control

The person running the scoreboard is often not you. Two ways to give them the
board without giving them your account:

**Operator link (recommended).** Every overlay carries a second unguessable
token, and the dashboard shows the resulting link:

```
https://your-host/board?c=<control-token>
```

Anyone who opens it gets the full control board for **that one overlay** — no
login, no account. It cannot touch your other overlays, your teams and presets,
or your account settings. Hand it to the volunteer on the bench, bookmark it on
a courtside tablet, or paste it into a stream-deck button. Installing it as an
app from the browser ("Install app" / "Add to Home screen") creates a launcher
that opens that board directly, with no login.

To revoke it, mint a fresh token from the overlay's dashboard entry (or
`POST /api/v1/overlays/{oid}/regenerate-control-token`). **The old link stops
working immediately**, and so does any app installed from it (install the new
link again) — do this when a season ends or a volunteer moves on.
Treat the link like a password: anyone who has it can change the score.

**Public bookmark — off by default; leave it off unless you need it.** An
overlay can also opt into a permanent `?u=<username>&oid=<overlay-id>` URL,
toggled per overlay from the dashboard.

> ⚠️ Unlike the operator link, **this URL contains no secret** — anyone who
> guesses your username and overlay id gets full control of the board. Only
> turn it on when a kiosk needs a URL that survives token rotation, and only on
> a trusted network.
> [AUTHENTICATION.md §1.2](AUTHENTICATION.md#12-board-credentials--the-four-ways-to-reach-one-overlay)
> explains the trade-off and how it is enforced.

The OBS output link (`/overlay/{public_token}`) is a third, separate token. It
is **output only** — it renders the scoreboard and cannot change anything — so
it is safe to embed in a browser source or share with a streaming partner.

### Lining up a match video

Every point and timeout of a report can open the match video at its moment. The match owner sets it up once per match, after it has ended:

1. In the report or the reports list, open **Add video** (**Edit video** if it already has one), paste the link and turn on **Open the video at any point**. For a live stream, wait until its recording is available: times can move while it is live or if it is trimmed.
2. Choose where the video is. For a site that is not listed, choose **Other** and enter how it writes a time in its links.
3. Pick a moment, find it in the video and enter its time:
   - **Match start** is when **Start** was pressed on the board. It is not offered if nobody pressed it.
   - **First point scored** is the best choice then. Enter the time at which the rally *ends*, not the serve.
   - **End of set 1** is better if the first points were entered late or several at once, or if the recording starts after them. A delay in the moment you use shifts every point by as much.
4. Press **Try it**. It opens a point from late in the match, where a wrong time shows best. Adjust with **−1 s** and **+1 s**.
5. Choose whether to **Play the video inside the report**. **Video preview** shows whether the site allows it. If it does not, turn the player off and the points open the site instead.

If the times are right at first and wrong later, the recording has a cut or a pause. One time lines up the whole match, so that cannot be corrected.

Each point opens when the previous one ended. The first point of a set opens 20 seconds before it was entered, to skip the break, and so does the first point of a match without **Start**.

---

## Usage

### Running Locally

1.  **Clone the repository** and install dependencies:
    ```bash
    pip install -U pip uv
    uv sync --frozen
    ```

2.  **Build the frontend**:
    ```bash
    cd frontend && npm ci && npm run build && cd ..
    ```

3.  **Configure Environment Variables** *(optional)*:
    Create a `.env` file in the root directory or export variables in your terminal. Nothing is required for first run — the app ships with sensible defaults and persists to SQLite at `data/app.db`. Set `DATABASE_URL` to point at PostgreSQL instead of SQLite.

    ```env
    # .env file (all optional)
    # DATABASE_URL=postgresql+psycopg://user:pass@host/db
    ```

4.  **Start the Application**:
    ```bash
    python main.py
    ```
    Alembic migrates the schema to head automatically on startup. The FastAPI server starts on port 8080 (configurable via `APP_PORT`). The app is available at `http://localhost:8080/` — the front door is a **login** screen.

5.  **Claim the first admin** — On the very first start with no administrator, a one-time **bootstrap token** is logged at `WARNING` level (look in the startup output / `docker logs`). Open `/claim-admin`, paste the token, and create the first admin account. After that, users self-register at `/register` (an admin can toggle registration off), and each user creates overlays from their account dashboard (opening `/board?oid=<new-id>` while signed in also auto-registers the overlay). The overlay's OBS output is served at `http://localhost:8080/overlay/{public_token}`.

> **Tip:** For frontend development with hot-reload, run `cd frontend && npm run dev` alongside `python main.py`. Vite serves on port 3000 and proxies API calls to the backend on port 8080.

### Running with Docker

The Dockerfile uses a multi-stage build: Node.js builds the React frontend, then the result is copied into the Python image. No separate frontend container or nginx is needed.

> Requires **Docker Compose 2.24.0+**. Both shipped Compose files use the
> `env_file.required` attribute introduced in that release so `.env` can stay
> optional; legacy `docker-compose` and older v2 plugins are not supported.
>
> Deploying behind a **Traefik** reverse proxy? Use [`docker-compose.traefik.yml`](docker-compose.traefik.yml) + [`.env.traefik.example`](.env.traefik.example) instead — it publishes the app through Traefik (TLS, HTTP→HTTPS redirect, WebSocket pass-through) with no host ports, SQLite on a volume by default and an optional PostgreSQL service.

1.  Create a `.env` file (everything here is optional; Compose passes every
    entry through to the app, so advanced settings do not need a matching
    `docker-compose.yml` edit):
    ```env
    EXTERNAL_PORT=80
    APP_TITLE=MyScoreboard
    # DATABASE_URL=postgresql+psycopg://user:pass@host/db  # default: SQLite under data/
    ```
    To expose the container only to a reverse proxy on the same host, use
    `EXTERNAL_PORT=127.0.0.1:8080`.
2.  Run Docker Compose:
    ```bash
    docker compose up -d
    ```
3.  **Claim the first admin:** read the one-time bootstrap token from the
    startup log (`docker compose logs app` — logged at `WARNING`), open
    `/claim-admin`, and create the first administrator. The SQLite database,
    session/report secrets and the admin-bootstrap token file all live under
    `data/`, so persist that directory across container restarts.

### Upgrading from a single-tenant deployment

> ⚠️ **This is a clean break — there is no automatic data migration.** The
> multi-user app keys runtime data per user (`"<user_id>:<oid>"`) instead of by
> the bare overlay id, so an older single-tenant deployment's on-disk data is
> **not** carried over: pre-existing `data/overlay_state_*.json`,
> `data/audit_*.jsonl`, and the old file-based `data/matches/` archive are left
> orphaned (nothing is deleted, but the new app never reads them).
>
> To upgrade, **start from a fresh `data/` directory**: let the app create a new
> database, claim the first admin from the startup-log token, then recreate your
> users, overlays, teams and presets. An existing **teams/presets catalog** can
> be carried across with the admin JSON import (the **Teams** and **Presets**
> admin pages, or `POST /api/v1/admin/{teams,presets}/import`). In-progress
> overlay state and historical match reports are not migrated.

### Upgrading a large PostgreSQL deployment

Schema migrations run automatically on startup, inside a transaction. One
revision (`0005_perf_indexes`) adds indexes to `teams`, `team_groups`,
`icons`, `presets` and `auth_sessions`, and a plain `CREATE INDEX` briefly
locks the table against writes. For any normal deployment this is
imperceptible.

If your `teams` table is large enough that you would rather not take that
lock during a restart, create the indexes ahead of time without blocking
writes, then upgrade as usual:

```sql
CREATE INDEX CONCURRENTLY ix_teams_name      ON teams (name);
CREATE INDEX CONCURRENTLY ix_teams_is_global ON teams (is_global);
-- …and the same for the other indexed columns, if wanted.
```

`CREATE INDEX CONCURRENTLY` cannot run inside a transaction, which is why
the migration itself does not use it. The revision skips any index that is
already present — matched by name *or* by indexed column — so pre-creating
them (under these names or your own) is safe and the upgrade proceeds
normally. Rolling the revision back leaves the indexes in place rather than
dropping them, so a downgrade never destroys one you created yourself. This
is not required; it is only worth doing when the write lock would be
disruptive.

---

## Configuration

Configure the application using the following environment variables:

| Variable | Description | Default Value |
| :--- | :--- | :--- |
| `APP_PORT` | The TCP port where the application will run. | `8080` |
| `APP_TITLE` | Application title shown in the browser tab, the init screen heading and the PWA manifest. | `Volley Scoreboard` |
| `OVERLAY_PUBLIC_URL` | *(Optional)* Public base URL for overlay output links served by the built-in engine. If unset, URLs are constructed from the request's host. Its exact HTTP(S) origin is added to the default CSP `frame-src` allow-list so split-host previews work without allowing every HTTPS origin. When overlays are served from a separate origin via a reverse proxy, route `/media` (hosted icon images) to this backend on that origin too. | |
| `MATCH_GAME_POINTS` | Points needed to win a set. | `25` |
| `MATCH_GAME_POINTS_LAST_SET` | Points needed to win the last set. | `15` |
| `MATCH_SETS` | Total sets in the match (best of N). | `5` |
| `STALE_SET_THRESHOLD_MINUTES` | Minutes a single set may run before the control-UI "match looks abandoned" prompt fires on the next page load. `0` disables the prompt entirely (useful for long all-day tournaments). Negative values clamp to `0`; non-numeric values fall back to the default. | `60` |
| `ENABLE_MULTITHREAD` | If `true`, overlay state preparation and broadcasts run in the shared background executor. | `true` |
| `OVERLAY_EXECUTOR_MAX_WORKERS` | Maximum worker threads in the process-wide overlay executor. Work for one overlay stays ordered even when several workers are available. | `8` |
| `OVERLAY_EXECUTOR_MAX_QUEUE` | Additional overlay tasks accepted beyond the active worker count; callers apply backpressure when this bounded capacity is full. | `256` |
| `LOGGING_LEVEL` | Log level (`debug`, `info`, `warning`, `error`). | `warning` |
| `LOG_FORMAT` | Log output format: `text` (ANSI-coloured, for dev) or `json` (one JSON object per line, for log aggregators). | `text` |
| `LOG_FILE` | *(Optional)* Path to a rotating log file. When set, a file handler is attached alongside stdout; when unset, logs go to stdout only. | |
| `LOG_FILE_MAX_BYTES` | Rotation threshold for `LOG_FILE` in bytes. | `10485760` (10 MiB) |
| `LOG_FILE_BACKUPS` | Number of rotated log files to retain. | `5` |
| `LOG_REDACT` | If `true`, PII fields (OIDs, URLs) are redacted in log output and error reports from the SPA. | `true` |
| `SENTRY_DSN` | *(Optional)* Enables Sentry exception aggregation. Request bodies, cookies, credentials, query strings, and capability-bearing URL segments are removed from errors and sampled performance transactions before events leave the app. | *(unset → disabled)* |
| `SENTRY_ENVIRONMENT` | *(Optional)* Environment label attached to Sentry events (for example `production`). | |
| `SENTRY_RELEASE` | *(Optional)* Release identifier attached to Sentry events. | |
| `SENTRY_TRACES_SAMPLE_RATE` | Fraction of requests recorded as Sentry performance traces (`0.0`–`1.0`). Error capture does not require tracing. | `0` |
| `DATABASE_URL` | SQLAlchemy 2.0 database URL. SQLite by default; point at PostgreSQL (`postgresql+psycopg://…`) with no code change. Alembic migrates to head automatically on startup. | `sqlite:///data/app.db` |
| `SESSION_SECRET` | Secret that hardens cookie sessions. **Auto-minted and persisted to `data/.session_secret` on first start when unset.** | *(auto)* |
| `MATCH_REPORT_SIGNING_SECRET` | HMAC key for signed match-report share URLs. When unset, startup seeds it once from the current `SESSION_SECRET` (preserving existing links) and persists it separately to `data/.match_report_signing_secret`; later session-key rotations do not revoke report links. Pin it explicitly across replicas. | *(auto)* |
| `SESSION_COOKIE_SECURE` | Forces the `Secure` flag on the `vsession` cookie. By default it is set automatically when the request is served over HTTPS. | *(auto over HTTPS)* |
| `SESSION_TTL_HOURS` | Lifetime of a login session in hours. | `336` (14 days) |
| `REGISTRATION_OPEN` | Pin self-service registration at `/register` open (`true`) or closed (`false`). When unset, registration is open only until the first admin is claimed, then closes automatically. DB-backed once toggled; admins manage it from the `/admin` page. | _(unset — auto-close after first admin)_ |
| `ADMIN_BOOTSTRAP_TOKEN` | First-admin bootstrap token. When unset, a one-time token is minted on first start, logged at `WARNING`, and persisted to `data/.admin_bootstrap_token` (mode `0600`). Set it explicitly to pin a known value. See [AUTHENTICATION.md](AUTHENTICATION.md). | *(auto)* |
| `TRUSTED_HOSTS` | Comma-separated allow-list of hostnames the app accepts in the `Host` header. Wildcard subdomains (`*.example.com`) supported. Requests outside the list are rejected with HTTP 400 before any handler reads `request.base_url`. See [AUTHENTICATION.md](AUTHENTICATION.md) §6.2. | *(unset → no enforcement)* |
| `CORS_ALLOWED_ORIGINS` | Comma-separated allow-list of origins permitted to call the API cross-origin. `*` is rejected (credentialed API; explicit origins only). Default: same-origin only. See [AUTHENTICATION.md](AUTHENTICATION.md) §6.3. | *(unset → no CORS)* |
| `REMOTE_CONFIG_URL` | URL to a remote JSON file with non-account configuration fetched on startup. Values it returns override the local environment (a few bootstrap settings excepted — see *Remote Configuration*), so the fetch is SSRF-guarded and never follows redirects. | |
| `REMOTE_CONFIG_ALLOW_PRIVATE_IPS` | If `true`, allows a `REMOTE_CONFIG_URL` whose host resolves to a private / loopback / link-local IP. Default `false` — such sources are refused with a logged error, since whatever answers gets to set most of this app's configuration. Set it when the config lives on a trusted internal host, e.g. a Compose sidecar. | `false` |
| `CUSTOMIZATION_CACHE_TTL_SECONDS` | Single knob overriding the TTL (seconds) of both customization caches. When unset, the GameService cache defaults to `5` and the Backend cache to `60`. | *(per-cache defaults)* |
| `APP_DEFAULT_LOGO` | URL of the fallback team logo used when a team has none configured. | *(flaticon volleyball icon)* |
| `DEFAULT_TEAM_LOGO` | Logo path baked into a blank in-process overlay state (used by the built-in overlay server when an overlay is created). | `/static/images/default_volleyball.svg` |
| `SET_SUMMARY_DEFAULT_STYLE` | Default style of the between-sets summary panel. | `brand_ledger` |
| `OVERLAY_LOCALE` | Fallback locale for overlay rendering when neither the `?lang=` query parameter nor a persisted overlay locale is present. | *(browser/`en`)* |
| `APP_RELOAD` | Development only: if `true`, runs uvicorn with auto-reload. | `false` |
| `WEBHOOKS_URL` | *(Optional)* Single outbound webhook endpoint. POSTed JSON `{event, oid, ts, state, details}` on `set_end`, `match_end`, `timeout`, `serve_change`. | |
| `WEBHOOKS_SECRET` | *(Optional)* Shared secret for HMAC-SHA256 signing of single-URL webhook bodies. Sent as `X-Webhook-Signature: sha256=<hex>`. | |
| `WEBHOOKS_EVENTS` | *(Optional)* CSV subset of events the single-URL webhook should receive. | *(all events)* |
| `WEBHOOKS_TIMEOUT_S` | *(Optional)* POST timeout in seconds for the single-URL webhook (`WEBHOOKS_JSON` targets carry their own `timeout_s`). Must be greater than `0`. | `5` |
| `WEBHOOKS_JSON` | *(Optional)* JSON list of webhook targets, e.g. `[{"url":"…","secret":"…","events":["set_end"],"timeout_s":5}]`. Takes precedence over `WEBHOOKS_URL`. | |
| `WEBHOOKS_ALLOW_PRIVATE_IPS` | If `true`, allows webhook targets whose host resolves to private / loopback / link-local IPs. Default: `false` — such targets are rejected with a logged warning to block accidental SSRF (`http://localhost/admin`, cloud metadata at `169.254.169.254`, etc.). Trusted-LAN deployments that need to call internal receivers opt in here. | `false` |
| `MATCH_REPORT_PUBLIC` | If `true`, `/match/{id}/report` is reachable by anyone, with no cookie or signed URL required. When unset, the report is reachable only by its owner's session cookie or an owner-minted signed share URL. | `false` |
| `MATCH_VIDEO_PLAYER` | The player that shows the match video inside the report. `true`: it starts on for each match with a video that can be embedded. `false`: it starts off. Either way the owner decides for each match in **Edit video**, and that choice stays when the variable changes. `disabled`: there is no player in any report and the form does not offer it. The report's CSP allows only the site of its own video; with a custom `SECURITY_CSP`, add the sites to its `frame-src` (`media-src` for video files). | `true` |
| `METRICS_ENABLED` | Expose Prometheus metrics at `/metrics`. Set `false` to return 404. | `true` |
| `METRICS_TOKEN` | *(Optional)* Require `Authorization: Bearer <token>` on `/metrics`. Compared in constant time; never accepted in the query string. | *(unset → open)* |

Rarely-needed knobs (auth rate limiting, security response headers, audit-log
retention, WebSocket hub limits, webhook retries, preset caps, list-endpoint
paging via `LIST_DEFAULT_LIMIT` / `LIST_MAX_LIMIT`, expired-login-row sweeping
via `AUTH_SESSION_SWEEP_INTERVAL_SECONDS`, idle game-session eviction via
`SESSION_TTL_SECONDS` — not to be confused with `SESSION_TTL_HOURS`, the
login-cookie lifetime) are documented in the **Advanced tuning** section of
[`.env.example`](.env.example).

<br>

### Accounts, Teams and Presets

Teams and presets are stored in the database, not in environment variables:

*   **Teams** — A global catalog (curated and activated by admins) plus each
    user's own custom teams, organised into groups. Users work with
    `/api/v1/teams/catalog`, `/teams/mine/custom`, and `/my/groups…` (their own
    groups plus the admin-published ones). Admins manage the catalog under
    `/api/v1/admin/teams…` and `/admin/team-groups…`.
*   **Presets** — A user's own customization presets follow them across all
    of their scoreboards; admins can additionally activate global presets that
    every user sees. Users work with `/api/v1/customization/presets`
    (`GET`/`POST`/`DELETE {slug}`); admins manage globals under
    `/api/v1/admin/presets…`.
*   **Teams for other tools** — `GET /api/teams/<token>` returns the teams of
    an overlay's owner as a catalog JSON document, where `<token>` is the one
    in that overlay's output link (`/overlay/<token>`). Add
    `?group=<name or id>` to get only one of the owner's groups. Hosted logos
    come as absolute URLs. The token is read-only: it cannot drive the
    scoreboard, but anyone who has the output or spectator link can read the
    team list with it.
*   **Import/export** — On the Team catalog page, admins can download a
    gzip-compressed, versioned JSON backup (`team-catalog.json.gz`) and choose
    whether to embed hosted logos. Import accepts both compressed backups and
    plain `.json` files, previews name conflicts, and offers **Replace**,
    **Save with another name**,
    or **Replace all** before changing the catalog. The legacy API payloads
    remain available for migration tooling: teams use the `APP_TEAMS` shape and
    presets use `APP_THEMES`; neither is a runtime environment variable.
*   **Icon library** — Team logo images can be hosted by the app itself
    instead of pointing at external URLs. Admins manage global icons on
    `/admin/teams`; every user has a personal library on `/teams`
    (`ICONS_MAX_PER_USER`, 50 by default). Uploads are resized to fit
    `ICONS_MAX_DIM` (512 px) and re-encoded to WebP server-side. The team
    editors' *Logo* field offers a **Library** picker next to the plain URL
    input, and both teams pages include an **Import team logos** tool that
    downloads existing external logo URLs into the library and repoints the
    teams. API: `/api/v1/icons…` (personal) and `/api/v1/admin/icons…`
    (global).

#### Data directory and backups

The database holds accounts, teams, presets, match reports and icon
*metadata*, plus the live runtime state — each overlay's current scoreboard,
its session flags and its action audit log. The `data/` directory is part of
the application state too: icon images live in `data/media/icons/` (served
from the public `/media` mount) and the generated secrets (`.session_secret`,
…) are files there.

*   **Default (SQLite)** — accounts live in `data/app.db` and runtime state
    in `data/runtime.db` next to it (a separate file so live scoring never
    waits on an account write), so backing up the `data/` directory (the
    `overlay_data` volume in the Docker setups) captures everything in one
    place. Stop the app or use `sqlite3 … .backup` for a consistent copy:
    `runtime.db` runs in WAL mode, so copy its `-wal`/`-shm` files with it.
*   **PostgreSQL** — runtime state lives in the same database (`runtime_*`
    tables), so a `pg_dump` captures every scoreboard and audit log; back up
    the `data/` directory as well for icon images and secrets. Restoring
    only the database leaves teams pointing at missing icon files (the UI
    falls back to the team initial; re-upload or re-run the logo import to
    heal).
*   **Upgrading from a release that kept runtime files** — on first start
    the app imports every `data/overlay_state_*.json`,
    `data/session_meta_*.json` and `data/audit_*.jsonl[.N]` into the
    database and renames each to `*.imported`. Nothing is deleted; remove
    the `*.imported` files once you are happy with the upgrade.

#### Team import/export JSON (`APP_TEAMS` shape)
```json
{
    "Local": {
        "icon": "https://cdn-icons-png.flaticon.com/512/8686/8686758.png",
        "color": "#060f8a",
        "text_color": "#ffffff"
    },
    "Visitor": {
        "icon": "https://cdn-icons-png.flaticon.com/512/8686/8686758.png",
        "color": "#ffffff",
        "text_color": "#000000"
    }
}
```

#### Preset import/export JSON (`APP_THEMES` shape)
```json
{
    "Change position and show logos theme": {
        "Height": 10,
        "Left-Right": -33.5,
        "Logos": true
    },
    "Change only game status colors": {
        "Game Status Color": "#252525",
        "Game Status Text Color": "#ffffff"
    }
}
```

### Overlay serving

Overlays are served in-process. The OBS capability URLs
(`/overlay/{public_token}`, `/follow/{public_token}`, `/ws/{public_token}`) are
public-by-design entry points that OBS and spectators load — they're addressed
by an unguessable per-overlay `public_token`, never the raw oid.

See [AUTHENTICATION.md](AUTHENTICATION.md) for the full route inventory.

### Remote Configuration
Import non-account configuration from an external resource via `REMOTE_CONFIG_URL`. The application fetches this JSON file on startup and its values override the local environment. (Teams and presets are no longer sourced remotely — they live in the database; see *Accounts, Teams and Presets* above.)

A few settings are read from the local environment only, because they are needed before or independently of the fetch: `DATABASE_URL`, the cookie `SESSION_SECRET`, `ADMIN_BOOTSTRAP_TOKEN`, `TRUSTED_HOSTS`, `CORS_ALLOWED_ORIGINS` and `LOG_REDACT`. Set those in `.env` or Compose.

Because whatever answers gets to set most of this app's configuration — including the match-report signing key, `METRICS_TOKEN`, the `MATCH_REPORT_PUBLIC` gate, the webhook destination match state is POSTed to, and the `OVERLAY_PUBLIC_URL` origin that widens the CSP `frame-src` — the fetch is guarded like an outbound webhook: redirects are never followed (point the variable at the final URL), and a host resolving to a private / loopback / link-local address is refused unless you set `REMOTE_CONFIG_ALLOW_PRIVATE_IPS=true`. Set that flag if your config source is an internal host such as a Compose sidecar; when a fetch is refused the app logs an error and falls back to the local environment.

### Available Endpoints

| Endpoint | Description |
| :--- | :--- |
| `/` | Account dashboard (React SPA; redirects to `/login` when unauthenticated) |
| `/login` · `/register` · `/claim-admin` · `/admin` | SPA routes for sign-in, self-registration, first-admin claim, and the admin panel |
| `/board?oid=X` | Scoreboard / control screen (SPA route, scoped to the signed-in user) |
| `/api/v1/...` | REST API (see [FRONTEND_DEVELOPMENT.md](FRONTEND_DEVELOPMENT.md)) |
| `/api/v1/auth/...` | Account auth: `register`, `login`, `logout`, `GET context`, `change-password`, `PATCH`/`DELETE me`, `claim-admin`. |
| `/api/v1/admin/users` | Admin user management (create with temp password, reset-to-temp, set role/active, delete) plus the registration toggle. |
| `/api/v1/overlays` | Manage the signed-in user's overlays (list/create/delete; each carries a `public_token`). |
| `/api/v1/app-config` | Runtime SPA bootstrap config (currently `{ title }`). Used by the SPA on load. |
| `/api/v1/_log` | `POST` endpoint for SPA client-side error reports. Rate-limited per peer IP; unauthenticated by design. |
| `/api/v1/ws?oid=X` | WebSocket for real-time state updates (frontend; cookie-authenticated). |
| `/api/v1/session/video?oid=X` | `POST` — set or remove (`null`) the public video link of the match on the board, before or during the match. Owner or control link only, not the public bookmark. |
| `/api/v1/session/rules?oid=X` | `POST` — update match rules (`mode` indoor/beach, `points_limit`, `points_limit_last_set`, `sets_limit`, `reset_to_defaults`). Backs the React config panel's "Match rules" section. |
| `/api/v1/audit?oid=X[&limit=N]` | `GET` — recent records from the per-OID action audit log (default `limit=100`, max `1000`). |
| `/api/v1/audit/consistency?oid=X` | `GET` — rebuild the match from the audit log and list any field where it disagrees with the live scoreboard. |
| `/api/v1/matches[?oid=X]` | `GET` — list the user's archived match reports with owner-scoped OID/mode/date filters, stable sorting and `limit`/`offset` paging. `not_in_tournament=<id>` leaves out the matches one of the caller's tournaments already holds; `tournament_id=<id>` keeps only those of one, `no_tournament=true` only those in none (the two together are a 422); `team=<text>` matches part of either team's name, ignoring case and accent composition; `ended_in=<from>,<to>` (repeatable, Unix seconds) keeps several separate time windows. |
| `/api/v1/matches/days` | `GET` — distinct local calendar days containing the user's archived matches (optional OID/mode/`not_in_tournament`/`tournament_id`/`no_tournament`/`team` filters). |
| `/api/v1/matches/facets[?oid=X]` | `GET` — the match modes and team names found among the user's archived matches; backs the Type filter and the team suggestions. |
| `/api/v1/matches/bulk-delete` | `POST` — transactionally delete up to 100 selected reports owned by the caller. |
| `/api/v1/matches/{match_id}` | `GET`/`PATCH`/`DELETE` — full archived match snapshot, edit its public video link and timing, or delete it. |
| `/api/v1/matches/{match_id}/video` | `GET` — the match's video, plus the moments used to line it up with the match. |
| `/api/v1/matches/{match_id}/date` | `PUT` — move the match to another start time; durations and video times stay. |
| `/api/v1/matches/{match_id}/sign-url` | `POST` — owner mints an HMAC-signed share URL for the printable report. |
| `/api/v1/tournaments[/{id}]` | `GET`/`POST`/`PATCH`/`DELETE` — the user's events (called *tournaments* in the API): named sets of their match reports with a permanent share link, optional phases, auto-add scoreboards and the phase automatically added matches are filed under. `POST` can create the phases in the same request. |
| `/api/v1/tournaments/{id}/matches[/remove\|/phase]` | `POST` — add matches (optionally under a `phase_id`), remove them, or file them under a phase. |
| `/api/v1/tournaments/{id}/regenerate-token` | `POST` — mint a new share link, revoking the old one. |
| `/api/v1/game/amend-point` | `POST` — correct how a recorded point was won, or by whom, until the board is reset. Body: `{"ts", "point_type"?, "error_type"?, "player_id"?}`. The score does not change; a finished match's report is corrected too. |
| `/api/v1/game/undo` | `POST` — pop the last forward `add_point`/`add_set`/`add_timeout` from the audit log and reverse it. Returns 200 with `success=false` and `message="Nothing to undo."` when the log is empty. |
| `/match/{match_id}/report` | `GET` — print-friendly HTML match report. Reachable by the owner's session cookie, an owner-minted signed URL, an event share link, or by anyone when `MATCH_REPORT_PUBLIC=true`. |
| `/event/{share_token}` | `GET` — public event page: the event's matches grouped by phase (filterable by phase, day and team), group-stage standings and the champion / leader, with links to the reports. |
| `/overlay/{public_token}` | Overlay HTML for OBS browser sources (built-in engine; no cookie). `?style=mosaic` renders a preview grid of every selectable style. |
| `/follow/{public_token}` | Public mobile-first spectator page (no cookie). |
| `/ws/{public_token}` | WebSocket for OBS browser sources (overlay state broadcast; no cookie). |
| `/api/state/{public_token}` | `GET` — the overlay's current state as JSON (teams, colours, logos, score): the document `/ws/{public_token}` sends, for integrations that only need a one-off read (no cookie). |
| `/api/teams/{public_token}[?group=X]` | `GET` — the overlay owner's teams as a team catalog JSON document (no cookie). `group` narrows it to one of the owner's groups by name or id. |
| `/api/themes` | List preset overlay themes (public). |
| `/metrics` | Prometheus exposition. Open by default for backwards compatibility; disable with `METRICS_ENABLED=false` or require a bearer token with `METRICS_TOKEN`. |
| `/health` | Health check endpoint. Returns `200 OK` with a timestamp. |

For a full audit of every route and its authentication requirements, see
[AUTHENTICATION.md](AUTHENTICATION.md).

---

## Troubleshooting

| Issue | Solution |
| :--- | :--- |
| App won't start | Check logs for errors (Alembic runs migrations on startup). Ensure the `data/` directory is writable. |
| Overlay not updating | Ensure the overlay exists and try calling `POST /api/v1/session/init` again. |
| Docker container crashes | Check logs with `docker-compose logs app`. Ensure all environment variables in `.env` are properly formatted (especially JSON values). |
| Can't sign in on first run | No administrator exists yet. Check the startup log / `docker logs` for the one-time bootstrap token (logged at `WARNING`), then claim the first admin at `/claim-admin`. The token is also persisted to `data/.admin_bootstrap_token`. |
| Overlay not receiving updates | Confirm the overlay exists (create it from your account dashboard if needed) and that OBS is pointed at its `public_token` URL (`/overlay/{public_token}`). Check that `overlay_templates/` exists. |

---

## Contributing

Contributions are welcome! Here's how to get started:

1.  **Fork** the repository and create a feature branch.
2.  **Install dependencies** and ensure tests pass:
    - Backend: `uv sync --frozen && uv run pytest tests/`
    - Frontend: `cd frontend && npm ci && npm test`
3.  **Follow existing patterns** — see [DEVELOPER_GUIDE.md](DEVELOPER_GUIDE.md) for architecture and conventions.
4.  **Submit a Pull Request** against the `dev` branch with a clear description of your changes.

---

## License

This project is licensed under the **Apache License 2.0**. See the [LICENSE](LICENSE) file for details.

---

## Disclaimer

This software was developed as a personal project and is provided **as-is**. It was built iteratively and may lack comprehensive error handling.

> [!CAUTION]
> **Security Warning:** Although the app uses per-user accounts with HttpOnly cookie sessions, it was built for trusted, small-scale use. **Do not expose this application directly to the internet without additional security measures** (HTTPS termination, `TRUSTED_HOSTS`, a strong `SESSION_SECRET`, and a locked-down registration policy).

**Use at your own risk.**
