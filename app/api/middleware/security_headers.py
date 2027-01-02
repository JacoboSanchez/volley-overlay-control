"""ASGI middleware that adds baseline HTTP security response headers.

The middleware is configured with conservative defaults that work for
the bundled SPA, the ``/manage`` admin page, the ``/match/{id}/report``
print page, and the OBS-facing ``/overlay/{id}`` templates without
forcing a CSP nonce migration. Operators can override the defaults via
environment variables when they want a stricter posture (e.g. drop
``'unsafe-inline'`` after auditing inline scripts).

Headers applied to every response:

* ``X-Content-Type-Options: nosniff`` — disables MIME-type guessing.
* ``Referrer-Policy: strict-origin-when-cross-origin`` — keeps the path
  out of cross-origin referers.
* ``Permissions-Policy`` — denies geolocation/microphone/camera by
  default; the app does not use them.

Headers applied only to HTML responses:

* ``Content-Security-Policy`` — locks ``default-src``/``script-src`` to
  ``'self'`` plus ``'unsafe-inline'`` for the existing inline overlay and
  match-report scripts. ``style-src`` separately permits inline styles.
  ``img-src`` allows ``https:`` and ``data:`` so team logos still load
  from operator-selected CDNs and embedded data URLs. ``frame-src`` allows
  ``'self'`` plus the exact HTTP(S) origin configured by
  ``OVERLAY_PUBLIC_URL`` for split-host preview deployments. A match report
  whose video plays in it sets its own, with that player added
  (:func:`page_csp`).
  Overlay routes (``/overlay/*``) get a relaxed ``frame-ancestors *``
  because OBS browser sources embed them off-origin.
* ``X-Frame-Options: SAMEORIGIN`` for non-overlay routes (legacy
  fallback for browsers that ignore CSP ``frame-ancestors``).

Headers applied to ``/api/v1/`` responses:

* ``Cache-Control: no-store`` — authenticated API responses must not
  be cached by intermediaries. Existing endpoints that already set
  ``Cache-Control`` (e.g. the SPA shell) are not overridden.
"""

from __future__ import annotations

import ipaddress
from collections.abc import Iterable
from urllib.parse import urlsplit

import idna
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.env_vars_manager import EnvVarsManager


def _env(name: str, default: str) -> str:
    """Read *name* through the shared path, treating blank as unset."""
    return EnvVarsManager.get_str_env(name, default)


_DEFAULT_CSP = (
    "default-src 'self'; "
    "script-src 'self' 'unsafe-inline'; "
    "style-src 'self' 'unsafe-inline'; "
    # ``http:`` deliberately omitted: HTTPS deployments would block
    # mixed-content images anyway, and ``'self'`` already covers
    # plain-HTTP localhost dev servers. Arbitrary HTTPS remains necessary
    # because operators may use external team-logo URLs. Deployments that
    # only use the hosted icon library can narrow this via ``SECURITY_CSP``.
    "img-src 'self' data: https:; "
    "font-src 'self' data:; "
    "connect-src 'self' ws: wss: https:; "
    # The configured OVERLAY_PUBLIC_URL origin is added at response time.
    # Without an explicit ``frame-src``, browsers fall back to
    # ``default-src 'self'`` and block split-host overlay previews.
    "frame-src 'self'; "
    "object-src 'none'; "
    "base-uri 'self'; "
    "form-action 'self'; "
    "frame-ancestors 'self'"
)

_OVERLAY_CSP_FRAME_ANCESTORS = "frame-ancestors *"
# Overlay templates pull webfonts from Google Fonts (Outfit, Inter,
# Roboto, Oswald, Montserrat, Rajdhani, Barlow Condensed, Chakra Petch,
# Rubik). The stylesheet is served from fonts.googleapis.com and the
# woff2 files from fonts.gstatic.com — both must be allowed for the
# OBS-rendered overlays to keep their intended typography. We only
# relax this on /overlay/* paths; the control UI, /manage, and the
# match report stay locked to 'self'.
_OVERLAY_CSP_STYLE_HOSTS = "https://fonts.googleapis.com"
_OVERLAY_CSP_FONT_HOSTS = "https://fonts.gstatic.com"
_DEFAULT_PERMISSIONS_POLICY = (
    "geolocation=(), microphone=(), camera=(), payment=(), usb=()"
)
_DEFAULT_REFERRER_POLICY = "strict-origin-when-cross-origin"

