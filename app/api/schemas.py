import re
import time
from typing import Annotated, Any, Literal, TypedDict, cast

from pydantic import BaseModel, Field, RootModel, field_validator, model_validator

from app.db.models.preset import Preset
from app.db.models.roster import PlayerRoster
from app.db.models.team import Team
from app.id_validation import API_OID_PATTERN
from app.video_timing import PlayerDefault, VideoTimeFormat, VideoTiming
from app.video_url import normalize_video_url

# Ids are 32-bit integer primary keys; bounding them turns an out-of-range
# value into a 422 instead of a database overflow error.
RowId = Annotated[int, Field(ge=1, le=2**31 - 1)]

# ---------------------------------------------------------------------------
# Request models
# ---------------------------------------------------------------------------


class InitRequest(BaseModel):
    oid: str = Field(min_length=1, max_length=200)
    points_limit: int | None = None
    points_limit_last_set: int | None = None
    sets_limit: int | None = None

    @field_validator("oid")
    @classmethod
    def validate_oid(cls, v: str) -> str:
        if not API_OID_PATTERN.match(v):
            raise ValueError(
                'OID must contain only alphanumeric characters, hyphens, underscores, slashes, and dots. ".." is not allowed.'
            )
        return v


class TeamActionRequest(BaseModel):
    team: Literal[1, 2]
    undo: bool = False


# Per-point classification vocabulary (optional, opt-in scouting tags).
# ``POINT_TYPES`` / ``ERROR_TYPES`` are the single source of truth; the
# frontend mirrors them in ``frontend/src/api/client.ts`` and the match
# report / live stats aggregate against them. Keep the tuples and the
# ``Literal`` aliases below in sync.
POINT_TYPES = ("ace", "kill", "block", "opp_error")
PointType = Literal["ace", "kill", "block", "opp_error"]

ERROR_TYPES = (
    "serve_error",
    "attack_error",
    "reception_error",
    "set_error",
    "defense_error",
    "ball_handling",
    "net_fault",
    "position_fault",
    "other",
)
ErrorType = Literal[
    "serve_error",
    "attack_error",
    "reception_error",
    "set_error",
    "defense_error",
    "ball_handling",
    "net_fault",
    "position_fault",
    "other",
]


class AddPointRequest(TeamActionRequest):
    """Body for ``POST /api/v1/game/add-point``.

    Extends the shared team-action body with optional scouting tags.
    ``point_type`` classifies how the rally was won; ``error_type``
    sub-classifies an opponent error and is only valid when
    ``point_type == "opp_error"``. ``player_id`` names who won the point, or
    who made the error: a player of the roster that side uses on this board.
    It needs a ``point_type``, which decides the side. All are ignored on
    undo and may be omitted entirely to record an untyped point as before.
    """

    point_type: PointType | None = None
    error_type: ErrorType | None = None
    player_id: RowId | None = None

    @model_validator(mode="after")
    def _tags_need_their_point_type(self) -> AddPointRequest:
        if self.error_type is not None and self.point_type != "opp_error":
            raise ValueError("error_type is only valid when point_type == 'opp_error'.")
        if self.player_id is not None and self.point_type is None and not self.undo:
            raise ValueError("player_id is only valid with a point_type.")
        return self


class AmendPointRequest(BaseModel):
    """Body for ``POST /api/v1/game/amend-point``.

    ``ts`` is the timestamp of the point's audit record. ``point_type`` and
    ``error_type`` replace the recorded ones, so leaving them out clears them.
    ``player_id`` works as in :class:`AddPointRequest`, with ``null`` to
    unassign the player; left out, the recorded player stays if the
    correction still concerns the same team.
    """

    ts: float
    point_type: PointType | None = None
    error_type: ErrorType | None = None
    player_id: RowId | None = None

    @model_validator(mode="after")
    def _tags_need_their_point_type(self) -> AmendPointRequest:
        if self.error_type is not None and self.point_type != "opp_error":
            raise ValueError("error_type is only valid when point_type == 'opp_error'.")
        if self.player_id is not None and self.point_type is None:
            raise ValueError("player_id is only valid with a point_type.")
        return self


class PlayerTag(TypedDict):
    """The player a point is recorded for, as written to the audit log.

    Number and name travel with the id so that the match keeps its own copy:
    editing or deleting the roster later changes no recorded match.
    """

    id: int
    number: int
    name: str
    # Tells whose player it was once the roster or the player is deleted.
    roster_id: int


