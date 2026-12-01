"""Keep the on-air overlay assets inside the JavaScript/CSS quality gates."""

import json
import re
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent


def _read(path: str) -> str:
    return (REPO_ROOT / path).read_text(encoding="utf-8")


def test_frontend_scripts_cover_first_party_overlay_assets() -> None:
    package = json.loads(_read("frontend/package.json"))
    scripts = package["scripts"]

    assert "npm run lint:overlays" in scripts["lint"]
    assert "overlay_static/js" in scripts["lint:overlays"]
    assert "../overlay_static/js" in scripts["format:check"]
    assert "../overlay_static/css" in scripts["format:check"]
    assert "../overlay_static/css" in scripts["stylelint"]


def test_eslint_config_covers_browser_scripts_but_excludes_vendored_gsap() -> None:
    config = _read("frontend/eslint.config.js")
    prettier_ignore = _read("frontend/.prettierignore")

    assert "overlay_static/js/**/*.js" in config
    assert "...globals.browser" in config
    assert "'no-undef': 'error'" in config
    assert "'no-unused-vars': [" in config
    assert "overlay_static/js/gsap.min.js" in config
    assert "../overlay_static/js/gsap.min.js" in prettier_ignore


def test_precommit_hooks_cover_overlay_javascript_and_css() -> None:
    config = yaml.safe_load(_read(".pre-commit-config.yaml"))
    hooks = {
        hook["id"]: hook
        for repo in config["repos"]
        if repo["repo"] == "local"
        for hook in repo["hooks"]
    }

    assert "overlay_static/" in hooks["frontend-prettier"]["files"]
    assert "overlay_static/js/" in hooks["frontend-eslint"]["files"]
    assert "overlay_static/css/" in hooks["overlay-stylelint"]["files"]
    assert "npm run stylelint" in hooks["overlay-stylelint"]["entry"]


def test_long_team_names_keep_an_older_obs_wrapping_fallback() -> None:
    fallback = "overflow-wrap: break-word;\n  overflow-wrap: anywhere;"

    for stylesheet in (
        "overlay_static/css/corners_shared.css",
        "overlay_static/css/spectator.css",
        "overlay_static/css/vertical.css",
    ):
        assert fallback in _read(stylesheet), stylesheet


def test_neon_compact_mode_collapses_the_whole_header() -> None:
    """Simple mode must hide `neon`'s header, chips and set label alike.

    The header carries a ``min-height``, which would win over the
    ``max-height: 0`` collapse and leave an 18px stub across the top of
    the card — so both have to be zeroed together, and both have to ride
    the transition: a snapping minimum slams the row back open to 18px
    on the way out of compact mode, before anything else has moved.
    """
    css = _read("overlay_static/css/neon.css")

    collapse = re.search(r"\.compact-mode \.head \{([^}]*)\}", css)
    assert collapse, "neon.css no longer collapses .head in compact mode"
    for declaration in ("max-height: 0", "min-height: 0"):
        assert declaration in collapse.group(1), declaration

    base = re.search(r"\n\.head \{([^}]*)\}", css)
    assert base, "neon.css no longer has a .head rule"
    transition = re.search(r"transition:([^;]*);", base.group(1))
    assert transition, "the .head rule no longer animates its collapse"
    for prop in ("max-height", "min-height"):
        assert prop in transition.group(1), prop


def test_neon_skips_the_header_animation_on_the_first_payload() -> None:
    """A browser source opening in simple mode must not animate the collapse.

    ``app.js`` applies the first state behind ``.priming`` precisely so a
    transitioning style can sit that one out; without neon's opt-out the
    header animates shut over the card's fade-in, flashing the `SET n`
    label compact mode is there to remove.
    """
    css = _read("overlay_static/css/neon.css")
    js = _read("overlay_static/js/app.js")

    assert re.search(r"\.priming \.head \{[^}]*transition:\s*none", css), (
        "neon.css no longer opts out of the header transition while priming"
    )
    assert 'classList.add("priming")' in js, (
        "app.js no longer marks the first compact-mode application"
    )


def test_set_summary_ignores_output_scale_and_margin() -> None:
    """The recap must not inherit the scoreboard-tuned body transform."""
    css = _read("overlay_static/css/set_summary.css")
    start = css.index("  transform: var(--output-inverse-transform")
    rule = css[start : css.index(";", css.index("transform-origin", start))]
    assert "var(--output-inverse-transform, none)" in rule
    assert "transform-origin: 0 0" in rule
    # The body transform must stay put so the scoreboard never resizes.
    assert "body.set-summary-mode {\n  transform" not in css
    js = _read("overlay_static/js/app.js")
    assert '"--output-inverse-transform"' in js


def test_output_scale_zooms_about_the_overlay_anchor() -> None:
    """``Scale`` must pivot on the overlay's anchor point, not the canvas centre.

    A corner-anchored scoreboard shrunk with the output ``Scale`` used to
    drift toward the middle of the frame because the body zoom was a
    ``transform-origin: center`` scale. The body transform now composes the
    centred ``Margin`` inset (outermost) with a ``Scale`` zoom about
    ``outputScaleOrigin`` — the zone corner/edge, the free-mode top-left
    coordinate, or the edge-pinned styles' vertical edge.
    """
    js = _read("overlay_static/js/app.js")

    assert 'transformOrigin = "center center"' not in js
    assert "function outputScaleOrigin(" in js
    assert "function scaleAbout(" in js

    start = js.index("function updateOutputTransform(")
    body = js[start : js.index("\n}\n", start)]
    assert "scaleAbout(marginFactor, CANVAS_W / 2, CANVAS_H / 2)" in body
    assert "outputScaleOrigin(geometry)" in body
    # Margin is pushed first so it ends up outermost in the transform list.
    assert body.index("scaleAbout(marginFactor") < body.index("outputScaleOrigin(geometry)")

    # Only a vertical-placement change on an edge-pinned style must refresh
    # the zoom too, since the state diff keys it off the geometry alone.
    start = js.index("function applyVerticalAnchor(")
    body = js[start : js.index("\n}\n", start)]
    assert "updateOutputTransform(state.overlay_control.geometry)" in body
