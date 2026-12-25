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