class SetScoreRequest(BaseModel):
    team: Literal[1, 2]
    set_number: int = Field(ge=1)
    value: int = Field(ge=0, le=99)


class SetSetsRequest(BaseModel):
    team: Literal[1, 2]
    value: int = Field(ge=0, le=9)


class ServeRequest(BaseModel):
    team: Literal[1, 2]


class VisibilityRequest(BaseModel):
    visible: bool


class SimpleModeRequest(BaseModel):
    enabled: bool


# Set summary overlay — list of supported visual styles (mirrored in the
# frontend `SET_SUMMARY_STYLES` constant and the runtime overlay CSS).
SET_SUMMARY_STYLE_CHOICES = (
    "brand_ledger",
    "bento",
    "glass",
    "brand_columns",
    "ledger_diff",
    "bumper",
    "side_panel",
)
SetSummaryStyle = Literal[
    "brand_ledger",
    "bento",
    "glass",
    "brand_columns",
    "ledger_diff",
    "bumper",
    "side_panel",
]


class SetSummaryRequest(BaseModel):
    enabled: bool


class SwapSidesRequest(BaseModel):
    """Set the *effective* display orientation (True = team 2 left)."""

    swapped: bool


class AutoSwapSidesRequest(BaseModel):
    enabled: bool


class SetSummaryStyleRequest(BaseModel):
    style: SetSummaryStyle


class VideoUrlRequest(BaseModel):
    """A match's public video link; ``null`` or empty removes it."""

    video_url: str | None

    @field_validator("video_url")
    @classmethod
    def validate_video_url(cls, v: str | None) -> str | None:
        return normalize_video_url(v)


class MatchVideoRequest(VideoUrlRequest):
    """The video of an archived match.

    ``video_timing`` makes the report link each point to its moment in the
    video; ``null`` leaves only the plain link. Its ``player`` plays them
    inside the report; ``null`` turns that off. Left out, the stored one stays
    unless the link changes.
    """

    video_timing: VideoTiming | None = None


class MatchDateRequest(BaseModel):
    """When an archived match started, in Unix seconds."""

    started_at: float = Field(ge=0, allow_inf_nan=False)

    @field_validator("started_at")
    @classmethod
    def validate_started_at(cls, v: float) -> float:
        # A day of margin, for a device whose clock runs ahead.
        if v > time.time() + 86_400:
            raise ValueError("A match cannot start in the future.")
        return v


class VideoMoment(BaseModel):
    """A moment of a match, ``at`` whole seconds from its start."""

    kind: Literal["start", "point", "set_end"]
    at: int
    set: int | None = None
    score: tuple[int, int] | None = None


class MatchVideoResponse(BaseModel):
    """What the form that edits a match's video needs."""

    match: dict[str, Any]
    video_url: str | None
    video_timing: VideoTiming | None
    # The time format the caller used last, to start from.
    last_format: VideoTimeFormat | None
    # Whether the player in the report starts on or off when ``video_timing``
    # has no ``player`` yet, or is not available (``MATCH_VIDEO_PLAYER``).
    player_default: PlayerDefault
    # Moments to line the match up with the video. Empty when the match has
    # no point-by-point log, and so nothing to link.
    moments: list[VideoMoment]
    # A late point to try the link with; its ``at`` is where it begins.
    check: VideoMoment | None


class SetRulesRequest(BaseModel):
    """Body for ``POST /api/v1/session/rules``.

    All fields are optional. ``mode`` switches between ``"indoor"``,
    ``"beach"`` and ``"table_tennis"``; ``reset_to_defaults`` replaces
    every limit with the canonical preset for the resulting mode
    (per-field overrides in the same call still win).
    """

    mode: Literal["indoor", "beach", "table_tennis"] | None = None
    points_limit: int | None = Field(default=None, ge=1, le=99)
    points_limit_last_set: int | None = Field(default=None, ge=1, le=99)
    sets_limit: int | None = Field(default=None, ge=1, le=7)
    reset_to_defaults: bool = False


# ---------------------------------------------------------------------------
# Customization validation
# ---------------------------------------------------------------------------

