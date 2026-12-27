# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and the project follows [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

**This file covers the current major (7.x) and the unreleased work in
progress.** Older releases are in
[`docs/CHANGELOG-archive.md`](docs/CHANGELOG-archive.md); the release
workflow moves a superseded major there automatically. Every change is
written into `## [Unreleased]` below; nothing is ever appended to the
archive by hand.

## [Unreleased]

### Added

- **Link to the match video.** A match can carry a public link to its video,
  on any platform. The owner and anyone with the control link can set it
  before or during the match, at the top of **Links** (in the settings and
  behind the share button). When the match ends it moves to the match report,
  which shows a **Watch video** button, and **Reset** leaves the field empty
  for the next match. After that only the owner can add, change or remove it: from the
  reports list, from the report itself or from the board until it is reset.
  The public bookmark of a board only shows the link, because its address can
  be guessed.
- **Open the match video at any point.** The owner can line up the video with
  the match (**Edit video**), and every point and timeout in the report's
  timeline then opens the video where it begins: when the previous one ended,
  or 20 seconds before the first point of a set, to skip the break.
  Presets for YouTube, PeerTube, Twitch, Vimeo, Dailymotion and plain video
  files fill in how the site writes a time in its links, and any other site can
  be set up with the parameter name, the time format and its place in the link.
  The next video starts with the same settings.
- **Watch the match video inside the report.** A **Match video** section right
  under the result has the player and, beside it or, on a phone, below it, the
  points and timeouts of the match: picking one plays it, and there are buttons
  for the previous and the next one. It takes the place of the **Watch video**
  button and of the timeline at the end, which is still there on paper. The address of the player
  is filled in for YouTube, PeerTube and video files, and for any other site
  the owner can paste the one it offers for embedding. **Edit video** has the
  switch and a preview. Nothing is loaded from the video site until someone
  plays it. The new `MATCH_VIDEO_PLAYER` variable decides whether the
  player starts on for each match (`true`, the default), starts off (`false`)
  or is not available at all (`disabled`). Videos lined up before this change
  keep opening on their site until the owner saves them again.
- **Change the date of a match report.** The owner can set when a match was
  played (**Change date**, in the report and in the reports list), for example
  after scoring it later from its video. The whole report moves to that date,
  also in the filters and events, and keeps its duration and its video times.

### Changed

- Timeouts in the report's timeline show the team's name instead of its number.
- The match report screenshot in the docs shows the owner's new **Change date**
  and **Add video** buttons.

### Fixed

- A match ended by typing in its final score or by lowering the number of
  sets, which creates no report, no longer offers the previous match's report
  as its own.
- Undoing a mistaken point, timeout or set more than a few seconds later no
  longer also removes the team's previous one from the match report.

## [7.9.1] - 2026-12-24

### Changed

- Player positions in the rosters use the names volleyball uses in Spanish,
  Italian, French and German, such as **Colocador**, **Schiacciatore**,
  **Central** and **Zuspieler**.

## [7.9.0] - 2026-12-23

### Added

- **Light theme for the menu, sign-in and account pages.** They were always
  dark; now they follow the browser, or stay light or dark if you choose so
  under **Account → Preferences → Theme** or with the button on the sign-in
  page. The choice is saved per browser and is separate from the control
  board's own theme.
- **Player rosters.** The Teams page has a new **Player rosters** block with
  optional lists of players (number, name, position, available or not) for
  your own teams and for global ones. Only you see them. A team can have one
  per category, players can be pasted as a list ("7 Marta Ruiz" per line), and
  **Collect player statistics** turns a roster off without deleting it. If the
  team is deleted the roster stays, marked **Team deleted**, and can be moved
  to another team.
- **Record who scored each point.** When a team on the board has a player
  roster, its settings card offers it (**Player roster**), picked for you when
  the team has only one. From then on, after the point type the board asks
  which player scored, or which rival made the error if that team has a
  roster too. **Unassigned** and **Quick point** are always there. **Record
  the player**, in the Stats section, turns the question off on one device.
  Boards without a roster work as before.
- **Correct points already recorded.** When the board records point types or
  players, tap a point in **History** to change its type or player; the score
  stays. **Points without a player** lists every point of the match still
  waiting for one, so they can be filled in during a timeout or once the
  match is over: until the board is reset, its report is corrected too. Also
  as `POST /api/v1/game/amend-point`.
- **More charts in the match report.** A new **Teams in detail** section
  compares both teams by set and by stretch of the set: points per set by how
  they were won, points at the start, middle and end of the sets, reception
  efficiency per set, and own errors by cause. Each chart appears only when
  the match recorded what it needs.
- **Top players in the match report.** For each team with recorded players:
  who led in points, kills, aces, blocks, balance and the end of the sets, how
  the top scorers added up their points through the match, and every scorer's
  points by set.
- **Player statistics in the match report.** A new **Players** section has one
  table per team with recorded players: points, kills, aces, blocks, errors and
  balance, for the match or for one set, with what was left unassigned. The
  timeline names the player of each point, and the CSV gains `player_number`
  and `player_name`. The match keeps its own copy of the names, so editing the
  roster later does not change it. Matches without players look as before.
- **Choose a roster on the board (API).** `GET /api/v1/board/rosters` lists the
  owner's rosters a board can use and `PUT /api/v1/board/rosters` sets the one
  of each team, or none. It works with the shared control link, so whoever
  runs the board can read the players of the owner's rosters. Changing a team's name
  takes its roster off. The board state carries `team_1.roster_id` and
  `team_2.roster_id`; the overlay output carries nothing about rosters.
- **Record who played the point (API).** `POST /api/v1/game/add-point` accepts
  `player_id` with a `point_type`: the player who won the point or, for
  `opp_error`, the opponent who made the error. The audit log keeps the
  player's number and name, so later roster edits do not change recorded
  matches. If the player is no longer in the roster the point still counts,
  without a player.
- **Analyst screen.** A second person can record how each point was won and by
  whom from another device while someone else keeps the score. It asks about
  one point at a time, on one screen with large buttons, lists the points
  still to fill in and corrects the latest ones; it cannot change the score.
  In the **Statistics** settings of a board with a player roster, share its
  link through the device's own menu, copy it or show it as a QR code; it is
  also in **My overlays → Advanced**. It needs no login and carries the same
  key as the control link. On the scoreboard, turn **Record the player**
  off to keep tapping points without being asked.
- **Season statistics per player.** Each roster on the Teams page has a new
  **Statistics** page that adds up every finished match it was used in:
  matches, points, points per match, kills, aces, blocks, errors and balance
  of each player. Filter by event or by dates, sort by any column, and choose
  a player to follow match by match, in a chart and in a table with links to
  the reports. Players who left the roster keep their numbers.
- **Statistics of a roster across matches (API).**
  `GET /api/v1/my/rosters/{id}/stats` returns the archived matches a roster
  was used in, with what each player did in every one and the tournaments they
  belong to. Correcting a point or deleting a match shows there at once.
- **Player rosters API.** `GET`/`POST /api/v1/my/rosters` and
  `PATCH`/`DELETE /api/v1/my/rosters/{id}` keep optional player lists
  (number, name, position, available) for any team the user can see, global
  catalog teams included. Rosters are private to their owner. A team can have
  several, told apart by a category label. Deleting a team keeps its rosters,
  which can then be moved to another team, and replacing the global catalog
  reattaches them by team name. Migration `0012_player_rosters` (two new
  tables) runs automatically on start.
- **Setting and defense errors.** Two new causes of an opponent error,
  **Setting error** and **Defense error**, on the board, the analyst screen,
  the spectator page and the match report; also as `error_type` `set_error`
  and `defense_error` in `POST /api/v1/game/add-point` and
  `POST /api/v1/game/amend-point`. Points already recorded keep their cause.

### Changed

- **The public match history follows the browser's light or dark theme**, like
  the match report, instead of always being dark.
- Refreshed the README screenshots of the sign-in and account pages.
- Redesigned the single-match report with a team comparison, a selectable
  set chart and the last ten points. Expand the details to compare errors
  by cause, inspect player statistics when available and follow each point
  in the timeline. Updated the README screenshot and all six translations.
- The question about the cause of an error now explains when a failed
  reception is an ace: when the serve caused it.
- Added a README screenshot of the causes of an opponent error.
- **Frontend (runtime):** added `uqr` `0.1.3`, a QR code encoder without
  dependencies, downloaded only when a code is shown.
- The README screenshot of **My overlays** shows the sharing and OBS links
  again.
- Added README screenshots of the season statistics of a roster and of the
  analyst screen.
- Refreshed the README screenshot of the logo import, whose Teams page now
  shows the player rosters.
- The demo names in the README screenshots of the Administration page and the
  Duna scoreboard are now English, like the rest.

### Fixed

- Correcting both scores by hand no longer counts the score between the two
  edits as a lead or a comeback in match reports and live overlay statistics.
- The bars of the match report now show in a printout or PDF. Browsers left
  them out unless background graphics were turned on.
- Keyboard shortcuts no longer act behind the point-type picker. Pressing the
  other team's key there scored the half-answered point for that team.

## [7.8.0] - 2026-12-19

### Added

- **Events: share a chosen set of match reports with one link.** The
  account Reports page has a new **Events** tab. **New event**
  asks for a name and the scoreboards to follow. Each event has a permanent public
  page at `/event/<token>` that lists only its matches and opens their
  reports without a login. It does not need `MATCH_REPORT_PUBLIC` and does
  not reveal an overlay's output token. **Regenerate link** revokes the old
  link; deleting an event keeps its reports.
- **Managing an event.** An opened event has three tabs.
  **Matches** lists its matches in the sections of the shared page; **Add
  matches** picks finished matches from all your scoreboards at once
  (filterable by scoreboard and, on a calendar of the days with matches, by day; hiding the ones already in) and files
  them under a phase in the same step, and a selection bar moves matches to
  another phase or takes them out. **Phases** orders the phases and chooses
  the winner; while an event has no phases it offers common sets (Group
  stage · Semi-finals · Final, Semi-finals · Final, Regular season) as a
  one-click start. **Sharing and settings** holds the share link, automatic
  adding, the name and deletion. Selecting matches in the report list and
  choosing **Add to event…** still works, and can file them under a
  phase too. A change the server rejects says why (a duplicate phase name,
  the event limit, …) instead of a generic error.
- **Event phases.** An event can define ordered phases (Group
  stage, Semi-finals, Final, …). Each phase is either **Matches only** or a
  **Group stage, with standings** (any number of them), which shows a
  standings table on the shared page. **The event is won by** picks
  at most one phase: its latest match names the **Champion**, or, when that
  phase is a group stage, the top of its standings is the **Leader**.
- **Shared event page.** Matches are grouped by phase, latest phase
  first, as cards with the per-set scores. The header shows the dates and
  the number of teams, matches and sets played; visitors can filter by
  phase, day and team. The day filter is a calendar of the months played
  in, where only days with matches can be chosen. The page is titled with
  the event's name alone. Group stages get a standings table (played, won,
  lost, sets, points, points ratio), where teams are matched by name.
  The calendar offers the days that have a match under the phase and team
  already chosen, a day without matches in the link is ignored, and filters
  that leave nothing show a **Clear filters** link. Match times are shown in
  the visitor's own time zone, as on the match report. The team filter is
  applied with a **Filter** button rather than on selection. With a filter
  on, the header's dates, teams and sets describe only the matches listed,
  and the match count says out of how many (“6 of 9 matches”). The header's
  dates and the chosen day are written in the visitor's own date format,
  like the match times (12/13/2026 in US English, 13/12/2026 in Spanish).
- **Event links stay private.** A report opened from an event sends
  `Referrer-Policy: no-referrer` and `X-Robots-Tag: noindex`, like the event
  page, and printing it no longer prints the share token in the page
  address.
- **Event editing, keyboard and screen readers.** Escape in the day calendar
  closes the calendar, not the dialog around it; focus stays on a sensible
  control after choosing a day, emptying an event or applying a phase set;
  each match checkbox is named after its match; and on phones every match
  table keeps its **Select all**. Changing a filter in **Add matches**
  clears the selection. If the event could not be re-read after a change,
  further changes are held back until it loads again, so a save can no
  longer overwrite phases with an outdated list.
- **More filters on the report list and in Add matches.** The day picker
  now selects one day, a range (click a second day, or Shift-click) or
  several single days (Ctrl/⌘-click, or **Pick several days** on a phone).
  With two or more scoreboards the report list opens on **All
  scoreboards** (with a Scoreboard column) instead of the first one; a link
  that names a scoreboard still opens on it.
  The report list can also be filtered by **Event** (any, one of yours, or
  not in an event) and by **Team** (either side, with suggestions from your
  archived matches); each active filter shows as a removable chip, with
  **Clear filters** beside them. The **Type** filter is shown only when the
  matches of the chosen scoreboards span more than one type, lists only those types, and no longer
  resets the chosen days. **Add matches** gets the same Days, Team and Type
  filters, an Event column, and a **Show** choice (not in this event, not
  in any event, all matches) in place of the hide tick box.
  `GET /api/v1/matches` and `/matches/days` accept `tournament_id`,
  `no_tournament` and `team`, `/matches` also a repeatable `ended_in`, and
  the new `GET /api/v1/matches/facets` lists the match types and team
  names in the caller's archive. Team search ignores case and accents'
  encoding, and stays fast on large archives: each archived match now
  stores its two team names in their own columns. A `team` term over 200
  characters matches nothing, and `tournament_id` together with
  `no_tournament=true` is rejected (`422`).
  Calendar days are announced with their full date and whether they have
  matches; the Scoreboard column and pills show the scoreboard's name as
  the filter does; a filter chosen for an event that is later deleted is
  dropped.
- **Auto-add.** An event can follow scoreboards so every match that
  finishes on them joins it automatically, filed under the phase chosen in
  **File them under** (none by default; a phase set chosen on the Phases
  tab starts with its first phase). Move it on as the event advances.
- New owner API under `/api/v1/tournaments` (the API and the database call
  events *tournaments*); each phase carries `is_group`, `decides_winner`
  and `auto_add_target` flags. `GET /api/v1/matches` summaries
  now include the `tournaments` each match belongs to, and it and
  `GET /api/v1/matches/days` accept `not_in_tournament=<id>` to leave out
  the matches an event of the caller's already holds. Reports opened
  from an event page link back to it, and their copy-link and CSV
  download keep working for the recipient.

### Changed

- **Redesigned match report.** `/match/{id}/report` now opens with the
  result at a glance (teams, sets, per-set scores, duration, total points)
  and adds: who led the scoreboard (share of rallies each team was ahead),
  a head-to-head table (total points, points on serve, reception
  efficiency, best run, biggest lead, timeouts), one lead chart for the
  whole match with set dividers and timeout marks, a card per set with a
  rally-by-rally point strip, and — when points were tagged — how each team
  won its points. It replaces the set-by-set table, the per-set score
  charts and the serve/receive and point-type highlight cards; the
  remaining highlights are now **Key moments**. A match archived without a
  point-by-point log shows only the result and a reduced head-to-head, and
  no empty sections. Reports opened from an event also show the match's
  phase and links to other matches of that event. Signed links, CSV
  export, the action timeline, printing on a light palette and the six
  languages work as before.