# Paths whose responses are HTML and therefore receive CSP / X-Frame-Options.
# We treat the catch-all SPA mount, the manage page, the match report, and
# the overlay templates as HTML; explicit "html=True" responses elsewhere
# still get the headers because we sniff the Content-Type at send time.
_OVERLAY_PREFIXES: tuple[str, ...] = ("/overlay/",)
_ASCII_DECIMAL_DIGITS = frozenset("0123456789")
_ASCII_OCTAL_DIGITS = frozenset("01234567")
_ASCII_HEX_DIGITS = frozenset("0123456789abcdefABCDEF")


def _parse_whatwg_ipv4_number(part: str) -> int | None:
    """Parse one IPv4 number using the WHATWG URL Standard's radices."""
    if not part:
        return None

    radix = 10
    digits = part
    allowed_digits = _ASCII_DECIMAL_DIGITS
    if part[:2].lower() == "0x":
        radix = 16
        digits = part[2:]
        allowed_digits = _ASCII_HEX_DIGITS
    elif len(part) >= 2 and part.startswith("0"):
        radix = 8
        digits = part[1:]
        allowed_digits = _ASCII_OCTAL_DIGITS

    # WHATWG treats a stripped ``0x`` prefix as zero.
    if not digits:
        return 0
    if any(character not in allowed_digits for character in digits):
        return None
    return int(digits, radix)


def _ends_in_whatwg_ipv4_number(host: str) -> bool:
    """Return whether WHATWG host parsing treats *host* as IPv4 syntax."""
    parts = host.split(".")
    if parts[-1] == "":
        parts.pop()
    if not parts:
        return False

    last = parts[-1]
    if last and all(character in _ASCII_DECIMAL_DIGITS for character in last):
        return True
    return _parse_whatwg_ipv4_number(last) is not None


def _parse_whatwg_ipv4(host: str) -> str | None:
    """Return the browser-canonical IPv4 address for *host*, if valid."""
    parts = host.split(".")
    if parts[-1] == "" and len(parts) > 1:
        parts.pop()
    if not parts or len(parts) > 4:
        return None

    numbers: list[int] = []
    for part in parts:
        number = _parse_whatwg_ipv4_number(part)
        if number is None:
            return None
        numbers.append(number)

    if any(number > 255 for number in numbers[:-1]):
        return None
    if numbers[-1] >= 256 ** (5 - len(numbers)):
        return None

    ipv4 = numbers[-1]
    for index, number in enumerate(numbers[:-1]):
        ipv4 += number * 256 ** (3 - index)
    return ipaddress.IPv4Address(ipv4).compressed


def _augment_directive(parts: list[str], name: str, *extras: str) -> None:
    """Append *extras* to the CSP directive *name* in-place.

    If the directive is missing, a new one is appended that starts at
    ``'self'`` and adds *extras*. Existing tokens are preserved so an
    operator-supplied ``SECURITY_CSP`` override never loses entries.
    """
    lower = name.lower()
    for i, part in enumerate(parts):
        tokens = part.split()
        if tokens and tokens[0].lower() == lower:
            for extra in extras:
                if extra not in tokens:
                    tokens.append(extra)
            parts[i] = " ".join(tokens)
            return
    parts.append(" ".join((name, "'self'", *extras)))


def _overlay_public_origin() -> str | None:
    """Return the configured overlay HTTP(S) origin as a safe CSP source.

    ``OVERLAY_PUBLIC_URL`` is also used to build the iframe URL.
    """
    return csp_origin(EnvVarsManager.get_env_var("OVERLAY_PUBLIC_URL", ""))