# Allowed keys for customization updates
ALLOWED_CUSTOMIZATION_KEYS = {
    "Team 1 Name",
    "Team 1 Text Name",
    "Team 1 Color",
    "Team 1 Text Color",
    "Team 1 Logo",
    "Team 2 Name",
    "Team 2 Text Name",
    "Team 2 Color",
    "Team 2 Text Color",
    "Team 2 Logo",
    "Color 1",
    "Color 2",
    "Text Color 1",
    "Text Color 2",
    "Logos",
    "Gradient",
    "Height",
    "Width",
    "Left-Right",
    "Up-Down",
    # Output-wide zoom (%) and symmetric outer margin (% of canvas) for
    # the built-in overlay engine. Applied as a global transform by app.js.
    "Scale",
    "Margin",
    # Placement anchor: 'free' (legacy absolute xpos/ypos) or one of the
    # nine zone values ('top-left' … 'bottom-right'). In zone mode app.js
    # pins the matching corner/edge against the box's measured size and
    # treats Left-Right/Up-Down as a fine nudge (% of canvas).
    "Anchor",
    "preferredStyle",
    # Overlay surface theme: '' (per-style default), 'dark' or 'light'.
    # Applied by app.js as a body class on styles that define the
    # matching palette; a ``?theme=`` URL override takes precedence.
    "overlayTheme",
    # Vertical anchor for edge-pinned styles (pylons/corners): 'top',
    # 'bottom' or 'center' (any other string, including the legacy '',
    # also renders centred; an absent key defaults to top). Applied by
    # app.js as a ``data-vertical-anchor`` attribute; an ``?anchor=``
    # URL override takes precedence.
    "verticalAnchor",
    # Operator UI locale, broadcast to OBS-embedded overlays (whose URL
    # is fixed in the streaming app and cannot carry ``?lang=``).
    "locale",
}

# Per-value bounds for ``PUT /customization``. Logos can hold base64
# data URLs so they get a much larger budget than the rest. Everything
# else maps to a short label or a numeric position, so 256 chars is
# generous and keeps a malicious operator from stuffing megabyte
# strings into the broadcast state.
LOGO_KEYS = frozenset({"Team 1 Logo", "Team 2 Logo"})

# Accepted values for the ``Anchor`` placement field. ``free`` is the
# legacy absolute-coordinate mode; the nine zone values pin the overlay
# to a screen zone. ``update_customization`` rejects anything else so a
# bad value can never reach the broadcast state (the overlay client also
# treats unknown anchors as ``free``, but we validate up front).
VALID_ANCHORS = frozenset(
    {
        "free",
        "top-left",
        "top-center",
        "top-right",
        "middle-left",
        "middle-center",
        "middle-right",
        "bottom-left",
        "bottom-center",
        "bottom-right",
    }
)

MAX_LOGO_VALUE_LENGTH = 8192
MAX_STRING_VALUE_LENGTH = 256
MAX_CUSTOMIZATION_KEYS = 64

# Logo URL schemes accepted by the customization endpoint. Any other
# scheme (``javascript:``, ``vbscript:``, ``data:text/html`` …) is
# rejected so a compromised client cannot plant XSS payloads via a
# logo string that downstream surfaces (match report, /links preview,
# overlay templates) interpolate into ``<img src=…>``.
ALLOWED_LOGO_PREFIXES = (
    "http://",
    "https://",
    "data:image/",
)


def is_safe_logo_url(value: object) -> bool:
    """Return True iff *value* is a non-empty string with an allowed scheme.

    Protocol-relative URLs (``//cdn.example.com/logo.png``) are accepted
    because :func:`app.customization.Customization.fix_icon` rewrites
    them to ``https://`` before they are persisted.

    Same-origin absolute paths (``/media/icons/x.webp``, the
    ``/static/...`` default logo) are accepted too — the hosted icon
    library stores icons as origin-relative URLs so they work behind
    any hostname. The second-character guard is load-bearing: ``//host``
    is protocol-relative (handled above), and ``/\\evil.com`` would be
    normalized to ``https://evil.com/`` by WHATWG URL parsers, so a
    backslash in position two is rejected outright.
    """
    if not isinstance(value, str):
        return False
    candidate = value.strip()
    if not candidate:
        return False
    if len(candidate) > MAX_LOGO_VALUE_LENGTH:
        return False
    if candidate.startswith("/") and not candidate.startswith(("//", "/\\")):
        return True
    if candidate.startswith("//"):
        candidate = "https:" + candidate
    lowered = candidate.lower()
    return lowered.startswith(ALLOWED_LOGO_PREFIXES)


