"""The player that shows the match video inside the report.

Nothing is loaded from the video site until the reader picks a point: the
page only carries, on every link into the video, what the player needs. The
links stay as they are for a browser without scripts, a click that asks for a
new tab, and paper.
"""

from __future__ import annotations

import html

from app.api.middleware.security_headers import csp_origin, page_csp
from app.match_report.i18n import t as _t
from app.video_timing import VideoPlayer, link_to

_FRAME_ALLOW = "autoplay; encrypted-media; fullscreen; picture-in-picture"


def play_attrs(player: VideoPlayer | None, second: int) -> str:
    """What a link into the video needs to be played on the page."""
    if player is None:
        return ""
    if player.kind == "video":
        return f' data-second="{second}"'
    return f' data-player="{html.escape(link_to(player.url, player, second), quote=True)}"'


def player_csp(player: VideoPlayer) -> str:
    """The page's CSP, with this player allowed."""
    if player.kind == "video":
        # As for images: a file often redirects to another host.
        return page_csp(media_src="https:")
    return page_csp(frame_src=csp_origin(player.url) or "'none'")


def render_player(player: VideoPlayer, video_url: str, locale: str) -> str:
    """The section that plays the video, right under the result.

    ``PLAYER_JS`` puts the points beside the player, taking them from the
    timeline. Without scripts the section is hidden, and the timeline still
    links to the video.
    """
    def text(key: str) -> str:
        return html.escape(_t(locale, key), quote=True)

    src = f' data-src="{html.escape(player.url, quote=True)}"' if player.kind == "video" else ""
    return (
        '<noscript><style>.match-video { display: none; }</style></noscript>'
        f'<section class="block match-video" id="match-video"><h2>{text("matchVideo")}</h2>'
        '<div class="card match-video-card">'
        f'<div class="video-player" id="video-player"{src}>'
        '<div class="vp-screen"><button type="button" class="vp-start">'
        '<svg aria-hidden="true" width="26" height="26" viewBox="0 0 14 14" fill="currentColor">'
        f'<path d="M3 1l9 6-9 6z"/></svg><span>{text("watchVideo")}</span></button></div>'
        f'<div class="vp-now" role="status"><b></b><span>{text("timelineVideoHint")}</span></div>'
        f'<button type="button" class="vp-close" aria-label="{text("close")}" hidden>×</button>'
        '<div class="vp-actions">'
        f'<button type="button" data-step="-1" disabled>{text("videoPrevious")}</button>'
        f'<button type="button" data-step="1">{text("videoNext")}</button>'
        f'<a class="vp-site" href="{html.escape(video_url, quote=True)}" target="_blank" '
        f'rel="noopener noreferrer">{text("videoOnSite")}</a>'
        '</div></div></div></section>'
    )


def render_preview(player: VideoPlayer, second: int) -> str:
    """A page with nothing but the player, at *second*."""
    if player.kind == "video":
        src = html.escape(f"{player.url.partition('#')[0]}#t={second}", quote=True)
        media = f'<video src="{src}" controls autoplay playsinline></video>'
    else:
        src = html.escape(link_to(player.url, player, second), quote=True)
        media = (
            f'<iframe src="{src}" title="Video" allow="{_FRAME_ALLOW}" '
            'referrerpolicy="strict-origin"></iframe>'
        )
    return (
        '<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>Video</title><style>'
        "html,body{margin:0;height:100%;background:#000}"
        "iframe,video{display:block;width:100%;height:100%;border:0}"
        f"</style></head><body>{media}</body></html>"
    )


PLAYER_CSS = """
  .match-video-card { display: grid; gap: 14px; padding: 14px; }
  .video-player { display: grid; grid-template-columns: minmax(0, 1fr) auto; align-items: center; }
  .vp-screen { grid-column: 1 / 3; aspect-ratio: 16 / 9; border-radius: 10px; overflow: hidden; background: #10131a; }
  .vp-screen > * { display: block; width: 100%; height: 100%; border: 0; }
  .vp-now { padding-top: 6px; font-size: 14px; overflow-wrap: anywhere; }
  .vp-now b { display: block; font-size: 15px; }
  .vp-now span { color: var(--muted); }
  .vp-actions { grid-column: 1 / 3; display: flex; flex-wrap: wrap; gap: 8px; margin-top: 6px; }
  .video-player button, .vp-site {
    display: inline-flex; align-items: center; justify-content: center; min-width: 44px; min-height: 44px;
    padding: 0 14px; border: 1px solid var(--border); border-radius: 9px; background: var(--btn-bg);
    color: var(--fg); font: inherit; font-size: 14px; font-weight: 600; text-decoration: none; cursor: pointer;
  }
  .video-player button:disabled { opacity: 0.45; cursor: default; }
  .video-player .vp-close { padding: 0; border: 0; background: none; font-size: 24px; }
  .video-player .vp-close[hidden] { display: none; }
  .video-player .vp-start {
    display: flex; flex-direction: column; gap: 10px; border: 0; border-radius: 0; background: none;
    color: #fff; font-size: 17px;
  }
  .video-player .vp-start:hover { background: #ffffff1a; }
  .video-player .vp-start:focus-visible { outline: 3px solid #fff; outline-offset: -6px; }
  .vp-site { margin-left: auto; }
  .match-video .timeline { padding: 6px 8px; max-height: min(420px, 50vh); }
  /* Side by side, also on a phone on its side; else above the points. */
  @media screen and (min-width: 900px), screen and (min-width: 640px) and (max-height: 640px) {
    .match-video-card { grid-template-columns: minmax(0, 1.25fr) minmax(0, 1fr); align-items: start; }
    /* As tall as the player, whose size does not depend on the list. */
    .match-video-card { position: relative; }
    .match-video .timeline { position: absolute; inset: 14px 14px 14px calc(55.5% + 7px); max-height: none; }
    .match-video .chip-glyph { display: none; }
    .match-video .timeline-set .play { min-width: 78px; padding: 0 9px; }
  }
  @media screen and (max-width: 580px) { .match-video-card { padding: 10px; } }
  @media print { .match-video { display: none; } }
"""