- The report and the shared event page follow the reader's light or
  dark colour scheme and share one look.
- Database migrations `0008_tournaments` (four tables),
  `0009_tournament_phase_kinds` (two phase columns) and
  `0010_tournament_auto_add_phase` (one phase column) and
  `0011_match_report_team_names` (four team-name columns on archived
  matches, filled for existing ones) run automatically on startup.
- **Printing a report asks Yes or No.** The “Include the action timeline in
  the printout?” question is now the report's own dialog with **Yes** and
  **No** (both print) and a close button that prints nothing, instead of
  the browser's OK / Cancel box, where “Cancel” read as “don't print”.
- README: the report list filters, the report's Copy link and Print
  question, and the event page header that follows its filters are
  described under **Match History**.

### Fixed

- **Copy link on a match report copies a link that opens.** It copied only
  the path (`/match/<id>/report`). The link and the permalink printed in
  the footer now start with `OVERLAY_PUBLIC_URL` when it is set, and
  otherwise with the address the report was opened on.

## [7.7.5] - 2026-12-17

### Dependencies

- **Backend (runtime):** `fastapi` `0.165.2` → `0.168.0` and `idna` `3.21`
  → `3.22` — `uv.lock` refreshes only, since `pyproject.toml` floats both.
  The committed API contract is unchanged.
  [#684](https://github.com/JacoboSanchez/volley-overlay-control/pull/684),
  [#682](https://github.com/JacoboSanchez/volley-overlay-control/pull/682)
- **Backend (dev-only):** `ruff` `0.17.6` → `0.17.7`, the lint gate, pinned
  exactly.
  [#683](https://github.com/JacoboSanchez/volley-overlay-control/pull/683)
- **Frontend (runtime):** `react-router` `8.5.1` → `8.5.4`, the control
  UI's router.
  [#680](https://github.com/JacoboSanchez/volley-overlay-control/pull/680)
- **Frontend (dev-only):** `@testing-library/user-event` `14.6.14` →
  `14.6.15` and `stylelint-config-recommended` `19.0.0` → `19.1.0`.
  [#679](https://github.com/JacoboSanchez/volley-overlay-control/pull/679),
  [#681](https://github.com/JacoboSanchez/volley-overlay-control/pull/681)

## [7.7.4] - 2026-12-13

### Fixed

- **"View report" at match end opened the previous match's report.** The
  match-end state was built and broadcast before the finished match was
  archived, so the control board's report button linked to the previous
  match (or did not appear at all for an overlay's first match) until the
  page was reloaded. The match is now archived first, so the button links
  to the match that just finished, and a reset clears the remembered
  report id.

## [7.7.3] - 2026-12-10

### Dependencies

- **Backend (runtime):** `fastapi` `0.165.0` → `0.165.2`, `sqlalchemy`
  `2.1.9` → `2.1.10` and `idna` `3.20` → `3.21` — `uv.lock` refreshes only,
  since `pyproject.toml` floats all three. FastAPI 0.165.1 now marks
  file-upload fields as `"format": "binary"` in the OpenAPI document, so
  the committed API contract (`frontend/schema/openapi.json` and
  `frontend/src/api/schema.d.ts`) is regenerated for the two icon-upload
  request bodies. The endpoints themselves accept and return exactly what
  they did before.
  [#671](https://github.com/JacoboSanchez/volley-overlay-control/pull/671),
  [#672](https://github.com/JacoboSanchez/volley-overlay-control/pull/672),
  [#673](https://github.com/JacoboSanchez/volley-overlay-control/pull/673)
- **Frontend (runtime):** `react-colorful` `5.8.1` → `5.9.0`, the colour
  picker in the control UI.
  [#669](https://github.com/JacoboSanchez/volley-overlay-control/pull/669)
- **Frontend (dev-only):** `@testing-library/user-event` `14.6.13` →
  `14.6.14` and `@vitejs/plugin-react` `6.3.0` → `6.3.1`.
  [#668](https://github.com/JacoboSanchez/volley-overlay-control/pull/668),
  [#670](https://github.com/JacoboSanchez/volley-overlay-control/pull/670)

## [7.7.2] - 2026-12-06

### Security

- **Frontend (transitive, dev-only):** cleared the four open advisories on
  the `glob` / `minimatch` chain of the lint and build toolchain; `npm
  audit` goes from 10 moderate findings to 0. `minimatch` moves `10.2.5` →
  `11.0.10`, patching
  [GHSA-g3hv-75wg-m249](https://github.com/advisories/GHSA-g3hv-75wg-m249)
  (denial of service through glob-part amplification) and
  [GHSA-c859-jr93-m5j4](https://github.com/advisories/GHSA-c859-jr93-m5j4)
  (`minimatch.escape()` output matching more or less than the literal
  input). No 10.x release is patched, which is why Dependabot could not
  raise it in place. Two chains pulled it in. `typescript-eslint` moves
  `8.72.2` → `8.74.0`, which depends on `minimatch` 11 itself. The other is
  `vite-plugin-pwa` → `workbox-build` → `glob@^11`; both parents are already
  at their latest release, so a new `overrides` entry scoped to
  `workbox-build` moves `glob` `11.1.0` → `15.0.0`. That also patches
  `glob`'s own
  [GHSA-3g3m-2fjr-6pw4](https://github.com/advisories/GHSA-3g3m-2fjr-6pw4)
  and
  [GHSA-c6wh-w8c3-cv3g](https://github.com/advisories/GHSA-c6wh-w8c3-cv3g).
  `workbox-build` only calls `globSync`, which is unchanged across those
  majors, and the generated service worker precaches exactly the same
  files as before.

  The `minimatch@10` → `brace-expansion` override is removed: no
  `minimatch` 10 is left in the tree, and 11 already requires a patched
  `brace-expansion`. Nothing here ships to users; these packages run at
  lint and build time over patterns from this repo's own config.
  [#665](https://github.com/JacoboSanchez/volley-overlay-control/pull/665)
- **Frontend (transitive, dev-only):** `cross-spawn` `7.0.6` → `7.1.2`,
  pulled in by `eslint`, fixing three Windows-only command and argument
  injection advisories (GHSA-ghv9-86vm-4v8m, GHSA-m6qr-m48x-3xhh,
  GHSA-w3gc-668g-rf8f) — a `package-lock.json` refresh only.
  [#663](https://github.com/JacoboSanchez/volley-overlay-control/pull/663)
- **Frontend (transitive, dev-only):** `terser` `5.46.1` → `5.51.4`, the
  minifier behind `vite` and `workbox-build`, fixing a leak of input source
  through source maps (GHSA-6jpm-p5cq-9q44) — a `package-lock.json` refresh
  only.
  [#664](https://github.com/JacoboSanchez/volley-overlay-control/pull/664)

### Dependencies

- **Backend (runtime):** `sentry-sdk` stays on `2.68.1`. The move to `3.0.1`
  that merged after 7.7.1 is reverted before it reached a release, and the
  `<3` ceiling in `pyproject.toml` is back. 3.0 removes the
  `send_default_pii`, `include_local_variables` and
  `before_send_transaction` options, so the SDK rejected the privacy-safe
  setup and error tracking switched itself off at startup for any
  deployment with `SENTRY_DSN` set; the scoreboard itself kept running. CI
  missed it because every test stubbed the SDK call. A new test hands the
  same options to the installed SDK, so a bump that breaks them fails CI
  from now on.
  [#662](https://github.com/JacoboSanchez/volley-overlay-control/pull/662)
- **Backend (dev-only):** `httpx` `0.28.1` → `0.29.0`, the client behind the
  API test suite — a `uv.lock` refresh only, since `pyproject.toml` floats
  at `>=0.28.1`.
  [#661](https://github.com/JacoboSanchez/volley-overlay-control/pull/661)
- **Frontend (dev-only):** `vitest` and `@vitest/coverage-v8` `5.1.1` →
  `5.1.2`, `@types/react` `19.3.0` → `19.3.3`, `rollup-plugin-visualizer`
  `7.1.1` → `7.3.0` and `jsdom` `30.1.2` → `31.0.1`.
  [#656](https://github.com/JacoboSanchez/volley-overlay-control/pull/656),
  [#657](https://github.com/JacoboSanchez/volley-overlay-control/pull/657),
  [#658](https://github.com/JacoboSanchez/volley-overlay-control/pull/658),
  [#660](https://github.com/JacoboSanchez/volley-overlay-control/pull/660)

## [7.7.1] - 2026-12-01

### Fixed

- **Set recap ignores the output Scale and Margin.** Those settings are
  tuned for the compact scoreboard, but they also shrank the recap into
  the anchor corner. The recap now always renders full-size and centred
  while it is showing, and the scoreboard keeps its size while it fades.

## [7.7.0] - 2026-11-29

### Fixed

- **Set recap keeps bright team colours.** A bright saturated primary
  (yellow, lime) was mistaken for near-white and replaced by the red or
  orange accent. It is now used as configured, and text printed on it
  switches to dark ink. A genuinely near-white primary with no usable
  secondary is toned down to a light grey of the same tint instead of
  jumping to an unrelated accent, and a team with no colour at all never
  gets the accent its opponent is using.
- **Bento recap chips readable with bright team colours.** On the light
  theme the point chips print their numbers in dark ink when the team
  colour is bright.
- **Columns recap point-type chips on the light theme.** The ace / kill /
  block / opponent-error chips inside the team panels were dark on a
  dark panel and nearly invisible; they now keep their light text there.

## [7.6.4] - 2026-11-28

### Dependencies

- **Backend (runtime):** `fastapi` `0.163.1` → `0.165.0`, `sqlalchemy`
  `2.1.8` → `2.1.9` and `python-multipart` `0.0.33` → `0.0.34` — `uv.lock`
  refreshes only, since `pyproject.toml` floats at `>=0.141.1`, `>=2.0.52`
  and `>=0.0.32`.
  [#649](https://github.com/JacoboSanchez/volley-overlay-control/pull/649),
  [#648](https://github.com/JacoboSanchez/volley-overlay-control/pull/648),
  [#650](https://github.com/JacoboSanchez/volley-overlay-control/pull/650)
- **Backend (dev-only):** `ruff` `0.17.5` → `0.17.6`, the lint gate, pinned
  exactly.
  [#651](https://github.com/JacoboSanchez/volley-overlay-control/pull/651)
- **Frontend (dev-only):** `vitest` and `@vitest/coverage-v8` `5.1.0` →
  `5.1.1`, `@testing-library/jest-dom` `7.0.1` → `8.0.0`,
  `@testing-library/user-event` `14.6.12` → `14.6.13` and
  `@vitejs/plugin-react` `6.1.2` → `6.3.0`.
  [#644](https://github.com/JacoboSanchez/volley-overlay-control/pull/644),
  [#646](https://github.com/JacoboSanchez/volley-overlay-control/pull/646),
  [#647](https://github.com/JacoboSanchez/volley-overlay-control/pull/647)

## [7.6.3] - 2026-11-21

### Changed

- **An operator link installed as an app now opens its board directly.**
  Installing `/board?c=<token>` from the browser ("Install app" / "Add to
  Home screen") used to create a launcher for the app root, which asked for
  a login the operator does not have. The launcher now reopens that same
  board, with no login, named after the overlay. It lasts as long as the
  token: after regenerating the link, install the new one again.

## [7.6.2] - 2026-11-15

### Fixed

- **Scoreboards no longer grow with the phone's font size.** Android apps
  that show the overlay through the system WebView (PRISM Live Studio and
  similar) applied the phone's accessibility font size to it, so scores and
  names rendered oversized and spilled out of their boxes. The overlay now
  measures that text zoom on load and cancels it, keeping the same
  proportions as in OBS. The spectator page still follows the reader's font
  size.

## [7.6.1] - 2026-11-14

### Added

- **Team catalog for other tools:** `GET /api/teams/{public_token}` returns
  the overlay owner's teams as a team catalog JSON document (the format of
  the Team catalog export), addressed by the overlay's read-only output
  token, the one in `/overlay/<token>`. An optional `group=<name or id>`
  narrows it to one of the owner's shared or private groups. Hosted logos are
  absolute URLs instead of embedded data, so the document is small enough for
  another tool to poll and keep its team list in step with the scoreboard.
  Like the other token routes, its path is redacted in Sentry events and
  unknown tokens count towards the capability rate limit.

## [7.6.0] - 2026-11-14

### Added

- **Three new scoreboards: Momentum, Tablero and Anillos.** *Momentum* stacks
  two team rows over a strip of the live set's last twelve rallies — raised
  chips for the left team, lowered for the right — so a run reads at a glance.
  *Tablero* is a symmetric split-flap gym board with one flap per score and a
  smaller pair for the sets won. *Anillos* is a pill whose two rings fill as
  each team approaches the set's point target (25/15 indoor, 21 beach). All
  three are dark by default with a light theme and honour side swaps, optional
  logos and the position/size controls. In simple mode the one-line Tablero
  and Anillos drop the team names and keep the logos, while two-row Momentum
  keeps the names and drops the logos; sets won and timeouts stay on all
  three. They appear in the style gallery with
  localized names and renderer thumbnails.
- **Side panel set summary.** A seventh recap design: a full-height column
  docked to the right edge that leaves the picture visible on the rest of
  the frame. It shows both teams with the set score, the sets table, one
  block per recorded rally, longest streak, timeouts and the set/match
  clocks, in the dark or light palette of the active scoreboard. Like the
  other recaps it is unaffected by simple mode.
- **Overlay state over HTTP:** `GET /api/state/{public_token}` returns the
  overlay's current state as JSON — team names, colours, logos, sets and
  points — the same document an OBS source receives on `/ws/{public_token}`,
  addressed by the same output-only token. It lets an integration read the
  match as it stands without holding a WebSocket open. Like the other token
  routes, its path is redacted in Sentry events and unknown tokens count
  towards the capability rate limit.

### Changed

- Refreshed the style mosaics, gallery captures and catalogue thumbnails for
  the new scoreboards and set summary.

### Dependencies

- **Security:** `opentelemetry-api` `1.45.1` → `1.45.2` (transitive, via
  FastAPI) for CVE-2026-126360, which `pip-audit` reports against the runtime
  lock — `uv.lock` refresh only.
  [#631](https://github.com/JacoboSanchez/volley-overlay-control/pull/631)
- **Docker image:** the runtime stage moves from `python:3.14-slim` to
  `python:3.15-slim`. To get CPython 3.15 (`cp315`) wheels, the lock picks
  up `psycopg`/`psycopg-binary` `3.3.4` → `3.3.8`, `pydantic` `2.13.2` →
  `2.14.3` (`pydantic-core` `2.46.2` → `2.50.4`), `httptools` `0.8.0` →
  `0.9.0`, `markupsafe` `3.0.3` → `3.0.4`, `uvloop` `0.22.1` → `0.23.0` and
  `watchfiles` `1.1.1` → `1.3.0` — `uv.lock` refreshes only. `pyyaml` (used
  only by uvicorn for YAML log configs) has no 3.15 wheel yet and installs
  as its pure-Python build. The supported floor stays Python 3.14.
  [#622](https://github.com/JacoboSanchez/volley-overlay-control/pull/622)
- **Frontend (dev-only):** `stylelint` `17.16.0` → `18.0.0` alongside
  `stylelint-config-recommended` `18.0.0` → `19.0.0`, which requires it
  as a peer.
  [#625](https://github.com/JacoboSanchez/volley-overlay-control/pull/625)
- **Frontend (dev-only):** `eslint-plugin-react-hooks` `5.2.0` → `7.1.1` and
  `typescript-eslint` `8.59.2` → `8.72.x`. ESLint stays on 9 because
  `eslint-plugin-react` and `eslint-plugin-jsx-a11y` do not support ESLint 10
  yet. Of the React Compiler rules that react-hooks 7 adds to `recommended`,
  `set-state-in-effect`, `refs`, `immutability` and `purity` are off for now
  (they flag existing code that needs a refactor of its own); the rest are on.
  Part of
  [#317](https://github.com/JacoboSanchez/volley-overlay-control/pull/317)

## [7.5.1] - 2026-11-05

### Fixed

- **The spectator page no longer shows a beach side-switch countdown on an
  indoor match.** After an overlay had been used in beach mode, switching
  its rules to indoor (even with a reset) left the last beach countdown —
  "Switch in 5 pts" — on the spectator page, including before the first
  point, although indoor teams only switch sides in the deciding set. The
  overlay payload now always sends the field (`null` outside beach mode), so
  the stored state is cleared, and the OBS/spectator feed drops a stale
  countdown for any non-beach match right away, without waiting for the
  next action.

## [7.5.0] - 2026-11-05

### Added

- **A published overlay state contract.** What OBS browser sources receive
  over `/ws/{public_token}` is now defined in
  `app/overlay/payload_schema.py` and published as a JSON Schema
  (`overlay_static/schema/overlay-state.schema.json`) for anyone writing
  an overlay template or consumer. The overlay scripts are type-checked
  against it (`npm run typecheck` now includes `typecheck:overlays`), and a
  contract test fails when the payload builder and the schema disagree. A
  brand-new overlay's first frame now carries the full contract too,
  instead of a partial placeholder.

- **`GET /api/v1/audit/consistency`** rebuilds the match from the action
  audit log and reports every field (score, sets, current set, timeouts,
  serve) where it disagrees with the live scoreboard. Every action records a
  post-state snapshot, so the history alone reproduces the board; the new
  `app/api/audit_replay.py` makes that a checked invariant, enforced by
  random-walk tests over the real scoring service.

### Fixed

- **On-air timers no longer jump when an OBS source reconnects.** The
  first frame a reconnecting browser source received carried the server
  time of the overlay's last broadcast — possibly hours old — and the
  overlay derives its clock skew from it. The server time is now stamped
  when each frame is sent.

- **Correcting a mistapped point no longer moves the serve.** Tapping +1
  and immediately −1 on the same team is folded into a no-op in the audit
  log, but the serve indicator stayed with the mistapped team; it now goes
  back to where it was.
- **Undo no longer hides a point or timeout that is still on the board.**
  A point undo that fell back to the previous set could tombstone that
  team's newest point in *another* set; an undo with nothing to remove still
  consumed a history entry; a timeout undo could consume a timeout from an
  earlier set while removing one from the current set; and a quick re-tap
  after such an undo could restore a record in the wrong place. Each left
  the history (and so the timeline, match report and server-side undo
  stack) disagreeing with the scoreboard. Undo now only consumes the entry
  it actually reverses, and the quick "undo the undo" shortcut only applies
  when the two taps are adjacent in the history.
- **Undo across a set boundary records the set it changed**, including that
  set's timeouts, instead of the set the match had moved on to.
- **The Undo button no longer gets stuck after a manual correction.** When a
  score or sets edit left the newest point or timeout with nothing to undo
  from where the match now stands, Undo kept "undoing" that entry without
  changing anything. It now skips such entries, leaving them in the history
  that reports and live stats read, and undoes the newest action it can.

### Security

- **Documented and enforced the overlay template trust boundary.**
  Overlay templates and scripts run on the app's origin with the viewing
  owner's session (the control UI previews them same-origin), so they are
  trusted code. `AUTHENTICATION.md` §2.5.1 records why templates must never
  be user-uploadable and what a safe design for custom templates would
  need. New tripwire tests keep templates catalog-only, keep operator data
  out of HTML sinks (`|safe`, `innerHTML`, …), and keep uploads inert.
- **The OBS feed no longer reveals the owner's account id.** The state
  pushed over `/ws/{public_token}` included internal bookkeeping — the
  storage key `"<user_id>:<oid>"` and the raw score model — to anyone
  holding the public overlay URL. Only the documented overlay state is sent
  now.

### Changed

- **Live scoreboard state, session settings and the action audit log now
  live in the database** instead of one file per overlay under `data/`.
  On SQLite (the default) they go to `data/runtime.db` next to `app.db`; on
  PostgreSQL they share the main database, so a `pg_dump` now backs up every
  scoreboard and audit log (icons and secrets still live in `data/`). On the
  first start after upgrading, existing `overlay_state_*.json`,
  `session_meta_*.json` and `audit_*.jsonl` files (rotations included) are
  imported automatically and renamed to `*.imported`; nothing is deleted.
  `AUDIT_LOG_MAX_BYTES` × `AUDIT_LOG_MAX_FILES` still bounds each overlay's
  audit history (now a byte budget on rows rather than a set of rotated
  files), and `/health/ready` reports a new `runtime_db` check.

- **Internal: the typed match state is now the only in-app model.** The
  overlay payload builder and `Backend.save_model` take the typed `State`
  instead of reading the legacy flat `"Team 1 Game 3 Score"` dict by key
  name; that dict remains the persisted wire format only, so existing state
  files load unchanged. Dead leftovers of the removed cloud backend
  (`State.simplify_model`, `Backend.save_json_model`,
  `reduce_games_to_one`) were dropped, and an unknown persisted serve marker
  now loads as "nobody serving" instead of failing to parse. No overlay or
  API output changes.

### Dependencies

- **Backend (runtime):** `python-multipart` `0.0.32` → `0.0.33` — a
  `uv.lock` refresh only, since `pyproject.toml` floats at `>=0.0.32`.
  [#615](https://github.com/JacoboSanchez/volley-overlay-control/pull/615)
- **Backend (dev-only):** `ruff` `0.17.1` → `0.17.3` and `mypy` `2.4.0` →
  `2.4.1` (both pinned in `pyproject.toml`); `pytest` `9.1.1` → `9.2.0` and
  `pytest-asyncio` `1.4.1` → `1.4.1.post1` — `uv.lock` refreshes only, since
  `pyproject.toml` floats at `>=9.1.1` and `>=1.4.0`.
  [#617](https://github.com/JacoboSanchez/volley-overlay-control/pull/617),
  [#614](https://github.com/JacoboSanchez/volley-overlay-control/pull/614),
  [#616](https://github.com/JacoboSanchez/volley-overlay-control/pull/616),
  [#613](https://github.com/JacoboSanchez/volley-overlay-control/pull/613)
- **Frontend (dev-only):** `vite-plugin-pwa` `1.3.0` → `2.0.0`,
  `vite-plugin-compression2` `2.5.3` → `2.5.4` and `globals` `17.13.0` →
  `17.14.0`.
  [#610](https://github.com/JacoboSanchez/volley-overlay-control/pull/610),
  [#611](https://github.com/JacoboSanchez/volley-overlay-control/pull/611),
  [#612](https://github.com/JacoboSanchez/volley-overlay-control/pull/612)

## [7.4.2] - 2026-11-03

### Changed

- **The output Scale now zooms about the overlay's anchor.** Shrinking or
  growing a scoreboard with the Position section's *Scale* used to zoom the
  whole frame about the centre of the canvas, so an overlay pinned to a
  corner drifted toward the middle of the screen as it got smaller. The zoom
  now pivots on the overlay's own anchor point: the chosen zone corner or
  edge (plus any H/V nudge), the box's top-left coordinate in *Free* mode,
  and the top edge, centre or bottom edge for the edge-pinned pylons and
  corners styles. A top-left overlay at 50% Scale now stays flush in the
  top-left corner, and changing an edge-pinned style's vertical placement
  re-anchors the zoom immediately. *Margin* keeps zooming about the centre,
  since its job is a uniform border on all four edges, and it is applied
  outside the Scale zoom so that border stays a true canvas percentage at
  any Scale. Overlays at the default 100% Scale render exactly as before.

### Security

- **Frontend (transitive, dev-only):** `fast-uri` `3.1.7` → `3.1.9`, pulled
  in by `ajv` in the build toolchain, fixing five URI parsing and
  normalisation advisories (GHSA-hrr3-gc8f-f4qj, GHSA-w74x-v6f9-j3xg,
  GHSA-wjr9-j795-jxcr, GHSA-xhq7-xmqj-769h, GHSA-333x-w4r6-6crp) — a
  `package-lock.json` refresh only.
  [#596](https://github.com/JacoboSanchez/volley-overlay-control/pull/596)
- **Frontend (transitive, dev-only):** `undici` `8.11.2` → `8.12.3`, pulled
  in by `jsdom` for the Vitest DOM, picking up the 8.12.2 security batch of
  TLS, cache-poisoning and denial-of-service fixes (GHSA-qrxm-fqhp-jwvm,
  GHSA-2m5v-pch6-74hx, GHSA-4w7w-5xrc-9h26, GHSA-xjj6-f33q-929c,
  GHSA-55wc-3pg8-jfw6, among others) — a `package-lock.json` refresh only.
  [#597](https://github.com/JacoboSanchez/volley-overlay-control/pull/597)
- **Frontend (dev-only):** `serialize-javascript` `7.0.5` → `7.1.4`, the
  `overrides` pin for `@rollup/plugin-terser`, picking up the `</script>`
  escaping fixes (GHSA-gfhx-hw2g-v5hg, GHSA-m5mm-p8h7-m29v).
  [#598](https://github.com/JacoboSanchez/volley-overlay-control/pull/598)

### Dependencies

- **Backend (runtime):** `fastapi` `0.146.0` → `0.162.0`, `starlette` `1.9.0`
  → `1.10.0`, `sqlalchemy` `2.1.5` → `2.1.6` and `alembic` `1.20.0` →
  `1.20.1` — `uv.lock` refreshes only, since `pyproject.toml` floats at
  `>=0.141.1`, `>=1.6.0`, `>=2.0.52` and `>=1.19.1`.
  [#604](https://github.com/JacoboSanchez/volley-overlay-control/pull/604),
  [#606](https://github.com/JacoboSanchez/volley-overlay-control/pull/606),
  [#607](https://github.com/JacoboSanchez/volley-overlay-control/pull/607),
  [#605](https://github.com/JacoboSanchez/volley-overlay-control/pull/605)
- **Backend (dev-only):** `pytest-asyncio` `1.4.0` → `1.4.1` — a `uv.lock`
  refresh only, since `pyproject.toml` floats at `>=1.4.0`.
  [#602](https://github.com/JacoboSanchez/volley-overlay-control/pull/602)
- **Frontend (runtime):** `react` and `react-dom` `19.3.0` → `19.3.1`, and
  `react-router` `8.4.0` → `8.5.0`.
  [#600](https://github.com/JacoboSanchez/volley-overlay-control/pull/600),
  [#601](https://github.com/JacoboSanchez/volley-overlay-control/pull/601)
- **Frontend (dev-only):** `vite` `8.3.4` → `8.3.5`.
  [#603](https://github.com/JacoboSanchez/volley-overlay-control/pull/603)
- **CI:** `docker/login-action` `4.6.0` → `4.7.0` in both Docker publish
  workflows.
  [#599](https://github.com/JacoboSanchez/volley-overlay-control/pull/599)

## [7.4.1] - 2026-10-22

### Security

- **Backend (runtime):** `pillow` `12.3.0` → `13.0.0`, fixing eight CVEs in
  the image decoder used for team icons (CVE-2026-112395, CVE-2026-112397,
  CVE-2026-112400, CVE-2026-112404, CVE-2026-112895, CVE-2026-112896,
  CVE-2026-112897, CVE-2026-112899) — a `uv.lock` refresh only, since
  `pyproject.toml` floats at `>=12.3.0`.
  [#593](https://github.com/JacoboSanchez/volley-overlay-control/pull/593)
- **Backend (transitive):** `certifi` `2026.2.25` → `2026.10.19`, which drops
  the emSign root CAs whose intermediate keys were compromised
  ([GHSA-6q48-6c7w-9gw2](https://github.com/advisories/GHSA-6q48-6c7w-9gw2)).
  Pulled in by `requests` and `sentry-sdk`.
  [#593](https://github.com/JacoboSanchez/volley-overlay-control/pull/593)

### Dependencies

- **Backend (runtime):** `fastapi` `0.142.2` → `0.146.0`, `starlette` `1.7.0`
  → `1.9.0` and `sqlalchemy` `2.1.3` → `2.1.5` — `uv.lock` refreshes only,
  since `pyproject.toml` floats at `>=0.141.1`, `>=1.6.0` and `>=2.0.52`.
  [#584](https://github.com/JacoboSanchez/volley-overlay-control/pull/584),
  [#590](https://github.com/JacoboSanchez/volley-overlay-control/pull/590),
  [#589](https://github.com/JacoboSanchez/volley-overlay-control/pull/589),
  [#583](https://github.com/JacoboSanchez/volley-overlay-control/pull/583),
  [#588](https://github.com/JacoboSanchez/volley-overlay-control/pull/588)
- **Backend (dev-only):** `ruff` `0.16.10` → `0.17.1`, the lint gate, pinned
  exactly.
  [#582](https://github.com/JacoboSanchez/volley-overlay-control/pull/582),
  [#591](https://github.com/JacoboSanchez/volley-overlay-control/pull/591)
- **Frontend (dev-only):** `vite` `8.3.1` → `8.3.4`; the `vitest` group moves
  `vitest` and `@vitest/coverage-v8` `5.0.3` → `5.0.5`;
  `@testing-library/user-event` `14.6.7` → `14.6.8`; `@vitejs/plugin-react`
  `6.1.1` → `6.1.2`; `prettier` `3.9.6` → `3.9.10`; and `globals` `17.12.0` →
  `17.13.0`.
  [#585](https://github.com/JacoboSanchez/volley-overlay-control/pull/585),
  [#586](https://github.com/JacoboSanchez/volley-overlay-control/pull/586),
  [#587](https://github.com/JacoboSanchez/volley-overlay-control/pull/587),
  [#579](https://github.com/JacoboSanchez/volley-overlay-control/pull/579),
  [#580](https://github.com/JacoboSanchez/volley-overlay-control/pull/580),
  [#581](https://github.com/JacoboSanchez/volley-overlay-control/pull/581)

## [7.4.0] - 2026-10-14

### Added

- **Duna beach scoreboard.** A graphite horizontal bar with amber accents,
  central points, pair names, sets won and a current-set tab. Supports the
  shared live feed, serving indicators, optional logos, simple mode, side
  swaps and position/size and score-colour controls. Graphite is its default
  palette; the light overlay theme turns the bar sand with graphite text,
  keeping the amber frame and set tab and a deeper amber serving triangle.
  Available in the Beach style gallery with localized descriptions and a
  renderer thumbnail.

- **Visual style selection for scoreboards and set recaps.** Compact controls
  show a thumbnail, a friendly name and a short description. Open the gallery
  to compare designs, filter scoreboards by category, or use the native quick
  list. Current and recently selected designs appear first. Only confirmation
  selects a design; browsing an isolated example never changes the live overlay.
  Presentation text is translated in all six supported languages.

### Changed

- Configuration sections now place Set Summary, Display, Button Appearance,
  Match Rules and Statistics, in that order, between Position & Size and Presets
  in both portrait and landscape layouts. Refreshed the configuration capture.
- Style-gallery previews and visible thumbnails now use the current team names,
  colours, logos, logo visibility and scoreboard colours, including unsaved
  configuration edits. Off-screen thumbnails release their isolated renderers.
  Sample scores remain fixed; unconfigured examples use neutral teams A and B.
- Refreshed the operator screenshots and added mobile style-gallery captures.
  The screenshot workflow also regenerates the lightweight catalogue thumbnails
  from the actual overlay renderers.
- Refreshed the style mosaics and catalogue thumbnails for Duna, and added a
  dedicated beach-scoreboard capture to the README.
- **The overlay theme is always configurable, because it also themes the set
  summary.** The Overlay section's Default / Dark / Light choice used to appear
  only for scoreboard styles with their own light/dark palette, squeezed beside
  the style picker. It is now a three-button toggle on its own row under the
  style picker, shown for every style, with a hint saying whether the selected
  scoreboard follows it or keeps its own palette. An explicit dark or light
  theme now reaches the set summary on every scoreboard style (previously it
  was ignored, and the recap fell back to the scoreboard's native palette);
  "Default" still follows that native palette.

### Dependencies

- **Backend (runtime):** `fastapi` `0.141.1` → `0.142.2` — a `uv.lock`
  refresh only, since `pyproject.toml` already floats at `>=0.141.1`. The new
  release pulls in `opentelemetry-api` `1.45.1` as a transitive dependency.
  [#571](https://github.com/JacoboSanchez/volley-overlay-control/pull/571)
- **Backend (runtime):** `sqlalchemy` `2.1.1` → `2.1.3` — a `uv.lock` refresh
  only (`pyproject.toml` floats at `>=2.0.52`).
  [#569](https://github.com/JacoboSanchez/volley-overlay-control/pull/569)
- **Backend (runtime):** `python-dotenv` `1.2.3` → `1.2.4`, pinned exactly in
  `pyproject.toml`.
  [#566](https://github.com/JacoboSanchez/volley-overlay-control/pull/566)
- **Backend (transitive):** `mako` `1.3.12` → `1.4.2`, pulled in by `alembic`.
  [#575](https://github.com/JacoboSanchez/volley-overlay-control/pull/575)
- **Backend (dev-only):** `ruff` `0.16.9` → `0.16.10` and `mypy` `2.3.1` →
  `2.4.0` — the lint and type-check gates, both pinned exactly.
  [#572](https://github.com/JacoboSanchez/volley-overlay-control/pull/572),
  [#570](https://github.com/JacoboSanchez/volley-overlay-control/pull/570)
- **Frontend (dev-only):** the `vitest` group moves `vitest` and
  `@vitest/coverage-v8` `5.0.2` → `5.0.3`; `stylelint` `17.15.0` → `17.16.0`;
  `jsdom` `30.1.1` → `30.1.2`; and the transitive `source-map-js` `1.2.1` →
  `1.2.2`.
  [#565](https://github.com/JacoboSanchez/volley-overlay-control/pull/565),
  [#567](https://github.com/JacoboSanchez/volley-overlay-control/pull/567),
  [#568](https://github.com/JacoboSanchez/volley-overlay-control/pull/568),
  [#576](https://github.com/JacoboSanchez/volley-overlay-control/pull/576)

## [7.3.0] - 2026-10-04

### Changed

- **The board shows a live preview of the set recap while it is on air.**
  The centre column used to replace the overlay preview with a "Showing set N
  on the overlay" line and the six-style picker. It now shows the whole OBS
  frame (the full 1920×1080 canvas scaled into the preview card) with the
  recap on it, plus the existing **Hide summary** button. It reuses the
  scoreboard preview's iframe, so turning the recap on or off does not reload
  it. On landscape phones the hide button moves up next to the swap-sides
  button so the bottom control bar no longer covers it. With the preview
  switched off (or when the overlay link can't be loaded), the board shows
  the "on air" status line and the hide button instead. The recap style is
  now chosen only in the config panel's recap section.

### Fixed

- **"Hide summary" works on every board.** Hiding the set recap was blocked
  on any device where the set-summary setting was off. So when the recap
  was put on air from another device, or by another device's auto-show, the
  hide button on that board did nothing. The setting now only controls
  showing the recap; hiding it always works.

## [7.2.1] - 2026-09-20

### Dependencies

- **Backend (runtime):** `alembic` `1.19.2` → `1.20.0` — a `uv.lock` refresh
  only, since `pyproject.toml` already floats at `>=1.19.1`. Alembic runs
  `upgrade head` on every startup behind the cross-process file lock, so this
  bump lands on the boot path rather than in tooling.
  [#542](https://github.com/JacoboSanchez/volley-overlay-control/pull/542)
- **Backend (transitive):** `anyio` `4.13.0` → `4.14.2`. The async primitives
  underneath Starlette, httpx and watchfiles; nothing under `app/` imports it
  directly, so the lock entry only records which version the request path and
  the test client run on.
  [#546](https://github.com/JacoboSanchez/volley-overlay-control/pull/546)
- **Backend (dev-only):** `ruff` `0.16.6` → `0.16.7` — the lint gate, pinned
  exactly so CI and a local run report identical findings. Clean on the
  merged tree.
  [#544](https://github.com/JacoboSanchez/volley-overlay-control/pull/544)
- **Frontend (runtime):** the `react` group moves `react` and `react-dom`
  `19.2.8` → `19.3.0`, carrying `@types/react` `19.2.18` → `19.3.0` and
  `@types/react-dom` `19.2.7` → `19.3.0` (dev-only) along with them so the
  control SPA's types stay in step with the renderer they describe.
  [#541](https://github.com/JacoboSanchez/volley-overlay-control/pull/541)
- **Frontend (dev-only):** `vite` `8.2.0` → `8.3.0` and `@vitejs/plugin-react`
  `6.0.5` → `6.1.1` — the SPA build and its React transform, and with them the
  PWA manifest and pre-compressed assets both plugins emit at build time. The
  production bundle builds and the vitest suite passes unchanged.
  [#543](https://github.com/JacoboSanchez/volley-overlay-control/pull/543),
  [#545](https://github.com/JacoboSanchez/volley-overlay-control/pull/545)

## [7.2.0] - 2026-09-13

### Changed

- **Set summaries now follow the active scoreboard palette.** Rallies switches
  its surfaces, text, separators, shadows and previous-set cells between light
  and dark themes while keeping team colours as accents; Bento, Glass,
  Comparativa and the neutral centre of Columnas adapt as well. The default
  theme now resolves from each scoreboard style's declared native palette, so
  light-card styles also receive a matching recap without an explicit theme
  selection. The deliberately theatrical Bumper variant keeps its dark title
  card treatment. The set-summary documentation screenshot now shows the
  native-light result.
- **The set-summary “Ledger” style is now “Rallies”.** The recap is a compact
  lower third without a top banner: team names and logos, small previous-set
  scores beside the current score, a team-coloured rally ribbon, match standing
  and set/match clocks. Existing selections keep working. Long rally histories
  wrap, missing events are not fabricated, and similar team colours gain an
  away-team pattern. Live sets are no longer labelled final merely because
  their scores appear in the payload's set-history slots.
- **README screenshots were refreshed** to show the new Rallies recap.
  The point-type picker capture now uses the signed-in account’s settings
  namespace, restoring that screenshot after browser preferences were scoped
  per account.
- **`neon` simple mode now hides the whole header, not just the set-history
  chips.** The operator's "show only current set" toggle left the card's top
  strip in place with nothing in it but the localized `SET n` label — a row of
  empty space above the two team rows. It now collapses the header entirely,
  so the card is just the two rows (logo, name, serve lamp, timeout dots, sets
  won, points) and gives back ~37px of screen. The header animates shut and
  back open rather than popping either way, so flipping the toggle mid-match
  is not a jump cut on air, while a browser source that *opens* with the
  toggle already on renders the collapsed card outright instead of animating
  it over the scoreboard's fade-in. Both the dark and light card surfaces are
  covered. Screenshots regenerated (`07-overlay-mosaic-simple.png`).

### Fixed

- **Rallies recap keeps the complete set sequence through long deuce sets.**
  While Rallies is on air, the overlay payload preserves the displayed set's
  complete rally bucket while keeping every other set—and ordinary
  broadcasts—at the protective 60-event cap, so a 32–30 set still shows and
  highlights the winning rally without growing unrelated WebSocket payloads.

- **Regenerating an overlay's control link — or switching its permanent
  bookmark off — no longer throws the operator back to the plain overlay
  list.** Every action on the Overlays page refreshed the list by swapping it
  for the loading placeholder, which unmounted the cards and discarded their
  open state, so the card collapsed under the click that had just minted or
  revoked a link — exactly when the new URL was still waiting to be copied.
  A refresh now keeps the list on screen: the card, its *Links and settings*
  panel and the *Advanced* bookmark disclosure all stay open, revoking public
  access leaves that disclosure open on the toggle that switches it back on,
  and the regenerate button stays busy until the new URL is actually rendered,
  so the revoked one cannot be copied in the gap. Each action also writes the
  server's own response into the list before refetching: a refresh that fails
  after the change already committed now leaves the card showing what you just
  did — the new link, the flipped flag, the deleted overlay gone — under the
  error banner, instead of emptying the page or leaving a revoked link under
  the Copy button. And because the cards now stay clickable while a refresh
  runs, two requests can overlap: only the newest listing response is applied,
  and each action writes only the fields it changes, so neither a slower
  earlier refresh nor a concurrent action's whole-row response can revert what
  you just did — a favorite toggle can no longer put a revoked control link
  back under the Copy button.
- **Set-summary recap: the `glass` score tile no longer clips "timeouts used"
  and "total points".** The flex rules that protect those two rows — the stats
  block holding its height while the taller hero-score block absorbs the
  shortfall — were scoped to `.ss-has-breakdown`, so they only applied when the
  set carried scouting tags. The clipping happened in the other case: with no
  tags the tile keeps its roomier type, "services won" wraps onto a second
  line, and the two bottom stat rows were pushed off the tile from 1366x768
  down. The protection is now unconditional, the tag-only rules keep just the
  extra tightening they were always about, and the services value is held to
  one line so the block's height no longer depends on how long that string is.
  Both stat rows stay whole at every canvas size, tagged or not.
- **Set-summary recap: the `bumper` card no longer collides with the
  point-by-point strip when the set carries scouting tags.** The variant's
  centre card is a free-floating panel centred in a fixed stage row, with the
  full-width chip ledger below it — and it also rendered the two-row
  point-type breakdown, which grew it from 371px to 534px. On a 1280x720
  browser source that row is only ~420px, so the card was clipped along its
  top edge and its bottom 35px sat over the ledger, hiding the away team's
  whole chip row and final score. The card now carries only its ribbon and
  hero rows, so it fits its row at every canvas size instead of just at 1080p,
  where the taller row had been hiding the bug. The tagged counts are
  unchanged in the `bento`, `glass`, `brand_ledger`, `brand_columns` and
  `ledger_diff` recaps, which lay them out inside a sized panel. The card also
  outgrew its row on canvases of 1024x576 and below whether or not the set was
  tagged, because it was sized purely off the stage's width while the stage
  itself is free-form — a short canvas lost height far faster. Its type and
  padding are now bounded by the stage height as well, every bound a no-op at
  1280x720 and above, and the centre stats panel uses `minmax(0, 1fr)` rows so
  a single wrapped value can no longer make all four rows taller at once.
- **Set-summary recap: the timeout counters now belong to the set being
  recapped.** The `bento`, `glass`, `ledger_diff` and `bumper` variants read
  the live `timeouts_taken` counter, which the backend restarts when the match
  moves on to the next set — so the recap of a set that had just finished
  reported "0 · 0" while its own ledger still drew the `T` markers and the
  scoresheet chart still drew the timeout lines. All four now read the
  persisted per-set counters (`team.timeouts_by_set`, the values the backend
  enforces the per-set cap against), so a finished set recaps its own totals
  and a best-effort audit write that failed can no longer under-report a
  timeout the state already counted. An old state file whose only timeout
  counter is the flat `Team N Timeouts` key migrates into the current set, the
  same way `State` reads it elsewhere. The audit-derived event list stays in
  place for the ledgers' `T` markers and the chart's timeout lines. An
  over-limit timeout attempt (a third for one team in a set, reachable through
  the API or a stale control client) is now rejected before it is written to
  the audit log, so those markers cannot show a timeout past the two-per-set
  rule; table tennis already rejected its second attempt this way.

### Dependencies

- **Backend (runtime):** `alembic` `1.19.1` → `1.19.2` — a `uv.lock` refresh
  only, since `pyproject.toml` already floats at `>=1.19.1`. Migrations run on
  every startup behind the cross-process lock, so this is a boot-path bump
  rather than a tooling one.
  [#532](https://github.com/JacoboSanchez/volley-overlay-control/pull/532)
- **Frontend (runtime):** `react-colorful` `5.8.0` → `5.8.1`. The colour
  picker behind the swatches in the customization panel, the team editor and
  the team cards; a patch release with no API change.
  [#529](https://github.com/JacoboSanchez/volley-overlay-control/pull/529)
- **Frontend (dev-only):** `stylelint` `17.14.1` → `17.15.0` and `globals`
  `17.9.0` → `17.12.0` — the overlay CSS gate, and the global sets the ESLint
  flat config builds each environment from. Neither reports a new finding on
  the merged tree.
  [#530](https://github.com/JacoboSanchez/volley-overlay-control/pull/530),
  [#531](https://github.com/JacoboSanchez/volley-overlay-control/pull/531)
- **Frontend (transitive):** the `js-yaml` `overrides` pin moves `4.3.1` →
  `4.3.2`. Nothing in the app imports it; the entry exists only to hold the
  version that dev tooling pulls in.
  [#533](https://github.com/JacoboSanchez/volley-overlay-control/pull/533)

## [7.1.4] - 2026-09-07

### Dependencies

- **Backend tooling (dev-only):** `ruff` `0.15.8` → `0.16.6` and `mypy`
  `1.19.1` → `2.3.1`. Both are pinned exactly in the `dev` dependency group
  precisely so that a new release cannot quietly introduce findings the
  local pre-commit hook never saw, which is why each arrives as its own
  Dependabot PR. Re-running both gates on the merged tree reports no new
  findings — `ruff check .` clean, `mypy` clean across 141 source files —
  so the mypy major needed no annotation changes.
  [#523](https://github.com/JacoboSanchez/volley-overlay-control/pull/523),
  [#524](https://github.com/JacoboSanchez/volley-overlay-control/pull/524)
- **Frontend (dev-only):** `vitest` and `@vitest/coverage-v8` `4.1.x` →
  `5.0.0`. A major bump of the test runner; the 1011-test suite passes
  unchanged across all 99 files, so no test or config migration was needed.
  [#525](https://github.com/JacoboSanchez/volley-overlay-control/pull/525)
- **Frontend (dev-only):** `@testing-library/user-event` `14.6.6` → `14.6.7`.
  [#526](https://github.com/JacoboSanchez/volley-overlay-control/pull/526)
- **Frontend types:** `@types/react-dom` `19.2.5` → `19.2.7`.
  [#527](https://github.com/JacoboSanchez/volley-overlay-control/pull/527)

## [7.1.3] - 2026-09-07

### Added

- **The admin Team catalog can now be exported and imported as a portable,
  versioned JSON file.** Exports can optionally embed app-hosted logos;
  imports preview duplicate names and let the admin replace one, save it under
  another name, or replace all remaining conflicts. Replacements preserve
  team IDs and group memberships, embedded images pass through the existing
  safe WebP pipeline, and stale conflict decisions are rejected.

### Changed

- **Portable team-catalog downloads are now gzip-compressed** as
  `team-catalog.json.gz`, reducing the overhead of embedded base64 logos.
  Import remains compatible with both compressed backups and plain JSON files.
- **README screenshots were refreshed** after adding the catalog transfer
  controls to the account UI.
- **Python dependencies moved to `pyproject.toml` + `uv.lock`.** The four
  `requirements*.txt` / `requirements*.lock` files are replaced by declared
  ranges in `pyproject.toml` — runtime in `[project.dependencies]`, and the
  test stack plus the pinned `ruff`/`mypy` gates in a PEP 735
  `[dependency-groups] dev` — resolved into a single hashed `uv.lock`. This
  closes a recurring failure mode rather than a one-off bug: Dependabot's
  `pip` ecosystem raised the declared range but could not regenerate the
  compiled lock, so **every** Python update PR arrived failing the lock gate
  and needed a manual `uv pip compile` follow-up (most recently #517 and
  #518, and before them `idna`, `starlette` and `alembic`). Dependabot's `uv`
  ecosystem updates the manifest and the lockfile together in one PR, so the
  class of breakage disappears. Setup is now `uv sync`; the bespoke 55-line
  lockfile-consistency gate collapses to `uv lock --check`, and the image
  installs the same pins via `uv export` with `--no-dev`, so the development
  tooling never ships. The migration is a pure format change — every one of
  the 46 previously reviewed pins is carried over unchanged, so nothing
  upgrades under cover of the move.

### Dependencies

- **Backend runtime:** `sentry-sdk[fastapi]` `>=2.68.0` → `>=2.68.1`. The bump
  raised only the declared range, leaving `requirements.lock` pinned at
  `2.68.0`; that fails the lockfile-satisfies-`requirements.txt` gate in CI
  with an unsatisfiable resolution, before ruff, mypy or any test runs, so
  the lock is recompiled here too. Only that one pin moves. The release is
  inert for this app: its headline change restores auto-collected logs when
  `enable_logs=True`, which `configure_error_tracking()` never passes, and
  the remaining fixes target integrations this app does not use.
- **Backend runtime:** `websocket-client` `>=1.9.0` → `>=1.9.1`. The bump
  raised only the declared range, leaving `requirements.lock` pinned at
  `1.9.0`; that fails the lockfile-satisfies-`requirements.txt` gate in CI
  with an unsatisfiable resolution, before ruff, mypy or any test runs, so
  the lock is recompiled here too. The pin resolves to `1.9.2`, the newest
  release satisfying the new floor, which adds a fix for a race in
  `WebSocketApp.close()` when the `run_forever()` thread clears the socket
  mid-handshake. Only that one pin moves.

## [7.1.2] - 2026-08-28

### Security

- **The published image now applies Debian security updates at build time.**
  The runtime stage inherited whatever OS packages `python:3.14-slim`
  happened to ship, so a Debian fix published between base-image rebuilds
  stayed unapplied — most recently the `util-linux` cluster
  (CVE-2026-53613, CVE-2026-53614, CVE-2026-53615, fixed in
  `2.41.5-0+deb13u1`), which turned the Trivy gate red on every pull
  request. An `apt-get upgrade` in the runtime stage takes those fixes
  instead of suppressing the finding, matching how the image already drops
  `pip`/`setuptools` rather than allow-listing their advisories. An
  `APT_REFRESH` build argument keeps that layer from being replayed stale
  out of the persistent Buildx cache: CI and the dev image pass the UTC
  date, so the upgrade re-runs once a day, and the release workflow passes
  its run id so a published image always resolves packages from the
  current archive.

### Dependencies

- **Backend runtime:** `uvicorn[standard]` `>=0.52.1` → `>=0.52.3`,
  `sentry-sdk[fastapi]` `>=2.66.1` → `>=2.68.0`, `sqlalchemy` `>=2.0.51`
  → `>=2.0.52` and `python-dotenv` `1.2.2` → `1.2.3`. Dependabot only
  moves the declared ranges, so `requirements.lock` was recompiled in the
  same change to keep the lock-satisfies-`requirements.txt` gate green;
  it moves exactly those four pins (`uvicorn` resolves to `0.52.4`) with
  no transitive churn.
  [#502](https://github.com/JacoboSanchez/volley-overlay-control/pull/502),
  [#503](https://github.com/JacoboSanchez/volley-overlay-control/pull/503),
  [#504](https://github.com/JacoboSanchez/volley-overlay-control/pull/504),
  [#505](https://github.com/JacoboSanchez/volley-overlay-control/pull/505)
- **Backend runtime:** `idna` `>=3.18` → `>=3.19`. Dependabot only moves the
  declared range, so both lockfiles were recompiled in the same change to
  keep the lock-satisfies-`requirements.txt` gate green; the resolution
  moves that one pin in `requirements.lock` and `requirements-dev.lock`
  with no transitive churn. The release restores the `std3_rules` option
  that had been inert since Unicode 16 — `_overlay_public_origin()` passes
  it explicitly when normalising `OVERLAY_PUBLIC_URL` into the CSP frame
  source, and the encoding is unchanged for every host the middleware
  accepts or rejects.
  [#510](https://github.com/JacoboSanchez/volley-overlay-control/pull/510)
- **Frontend (dev-only):** `@vitejs/plugin-react` `6.0.4` → `6.0.5`
  (restores a linear react-compiler preset filter after the 6.0.3
  regression), `rollup-plugin-visualizer` `7.0.1` → `7.1.1` (drops the
  deprecated `source-map` `0.8.0-beta.0` in favour of `0.8.0`) and
  `@testing-library/user-event` `14.6.3` → `14.6.4` (keyboard event
  `repeat` property fix).
  [#506](https://github.com/JacoboSanchez/volley-overlay-control/pull/506),
  [#507](https://github.com/JacoboSanchez/volley-overlay-control/pull/507),
  [#508](https://github.com/JacoboSanchez/volley-overlay-control/pull/508)

## [7.1.1] - 2026-08-16

### Changed

- **The Config panel opens on Teams, and Presets moved below Position &
  Size.** The section list now reads Teams → Overlay Style → Position & Size
  → Presets → …, so the fields an operator touches before every match come
  first and the saved-configuration entry point sits with the appearance
  settings it restores. Teams is also the section the panel opens on, in both
  the landscape sidebar and the portrait accordion; the preset list is now
  fetched only once that section is opened. The config-panel README
  screenshot was regenerated for the new section order.

## [7.1.0] - 2026-08-15

### Added

- **Revision-safe multi-operator control and privacy-preserving presence.**
  Every control-state response and WebSocket broadcast now carries a persisted
  monotonic revision. Bundled-client mutations conditionally send their last
  rendered revision; stale writes return `409 state_revision_conflict` and the
  UI reloads authoritative state instead of silently overwriting another
  operator. Browser tabs use ephemeral ids for an aggregate connected-
  controller indicator and optional audit attribution. A tab duplicated from
  a live one claims a fresh id instead of inheriting its opener's, so two
  real controllers are never counted (or attributed) as one. Presence and
  audit metadata never disclose the overlay owner's account identity, while
  clients that omit the new headers remain backward compatible. Background
  writes — the overlay locale sync that follows the operator's UI language — go
  through the same serialized mutation queue as scoring actions, so they can
  no longer send a stale revision alongside a point and lose one of the two
  to a conflict. The match-rule controls (mode, limits, auto side switch) and
  the config panel's Save use that queue too, and a change rejected by a
  conflict now says so instead of silently snapping back.
- **A usability, functionality and performance roadmap** now records the
  post-7.0 delivery order, user outcomes and measurable completion criteria in
  `docs/USABILITY_FUNCTIONALITY_PERFORMANCE_ROADMAP.md`.
- **Owner-scoped match calendar and bulk-delete APIs.**
  `GET /api/v1/matches/days` returns lightweight local calendar-day keys, and
  `POST /api/v1/matches/bulk-delete` removes up to 100 selected reports in one
  transaction without allowing ids from another account to cross the owner
  boundary. Selections survive paging, so the reports page splits a larger
  selection into requests the endpoint accepts, and refreshes the calendar
  after a deletion empties a day. Switching overlay, filter, sort or page
  while a list request is still open no longer lets the older response
  repopulate the table, and the shared history page treats an impossible
  date (`?day=2026-02-30`) as no filter instead of failing the request.

### Changed

- **Browser preferences and the recent overlay are isolated by account.**
  Language, board workflow settings, recent colours and the last owner OID now
  use the authenticated user id as their local-storage namespace. Existing
  unscoped values migrate once to the first account that reads them; later
  accounts start independently. Control links and public bookmarks use a
  separate guest namespace and no storage key contains their credential.
- **Overlay background work now uses one bounded, process-wide executor.**
  Creating or evicting a game session no longer creates or shuts down a
  private five-thread pool. Tasks remain FIFO within each per-user overlay
  key, different overlays can progress concurrently, and the bounded queue
  applies backpressure instead of retaining unlimited pending payloads.
  Unlabelled Prometheus metrics expose queue depth plus wait and run latency;
  worker and queue limits are operator-configurable. Scoring, display and
  customization endpoints run their work on a worker thread, so a saturated
  pool applies backpressure to that request alone instead of stalling every
  other request and live overlay update in the process. The WebSocket
  registry is lock-guarded for those cross-thread reads: a tab connecting
  while a mutation builds its response can no longer fail the request that
  was already applied.
- **Match-history browsing now stays bounded as archives grow.** The React
  reports page sends its mode/day/sort/page filters to SQL instead of fetching
  at most 500 matches and filtering them in memory. Summary queries omit the
  potentially large `audit_log` JSON column, sort ties deterministically, and
  the server-rendered history page uses the same filtered page queries. The
  post-restart latest-report lookup is now a one-row scalar query.

### Removed

- **Python 3.11 support. The minimum supported interpreter is now 3.14.**
  `requires-python` moves to `>=3.14`, ruff targets `py314`, and mypy
  type-checks against 3.14. CI drops the second interpreter with it: the
  backend job is no longer a matrix (a single 3.14 job replaces the
  `py3.11` / `py3.14` pair, so its coverage artifact is plain
  `coverage-xml`), and the frontend and security-scanner jobs — plus the
  release workflow, previously on 3.12 — now set up 3.14 as well.
  The Docker image already builds on `python:3.14-slim`, so container
  operators are unaffected; anyone running from source on 3.11
  must upgrade their interpreter before taking this release. With the
  floor raised, forward references that only existed to satisfy pre-3.14
  annotation evaluation are plain annotations again (PEP 649 defers them),
  and `SECURITY.md`'s out-of-scope note now names the base images the
  Dockerfile actually builds on.

## [7.0.0] - 2026-08-09

### Security

- **Request correlation and observability surfaces are now bounded and
  operator-controlled.** Client-provided `X-Request-ID` values are accepted
  only from a safe 64-character alphabet before being echoed or logged;
  malformed values are replaced. The request middleware now participates in
  W3C `traceparent`/`tracestate`, emits trace IDs in text and JSON logs, and
  propagates context through webhook and guarded outbound HTTP calls.
  `/metrics` remains open by default for compatibility, but can require a
  constant-time-compared `METRICS_TOKEN` bearer credential or be hidden with
  `METRICS_ENABLED=false`. Match-report HMACs now use a separately persisted
  `MATCH_REPORT_SIGNING_SECRET`; an upgraded installation seeds it from the
  current cookie key once so existing links survive, while later
  `SESSION_SECRET` rotation no longer affects report links.
  Fixes [#447](https://github.com/JacoboSanchez/volley-overlay-control/issues/447).

- **The remote-config fetch is now SSRF-guarded and never follows
  redirects.** `REMOTE_CONFIG_URL` was the only outbound `requests` call in
  the codebase with neither a `net_guard` check nor `allow_redirects=False`,
  even though whatever answers gets to set most of the app's configuration:
  the match-report signing key, `METRICS_TOKEN`, the `MATCH_REPORT_PUBLIC`
  gate, the webhook destination match state is POSTed to, and the
  `OVERLAY_PUBLIC_URL` origin that widens the CSP `frame-src`. It now runs the same
  `is_target_safe` check webhook delivery uses: a config host resolving to a
  private / loopback / link-local address is refused before the request
  fires, and a `30x` is reported rather than followed to whatever the
  redirect names. Deployments whose config source *is* internal (a Compose
  sidecar, an intranet file server) opt back in with the new
  `REMOTE_CONFIG_ALLOW_PRIVATE_IPS=true`; a refused fetch logs an error and
  falls back to the local environment. Part of [#441](https://github.com/JacoboSanchez/volley-overlay-control/issues/441).

- **The default Content Security Policy no longer permits string
  evaluation or arbitrary HTTPS iframes.** `script-src` drops the unused
  `'unsafe-eval'`; `frame-src` now allows only `'self'` and, for split-host
  deployments, the exact HTTP(S) origin configured by
  `OVERLAY_PUBLIC_URL`, using browser-compatible UTS #46 normalization
  for internationalized hostnames and WHATWG parsing for legacy IPv4 forms.
  The broad `img-src https:` source remains intentional because operators can
  configure external team-logo URLs.
  Fixes [#431](https://github.com/JacoboSanchez/volley-overlay-control/issues/431).

- **The rate limiter now covers the capability-token routes, and counts
  the status a token miss actually returns.** It watched only `/api/v1/`
  and counted only 401/403 — but an unknown `public_token` on
  `/overlay/*` or `/follow/*` is reported as **404**, so token guessing
  incremented nothing at all and was never throttled. A second `capability`
  surface now covers `/overlay/*`, `/follow/*` and `/match/*`, counting
  401/403/404. `/api/v1/` still ignores 404, where it means an ordinary
  missing resource rather than a credential probe.

  Buckets are keyed on `(surface, IP)` rather than IP alone. This is what
  makes widening the watched set safe: with one shared bucket, 403s
  collected by somebody's SPA against `/api/v1/` could have taken an
  on-air `/overlay/` browser source off the air — trading a brute-force
  risk for an availability one.

  `/ws/*`, `/media/**` and `/metrics` are deliberately still unwatched,
  and `AUTHENTICATION.md` now says why for each: a WebSocket handshake is
  ASGI scope type `websocket` and is structurally invisible to this
  middleware; `/media` carries no credential, so counting its 404s would
  risk blocking a venue's icons after an ordinary delete without
  addressing the actual concern (volume); and `/metrics` needs
  authentication, not throttling.

- **`AUTH_RATE_LIMIT_*` overrides now take effect.** They were evaluated
  at module import, so they only applied if the variable was set before
  the limiter was first imported — a footgun in tests and embedded use,
  and the reason the existing suite had to `importlib.reload` the module
  to change a limit. They are read per call now.

- **Cleared two of the three open Dependabot advisories on the frontend
  dev toolchain (build-time only).** `js-yaml` moves to 4.3.0 — the npm
  `override` floor was still `^4.2.0`, which pinned the tree to the last
  release affected by [GHSA-52cp-r559-cp3m](https://github.com/advisories/GHSA-52cp-r559-cp3m)
  (quadratic CPU on YAML merge-key chains). That also clears the
  `@redocly/openapi-core` alert, which was flagged only for depending on
  it. `brace-expansion` moves 5.0.6 → 5.0.9 in the modern `minimatch@10`
  chain, patching [GHSA-mh99-v99m-4gvg](https://github.com/advisories/GHSA-mh99-v99m-4gvg)
  (unbounded expansion → OOM) and
  [GHSA-3jxr-9vmj-r5cp](https://github.com/advisories/GHSA-3jxr-9vmj-r5cp).
  `npm audit` goes from 3 high to 1 high; nothing here ships to users.

  The remaining `brace-expansion` alert has **no upstream fix available**
  and is deliberately left alone rather than papered over. It is patched
  only in 5.0.8+, which changed its CommonJS export from the bare
  function to `{ expand, … }`. `minimatch` 3.x and 5.x do
  `const expand = require('brace-expansion')` and call it directly, so
  forcing 5.x on them throws `expand is not a function` and breaks
  `eslint` outright — and `eslint-plugin-react` (7.37.5) and
  `eslint-plugin-jsx-a11y` (6.10.2) are both already at their latest
  release and still depend on `minimatch@^3.1.2`. The 1.x/2.x/3.x/4.x
  maintenance backports do not clear the advisory either. Pinning those
  chains to their newest in-line release buys nothing and makes `npm
  audit` report 15 findings instead of 1, so the override is scoped to
  `minimatch@10` where 5.x actually loads. The exposure is a DoS on
  attacker-supplied glob patterns; these run at lint/build time over
  patterns from this repo's own config, and none of it reaches runtime.

### Added

- **The “My overlays” page now supports account-persisted favorites and
  fast filtering for long lists.** Favorite overlays sort first on every
  device, can be isolated with a one-click filter, and lists of six or more
  overlays gain name/id search with an explicit result count and empty state.

- **A property test for the live audit protocol, replacing five one-off
  regression tests with one invariant.** Review of the audit push protocol
  found five defects in the seam between the `GET /audit` read, the
  `audit_append` / `audit_invalidate` frames and the per-OID log lock —
  including one introduced while fixing another of the same shape. Both
  halves of that seam are now driven by randomised, seeded interleavings of
  log mutations (append, undo, rapid-pair tombstone/restore, clear, delete,
  rotation), transport faults (dropped, duplicated, reordered frames,
  disconnect/reconnect), transient read failures and board switches, and
  checked against one property: a client that believes it is current shows
  exactly what the log holds at the version it holds, and never shows a row
  the board never logged. `tests/test_audit_convergence_property.py` drives
  the real `action_log` — lock, tombstone filter, record cache and real
  rotation included — against a port of the client reducer, and
  `frontend/src/test/useAuditFeed.property.test.tsx` drives the real
  `useAuditFeed` hook against a model of the log; only the wire between them
  is faked. Each of the five reviewed defects is pinned as an injectable
  regression seed with a test asserting the property fails under it, so the
  next defect of that shape is caught by the property rather than by
  remembering to write its one-off test.
  Fixes [#488](https://github.com/JacoboSanchez/volley-overlay-control/issues/488).

- **Backfilled tests for the three highest-risk untested surfaces.**
  `frontend/src/test/useDoubleTap.test.tsx` covers the press-gesture state
  machine behind every score, timeout and set button — single tap, double
  tap, long press and their documented priority, the touch/mouse and
  keyboard-repeat guards, the cancel paths, the browser defaults the hook
  suppresses, and timer cleanup on unmount.
  `frontend/src/test/useScoreActions.test.tsx` covers the scoring handlers
  and the point-type-picker gate, including the referential stability that
  keeps a WebSocket state push from re-rendering the board's action context.
  `tests/test_match_report_access.py` covers the authorization gate on
  `/match/{id}/report` directly: public mode, signed capability URLs, the
  owner cookie, and every path that denies access.
  Fixes [#442](https://github.com/JacoboSanchez/volley-overlay-control/issues/442).

- **Opt-in privacy-scrubbed Sentry reporting and live operational gauges.**
  Setting `SENTRY_DSN` enables FastAPI error reporting and optional
  transaction sampling without sending request bodies, cookies, query strings,
  or capability-bearing URL paths. Errors and sampled transactions — including
  their spans, breadcrumbs, and transaction names — go through the same
  scrubber. `voc_rate_limit_blocked_buckets{surface}`
  reports buckets blocked right now, and the existing dead-letter gauge is
  refreshed from persistent storage at scrape time so restart does not reset
  the observed queue depth.

- **The backend typing gate now rejects every unannotated function.**
  All remaining application signatures are typed, including the
  `GameSession`/`Backend` game-service path and ASGI middleware boundaries;
  mypy now enables `disallow_untyped_defs` and disables implicit optionals,
  with Ruff `RUF013` enforcing the same optional-parameter syntax.
  Fixes [#443](https://github.com/JacoboSanchez/volley-overlay-control/issues/443).

- **The JavaScript and CSS that render the on-air overlays now pass the same
  automated quality gates as the React SPA.** ESLint checks every first-party
  script in `overlay_static/js/` with browser globals plus blocking
  `no-undef`/`no-unused-vars`; Prettier covers those scripts and all 35 overlay
  stylesheets; and Stylelint checks the CSS for invalid, duplicated, or
  deprecated declarations. Vendored `gsap.min.js` remains explicitly
  excluded. CI and pre-commit both enforce the expanded scope, with regression
  tests guarding the paths and commands. The first pass removed two dead
  JavaScript helpers and fixed duplicated selectors, viewport fallbacks, and
  deprecated wrapping declarations without changing overlay behavior.
  Fixes [#435](https://github.com/JacoboSanchez/volley-overlay-control/issues/435).

- **`limit` / `offset` paging on every account list endpoint**, closing
  the last unbounded reads
  ([#433](https://github.com/JacoboSanchez/volley-overlay-control/issues/433)).
  `GET /teams/catalog`, `/my/groups`, `/overlays`, `/icons`,
  `/customization/presets`, `/admin/team-groups`, `/admin/presets` and
  `/admin/users` all take the two parameters and push them into SQL. **Response bodies are unchanged** — a bare JSON array
  is still a bare JSON array; the full in-scope total travels in a new
  `X-Total-Count` header (exposed through CORS), so a client can tell a
  complete page from a truncated one without every existing consumer
  learning a new envelope. A caller that sends nothing gets
  `LIST_DEFAULT_LIMIT` rows — set well above any realistic catalog, so
  existing clients see no change — and no caller can ask for more than
  `LIST_MAX_LIMIT`. Both defaults live in `.env.example`.
  `GET /icons` pages the *global* library only — `mine` is already capped
  by `ICONS_MAX_PER_USER`. `GET /teams/catalog` gained a `scope` parameter:
  `global` (the default, the admin catalog) or `all` (every global team plus
  the caller's own customs), which gives the "All teams" roster embedded in
  `GET /my/groups` a pageable home of its own. The two export endpoints
  (`/admin/teams/export`, `/admin/presets/export`) deliberately do **not**
  page: they are backup surfaces where a silently truncated page would
  mean silently losing data on the next import.

  The bundled SPA walks every page. Its overlays, team catalog, groups,
  icon library and preset screens all render the complete listing, so the
  client follows `X-Total-Count` until it has everything rather than
  showing a silently truncated first page. A response without the header
  (an older server) is treated as a single complete page.

  Every paged `ORDER BY` ends in a unique key. `teams.name`, `icons.name`
  and `presets.name` carry no uniqueness constraint, so ordering by name
  alone would let the database return tied rows in a different order per
  query — and a client walking pages would then see some rows twice and
  miss others.

- **A background sweeper for expired login sessions.** `auth_sessions`
  rows were only ever deleted when their own token was presented again, so
  a user who logged in and then cleared their cookies left a row behind
  permanently (`SESSION_TTL_HOURS` defaults to 14 days). A periodic purge
  now runs alongside the existing in-memory session cleanup, on its own
  `AUTH_SESSION_SWEEP_INTERVAL_SECONDS` interval (6 h; `0` disables it for
  operators running an external janitor).

- **`tests/test_docs_consistency.py` — a drift guard for mechanically
  checkable doc claims**, in the same spirit as `tests/test_env_docs.py`.
  It asserts that the overlay-template and selectable-style counts quoted
  in the docs match what is on disk, that README's explicit style list
  matches `get_available_styles_list()`, that the documented quality-gate
  table matches the steps in `ci.yml` **in both directions** (a CI step
  that can fail the build and is not documented also fails), that every
  relative cross-document link and `#anchor` resolves, and that the
  changelog archive split stays clean. Each check fails loudly if its own
  pattern stops matching, so a reworded doc cannot silently disable the
  guard. This class of error — a template count stated as both 16 and 30,
  a gate list missing six gates CI fails on — is what
  [#448](https://github.com/JacoboSanchez/volley-overlay-control/issues/448)
  was opened about.

- **`voc_rate_limit_blocks_total{surface}`** — counts requests
  short-circuited with 429. Previously a brute-force attempt and a
  shared-NAT lockout of legitimate operators were indistinguishable in
  `/metrics`: both were just a `status="429"` label on the latency
  histogram, so an operator could not alert on either.

### Changed

- **Common overlay actions are now available directly from every collapsed
  card.** Operators can control the scoreboard or inspect its visual output in
  one click; creation, share/OBS links, naming, and destructive actions use a
  clearer progressive hierarchy with larger touch targets. Newly-created
  overlays are briefly highlighted, and the mobile layout keeps multiple
  boards within the first viewport. The account-page screenshots were
  regenerated to match the new interface.

- **The config panel's structure now matches its concerns.** The 675-line
  `ConfigPanel.tsx` mixed six of them: the form model, four independent
  remote lookups, history/back interception, save orchestration, the section
  registry and two full alternate layouts. It is now a ~250-line composition
  over `useConfigModel`, `useConfigOptions`, `useUnsavedChangesGuard`, a
  single `CONFIG_SECTIONS` registry (replacing four parallel structures a new
  section had to be added to in lockstep) and per-surface components for the
  top bar, bottom bar, section nav and section body. The dead `actions` prop
  is gone, and the five `setSetting as XSectionProps['setSetting']` casts —
  type holes with the same effect as `as any`, invisible to
  `no-explicit-any` — are replaced by the shared `SetSetting` type.
  Refs [#438](https://github.com/JacoboSanchez/volley-overlay-control/issues/438).

- **The SPA's API client is split by domain.** `api/client.ts` was a single
  909-line module with 139 exports that every consumer imported wholesale,
  so the login page reached the entire admin surface through the same module
  object. It is now `api/http.ts` (the transport: `fetch`, `ApiError`, the
  paginated-listing walk, the board credential mode) plus one module per
  route family — `board`, `auth`, `admin`, `teams`, `icons`, `presets`,
  `overlays`, `reports`, `app`. Every consumer imports only the domain it
  uses; the request behaviour is unchanged.
  Refs [#438](https://github.com/JacoboSanchez/volley-overlay-control/issues/438).

- **Shared hooks replace the SPA's copy-pasted list and action
  scaffolding.** `useAsyncAction` gains an `onError` option and is joined by
  `useAsyncRunner` (one pending flag and one error slot for a screen's whole
  set of actions) and `useToastAction`, replacing roughly fifty hand-rolled
  `useState(false)` busy flags and twenty-five repetitions of the same
  ApiError-detail ternary. `useTeamSelection` — hardcoded to numeric team ids,
  which is why the reports page grew its own near-identical copy — is now the
  generic `useSelection<K>`, shared by the reports, teams and admin-teams
  screens. No behaviour change.
  Refs [#438](https://github.com/JacoboSanchez/volley-overlay-control/issues/438).

- **The unsaved-changes prompt uses the app's own dialog.** Leaving the
  config panel with unsaved edits raised a browser `window.confirm` —
  unstyled, untranslated and ignoring the `ConfirmProvider` already mounted
  around the board. It now uses the same styled, translated confirmation as
  the reports and admin pages, on the back button, a swipe-back gesture, the
  dashboard link and an overlay switch alike.
  Refs [#438](https://github.com/JacoboSanchez/volley-overlay-control/issues/438).

- **The control SPA now loads account pages on demand instead of all at
  once.** `AppRouter` statically imported all thirteen pages, so anyone
  sitting on the login screen downloaded the admin, teams, reports,
  overlays and presets pages — and their transitive dependencies (icon
  library and picker, match calendar, JSON import/export, the colour
  picker) — before the login form could render. The eight signed-in
  account pages are now lazily loaded behind a Suspense boundary in
  `AccountLayout`, and the build splits React/Router and `react-colorful`
  into their own vendor chunks. The router chunk drops from 128 kB to
  16.8 kB; the unauthenticated front door and the board stay eager, since
  they are the first paint. No behaviour or layout change.
  Refs [#446](https://github.com/JacoboSanchez/volley-overlay-control/issues/446).

- **The control SPA no longer polls the audit log.** The momentum strip and
  the history drawer each re-fetched `GET /api/v1/audit` after every
  confirmed point — roughly 150–200 extra round trips over a five-set match,
  each racing the request that caused it. The backend now streams audit
  rows over the control WebSocket (`audit_append` / `audit_invalidate`, see
  [FRONTEND_DEVELOPMENT.md](FRONTEND_DEVELOPMENT.md)), and the board reads
  the log twice per board — once on mount and once when the socket opens,
  which closes the gap where an action by another client lands before the
  handshake — then follows it live. `GET /api/v1/audit` gains a `version`
  field and remains authoritative; it now answers **503** when the log
  cannot be read, rather than an empty page whose version would tell a
  following client it was up to date. A dropped message costs one extra
  fetch, never a wrong history. Verified end to end: scoring issues no
  audit request at all.
  Refs [#446](https://github.com/JacoboSanchez/volley-overlay-control/issues/446).

- **Material Icons is subsetted to the icons the app actually draws.** The
  SPA loaded the full ~2,200-glyph font — 125 kB of WOFF2 on first paint —
  to render 74 icons. It now ships a 5 kB subset built from the canonical
  list in `frontend/src/icons.ts` by
  `scripts/icons/build_font_subset.py`. A test fails the build if an icon is
  used without being listed, so a missing glyph surfaces in CI rather than
  as a blank box on an operator's screen. `material-icons` moves to
  devDependencies, leaving four runtime dependencies.
  Refs [#446](https://github.com/JacoboSanchez/volley-overlay-control/issues/446).

- **The HUD show/hide-controls handle is a real button.** It was a `div`
  with `role="button"`, `tabIndex` and a hand-written Enter/Space key
  handler — the last such element in the source tree. It now uses a native
  `<button>`, which brings correct keyboard and disabled semantics from the
  platform, and gains the `aria-expanded` state it never exposed. Appearance
  is unchanged.
  Refs [#446](https://github.com/JacoboSanchez/volley-overlay-control/issues/446).

- **Frontend type checking is stricter.** `tsconfig` adds
  `exactOptionalPropertyTypes`, `verbatimModuleSyntax` and
  `noFallthroughCasesInSwitch`, and ESLint now enforces the matching
  `consistent-type-imports` rule. This is a contributor-facing change with
  no runtime effect: the resulting fixes were type annotations and import
  statements only. `useGameState` also narrows the overlay id once rather
  than asserting it non-null at fourteen call sites, so an action fired
  without a board reports a failure instead of requesting a `null` one.
  Refs [#446](https://github.com/JacoboSanchez/volley-overlay-control/issues/446).

- **A slow remote config can no longer stall a request.** The background
  revalidation held `EnvVarsManager._lock` across its HTTP round-trip, so
  once a fetch outlived the 10s cache TTL any reader — the per-response CSP
  header lookup, the metrics token, the report gate — blocked on the socket
  inside an async handler. The fetch now runs outside the lock, which is
  taken only to swap the finished payload in, so stale-while-revalidate
  delivers what its name promises.
  [#441](https://github.com/JacoboSanchez/volley-overlay-control/issues/441).

- **Six more settings now honour `REMOTE_CONFIG_URL`.** The auth rate
  limiter (`AUTH_RATE_LIMIT_MAX_FAILURES`, `_WINDOW_SECONDS`,
  `_BLOCK_SECONDS`), the security-header knobs (`SECURITY_CSP`,
  `SECURITY_HSTS_SECONDS`), the Sentry settings, `OVERLAY_LOCALE` and
  `DEFAULT_TEAM_LOGO` read through `EnvVarsManager` instead of
  `os.environ`, so a remote config can set them rather than being silently
  ignored. That retires three more private parsers — including a fourth
  `_env_int` clone in the rate-limiter. The readers that stay on
  `os.environ` are the ones needed *before* the fetch can happen
  (`DATABASE_URL`, the cookie `SESSION_SECRET`, `ADMIN_BOOTSTRAP_TOKEN`,
  `TRUSTED_HOSTS`, `CORS_ALLOWED_ORIGINS`, `LOG_REDACT`); a new
  `tests/test_env_read_path.py` keeps that list exhaustive instead of
  aspirational. One behaviour change: a rate-limit knob set to `0` or a
  negative number now falls back to its documented default with a warning
  rather than being silently clamped to `1`.
  [#441](https://github.com/JacoboSanchez/volley-overlay-control/issues/441).

- **Environment configuration has one read path again, and it validates
  where the value is read.** Three mutually inconsistent mechanisms had
  grown up around 54 variables: `EnvVarsManager` (the only one honouring
  `REMOTE_CONFIG_URL`), module-level `_env_int`/`_env_float` helpers in
  `app/constants.py` reading `os.environ` directly at import time, and a
  third integer parser in `app/conf.py` — with `app/config_validator.py`
  as a fourth layer that clamped values by **mutating `os.environ`** at
  startup. Everything now goes through `EnvVarsManager`, which gained typed
  accessors — `get_int_env`, `get_float_env` (with inclusive `minimum` /
  `maximum` and an `exclusive_minimum` for timeouts) and `get_enum_env`
  alongside the existing `get_bool_env`. A malformed or out-of-range value
  degrades to the caller's default with one warning naming the variable and
  the constraint it broke, instead of being clamped in a startup pass that
  the actual reader could not see. `app/constants.py` still resolves its
  tunables once at import — several are baked into FastAPI route signatures
  — but it now reads them through the same path, so remote-config
  deployments configure them like anything else. [#441](https://github.com/JacoboSanchez/volley-overlay-control/issues/441).

### Fixed

- **The config panel no longer fails its option lookups silently.** The team
  groups, output links, overlay styles and per-style capabilities were each
  fetched with a bare `.catch(console.warn)`, so a failure left the operator
  looking at an empty dropdown with no explanation and no way to try again —
  while the save path beside it had a proper error banner. A failed lookup now
  raises a retryable banner, and one dead lookup no longer blanks the other
  three.
  Refs [#438](https://github.com/JacoboSanchez/volley-overlay-control/issues/438).

- **The config panel's section list is now announced correctly.** Accordion
  headers carried no `aria-expanded`/`aria-controls` and sidebar entries no
  `aria-current`, so a screen reader could not tell which section was open —
  unlike the team rows, overlay switcher, preset picker and match calendar,
  which all do this already.
  Refs [#438](https://github.com/JacoboSanchez/volley-overlay-control/issues/438).

- **A failed customization refresh no longer passes silently.** After a save
  from the config panel, the SPA re-reads customization from the server; that
  read discarded every error into an empty `catch`, so a network failure left
  the panel showing values the server had never confirmed with nothing on
  screen to say so. The failure now raises an error toast, and the last
  known-good customization is kept rather than cleared. The background
  overlay-locale sync uses the same call and stays quiet, as before.
  Refs [#446](https://github.com/JacoboSanchez/volley-overlay-control/issues/446).

- **Group listings no longer issue a query per group.** Every board load
  ran `GET /board/team-groups`, which spent `1 + 3N` queries — and
  materialised every `Team` row of every group — purely to compute a
  `count`. It now answers from two aggregate queries and reads no team
  rows at all. `GET /my/groups` similarly cost four queries per group, one
  of them a duplicate (`group_effective_teams` and `user_group_team_ids`
  each re-ran the same per-user membership lookup); it now costs a fixed
  two, and `/admin/team-groups` fetches its members in one batched query
  instead of one per group. Part of
  [#433](https://github.com/JacoboSanchez/volley-overlay-control/issues/433).

- **Indexes on the columns every listing filters and orders by**
  (migration `0005_perf_indexes`, which skips any index already present so a
  large PostgreSQL deployment can create them with `CREATE INDEX
  CONCURRENTLY` beforehand — see README, *Upgrading a large PostgreSQL
  deployment*): `teams.is_global`, `teams.name`,
  `team_groups.is_active`, `icons.is_global`, `presets.scope`,
  `presets.is_active`, and `auth_sessions.expires_at` — the last of which
  is what keeps the new session sweeper from being a full-table scan. The
  migration test now compares model indexes against the migrated schema in
  the same way it already compared columns, so an `index=True` added
  without a migration fails CI instead of only ever existing on a freshly
  `create_all`-ed test database.

- **`DELETE /matches/{id}` and `POST /matches/{id}/sign-url` no longer
  load the whole match snapshot to check ownership.** Both read
  `final_state`, `customization` and the entire `audit_log` JSON column
  solely to compare one integer, and neither uses the payload afterwards.
  They now select just the owning `user_id`.

- Stale credential-transport and reconnect documentation no longer describes
  the control WebSocket as cookie-only or claims capability signatures and
  tokens never travel in URLs. It now follows the implemented cookie,
  `?c=`, and `?u=&oid=` modes and the client's backoff behaviour.

- A dangling `#state-model` anchor in `FRONTEND_DEVELOPMENT.md` (the
  heading is *State Model Reference*), and the `/api/v1/ws` module
  docstring, which said the endpoint was authorized "two ways" when it
  resolves three.

- Two wrong paths in the new `AUTHENTICATION.md` §2.3 rows: the live-stats
  route is `/api/v1/matches/live/stats` (not `/api/v1/live-stats`), and the
  board team-group parameter is `{group_key}`. The guard now checks every
  path in that table against the committed OpenAPI schema, so a route
  inventory can no longer send an integrator to a 404.

- `FRONTEND_DEVELOPMENT.md`'s WebSocket section listed only two of the three
  credentials `/api/v1/ws` accepts, omitting the `?u=<username>&oid=<oid>`
  public bookmark that the bundled client already emits — so an integrator
  could have concluded bookmark-mode boards get no real-time updates. It now
  tabulates all three, and notes that the `X-Control-Token` header form is
  unavailable on a browser WebSocket.

- **Match-rule validation no longer silently skips remote-config
  deployments.** `validate_config()` clamped `MATCH_GAME_POINTS`,
  `MATCH_GAME_POINTS_LAST_SET` and `MATCH_SETS` in `os.environ` at startup,
  but `Conf` reads them through `EnvVarsManager`, which prefers the remote
  config cache over `os.environ` — so a remote `MATCH_GAME_POINTS=-5`
  reached the match rules unvalidated and produced a set that could never
  be won. The bound now travels with the read (`minimum=1`), so it applies
  to every source. `APP_PORT` is likewise validated (1–65535) where it is
  read, so a typo can no longer yield an overlay output URL of
  `http://localhost:notaport`, and `WEBHOOKS_TIMEOUT_S` — previously read
  with no validation at all, and missing from its own module's env-var
  docstring — must now be greater than zero. Fixes [#441](https://github.com/JacoboSanchez/volley-overlay-control/issues/441).

- **Docker Compose no longer drops unlisted application settings from
  `.env`.** Both the host-port and Traefik deployment files now pass the full
  optional `.env` through to the container, including security headers, auth
  rate limits, request caps, icon limits, webhook retries, WebSocket limits,
  and future settings. This optional-file support requires Docker Compose
  2.24.0 or newer. Environment documentation guards now also catch stale
  example entries and indirect `_env_*` readers. Fixes
  [#445](https://github.com/JacoboSanchez/volley-overlay-control/issues/445).

### Deprecated

- **The legacy `C-id[/style]` OID prefix is now dated for removal in
  `7.0.0`.** Nothing has produced it since the multi-user refactor — the UI,
  the docs and overlay CRUD all use the bare id — but five files still carry
  the shim so an OBS source or bookmark saved before that refactor keeps
  resolving. It stays accepted (and stripped) until 7.0.0; `_LEGACY_PREFIX`
  in `app/overlay_backends/utils.py` lists every call site to drop then.

### Removed

- **`app/config_validator.py`, `REST_USER_AGENT`, and the unreachable
  championship-layout branch.** The startup validator is gone with the
  read-time validation that replaces it (above), and with it the
  hand-maintained duplicate of `logging_config`'s default level. `Backend`
  kept a configured `requests.Session` (`REST_USER_AGENT`, a retrying
  HTTP adapter) and a `process_response` helper from the era when it
  called a cloud overlay service; it has made no outbound HTTP request
  since that backend was removed, so all three are deleted along with the
  env var, its `.env.example` entry and its Compose pass-through.
  `Conf.id` was a hardcoded legacy UUID whose only reader compared it
  against `State.CHAMPIONSHIP_LAYOUT_ID` — a different hardcoded UUID, so
  the `Sets Display` branch it guarded could never execute; both constants
  and the branch are gone. Part of [#441](https://github.com/JacoboSanchez/volley-overlay-control/issues/441).

- **The legacy flat team roster and its routes.** Groups replaced the flat
  per-user list as the unit of team selection, but the old model, service
  helpers and seven endpoints stayed behind it: `GET /api/v1/teams`,
  `GET|POST /teams/mine`, `POST /teams/mine/remove`, `GET /team-groups` and
  `POST /team-groups/{id}/copy-to-mine` are gone, along with the
  `user_team_list` table (dropped by migration `0004`). Nothing is lost with
  it — a team's own `owner_user_id` already determined what the virtual "All"
  group showed, so the table only ever mirrored a fact the schema could
  answer without it, and the SPA had already moved to `/my/groups*`. Two
  `teams_service` readers left without a caller (`list_active_groups`,
  `list_user_custom_teams`) went with them.

  **Migration `0004` carries the roster forward before dropping it.** A roster
  row for a *global* team is the only record that a user ever picked it, so
  those memberships are copied into that user's private **"My teams"** group
  (created if they have none) rather than discarded — which is the copy the
  code comments have attributed to a "0007 migration" that the migration
  squash lost. Custom teams need no copy; `teams.owner_user_id` already
  implies them. If your users added global teams through the old
  `POST /teams/mine` and never put them in a group, those teams now appear in
  their "My teams" group. Downgrading past `0004` reconstructs the table from
  those same two sources, so a rollback serves a populated `GET /teams`
  instead of an empty one.

  **One behaviour change:** `DELETE /api/v1/teams/mine/{team_id}` now deletes
  a custom team the caller owns and returns `404` for anything else. It
  previously also unlinked a *global* team from the caller's roster; with no
  roster, a global team is dropped from a single group via
  `DELETE /my/groups/{group_id}/teams/{team_id}` instead. The SPA only ever
  called it for custom teams.

- **Four dead modules and a compatibility shim** (~700 LOC total):
  `app/overlay/models.py` (Pydantic models with no reference anywhere),
  `app/api/presets_store.py` (the pre-DB on-disk preset store — `slugify`
  moved to `app/presets_service.py`, the rest deleted), `app/app_storage.py`
  (NiceGUI-era in-memory UI state, kept alive only by a `@patch` target),
  and `app/api/oid_validation.py` (a re-export of `app/id_validation.py`
  whose three in-tree callers now import from the canonical module).
  The unreferenced `PRESETS_MAX_RECORDS` env var goes with the preset store.
  Closes [#434](https://github.com/JacoboSanchez/volley-overlay-control/issues/434).

### Documentation

- **The two ways to control a board without logging in are finally
  documented.** An overlay's `control_token` (the shareable
  `/board?c=<token>` operator link) and the `public_control` flag (the
  stable `?u=<username>&oid=<oid>` bookmark) both grant *full board
  control with no login*, and neither appeared anywhere in the
  operator-facing docs — not even in the auth audit, which carefully
  covered `/media/**` while omitting these. `AUTHENTICATION.md` gains
  §1.2, a four-credential table (owner cookie, control token, public
  bookmark, OBS `public_token`) with precedence, failure statuses and how
  to revoke each; `README.md` gains a *Sharing board control* section
  aimed at operators. Both state plainly that `public_control` trades an
  unguessable token for a **guessable** URL — anyone who guesses a
  username and an overlay id gets the board — so it is off by default and
  belongs on trusted networks only. Fixes
  [#430](https://github.com/JacoboSanchez/volley-overlay-control/issues/430).

- **Session revocation is documented per mechanism, because they differ.**
  `AUTHENTICATION.md` §1.2 now spells out that logout revokes the current
  session, a **self password change deliberately keeps it alive** (every
  *other* session is revoked), and only an admin password reset or account
  delete kills all of them. The distinction matters after a cookie theft: if
  an attacker holds a copy of the cookie you are currently using, changing
  your password from that same browser does not lock them out — log out, or
  have an admin reset the account. Behaviour is unchanged; the docs
  previously listed "password change" as a revocation without the caveat,
  contradicting §2.2 of the same file.

- **The route inventory is complete and method-accurate for the first
  time.** 36 registered `/api/v1` routes had no row in `AUTHENTICATION.md`
  — every `/teams/mine*`, `/my/groups*` and `/customization/presets*`
  route, four `display/*` board actions, the whole admin
  teams/groups/presets surface, and the two unauthenticated endpoints
  (`/app-config`, `/_log`). Five non-API surfaces were missing too
  (`/metrics`, `/health/ready`, both `/match/{id}/report*` routes, and the
  gated `/matches/{public_token}` history listing). A document calling itself the
  per-route auth inventory while omitting 43% of the API is worse than
  none: a reader takes absence for "not an access path".

  The legend also gained a `G` class for routes that use hand-written,
  multi-mode access checks rather than a uniform route dependency — the two
  match-report routes and the
  `/matches/{public_token}` history listing, which were
  listed as `—` ("always public") under a section that closes by calling
  everything in it intentionally public, while `check_read_access` in fact
  returns `401` to an anonymous caller. Marking a protected route public in
  the document whose job is being unambiguous about access is the worst
  single error this file can contain. The history listing carried a second
  trap: a `{public_token}` in the path does not make the token the
  credential — there it only selects the overlay, and access still needs
  the owner's cookie or `MATCH_REPORT_PUBLIC`. Every remaining `—` row was
  audited against its handler.

  The guard now compares **`(method, path)` pairs across the whole schema**,
  in both directions. Path-only comparison had let rows advertise methods
  that 405 — `GET /api/v1/admin/teams` among seven such claims, all from
  over-compressed rows that listed two methods against two paths where each
  method belonged to only one. Schema-exempt WebSockets, hidden routes, and
  static mounts are also checked as exact operations, and mount coverage is
  exercised in both backend-only and built-frontend layouts.

- **The route inventory now distinguishes "needs a login" from "needs a
  board credential".** `AUTHENTICATION.md` §2.3 marked the whole scoring
  surface `Y + OID` ("requires a logged-in user"), which was wrong: those
  routes are reachable with a control token and no account. They are now
  `B`, and the missing rows (`/audit`, `/live-stats`, `/session/rules`,
  `/game/start-match`, `/game/undo`, `/style-capabilities`, `/board/*`,
  overlay CRUD, `regenerate-control-token`) are listed. `/api/v1/ws` was
  documented as cookie-only and accepts all three board credentials.

- **One home per topic across the docs.** The auth model was maintained
  independently in four files (`README.md`, `AGENTS.md`,
  `AUTHENTICATION.md`, `DEVELOPER_GUIDE.md`), which is how they drifted
  apart. `AUTHENTICATION.md` is now the single source of truth; the others
  carry a one-line summary and a link. `AGENTS.md` gains a documentation
  ownership table naming the owning file for each topic, and
  `FRONTEND_DEVELOPMENT.md`'s *Authentication* section now documents the
  control-token option a headless client actually wants (with a `curl`
  example) instead of restating the cookie model. Fixes
  [#448](https://github.com/JacoboSanchez/volley-overlay-control/issues/448).

- **The release workflow archives a superseded major by itself.** Cutting a
  version that bumps the major now moves the old major into
  `docs/CHANGELOG-archive.md` and retargets the "current major (N.x)"
  sentence, inside the release commit — so `main` never has to pass through
  a state where the changelog spans two majors. Minor and patch releases
  move nothing, and `--dry-run` previews which releases would move without
  writing. Neither file's heading states a version *range* any more: that
  was one more hand-maintained number waiting to drift.

- **`CHANGELOG.md` is 83 KB instead of 288 KB.** Releases `5.9.0` and
  earlier moved to
  [`docs/CHANGELOG-archive.md`](docs/CHANGELOG-archive.md), linked from the
  top of the live file. An entry is mandatory on every PR, so every
  contributor and every agent was reading and appending to a 5,400-line
  file; the live one now covers the current major plus `[Unreleased]`. No
  entry was reworded and none was lost. `scripts/release/cut_changelog.py`
  only ever reads `[Unreleased]`, so the release workflow is unaffected;
  the once-per-major archiving procedure is in `CONTRIBUTING.md`.

- **Concurrent overlay updates can no longer roll back persisted state.**
  Mutations and atomic JSON writes are now ordered per overlay across both
  synchronous and asynchronous callers, so a delayed older snapshot cannot
  replace a newer one on disk. The shared persistence cores also keep the
  sync and async paths on the same locking behavior. Fixes
  [#429](https://github.com/JacoboSanchez/volley-overlay-control/issues/429).

- **Screen readers now follow the selected language throughout the scoring
  controls.** Score, timeout, serve, dialog, and recent-action accessible
  labels and gesture instructions now use the six-locale catalog. Icon-only
  HUD controls expose translated names and pressed state without announcing
  Material icon ligatures, and a source guard rejects new hard-coded
  accessible text. Fixes
  [#436](https://github.com/JacoboSanchez/volley-overlay-control/issues/436).

- **Scoring a point no longer re-reads and re-parses the entire audit
  log.** `GameService.add_point` writes its audit record *before* building
  the state response, and that write bumps the log version the live-stats
  memo is keyed on — so the memo missed on every single point, and each
  miss walked the active audit file plus every rotated one
  (`AUDIT_LOG_MAX_BYTES` × `AUDIT_LOG_MAX_FILES`, 25 MiB with the
  defaults), `json.loads`-ing every line before running nine aggregation
  passes.

  `action_log` now keeps the parsed records per OID and folds each
  newly-written record into that cache, so the steady-state cost of a
  point is one line appended to a file rather than a full reparse. The
  cache is invalidated on rotation (which can discard the oldest file) and
  on `clear`/`delete`. Aggregation logic is untouched — this changes only
  how the records reach it.

  Handlers still call `GameService` synchronously on the event loop, as
  before. Moving those calls to a worker thread was tried and reverted:
  the single-threaded loop is what currently makes a mutation atomic with
  respect to every other handler, and `session.lock` is held only by the
  mutation routes — `/state` and the WebSocket snapshot never take it,
  and `get_state` itself writes via `_sync_table_tennis_serve`. Offloading
  therefore needs a full audit of every session reader first, tracked
  separately.

- **`WSHub` no longer depends on being called from the event loop to
  deliver a broadcast.** `broadcast_sync` resolved its loop with
  `asyncio.get_running_loop()`, which raises off-loop; the handler logged
  at debug level and returned, so the broadcast vanished with no visible
  error. Every current caller does run on the loop, so this was latent
  rather than live — but it made "must run on the loop" an undocumented
  precondition of a fire-and-forget API. `WSHub` now captures the loop at
  startup and schedules through `call_soon_threadsafe` when off-loop, the
  same approach `ObsBroadcastHub` already used.

- **The per-OID caches are now released when a session is retired.** The
  live-stats payload and the parsed audit records were keyed by OID and
  never evicted — `clear_cache` was documented as test-only, "production
  never needs it" — so an instance retained the full history of every
  overlay it had ever served. `SessionManager.remove` and
  `cleanup_expired` now drop both.

- **Live-stats failures are no longer silent.** Five `except Exception`
  handlers in `game_service.py` returned a fallback with no log line. The
  one wrapping `compute_live_stats` was the worst: on failure `/state`
  degraded permanently and invisibly (`current_set_started_at` became
  `None`, the summary set silently fell back to `current_set - 1`). All
  five now log.

- **The Docker healthcheck no longer marks the container permanently
  unhealthy when `APP_PORT` is changed.** Both `docker-compose.yml` and
  `docker-compose.traefik.yml` hardcoded `localhost:8080` in their
  `healthcheck.test`. A compose-level healthcheck overrides the image's
  own `HEALTHCHECK` (which already resolved `APP_PORT` correctly), so any
  operator moving the app off 8080 got a container that never became
  healthy — and, behind Traefik's health-gating plus
  `restart: unless-stopped`, never became routable either. Both files now
  interpolate `${APP_PORT:-8080}`, as does the published container port in
  `docker-compose.yml`.

### Security

- **Frontend build tooling now uses `fast-uri` 3.1.4.** The transitive
  dependency (via `vite-plugin-pwa` / Workbox / `ajv`) is bumped from
  3.1.2 to include the fixes for GHSA-4c8g-83qw-93j6 and
  GHSA-v2hh-gcrm-f6hx.

- **`requirements.lock` no longer ships versions below the floors declared
  in `requirements.txt`.** CI and the Dockerfile install from the lock
  only, so the declared minimums were not being enforced: the lock carried
  `fastapi==0.137.2` against a `>=0.139.2` floor, `uvicorn==0.49.0`
  against `>=0.51.0`, and `alembic==1.18.4` against `>=1.18.5`. (The two
  CVE-driven floors, `starlette` and `urllib3`, were correctly pinned.)
  The lock has been recompiled, and CI now fails when it cannot satisfy
  `requirements.txt`.

- **Migrated the router off the vulnerable `react-router-dom`.**
  `react-router-dom@7.18.1` is affected by GHSA-qwww-vcr4-c8h2 (high, RSC
  Mode CSRF bypass) and no patched release exists — 7.18.1 is the last
  version ever published, because React Router v8 folded DOM support into
  the core `react-router` package. The dependency is now
  `react-router@8.3.0`, which is above the advisory range.

  This SPA only uses the declarative API (`BrowserRouter`, `Routes`,
  `Route`, `Link`, `NavLink`, `Navigate`, `Outlet`, `MemoryRouter`,
  `useLocation`, `useNavigate`), all of which v8 exports unchanged, so the
  migration is the package swap plus the import specifier in 20 files.
  Verified by driving the built SPA in a real browser: anonymous access to
  a protected route still redirects to login, in-app links still navigate
  client-side without a full reload, the browser back button is still
  handled by the router, and `/board` still loads — with no
  module-resolution or router errors in the console.

  **This raises the Node floor for building the frontend to 22.22.**
  `react-router@8.3.0` declares `node >=22.22.0`, while CI selected Node 20
  and the docs advertised 20+ — so the documented environment would have
  installed an unsupported dependency, and `npm ci` would have failed
  outright anywhere `engine-strict` is set. CI now uses Node 22,
  `README.md` and `CONTRIBUTING.md` state 22.22+, and `frontend/package.json`
  declares the `engines.node` range so the mismatch cannot drift silently
  again. The Docker image already built the frontend on a newer Node, so
  published images were never affected.

### Changed

- **The largest backend coordinators are now split by responsibility.**
  `GameService` remains the stable route-facing facade while state
  presentation, scoring/lifecycle actions, display toggles, and customization
  live in focused services; overlay payload assembly and style discovery no
  longer live in `Backend` or `OverlayStateStore`; PWA/static/system-route
  policy no longer lives in the app factory; and the flat `match_report_*`
  cluster is now an `app.match_report` package with separate color, chart,
  and card renderers plus focused access, signing, export, stats, and template
  modules.
  Route request/response models also moved into the central API schema module,
  while team-group presentation and overlay-link policy moved into focused
  services.
  Compatibility facades preserve existing imports and runtime behavior.
  Fixes [#439](https://github.com/JacoboSanchez/volley-overlay-control/issues/439).

- **Type checking now covers the bodies of unannotated functions.**
  `check_untyped_defs` was off, so mypy skipped the body of every function
  without annotations while reporting "no issues found in 114 source
  files". Turning it on surfaced five real defects, now fixed: a variable
  reused with two different types in `app/config_validator.py`, an
  undeclared mixin attribute contract in `app/overlay_backends/base.py`,
  a wrongly-inferred payload dict in `app/bootstrap.py`, and an
  unguarded `Path(self.directory)` in `SPAStaticFiles._index_response`
  where `StaticFiles.directory` is optional upstream — that one would
  have raised `TypeError` rather than 404ing if the SPA were ever mounted
  without a directory. `split_custom_oid` / `strip_legacy_prefix` now
  declare the `None` they already accepted at runtime.
- **Lint warnings can no longer accumulate silently.** `npm run lint` runs
  with `--max-warnings 0`, and `no-explicit-any`, `no-unused-vars` and the
  three `jsx-a11y` rules are errors rather than warnings — the cleanup they
  were staged behind is complete. The four deliberate `autoFocus` uses on
  single-purpose auth pages carry justified inline disables.
- **The backend coverage floor lives in `pyproject.toml`.** It existed only
  as a `--cov-fail-under=70` flag in CI, so the plain `pytest --cov=app`
  documented in `AGENTS.md` enforced nothing.
- CI now runs the backend suite against **Python 3.14** as well as 3.11.
  3.14 is what the Dockerfile ships and it had never been tested.
- Every CI job now sets `timeout-minutes`; a hung job previously ran until
  GitHub's 6-hour default.
- `AGENTS.md` now lists the quality gates CI actually enforces (it omitted
  bandit, pip-audit, npm audit, eslint, prettier and the OpenAPI
  schema-drift check), corrects the claim that `npm run build` runs `tsc`
  (it is `vite build`, which does not type-check), and fixes the overlay
  template count (30 files, 27 selectable — one place said 16).

### Removed

- **Dropped the unused `feat/multi-user-db` deployment scaffolding.**
  `docker-publish-new.yml`, `docker-compose.traefik.new.yml` and
  `.env.traefik.new.example` duplicated their mainline counterparts and
  carried a personal hostname as the example value. The multi-user
  refactor they staged is merged.
- **Dropped the `PUID`/`PGID` environment knobs** from
  `docker-compose.yml`. Nothing read them: `docker-entrypoint.sh`
  hardcodes uid/gid 1000. They invited operators to set a value that
  silently did nothing.

### Dependencies

- **Backend runtime:** `sentry-sdk[fastapi]` `>=2.66.0` → `>=2.66.1`
  (upstream fix for exceptions raised inside `traces_sampler` and other
  callbacks) and `uvicorn[standard]` `>=0.52.0` → `>=0.52.1`. Only the
  `uvicorn` floor moved a pin in `requirements.lock` (`0.52.0` →
  `0.52.1`); the lock already resolved `sentry-sdk` to `2.66.1`.
  [#483](https://github.com/JacoboSanchez/volley-overlay-control/pull/483),
  [#484](https://github.com/JacoboSanchez/volley-overlay-control/pull/484)
- **Frontend:** `vite` `8.1.0` → `8.2.0` (patch-level bug fixes, then the
  8.2 minor; pulls `rolldown` `1.1.3` → `1.2.3` and `lightningcss`
  `1.32.0` → `1.33.0`).
  [#469](https://github.com/JacoboSanchez/volley-overlay-control/pull/469),
  [#486](https://github.com/JacoboSanchez/volley-overlay-control/pull/486)
- **Frontend types:** `@types/react` `19.2.17` → `19.2.18` and
  `@types/react-dom` `19.2.3` → `19.2.4`.
  [#485](https://github.com/JacoboSanchez/volley-overlay-control/pull/485)
- **Frontend (transitive, dev-only):** `brace-expansion` `1.1.14` →
  `1.1.18` and `2.0.3`/`2.1.0` → `2.1.4`.
  [#481](https://github.com/JacoboSanchez/volley-overlay-control/pull/481)
- **CI (GitHub Actions):** `docker/login-action` `4.4.0` → `4.6.0`
  (still pinned by commit SHA).
  [#464](https://github.com/JacoboSanchez/volley-overlay-control/pull/464)