# Explicit-scheme detector for the catalog icon validator: matches
# ``scheme:`` per RFC 3986 (letter, then letters/digits/+/-/.).
_EXPLICIT_SCHEME_RE = re.compile(r"^[a-zA-Z][a-zA-Z0-9+.\-]*:")


def is_acceptable_catalog_icon(value: object) -> bool:
    """Permissive gate for team-catalog ``icon`` writes.

    The catalog historically accepted any string (only a length cap),
    so plenty of stored values are scheme-less (``foo.png``) and an
    unrelated PATCH must not start rejecting them — the team editors
    always resend the full field set. This validator therefore only
    refuses values that are *positively* dangerous in an ``<img src>``:

    * an explicit scheme outside http/https/data:image (``javascript:``,
      ``vbscript:``, ``data:text/html`` …),
    * ``/\\`` and ``\\\\`` prefixes — WHATWG backslash normalization
      turns both into protocol-relative URLs that leave the origin, and
      a UNC path in an ``<img>`` can leak NTLM hashes on Windows.

    Everything scheme-less, same-origin, or allowlisted passes. The
    strict :func:`is_safe_logo_url` still guards the customization PUT
    (the path every value crosses before reaching an overlay).
    """
    if not isinstance(value, str):
        return False
    candidate = value.strip()
    if not candidate:
        return True
    if candidate.startswith(("/\\", "\\\\")):
        return False
    if candidate.startswith("//"):
        candidate = "https:" + candidate
    if _EXPLICIT_SCHEME_RE.match(candidate):
        return candidate.lower().startswith(ALLOWED_LOGO_PREFIXES)
    return True


# ---------------------------------------------------------------------------
# Response models
# ---------------------------------------------------------------------------


class TeamState(BaseModel):
    sets: int
    timeouts: int  # Current-set timeouts (kept for backwards compat).
    # Per-set timeout history keyed by ``"set_N"`` so an operator-side
    # undo across set boundaries can surface the prior set's count.
    timeouts_by_set: dict = {}
    scores: dict  # {"set_1": 5, "set_2": 12, ...}
    serving: bool
    # The player roster chosen for this team, or ``None``. It changes when
    # another is chosen, not when the owner edits, deletes or switches off
    # that one: ``GET /board/rosters`` has the current truth.
    roster_id: int | None = None


class BeachSideSwitch(BaseModel):
    """Beach volleyball side-switch indicator (only set when mode='beach').

    Sides switch every 7 combined points in non-tiebreak sets and
    every 5 in the tiebreak. ``is_switch_pending`` is true the moment
    a point crosses a boundary — operators should swap teams now.
    """

    interval: int
    points_in_set: int
    next_switch_at: int
    points_until_switch: int
    is_switch_pending: bool


class ServeSwitch(BaseModel):
    """Table-tennis serve-rotation indicator (only set when
    mode='table_tennis').

    The serve alternates every 2 points, then every point once both
    players reach 10 (deuce). ``server`` is the team (1 or 2) currently
    on serve; ``is_change_pending`` is true the moment a point handed
    the serve over — so the control UI can flash a "serve changes now"
    pill — and ``points_until_change`` counts down to the next handover.
    """

    server: int
    points_in_set: int
    next_change_at: int
    points_until_change: int
    is_change_pending: bool


class MatchPointInfo(BaseModel):
    """Per-team flags signalling that the next point would close out the
    current set or the entire match.

    Match point implies set point. The renderer is expected to show only
    the more specific label (match point) when both apply. All flags
    collapse to ``False`` once ``match_finished`` is true.
    """

    team_1_set_point: bool
    team_2_set_point: bool
    team_1_match_point: bool
    team_2_match_point: bool