PLAYER_JS = (
    """<script>
(() => {
  const player = document.getElementById('video-player');
  const screen = player.querySelector('.vp-screen');
  const poster = screen.firstElementChild;
  const close = player.querySelector('.vp-close');
  const [title, detail] = player.querySelector('.vp-now').children;
  const hint = detail.textContent;
  const steps = player.querySelectorAll('[data-step]');
  const site = player.querySelector('.vp-site');
  const siteHref = site.href;
  let current = -1;

  // The points go beside the video. On paper there is no video, and they are
  // the timeline at the end of the report again.
  const fold = document.getElementById('report-timeline-section');
  const list = fold.querySelector('.timeline');
  const events = [...list.querySelectorAll('li.has-video')];
  const besideVideo = () => { player.after(list); fold.hidden = true; };
  besideVideo();
  events[0].closest('details').open = true;
  window.addEventListener('beforeprint', () => { fold.append(list); fold.hidden = false; });
  window.addEventListener('afterprint', () => {
    const { scrollTop } = list;
    besideVideo();
    list.scrollTop = scrollTop;
  });

  const show = (link) => {
    if (player.dataset.src) {
      let video = screen.querySelector('video');
      if (!video) {
        video = document.createElement('video');
        video.controls = true;
        video.playsInline = true;
        video.src = player.dataset.src;
        screen.replaceChildren(video);
      }
      video.currentTime = Number(link.dataset.second);
      video.play().catch(() => {});
      return;
    }
    // A new frame each time: changing the address of the old one would add
    // every point to the browser's history.
    const frame = document.createElement('iframe');
    frame.title = player.getAttribute('aria-label');
    frame.allow = '"""
    + _FRAME_ALLOW
    + """';
    // Some sites refuse to play without knowing the page's origin, which a
    // report opened from an event does not send by itself.
    frame.referrerPolicy = 'strict-origin';
    frame.src = link.dataset.player;
    screen.replaceChildren(frame);
  };

  const play = (index) => {
    const event = events[index];
    const link = event.querySelector('.play');
    current = index;
    list.querySelectorAll('.last-played').forEach((el) => el.classList.remove('last-played'));
    event.classList.add('last-played');
    event.closest('details').open = true;
    close.hidden = false;
    const set = event.closest('.timeline-set').querySelector('h3');
    const score = event.querySelector('.running');
    title.textContent = [set && set.textContent, score && score.textContent.replace(/[()]/g, '')]
      .filter(Boolean).join(', ');
    detail.textContent = [...event.querySelectorAll('.rally-info > *')].map((el) => el.textContent).join(': ');
    steps.forEach((step) => { step.disabled = !events[index + Number(step.dataset.step)]; });
    site.href = link.href;
    show(link);

    // Keep the event in sight, and the player too.
    const row = event.getBoundingClientRect();
    const box = list.getBoundingClientRect();
    if (row.top < box.top || row.bottom > box.bottom) list.scrollTop += row.top - box.top - box.height / 4;
    if (screen.getBoundingClientRect().top < 0) screen.scrollIntoView();
  };

  list.addEventListener('click', (click) => {
    const link = click.target.closest('a.play');
    // With a key held, the reader wants the link itself.
    if (!link || click.ctrlKey || click.metaKey || click.shiftKey || click.altKey) return;
    click.preventDefault();
    const event = link.closest('li') || link.closest('.timeline-set').querySelector('li.has-video');
    play(events.indexOf(event));
  });
  player.addEventListener('click', (click) => {
    const button = click.target.closest('button');
    if (!button) return;
    if (button === poster) {
      play(0);
    } else if (button.dataset.step) {
      play(current + Number(button.dataset.step));
    } else {
      const video = screen.querySelector('video');
      if (video) video.pause();
      screen.replaceChildren(poster);
      close.hidden = true;
      title.textContent = '';
      detail.textContent = hint;
      site.href = siteHref;
      events[current].querySelector('.play').focus();
    }
  });
})();
</script>
"""
)
