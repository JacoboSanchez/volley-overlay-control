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


def render_player(player: VideoPlayer, locale: str) -> str:
    """The player, hidden until ``PLAYER_JS`` has something to play."""
    def text(key: str) -> str:
        return html.escape(_t(locale, key), quote=True)

    src = f' data-src="{html.escape(player.url, quote=True)}"' if player.kind == "video" else ""
    return (
        f'<section class="video-player" id="video-player" aria-label="{text("matchVideo")}"{src} hidden>'
        '<div class="vp-screen"></div>'
        '<div class="vp-now" role="status"><b></b><span></span></div>'
        f'<button type="button" class="vp-close" aria-label="{text("close")}">×</button>'
        '<div class="vp-actions">'
        f'<button type="button" data-step="-1">{text("videoPrevious")}</button>'
        f'<button type="button" data-step="1">{text("videoNext")}</button>'
        f'<a class="vp-site" target="_blank" rel="noopener noreferrer">{text("videoOnSite")}</a>'
        '</div></section>'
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
  .video-player { display: grid; grid-template-columns: minmax(0, 1fr) auto; align-items: center; margin-bottom: 12px; }
  .video-player[hidden] { display: none; }
  .vp-screen { grid-column: 1 / 3; aspect-ratio: 16 / 9; border-radius: 10px; overflow: hidden; background: #000; }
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
  .vp-site { margin-left: auto; }
  /* Side by side, also on a phone on its side; else above the points. */
  @media screen and (min-width: 900px), screen and (min-width: 640px) and (max-height: 640px) {
    .timeline-area.playing {
      display: grid; grid-template-columns: minmax(0, 1.25fr) minmax(0, 1fr); gap: 16px; align-items: start;
    }
    .playing .timeline { max-height: min(520px, 94vh); }
    .playing .chip-glyph { display: none; }
    .playing .timeline-set .play { min-width: 78px; padding: 0 9px; }
  }
  @media screen and (max-width: 639px), screen and (max-width: 899px) and (min-height: 641px) {
    .playing .video-player {
      position: sticky; top: 0; z-index: 2; margin-inline: -14px; padding: 0 14px 10px;
      border-bottom: 1px solid var(--border); background: var(--surface);
    }
    .playing .vp-screen { margin-inline: -14px; border-radius: 0; }
    .playing .timeline { max-height: none; }
  }
  @media screen and (max-width: 580px) {
    .playing .video-player { margin-inline: -10px; padding-inline: 10px; }
    .playing .vp-screen { margin-inline: -10px; }
  }
  @media print { .video-player { display: none; } }
"""

PLAYER_JS = (
    """<script>
(() => {
  const player = document.getElementById('video-player');
  const area = player.parentElement;
  const list = area.querySelector('.timeline');
  const screen = player.querySelector('.vp-screen');
  const [title, detail] = player.querySelector('.vp-now').children;
  const steps = player.querySelectorAll('[data-step]');
  const events = [...list.querySelectorAll('li.has-video')];
  let current = -1;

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
    const opening = player.hidden;
    current = index;
    list.querySelectorAll('.last-played').forEach((el) => el.classList.remove('last-played'));
    event.classList.add('last-played');
    event.closest('details').open = true;
    player.hidden = false;
    area.classList.add('playing');
    const set = event.closest('.timeline-set').querySelector('h3');
    const score = event.querySelector('.running');
    title.textContent = [set && set.textContent, score && score.textContent.replace(/[()]/g, '')]
      .filter(Boolean).join(', ');
    detail.textContent = [...event.querySelectorAll('.rally-info > *')].map((el) => el.textContent).join(': ');
    steps.forEach((step) => { step.disabled = !events[index + Number(step.dataset.step)]; });
    player.querySelector('.vp-site').href = link.href;
    show(link);

    // Keep the event in sight, and the player with it when it opens.
    const row = event.getBoundingClientRect();
    if (getComputedStyle(player).position === 'sticky') {
      const covered = player.offsetHeight;
      if (opening || row.top < covered || row.bottom > window.innerHeight) {
        window.scrollBy(0, row.top - covered - row.height);
      }
    } else {
      const box = list.getBoundingClientRect();
      if (row.top < box.top || row.bottom > box.bottom) list.scrollTop += row.top - box.top - row.height * 2;
      if (opening) player.scrollIntoView({ block: 'nearest' });
    }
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
    if (button.dataset.step) {
      play(current + Number(button.dataset.step));
      return;
    }
    const video = screen.querySelector('video');
    if (video) video.pause();
    screen.replaceChildren();
    player.hidden = true;
    area.classList.remove('playing');
    events[current].querySelector('.play').focus();
  });
})();
</script>
"""
)