class GameStateResponse(BaseModel):
    # Monotonic control-state version. Mutating callers can send it back in
    # ``X-Expected-State-Revision`` to turn an action into a conditional write.
    revision: int = 0
    current_set: int
    visible: bool
    simple_mode: bool
    match_finished: bool
    team_1: TeamState
    team_2: TeamState
    serve: str
    config: dict  # points_limit, sets_limit, mode, etc.
    beach_side_switch: BeachSideSwitch | None = None
    # Table-tennis serve-rotation indicator (None for volleyball modes,
    # where serve follows the rally winner). Drives the serve-change
    # countdown chip in the control UI.
    serve_switch: ServeSwitch | None = None
    match_point_info: MatchPointInfo | None = None
    # Display-side swap: the orientation every live view should render
    # right now (True = team 2 on the left), plus the auto-swap
    # setting so the config UI can show its toggle state. Presentation
    # only — team_1/team_2 identity in this response never changes.
    sides_swapped: bool = False
    auto_swap_sides: bool = False
    # True when the audit log has at least one pending undoable
    # forward record (any of add_point/add_set/add_timeout). Lets
    # frontends drive the global Undo button from the server-side
    # stack instead of maintaining their own LIFO.
    can_undo: bool = False
    # Wall-clock seconds at which the current match started, or
    # ``None`` when the match hasn't begun yet. Drives the live
    # match timer in the HUD and toggles the Start-match / Reset
    # button in the control bar.
    match_started_at: float | None = None
    # Wall-clock seconds at which the match transitioned to finished,
    # or ``None`` while the match is still in progress (or pending).
    # Lets clients freeze the match timer at the actual end-of-match
    # value instead of letting it keep ticking after match end.
    # Cleared on reset and on ``start_match``.
    match_finished_at: float | None = None
    # Wall-clock seconds at the first scoring event recorded in the
    # operator's current set, or ``None`` when no rally has been
    # played in this set yet. The React control UI uses this to
    # detect "abandoned" sessions on page load — if the current set
    # has been live for more than an hour the operator probably left
    # the scoreboard running by mistake and gets prompted to reset.
    current_set_started_at: float | None = None
    # Set summary overlay (panel that replaces the scoreboard between
    # sets with a chart + key stats). ``set_summary`` is the operator
    # toggle. ``set_summary_set_num`` is the resolved set the panel
    # shows — current_set when it has points, otherwise the previous
    # set so the operator can show a recap immediately after a set
    # ends. ``set_summary_style`` is the visual variant.
    set_summary: bool = False
    set_summary_set_num: int | None = None
    set_summary_style: str = "brand_ledger"
    # Server wall-clock at the moment this response was composed.
    # Lets clients derive a skew offset against their own ``Date.now()``
    # so every live-tick calculation (match elapsed, set duration,
    # stale-set "abandoned match" check) tracks the server even when
    # the client's system clock is wrong.
    server_time: float | None = None
    # Number of live output clients (OBS browser sources + spectator
    # pages) currently connected to this overlay's public broadcast.
    # Lets the control board show an "on-air" indicator so the operator
    # can confirm the scoreboard is actually reaching OBS/viewers.
    obs_clients: int = 0
    # Distinct browser-tab controllers currently attached to the private
    # control WebSocket. This is an aggregate only; presence frames carry the
    # optional non-sensitive labels separately.
    controller_count: int = 0
    # ``match_id`` of the report archived for the just-finished match,
    # populated only while ``match_finished`` is true so the control
    # board can offer a "View match report" link. ``None`` mid-match.
    last_match_id: str | None = None
    # Public link to the video of the match on the board. It is copied into
    # the match's report when the match finishes and cleared by a reset.
    video_url: str | None = None


class ActionResponse(BaseModel):
    success: bool
    state: GameStateResponse | None = None
    message: str | None = None


class CustomizationUpdateRequest(RootModel[dict[str, object]]):
    """Top-level customization object validated further by the service.

    Values stay broad here so nested metadata under an unknown key can reach
    the service's allow-list filter. Recognized customization keys are still
    restricted to safe scalar values by ``GameCustomizationService``.
    """


class AppConfigResponse(BaseModel):
    title: str
    # Minutes a single set may be live before the control-UI abandoned-
    # match prompt fires (0 disables). Sourced from the
    # ``STALE_SET_THRESHOLD_MINUTES`` env var; defaults to 60.
    stale_set_threshold_minutes: int = 60


# ---------------------------------------------------------------------------
# Account/catalog route models
# ---------------------------------------------------------------------------

# ---- schemas ---------------------------------------------------------------


class TeamOut(BaseModel):
    id: int
    name: str
    icon: str | None = None
    color: str | None = None
    text_color: str | None = None
    is_global: bool

    @classmethod
    def of(cls, t: Team) -> TeamOut:
        return cls(
            id=t.id,
            name=t.name,
            icon=t.icon_url,
            color=t.color,
            text_color=t.text_color,
            is_global=t.is_global,
        )