def csp_origin(raw: object) -> str | None:
    """Return the HTTP(S) origin of the URL *raw* as a safe CSP source.

    CSP needs only its origin, never its path/query/fragment. Reconstructing
    that origin from parsed components prevents whitespace or directive
    delimiters in a malformed value from becoming header syntax.
    """
    if not isinstance(raw, str) or not raw.strip():
        return None

    try:
        parsed = urlsplit(raw.strip())
        hostname = parsed.hostname
        port = parsed.port
    except ValueError:
        return None

    scheme = parsed.scheme.lower()
    if (
        scheme not in {"http", "https"}
        or not hostname
        or parsed.username is not None
        or parsed.password is not None
        or "%" in hostname
    ):
        return None

    try:
        address = ipaddress.ip_address(hostname)
    except ValueError:
        try:
            host = idna.encode(
                hostname,
                uts46=True,
                std3_rules=True,
            ).decode("ascii").lower()
        except (idna.IDNAError, UnicodeError):
            return None

        # Special-scheme URLs apply WHATWG's legacy IPv4 parser after IDNA.
        # Browsers therefore turn hosts such as ``127.1``, ``0x7f.1``, and
        # ``2130706433`` into ``127.0.0.1``. CSP must use the same serialized
        # origin as the iframe or the split-host preview is blocked.
        if _ends_in_whatwg_ipv4_number(host):
            ipv4_host = _parse_whatwg_ipv4(host)
            if ipv4_host is None:
                return None
            host = ipv4_host
    else:
        host = address.compressed
        if address.version == 6:
            host = f"[{host}]"

    port_suffix = f":{port}" if port is not None else ""
    return f"{scheme}://{host}{port_suffix}"


def _build_default_csp(**sources: str) -> str:
    """Return the baseline CSP with the configured preview origin allowed.

    *sources* are extra ones by directive, ``_`` for ``-``.
    """
    parts = [part.strip() for part in _DEFAULT_CSP.split(";") if part.strip()]
    overlay_origin = _overlay_public_origin()
    if overlay_origin is not None:
        _augment_directive(parts, "frame-src", overlay_origin)
    for directive, source in sources.items():
        _augment_directive(parts, directive.replace("_", "-"), source)
    return "; ".join(parts)


def page_csp(**sources: str) -> str:
    """The CSP of one page that needs more than the others, to be set on its
    response: ``page_csp(frame_src="https://video.example")``. An operator's
    ``SECURITY_CSP`` is used as it is."""
    return _env("SECURITY_CSP", "") or _build_default_csp(**sources)


def _build_html_csp(path: str) -> str:
    """Return the CSP string for an HTML response on *path*.

    Overlay routes are embedded in OBS browser sources, which load the
    page off-origin; ``frame-ancestors 'self'`` would break them, and
    several templates pull webfonts from Google Fonts. The overlay
    branch relaxes ``frame-ancestors``, ``style-src``, and ``font-src``
    only — every other ``script-src`` / ``img-src`` / ``connect-src``
    policy stays in force.
    """
    csp = _env("SECURITY_CSP", "") or _build_default_csp()
    if any(path.startswith(prefix) for prefix in _OVERLAY_PREFIXES):
        parts = [p.strip() for p in csp.split(";") if p.strip()]
        replaced = False
        for i, p in enumerate(parts):
            if p.lower().startswith("frame-ancestors"):
                parts[i] = _OVERLAY_CSP_FRAME_ANCESTORS
                replaced = True
                break
        if not replaced:
            parts.append(_OVERLAY_CSP_FRAME_ANCESTORS)
        _augment_directive(parts, "style-src", _OVERLAY_CSP_STYLE_HOSTS)
        _augment_directive(parts, "font-src", _OVERLAY_CSP_FONT_HOSTS)
        csp = "; ".join(parts)
    return csp


