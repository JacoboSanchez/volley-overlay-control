"""Server-rendered controls of the report page: selectors and dialogs."""

from html import escape

from app.match_report.i18n import t


def scope_tabs(
    locale: str, group: str, heading: str, panels: list[tuple[int | None, str]],
    *, latest: bool = False,
) -> str:
    """A native radio group. None is the whole match, integers are set numbers."""
    if len(panels) == 1:
        return panels[0][1]
    choices = []
    for number, body in panels:
        label = escape(t(locale, "playersMatch") if number is None else t(locale, "groupedSetLabel", n=number))
        tab = f"{group}-{number or 0}"
        checked = " checked" if number == panels[-1 if latest else 0][0] else ""
        choices.append(
            f'<input type="radio" name="{group}" id="{tab}"{checked}>'
            f'<label for="{tab}">{label}</label>'
            f'<div class="pl-panel"><p class="pl-scope">{label}</p>{body}</div>'
        )
    return (
        f'<div class="pl-tabs" role="radiogroup" aria-label="{escape(heading)}">'
        f'{"".join(choices)}</div>'
    )


def video_dialog(locale: str, match_id: str, video_url: str | None) -> str:
    """The owner's form to set, change or remove the match video link.

    Saved by the page script through ``PATCH /api/v1/matches/{id}``, which is
    what enforces the ownership.
    """

    def label(key: str) -> str:
        return escape(t(locale, key), quote=True)

    remove = (
        f'<button type="button" class="video-remove" data-video="remove">{label("videoRemove")}</button>'
        if video_url else ""
    )
    return (
        '<dialog class="print-ask video-edit" id="video-edit" aria-labelledby="video-edit-title" '
        f'data-endpoint="/api/v1/matches/{escape(match_id, quote=True)}">'
        "<form>"
        f'<p class="print-ask-q" id="video-edit-title">{label("matchVideo")}</p>'
        f'<label for="video-edit-url">{label("videoLink")}</label>'
        '<input id="video-edit-url" type="text" inputmode="url" autocomplete="off" '
        'autocapitalize="off" spellcheck="false" placeholder="https://" autofocus '
        f'aria-describedby="video-edit-hint" value="{escape(video_url or "", quote=True)}">'
        f'<p class="hint" id="video-edit-hint">{label("videoPublicHint")}</p>'
        f'<p class="video-error" role="alert" hidden data-invalid="{label("videoInvalid")}" '
        f'data-failed="{label("videoSaveFailed")}"></p>'
        '<div class="print-ask-actions">'
        f"{remove}"
        f'<button type="button" data-video="cancel">{label("cancel")}</button>'
        f'<button type="submit" class="print-ask-yes">{label("save")}</button>'
        "</div></form></dialog>"
    )