def _validate_catalog_icon(value: str | None) -> str | None:
    """Shared ``icon`` gate for every team write model.

    Permissive on purpose — legacy scheme-less values must keep
    round-tripping through PATCH — but positively dangerous strings
    (``javascript:`` and friends) are rejected at the door. See
    :func:`app.api.schemas.is_acceptable_catalog_icon`.
    """
    if value is not None and not is_acceptable_catalog_icon(value):
        raise ValueError("Icon URL scheme is not allowed.")
    return value


class TeamCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    icon: str | None = Field(default=None, max_length=2048)
    color: str | None = Field(default=None, max_length=32)
    text_color: str | None = Field(default=None, max_length=32)

    _icon_ok = field_validator("icon")(_validate_catalog_icon)


class TeamUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    icon: str | None = Field(default=None, max_length=2048)
    color: str | None = Field(default=None, max_length=32)
    text_color: str | None = Field(default=None, max_length=32)

    _icon_ok = field_validator("icon")(_validate_catalog_icon)


class CustomTeamRequest(TeamCreateRequest):
    pass


class CustomTeamUpdateRequest(TeamUpdateRequest):
    pass


class TeamGroupOut(BaseModel):
    id: int
    name: str
    is_active: bool
    teams: list[TeamOut]


class AdminTeamRequest(TeamCreateRequest):
    pass


class AdminTeamUpdateRequest(TeamUpdateRequest):
    pass


class ImportTeamsRequest(BaseModel):
    teams: dict[str, dict[str, Any]]
    replace: bool = False


class TeamCatalogTransferLogo(BaseModel):
    mime: Literal["image/webp"] = "image/webp"
    data: str = Field(min_length=1, max_length=6_000_000)


class TeamCatalogTransferTeam(TeamCreateRequest):
    key: str = Field(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")
    logo_asset: str | None = Field(default=None, max_length=64)


class TeamCatalogTransferPackage(BaseModel):
    format: Literal["volley-overlay-team-catalog"]
    version: Literal[1]
    teams: list[TeamCatalogTransferTeam] = Field(max_length=10_000)
    logos: dict[str, TeamCatalogTransferLogo] = Field(
        default_factory=dict, max_length=10_000,
    )

    @model_validator(mode="after")
    def _validate_transfer_references(self) -> TeamCatalogTransferPackage:
        keys = [team.key for team in self.teams]
        if len(keys) != len(set(keys)):
            raise ValueError("Team transfer keys must be unique.")
        missing = {
            team.logo_asset
            for team in self.teams
            if team.logo_asset is not None and team.logo_asset not in self.logos
        }
        if missing:
            raise ValueError("A team references a missing logo asset.")
        return self


class TeamCatalogConflictOut(BaseModel):
    key: str
    incoming_name: str
    existing_team_id: int | None = None
    existing_name: str
    kind: Literal["catalog", "file"]


class TeamCatalogPreviewOut(BaseModel):
    teams: int
    conflicts: list[TeamCatalogConflictOut]


class TeamCatalogConflictResolution(BaseModel):
    key: str = Field(min_length=1, max_length=64)
    action: Literal["replace", "rename"]
    name: str | None = Field(default=None, min_length=1, max_length=120)
    expected_team_id: int | None = None

    @model_validator(mode="after")
    def _validate_rename(self) -> TeamCatalogConflictResolution:
        if self.action == "rename" and not (self.name or "").strip():
            raise ValueError("A new name is required when renaming a team.")
        if self.action == "replace" and self.expected_team_id is None:
            raise ValueError("The previewed team id is required when replacing a team.")
        return self


class TeamCatalogTransferImportRequest(BaseModel):
    catalog: TeamCatalogTransferPackage
    resolutions: list[TeamCatalogConflictResolution] = Field(
        default_factory=list, max_length=10_000,
    )

    @model_validator(mode="after")
    def _validate_resolution_keys(self) -> TeamCatalogTransferImportRequest:
        keys = [resolution.key for resolution in self.resolutions]
        if len(keys) != len(set(keys)):
            raise ValueError("Conflict resolution keys must be unique.")
        return self


class TeamCatalogTransferImportOut(BaseModel):
    imported: int
    created: int
    replaced: int


class CreateGroupRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)