def _is_html_content_type(content_type: bytes) -> bool:
    return content_type.lower().startswith(b"text/html")


def _has_header(headers: Iterable[tuple[bytes, bytes]], name: bytes) -> bool:
    target = name.lower()
    return any(k.lower() == target for k, _ in headers)


class SecurityHeadersMiddleware:
    """Pure-ASGI middleware that injects baseline security response headers.

    Hooks into ``http.response.start`` so it can inspect the outgoing
    Content-Type and tailor CSP / X-Frame-Options to HTML responses
    only. Non-HTTP scopes (lifespan, websocket) are passed through
    untouched.

    Existing ``Cache-Control`` headers are preserved; the middleware
    only sets ``no-store`` on ``/api/v1/`` responses that don't already
    carry the directive (so explicit ``no-cache`` choices in
    ``bootstrap`` are respected).
    """

    def __init__(
        self,
        app: ASGIApp,
        *,
        hsts_seconds: int | None = None,
    ) -> None:
        self.app = app
        # HSTS is opt-in: setting it on a deployment that's not HTTPS-only
        # will lock browsers out. Operators enable it via env var.
        env_hsts = _env("SECURITY_HSTS_SECONDS", "")
        if hsts_seconds is None and env_hsts:
            try:
                hsts_seconds = max(0, int(env_hsts))
            except ValueError:
                hsts_seconds = None
        self._hsts_seconds = hsts_seconds

    async def __call__(
        self,
        scope: Scope,
        receive: Receive,
        send: Send,
    ) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        path = scope.get("path", "") or ""

        async def send_wrapper(message: Message) -> None:
            if message.get("type") != "http.response.start":
                await send(message)
                return

            headers: list[tuple[bytes, bytes]] = list(
                message.get("headers") or []
            )
            content_type = b""
            for k, v in headers:
                if k.lower() == b"content-type":
                    content_type = v
                    break

            # Always-on headers.
            if not _has_header(headers, b"x-content-type-options"):
                headers.append((b"x-content-type-options", b"nosniff"))
            if not _has_header(headers, b"referrer-policy"):
                headers.append((
                    b"referrer-policy",
                    _env(
                        "SECURITY_REFERRER_POLICY",
                        _DEFAULT_REFERRER_POLICY,
                    ).encode("latin-1"),
                ))
            if not _has_header(headers, b"permissions-policy"):
                headers.append((
                    b"permissions-policy",
                    _env(
                        "SECURITY_PERMISSIONS_POLICY",
                        _DEFAULT_PERMISSIONS_POLICY,
                    ).encode("latin-1"),
                ))

            # HSTS — opt in only.
            if self._hsts_seconds and not _has_header(
                headers, b"strict-transport-security",
            ):
                headers.append((
                    b"strict-transport-security",
                    f"max-age={self._hsts_seconds}; includeSubDomains".encode(
                        "latin-1",
                    ),
                ))

            # HTML-only headers (CSP + X-Frame-Options).
            if _is_html_content_type(content_type):
                if not _has_header(headers, b"content-security-policy"):
                    headers.append((
                        b"content-security-policy",
                        _build_html_csp(path).encode("latin-1"),
                    ))
                if not _has_header(headers, b"x-frame-options"):
                    # Overlay routes intentionally allow cross-origin
                    # framing (OBS browser source). Everything else is
                    # SAMEORIGIN as a legacy fallback for browsers that
                    # ignore CSP frame-ancestors.
                    if not any(
                        path.startswith(prefix) for prefix in _OVERLAY_PREFIXES
                    ):
                        headers.append((b"x-frame-options", b"SAMEORIGIN"))

            # API JSON responses — disable intermediary caching.
            if path.startswith("/api/v1/") and not _has_header(
                headers, b"cache-control",
            ):
                headers.append((b"cache-control", b"no-store"))

            message = {**message, "headers": headers}
            await send(message)

        await self.app(scope, receive, send_wrapper)