class GroupMemberRequest(BaseModel):
    team_id: int


class TeamGroupSetActiveRequest(BaseModel):
    is_active: bool


# Groups-as-primary-unit schemas. ``id`` is ``None`` for the synthetic "All"
# group; ``kind`` is ``'all'`` | ``'shared'`` | ``'private'``.
class GroupDetailOut(BaseModel):
    id: int | None
    name: str
    kind: str
    is_private: bool
    teams: list[TeamOut]
    # Team ids the caller may remove from this group (their own additions). For
    # the "All" group and a shared group's admin-intrinsic members this is empty.
    removable_ids: list[int] = Field(default_factory=list)


# ---- player rosters --------------------------------------------------------

PLAYER_POSITIONS = ("setter", "outside", "opposite", "middle", "libero")
PlayerPosition = Literal["setter", "outside", "opposite", "middle", "libero"]
MAX_PLAYERS_PER_ROSTER = 60


class RosterPlayerOut(BaseModel):
    id: int
    number: int
    name: str
    position: PlayerPosition | None = None
    available: bool


class RosterOut(BaseModel):
    id: int
    # ``None`` once the team was deleted; ``team_name`` is then its last name.
    team_id: int | None
    team_name: str
    category: str
    enabled: bool
    players: list[RosterPlayerOut]

    @classmethod
    def of(cls, r: PlayerRoster) -> RosterOut:
        return cls(
            id=r.id,
            team_id=r.team_id,
            team_name=r.display_team_name,
            category=r.category,
            enabled=r.enabled,
            players=[
                RosterPlayerOut(
                    id=p.id,
                    number=p.number,
                    name=p.name,
                    position=cast("PlayerPosition | None", p.position),
                    available=p.available,
                )
                for p in r.players
            ],
        )


class RosterStatsPlayerOut(BaseModel):
    id: int
    number: int
    name: str
    # Off = no longer in the roster; number and name are the last recorded.
    in_roster: bool


class RosterStatsLineOut(BaseModel):
    """What one player did in a match; without a player, what nobody was given."""

    player_id: int | None
    kill: int
    ace: int
    block: int
    # Points lost by the player's own error.
    error: int


class RosterStatsMatchOut(BaseModel):
    match_id: str
    # The side that used the roster. A practice match may use it on both, and
    # is then listed once for each.
    team: Literal[1, 2]
    ended_at: float | None
    # ``None`` = unnamed.
    rival_name: str | None
    won: bool | None
    sets_won: int
    sets_lost: int
    tournament_ids: list[int]
    # Points of the team that were recorded without a type.
    untyped: int
    lines: list[RosterStatsLineOut]


class RosterStatsTournamentOut(BaseModel):
    id: int
    name: str


class RosterStatsOut(BaseModel):
    """The matches a roster was used in, newest first, with who did what.

    The client adds them up, so that it can filter without asking again.
    """

    team_name: str
    category: str
    players: list[RosterStatsPlayerOut]
    matches: list[RosterStatsMatchOut]
    # The oldest archived matches, when there are too many to read.
    omitted: int
    tournaments: list[RosterStatsTournamentOut]


class BoardRosterOption(BaseModel):
    id: int
    team_name: str
    category: str


class BoardRostersOut(BaseModel):
    """What a board may choose from, and the rosters its teams use now.

    Only the chosen rosters come with their players.
    """

    options: list[BoardRosterOption]
    team_1: RosterOut | None = None
    team_2: RosterOut | None = None


class BoardRostersRequest(BaseModel):
    """Only the teams sent change; ``null`` takes the roster off."""

    team_1: RowId | None = None
    team_2: RowId | None = None


class RosterPlayerIn(BaseModel):
    # An existing player of the same roster; omit it to add one.
    id: RowId | None = None
    number: int = Field(ge=0, le=99)
    name: str = Field(min_length=1, max_length=80)
    position: PlayerPosition | None = None
    available: bool = True


class RosterCreateRequest(BaseModel):
    team_id: RowId
    category: str = Field(default="", max_length=60)
    enabled: bool = True
    players: list[RosterPlayerIn] = Field(
        default_factory=list, max_length=MAX_PLAYERS_PER_ROSTER,
    )


class RosterUpdateRequest(BaseModel):
    """Only the fields sent change. ``players`` replaces the whole list."""

    team_id: RowId | None = None
    category: str | None = Field(default=None, max_length=60)
    enabled: bool | None = None
    players: list[RosterPlayerIn] | None = Field(
        default=None, max_length=MAX_PLAYERS_PER_ROSTER,
    )


class BoardGroupOut(BaseModel):
    id: int | None
    name: str
    kind: str
    count: int


class BoardGroupListOut(BaseModel):
    groups: list[BoardGroupOut]
    selected_id: int | None


class CreateMyGroupRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)


class RenameMyGroupRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)


class GroupTeamsRequest(BaseModel):
    team_ids: list[int] = Field(default_factory=list)


class SelectGroupRequest(BaseModel):
    group_id: int | None = None


class PresetSummary(BaseModel):
    slug: str
    name: str
    source: Literal["user", "global"] = Field(
        "user",
        description="``user`` for the caller's own presets; ``global`` for "
        "admin-authored, admin-activated presets shared with everyone. "
        "Only the owner may delete a ``user`` preset; globals are admin-only.",
    )
    is_active: bool = True
    categories: list[str] = Field(default_factory=list)
    values: dict[str, Any] = Field(default_factory=dict)

    @classmethod
    def of(cls, p: Preset) -> PresetSummary:
        source: Literal["user", "global"] = "global" if p.scope == "global" else "user"
        return cls(
            slug=p.slug,
            name=p.name,
            source=source,
            is_active=p.is_active,
            categories=list(p.categories or []),
            values=dict(p.values or {}),
        )


class PresetListResponse(BaseModel):
    items: list[PresetSummary]


class PresetCreateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    values: dict[str, Any] = Field(
        ...,
        description="Subset of the caller's flat customization model to "
        "capture. Keys outside ``ALLOWED_CUSTOMIZATION_KEYS`` are dropped; "
        "an empty result is rejected with 400.",
    )


class AdminPresetCreateRequest(PresetCreateRequest):
    is_active: bool = True


class ImportThemesRequest(BaseModel):
    themes: dict[str, dict[str, Any]]
    replace: bool = False


class PresetSetActiveRequest(BaseModel):
    is_active: bool


class OverlayOut(BaseModel):
    """One of the caller's overlays."""

    oid: str = Field(..., description="Overlay identifier (unique per user)")
    description: str | None = Field(None, description="Optional friendly display name")
    public_token: str = Field(..., description="Public overlay-output capability token")
    output_url: str = Field(..., description="Built-in overlay output URL (the local /overlay/<token>)")
    control_token: str | None = Field(None, description="Shareable control capability token")
    control_url: str | None = Field(None, description="Ready-made shareable control-board link")
    public_control: bool = Field(False, description="Allow no-login control via the username+oid URL")
    public_control_url: str | None = Field(None, description="Stable username+oid bookmark link (when enabled)")
    is_favorite: bool = Field(False, description="Pin this overlay to the top of the owner's list")


class CreateOverlayRequest(BaseModel):
    oid: str = Field(..., min_length=1, max_length=64)
    description: str | None = Field(None, max_length=120)


class UpdateOverlayRequest(BaseModel):
    description: str | None = Field(None, max_length=120)
    public_control: bool | None = Field(None, description="Toggle no-login username+oid control")
    is_favorite: bool | None = Field(None, description="Pin or unpin this overlay in the owner's list")


class AuditDivergence(BaseModel):
    field: Literal["current_set", "serve", "sets", "score", "timeouts"] = Field(
        ..., description="Which part of the match state disagrees"
    )
    set_number: int | None = Field(None, description="Set the field belongs to (score / timeouts)")
    team: int | None = Field(None, description="Team the field belongs to (1 or 2)")
    replayed: int | str = Field(..., description="Value rebuilt from the audit log")
    live: int | str = Field(..., description="Value in the live match state")


class AuditConsistencyResponse(BaseModel):
    consistent: bool = Field(..., description="True when the replayed history matches the live state")
    records: int = Field(..., description="Visible audit records replayed")
    skipped: int = Field(..., description="Records without a usable post-state snapshot")
    starts_at_reset: bool = Field(
        ..., description="History begins at a reset, so it covers the whole match"
    )
    covered_sets: list[int] = Field(
        ..., description="Sets the surviving history scored in (others were pruned or never played)"
    )
    divergences: list[AuditDivergence] = Field(default_factory=list)
