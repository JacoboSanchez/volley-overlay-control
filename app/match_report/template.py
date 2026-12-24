"""HTML shell for the packaged print-friendly match report page.

The page follows the reader's colour scheme on screen and always prints on
the light palette. Section fragments come from
:mod:`app.match_report.sections`; they carry ``t1`` / ``t2`` classes that
the rules below paint from the scheme-aware ``--t1-chart`` /
``--t2-chart`` variables. Fonts are system stacks only: the app's CSP
(``font-src 'self' data:``) rules out web fonts.
"""

REPORT_TEMPLATE = """<!doctype html>
<html lang="{locale}">
<head>
<meta charset="utf-8">
<title>{title}</title>
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta property="og:title" content="{title}">
<meta property="og:description" content="{og_description}">
<meta property="og:type" content="website">
<meta property="og:site_name" content="Volley Overlay Control">
<meta name="twitter:card" content="summary">
<style>
  :root {{
    color-scheme: light dark;
    --bg: #f5f6f8;
    --fg: #161a22;
    --muted: #5b6474;
    --border: #d5dae3;
    --surface: #ffffff;
    --surface2: #eceff4;
    --btn-bg: #ffffff;
    --link: #1d4ed8;
    --chart-grid: #d5dae3;
    --chart-axis: #5b6474;
    /* Brand colours: only ever a ring around a team mark. */
    --t1: {team1_color};
    --t2: {team2_color};
    /* Contrast-checked team colours for everything that must be read
       against the page: bars, chart, emphasis. The dark block re-points
       them at the dark-surface-safe pair. */
    --t1-chart: {team1_chart};
    --t2-chart: {team2_chart};
    --pt-ink: #ffffff;
    --pt-kill: #2f6fe0;
    --pt-ace: #c97a10;
    --pt-block: #1f8f68;
    --pt-opp_error: #8a55d8;
    --pt-err: #d0433b;
  }}
  /* Scoped to screen so print keeps the light palette regardless of
     the OS theme — the report is a paper artefact when printed. */
  @media screen and (prefers-color-scheme: dark) {{
    :root {{
      --bg: #0d1016;
      --fg: #eef1f6;
      --muted: #a3adc2;
      --border: #2a3142;
      --surface: #151a23;
      --surface2: #1c2230;
      --btn-bg: #151a23;
      --link: #a8c8ff;
      --chart-grid: #2a3142;
      --chart-axis: #a3adc2;
      --t1-chart: {team1_chart_dark};
      --t2-chart: {team2_chart_dark};
      --pt-ink: #10131a;
      --pt-kill: #6aa2ff;
      --pt-ace: #f2a33a;
      --pt-block: #4cc79b;
      --pt-opp_error: #b99af5;
      --pt-err: #ff8a80;
    }}
  }}
  * {{ box-sizing: border-box; }}
  body {{
    font-family: system-ui, -apple-system, "Segoe UI", Roboto, sans-serif;
    color: var(--fg);
    background: var(--bg);
    margin: 0 auto;
    padding: 20px 16px 48px;
    max-width: 1040px;
    line-height: 1.5;
    font-size: 15px;
  }}
  a {{ color: var(--link); }}
  .sr-only {{
    position: absolute; width: 1px; height: 1px; padding: 0; margin: -1px;
    overflow: hidden; clip: rect(0, 0, 0, 0); white-space: nowrap; border: 0;
  }}
  .dim {{ color: var(--muted); font-weight: 400; }}
  .card {{ background: var(--surface); border: 1px solid var(--border); border-radius: 14px; }}
  .pad {{ padding: 16px; }}
  h2 {{
    margin: 0; font-size: 13px; font-weight: 600; letter-spacing: .08em;
    text-transform: uppercase; color: var(--muted);
  }}
  h3 {{ margin: 0; font-size: 15px; font-weight: 600; }}
  .block {{ display: flex; flex-direction: column; gap: 10px; margin-top: 28px; }}
  .hint {{ margin: -6px 0 0; font-size: 13px; color: var(--muted); }}
  .notice {{ margin: 0; font-size: 14px; color: var(--muted); }}
  .toolbar {{ display: flex; gap: 8px; flex-wrap: wrap; align-items: center; margin: 0 0 16px; }}
  .toolbar .spacer {{ flex: 1 1 auto; }}
  .toolbar button,
  .toolbar .toolbar-link {{
    cursor: pointer;
    font: inherit;
    font-size: 14px;
    min-height: 40px;
    padding: 0 14px;
    border: 1px solid var(--border);
    background: var(--btn-bg);
    color: var(--fg);
    border-radius: 10px;
    display: inline-flex;
    align-items: center;
    text-decoration: none;
  }}
  .toolbar button:hover,
  .toolbar .toolbar-link:hover {{ background: var(--surface2); }}
  .toolbar button:disabled {{ opacity: 0.6; cursor: default; }}
  .print-ask {{
    max-width: min(92vw, 380px); padding: 20px; border: 1px solid var(--border);
    border-radius: 14px; background: var(--surface); color: var(--fg);
  }}
  .print-ask::backdrop {{ background: rgba(0, 0, 0, 0.45); }}
  .print-ask form {{ margin: 0; }}
  .print-ask-head {{ display: flex; gap: 12px; align-items: flex-start; }}
  .print-ask-q {{ flex: 1 1 auto; margin: 0; font-size: 16px; line-height: 1.4; }}
  .print-ask-actions {{ display: flex; gap: 8px; justify-content: flex-end; margin-top: 18px; }}
  .print-ask button {{
    cursor: pointer; font: inherit; font-size: 14px; min-height: 40px; padding: 0 18px;
    border: 1px solid var(--border); background: var(--btn-bg); color: var(--fg); border-radius: 10px;
  }}
  .print-ask button:hover {{ background: var(--surface2); }}
  .print-ask .print-ask-yes {{ background: var(--fg); border-color: var(--fg); color: var(--bg); font-weight: 600; }}
  .print-ask .print-ask-close {{
    min-width: 40px; padding: 0; border-color: transparent; background: transparent;
    color: var(--muted); font-size: 22px; line-height: 1;
  }}
  .video-edit {{ width: min(92vw, 460px); }}
  .video-edit label {{ display: block; margin: 16px 0 6px; font-size: 13px; font-weight: 600; }}
  .video-edit input {{
    box-sizing: border-box; width: 100%; min-height: 44px; padding: 0 12px; font: inherit;
    font-size: 16px; border: 1px solid var(--border); border-radius: 10px;
    background: var(--bg); color: var(--fg);
  }}
  .video-edit .hint {{ margin: 8px 0 0; }}
  .video-edit .video-error {{ margin: 8px 0 0; font-size: 14px; font-weight: 600; }}
  .video-edit .video-remove {{ margin-right: auto; }}
  .toolbar .phase-chip {{
    display: inline-flex; align-items: center; min-height: 28px; padding: 0 12px;
    border-radius: 999px; background: var(--surface2); color: var(--muted); font-size: 13px;
  }}
  /* ---- hero ---- */
  .hero {{ padding: 20px 16px; display: flex; flex-direction: column; gap: 16px; }}
  .hero-meta, .hero-foot {{ text-align: center; font-size: 13px; color: var(--muted); }}
  .watch-video {{
    align-self: center; display: inline-flex; align-items: center; gap: 8px;
    min-height: 44px; padding: 0 20px; border-radius: 999px;
    background: var(--fg); color: var(--bg); font-size: 15px; font-weight: 600;
    text-decoration: none;
  }}
  .watch-video:hover {{ opacity: 0.88; }}
  .video-print {{ display: none; margin: 0; text-align: center; font-size: 13px; overflow-wrap: anywhere; }}
  .hero-meta .status {{
    font-weight: 700; letter-spacing: .08em; text-transform: uppercase; color: var(--fg);
  }}
  .hero-grid {{
    display: grid; grid-template-columns: minmax(0, 1fr) auto minmax(0, 1fr);
    align-items: start; gap: 12px;
  }}
  .hteam {{
    display: flex; flex-direction: column; align-items: center; gap: 8px;
    text-align: center; min-width: 0; color: var(--muted);
  }}
  .hteam.won {{ color: var(--fg); }}
  .hteam .name {{ font-size: clamp(13px, 3.3vw, 18px); font-weight: 700; line-height: 1.15; overflow-wrap: anywhere; }}
  .mark {{
    width: clamp(40px, 10vw, 54px); height: clamp(40px, 10vw, 54px); border-radius: 50%;
    display: flex; align-items: center; justify-content: center; overflow: hidden;
    background: var(--surface2); color: var(--fg); border: 3px solid;
    box-shadow: 0 0 0 1px var(--border);
    font-size: clamp(14px, 3vw, 18px); font-weight: 800;
  }}
  .mark.t1 {{ border-color: var(--t1); }}
  .mark.t2 {{ border-color: var(--t2); }}
  .mark .logo {{ width: 100%; height: 100%; object-fit: contain; }}
  /* currentColor keeps the pill readable in both schemes and survives
     monochrome print without a background dependency. */
  .winner-badge {{
    display: inline-block; padding: 2px 10px; border: 1px solid currentColor;
    border-radius: 999px; font-size: 12px; font-weight: 700;
  }}
  .hscore {{
    align-self: center;
    display: flex; align-items: baseline; gap: clamp(6px, 2vw, 16px);
    font-size: clamp(34px, 10vw, 60px); font-weight: 800; line-height: .9;
    font-variant-numeric: tabular-nums; color: var(--muted);
  }}
  .hscore .won {{ color: var(--fg); }}
  .hscore .dash {{ font-size: .5em; font-weight: 600; }}
  .set-chips {{
    list-style: none; margin: 0; padding: 0; display: flex; flex-wrap: wrap;
    justify-content: center; gap: 8px;
  }}
  .set-chips li {{
    min-width: 76px; flex: 1 1 76px; max-width: 136px; padding: 6px 12px; border-radius: 10px; background: var(--surface2);
    border-top: 3px solid var(--border); text-align: center;
    font-variant-numeric: tabular-nums; color: var(--muted);
  }}
  .set-chips li.w1 {{ border-top-color: var(--t1-chart); }}
  .set-chips li.w2 {{ border-top-color: var(--t2-chart); }}
  .set-chips .lbl {{ display: block; font-size: 11px; letter-spacing: .06em; text-transform: uppercase; }}
  .set-chips .sc {{ font-size: 18px; font-weight: 600; }}
  .set-chips .set-won {{ color: var(--fg); font-weight: 800; }}
  /* ---- shared bits ---- */
  .dot {{ display: inline-block; width: 10px; height: 10px; border-radius: 50%; margin-right: 6px; }}
  .t1.dot, .seg.t1, .fill.t1 {{ background: var(--t1-chart); }}
  .t2.dot, .seg.t2, .fill.t2 {{ background: var(--t2-chart); }}
  .dot.tied, .seg.tied {{ background: var(--muted); opacity: .45; }}
  .lead-bar, .pt-bar {{ display: flex; gap: 2px; height: 14px; border-radius: 7px; overflow: hidden; }}
  .seg {{ flex: 0 0 0; min-width: 2px; }}
  /* Bars and dots are backgrounds, which browsers leave out of a printout
     unless told otherwise: without them these charts print empty. */
  .seg, .dot, .fill, .pl-bar, .track, .tp-cell, .tp-shade {{ -webkit-print-color-adjust: exact; print-color-adjust: exact; }}
  .lead-legend, .legend {{ display: flex; flex-wrap: wrap; gap: 6px 20px; margin-top: 10px; font-size: 14px; color: var(--muted); }}
  .lead-item {{ display: inline-flex; align-items: center; }}
  .lead-item b {{ margin-left: 6px; color: var(--fg); }}
  /* ---- head to head ---- */
  .h2h {{ width: 100%; border-collapse: collapse; table-layout: fixed; }}
  .h2h th, .h2h td {{ padding: 10px 12px; border-bottom: 1px solid var(--border); }}
  .h2h tbody tr:last-child th, .h2h tbody tr:last-child td {{ border-bottom: 0; }}
  .h2h thead th {{ font-size: 14px; font-weight: 700; overflow-wrap: anywhere; }}
  .h2h thead th:nth-child(2) {{ width: 30%; }}
  .h2h th.t1, .h2h td.t1 {{ text-align: right; }}
  .h2h th.t2, .h2h td.t2 {{ text-align: left; }}
  .h2h tbody th {{ text-align: center; font-size: 13px; font-weight: 500; color: var(--muted); }}
  .h2h-val .num {{ font-size: 20px; font-weight: 600; font-variant-numeric: tabular-nums; color: var(--muted); }}
  .h2h-val.lead .num {{ font-weight: 800; color: var(--fg); }}
  .track {{ display: flex; height: 6px; margin-top: 4px; border-radius: 3px; background: var(--surface2); }}
  .h2h-val.t1 .track {{ justify-content: flex-end; }}
  .fill {{ display: block; height: 100%; border-radius: 3px; opacity: .45; }}
  .lead .fill, .fill.tint {{ opacity: 1; }}
  .fill.neutral {{ background: var(--muted); opacity: .5; }}
  /* ---- lead chart ---- */
  .chart-card {{ break-inside: avoid; }}
  .chart-card .legend {{ margin: 0 0 8px; }}
  .chart-scroll {{ overflow-x: auto; }}
  .momentum-chart {{ display: block; width: 100%; min-width: 560px; height: auto; }}
  .momentum-chart .chart-zero {{ stroke: var(--chart-axis); stroke-width: 1; }}
  .momentum-chart .chart-grid {{ stroke: var(--chart-grid); stroke-width: 1; stroke-dasharray: 2 4; }}
  .momentum-chart .chart-divider {{ stroke: var(--chart-axis); stroke-width: 1; stroke-dasharray: 5 4; opacity: .7; }}
  .momentum-chart .chart-axis, .momentum-chart .chart-set {{ fill: var(--chart-axis); font-size: 12px; }}
  .momentum-chart .chart-set {{ font-weight: 600; }}
  .momentum-chart .chart-area {{ stroke: none; opacity: .22; }}
  .momentum-chart .chart-area.t1, .momentum-chart .chart-end.t1 {{ fill: var(--t1-chart); }}
  .momentum-chart .chart-area.t2, .momentum-chart .chart-end.t2 {{ fill: var(--t2-chart); }}
  .momentum-chart .chart-line {{ fill: none; stroke-width: 2; stroke-linejoin: round; }}
  .momentum-chart .chart-line.t1 {{ stroke: var(--t1-chart); }}
  .momentum-chart .chart-line.t2 {{ stroke: var(--t2-chart); }}
  .momentum-chart .chart-end {{ stroke: var(--surface); stroke-width: 2; }}
  .momentum-chart .chart-end.tied {{ fill: var(--chart-axis); }}
  .momentum-chart .set-chart-timeout {{ stroke-width: 1; stroke-dasharray: 3 3; opacity: .8; }}
  .momentum-chart .set-chart-timeout[data-team="1"] {{ stroke: var(--t1-chart); }}
  .momentum-chart .set-chart-timeout[data-team="2"] {{ stroke: var(--t2-chart); }}
  .momentum-chart .set-chart-timeout-glyph {{ font-size: 11px; font-weight: 700; }}
  .momentum-chart .set-chart-timeout-glyph[data-team="1"] {{ fill: var(--t1-chart); }}
  .momentum-chart .set-chart-timeout-glyph[data-team="2"] {{ fill: var(--t2-chart); }}
  .legend .tm {{ margin-right: 6px; font-size: 11px; font-weight: 700; color: var(--fg); }}
  /* ---- set by set ---- */
  .set-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 300px), 1fr)); gap: 12px; }}
  .set-card {{ display: flex; flex-direction: column; gap: 12px; break-inside: avoid; }}
  .set-head {{ display: flex; align-items: baseline; gap: 12px; }}
  .set-head h3 {{ font-size: 13px; letter-spacing: .06em; text-transform: uppercase; color: var(--muted); }}
  .set-score {{ font-size: 26px; font-weight: 600; line-height: 1; font-variant-numeric: tabular-nums; color: var(--muted); }}
  .set-score .won {{ color: var(--fg); font-weight: 800; }}
  .set-score .dash {{ margin: 0 3px; }}
  .set-time {{ margin-left: auto; font-size: 13px; color: var(--muted); }}
  .point-strip {{ display: block; width: 100%; height: 22px; }}
  .point-strip .t1 {{ fill: var(--t1-chart); }}
  .point-strip .t2 {{ fill: var(--t2-chart); }}
  .set-facts {{ display: flex; flex-wrap: wrap; gap: 6px 8px; margin: 0; }}
  .set-facts div {{ display: flex; gap: 6px; padding: 3px 10px; border-radius: 999px; background: var(--surface2); font-size: 13px; }}
  .set-facts dt {{ color: var(--muted); }}
  .set-facts dd {{ margin: 0; font-weight: 600; }}
  /* ---- point types ---- */
  .pt-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 320px), 1fr)); gap: 20px 28px; }}
  .pt-team {{ display: flex; flex-direction: column; gap: 10px; min-width: 0; }}
  .pt-kill {{ background: var(--pt-kill); }}
  .pt-ace {{ background: var(--pt-ace); }}
  .pt-block {{ background: var(--pt-block); }}
  .pt-opp_error {{ background: var(--pt-opp_error); }}
  .pt-untagged {{ background: var(--muted); opacity: .35; }}
  .pt-err {{ background: var(--pt-err); }}
  .pt-legend {{ list-style: none; margin: 0; padding: 0; display: flex; flex-wrap: wrap; gap: 4px 18px; font-size: 14px; }}
  .pt-legend li {{ display: inline-flex; align-items: center; gap: 4px; }}
  .pt-legend .dot {{ margin-right: 2px; }}
  .pt-causes {{ margin: 0; font-size: 13px; color: var(--muted); }}
  /* ---- teams in detail ---- */
  .tc-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 340px), 1fr)); gap: 12px; }}
  .tc-card {{ min-width: 0; break-inside: avoid; }}
  .tc-card h3 {{ margin: 0; font-size: 15px; }}
  .tc-card .hint {{ margin: 4px 0 12px; }}
  .tc-card .h2h th, .tc-card .h2h td {{ padding: 8px 6px; }}
  .tc-card .h2h-val .num {{ font-size: 16px; }}
  .tc-set {{ margin: 12px 0; }}
  .tc-set h4 {{ margin: 0 0 4px; font-size: 13px; font-weight: 500; color: var(--muted); }}
  .tc-row {{ display: flex; align-items: center; margin: 4px 0; }}
  .tc-row .dot {{ flex: none; }}
  .tc-name {{ flex: none; width: 6em; margin-right: 8px; font-size: 13px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }}
  .tc-lane {{ flex: 1; min-width: 0; }}
  .tc-lane .pt-bar {{ min-width: 2px; height: 18px; border-radius: 4px; }}
  .tc-lane .seg {{ font-size: 11px; font-weight: 700; line-height: 18px; text-align: center; color: var(--pt-ink); }}
  .tc-lane .pt-ace, .tc-lane .pt-block {{ color: #10131a; }}
  .tc-card .h2h tbody th {{ overflow-wrap: anywhere; hyphens: auto; }}
  .tc-num {{ width: 2em; text-align: right; font-weight: 600; font-variant-numeric: tabular-nums; }}
  /* ---- players ---- */
  .pl-team h3 {{ margin: 0 0 10px; }}
  .pl-tabs {{ display: flex; flex-wrap: wrap; gap: 6px; }}
  .pl-tabs input {{ position: absolute; opacity: 0; pointer-events: none; }}
  .pl-tabs label {{ padding: 4px 12px; border: 1px solid var(--border); border-radius: 999px; font-size: 13px; cursor: pointer; }}
  .pl-tabs input:checked + label {{ background: var(--fg); color: var(--surface); }}
  .pl-tabs input:focus-visible + label {{ outline: 2px solid var(--link); outline-offset: 2px; }}
  .pl-panel {{ display: none; order: 1; width: 100%; margin-top: 6px; }}
  .pl-tabs input:checked + label + .pl-panel {{ display: block; }}
  .pl-scope {{ display: none; }}
  .pl-scroll {{ overflow-x: auto; }}
  .pl-table {{ width: 100%; border-collapse: collapse; font-size: 14px; font-variant-numeric: tabular-nums; }}
  .pl-table th, .pl-table td {{ padding: 7px 8px; border-bottom: 1px solid var(--border); text-align: right; white-space: nowrap; }}
  .pl-table th:first-child {{ width: 45%; min-width: 130px; padding-left: 0; text-align: left; font-weight: 500; white-space: normal; }}
  .pl-table thead th {{ font-size: 12px; font-weight: 500; color: var(--muted); }}
  .pl-table tfoot th, .pl-table tfoot td {{ border-bottom: 0; font-weight: 700; }}
  .pl-table .pl-pts {{ font-weight: 700; }}
  .pl-short {{ display: none; text-decoration: none; }}
  .pl-team .pl-scroll, .unassigned-team .pl-scroll {{ container-type: inline-size; }}
  @container (max-width: 520px) {{
    .pl-full {{ display: none; }}
    .pl-short {{ display: inline; }}
    .pl-table th, .pl-table td {{ padding: 7px 3px; font-size: 13px; }}
    .pl-table thead th {{ font-size: 11px; }}
    .pl-table th:first-child {{ width: auto; min-width: 60px; overflow-wrap: anywhere; }}
  }}
  .pl-num {{ display: inline-block; min-width: 1.6em; font-weight: 700; }}
  .pl-bar {{ background: var(--club); height: 5px; margin-top: 4px; border-radius: 3px; }}
  /* ---- key moments ---- */
  /* ---- top players ---- */
  .tp-team + .tp-team {{ margin-top: 14px; }}
  .tp-team h3 {{ margin: 0 0 12px; }}
  .tp-team .highlight {{ border-radius: 10px; background: var(--surface2); border-color: transparent; padding: 10px 12px; }}
  .tp-team .highlight .value {{ font-size: 16px; }}
  .tp-chart {{ margin-top: 18px; break-inside: avoid; }}
  .tp-chart h4 {{ margin: 0 0 8px; font-size: 14px; }}
  .race-chart {{ display: block; width: 100%; height: auto; }}
  .race-narrow {{ display: none; }}
  .race-grid {{ stroke: var(--chart-grid); stroke-width: 1; }}
  .race-divider {{ stroke: var(--chart-axis); stroke-width: 1; stroke-dasharray: 5 4; opacity: .5; }}
  .race-axis {{ fill: var(--chart-axis); font-size: 13px; }}
  .race-line {{ fill: none; stroke: var(--muted); stroke-width: 1.5; stroke-linejoin: round; opacity: .6; }}
  .race-lead {{ fill: none; stroke: var(--chart-axis); stroke-width: 1; opacity: .6; }}
  .race-end {{ fill: var(--muted); stroke: var(--surface); stroke-width: 2; }}
  .race-name {{ fill: var(--fg); font-size: 14px; }}
  .race-num, .race.t1 .race-name, .race.t2 .race-name {{ font-weight: 700; }}
  .race.t1 .race-line {{ stroke: var(--t1-chart); stroke-width: 3; opacity: 1; }}
  .race.t2 .race-line {{ stroke: var(--t2-chart); stroke-width: 3; opacity: 1; }}
  .race.t1 .race-end {{ fill: var(--t1-chart); }}
  .race.t2 .race-end {{ fill: var(--t2-chart); }}
  @media screen and (max-width: 640px) {{
    .race-wide {{ display: none; }}
    .race-narrow {{ display: block; }}
    .race-axis {{ font-size: 11px; }}
    .race-name {{ font-size: 12px; }}
    .tp-team .highlights {{ grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px; }}
    .tp-team .highlight .value {{ font-size: 15px; overflow-wrap: anywhere; }}
  }}
  .tp-map {{ width: 100%; border-collapse: separate; border-spacing: 2px; font-size: 14px; }}
  .tp-map th {{ padding: 4px 6px; font-weight: 500; text-align: center; font-size: 13px; }}
  .tp-map thead th {{ color: var(--muted); }}
  .tp-map th:first-child {{ width: 34%; padding-left: 0; text-align: left; overflow-wrap: anywhere; }}
  .tp-map td {{ padding: 0; }}
  .tp-cell {{ position: relative; display: block; padding: 6px; border-radius: 4px; background: var(--surface2); overflow: hidden; text-align: center; font-variant-numeric: tabular-nums; }}
  .tp-cell b {{ position: relative; font-weight: 600; }}
  .tp-shade {{ position: absolute; inset: 0; }}
  .tp-shade.t1 {{ background: var(--t1-chart); }}
  .tp-shade.t2 {{ background: var(--t2-chart); }}
  .highlights {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(190px, 1fr)); gap: 12px; }}
  .highlight {{ border: 1px solid var(--border); border-radius: 14px; padding: 14px 16px; background: var(--surface); break-inside: avoid; }}
  .highlight .label {{ font-size: 12px; color: var(--muted); margin-bottom: 4px; }}
  .highlight .value {{ font-size: 20px; font-weight: 700; }}
  .highlight .detail {{ font-size: 13px; color: var(--muted); margin-top: 2px; }}
  /* ---- more matches / facts ---- */
  .more {{ list-style: none; margin: 0; padding: 0; display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 300px), 1fr)); gap: 8px; }}
  .more a {{
    display: flex; justify-content: space-between; gap: 12px; padding: 12px 14px; min-height: 44px;
    border: 1px solid var(--border); border-radius: 12px; background: var(--surface);
    color: var(--fg); text-decoration: none;
  }}
  .more a:hover {{ background: var(--surface2); }}
  .more .go {{ color: var(--link); }}
  .more .ph {{ display: block; font-size: 12px; color: var(--muted); }}
  .facts {{ width: 100%; border-collapse: collapse; font-size: 14px; }}
  .facts th, .facts td {{ padding: 10px 14px; border-bottom: 1px solid var(--border); text-align: left; }}
  .facts th {{ width: 34%; font-weight: 500; color: var(--muted); }}
  .facts tr:last-child th, .facts tr:last-child td {{ border-bottom: 0; }}
  .facts td {{ overflow-wrap: anywhere; }}
  .timeline {{
    font-size: 13px;
    border: 1px solid var(--border);
    border-radius: 14px;
    background: var(--surface);
    padding: 12px;
    max-height: 480px;
    overflow: auto;
  }}
  .timeline-set {{ margin-bottom: 12px; }}
  .timeline-set h3 {{ margin: 0 0 6px; color: var(--muted); }}
  .timeline-set ol {{
    margin: 0;
    padding-left: 0;
    list-style: none;
    display: flex;
    flex-direction: column;
    gap: 4px;
  }}
  .timeline-set li {{
    margin: 0;
    padding: 4px 8px 4px 10px;
    border-radius: 6px;
    border-left: 3px solid var(--border);
    background: rgba(127, 127, 127, 0.04);
    display: flex;
    align-items: baseline;
    gap: 6px;
    flex-wrap: wrap;
  }}
  /* Per-action accent strip + glyph. Colours stay legible on both
     the dark and light schemes the rest of the report uses, and the
     glyph stays ASCII / a single emoji so the print stylesheet
     doesn't depend on a Material Icons font being loaded.
     Undo records are stripped upstream (``_collapse_undos`` drops
     both halves of every pair) so no ``undone`` modifier is
     emitted. */
  .timeline-set li.chip-point-t1 {{ border-left-color: var(--t1-chart); }}
  .timeline-set li.chip-point-t2 {{ border-left-color: var(--t2-chart); }}
  .timeline-set li.chip-point    {{ border-left-color: #607d8b;
    background: rgba(96, 125, 139, 0.07); }}
  .timeline-set li.chip-set      {{ border-left-color: #2e7d32;
    background: rgba(46, 125, 50, 0.10); }}
  .timeline-set li.chip-timeout  {{ border-left-color: #ff9800;
    background: rgba(255, 152, 0, 0.10); }}
  .timeline-set li.chip-serve    {{ border-left-color: #5c6bc0;
    background: rgba(92, 107, 192, 0.07); }}
  .timeline-set li.chip-edit     {{ border-left-color: #ab47bc;
    background: rgba(171, 71, 188, 0.08); }}
  .timeline-set li.chip-reset    {{ border-left-color: #9e9e9e;
    background: rgba(158, 158, 158, 0.10); }}
  .timeline-set li.chip-other    {{ border-left-color: var(--muted);
    background: rgba(127, 127, 127, 0.05); }}
  .chip-glyph {{
    display: inline-flex;
    align-items: center;
    justify-content: center;
    min-width: 22px;
    padding: 0 4px;
    border-radius: 4px;
    font-size: 11px;
    font-weight: 700;
    line-height: 18px;
    color: #fff;
    background: var(--muted);
    text-decoration: none;
  }}
  .chip-glyph-point-t1 {{ background: var(--t1-chart); color: var(--surface); }}
  .chip-glyph-point-t2 {{ background: var(--t2-chart); color: var(--surface); }}
  .chip-glyph-point    {{ background: #607d8b; }}
  .chip-glyph-set      {{ background: #2e7d32; }}
  .chip-glyph-timeout  {{ background: #ff9800; color: #1f1300; }}
  .chip-glyph-serve    {{ background: #5c6bc0; }}
  .chip-glyph-edit     {{ background: #ab47bc; }}
  .chip-glyph-reset    {{ background: #9e9e9e; color: #1a1a2e; }}
  .chip-glyph-other    {{ background: transparent;
    color: var(--muted);
    border: 1px solid var(--border); }}
  .timeline-legend {{
    margin: 8px 0 0;
    padding: 8px 10px;
    border-top: 1px dashed var(--border);
    display: flex;
    flex-wrap: wrap;
    gap: 6px 12px;
    font-size: 11px;
    color: var(--muted);
  }}
  .timeline-legend-item {{
    display: inline-flex;
    align-items: center;
    gap: 4px;
  }}
  @media print {{
    .timeline-set li {{
      background: transparent !important;
      border-left-style: solid;
    }}
    .chip-glyph {{
      background: transparent !important;
      color: var(--muted) !important;
      border: 1px solid var(--border);
    }}
  }}
  .timeline-set li .ts {{
    font-variant-numeric: tabular-nums;
    color: var(--muted);
    margin-right: 6px;
  }}
  .timeline-set li .running {{
    font-variant-numeric: tabular-nums;
    color: var(--muted);
    margin-left: 6px;
  }}
  .footer {{
    margin-top: 32px;
    font-size: 12px;
    color: var(--muted);
    border-top: 1px solid var(--border);
    padding-top: 12px;
    display: flex;
    flex-direction: column;
    gap: 4px;
  }}
  .footer-line {{ word-break: break-word; }}
  .footer-permalink {{
    color: inherit;
    text-decoration: underline;
    text-underline-offset: 2px;
  }}
  /* Match overview and shared set selectors */
  .hero {{
    background-image: linear-gradient(110deg,
      color-mix(in srgb, var(--t1) 17%, transparent), transparent 50%,
      color-mix(in srgb, var(--t2) 17%, transparent));
  }}
  .team-a, .set-chips .w1 .set-won, .chip-point-t1 strong {{ color: var(--t1-chart); }}
  .team-b, .set-chips .w2 .set-won, .chip-point-t2 strong {{ color: var(--t2-chart); }}
  .overview, .player-grid {{
    display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 410px), 1fr));
    gap: 16px; margin-top: 16px;
  }}
  .overview > section, .pl-team, .pl-panel {{ min-width: 0; overflow-wrap: anywhere; }}
  .overview > section > h2 {{
    color: var(--fg); text-transform: none; letter-spacing: normal; font-size: 18px;
    margin-bottom: 12px;
  }}
  .overview .block {{ margin-top: 20px; }}
  .overview .block .card {{ padding: 10px; background: var(--bg); }}
  .overview .lead-legend {{ font-size: 12px; gap: 6px 12px; }}
  .team-key, .set-caption, .summary-stat, .error-count, .player-error li {{
    display: flex; align-items: center; justify-content: space-between; gap: 10px;
    font-size: 13px;
  }}
  .team-key {{ margin: 10px 0; font-weight: 600; }}
  .team-key :last-child {{ text-align: right; }}
  .summary-stat {{ margin: 13px 0 4px; text-align: center; }}
  .summary-stat b, .error-count b {{ font-size: 18px; font-variant-numeric: tabular-nums; }}
  .summary-bar, .recent-strip {{ display: flex; gap: 3px; height: 7px; }}
  .summary-bar .seg, .recent-strip .seg {{ min-width: 0; border-radius: 3px; }}
  .recent-strip {{ height: 15px; }}
  .recent-strip .seg {{ flex: 1; }}
  .recent-label, .plot-help {{ font-size: 13px; color: var(--muted); margin: 14px 0 6px; }}
  .set-caption strong {{ font-size: 18px; }}
  .set-plot {{ display: block; width: 100%; }}
  .set-plot polyline {{ fill: none; stroke-width: 2.5; stroke-linejoin: round; }}
  .set-plot text {{ text-anchor: end; fill: var(--chart-axis); font-size: 12px; }}
  .set-plot .plot-grid {{ stroke: var(--chart-grid); }}
  .set-plot .plot-zero {{ stroke: var(--chart-axis); }}
  .set-plot .t1 {{ stroke: var(--t1-chart); }}
  .set-plot .t2 {{ stroke: var(--t2-chart); }}
  .report-fold {{
    margin-top: 14px; padding: 0 14px; border: 1px solid var(--border);
    border-radius: 12px; background: var(--surface);
  }}
  .report-fold[open] {{ padding-bottom: 14px; }}
  .report-fold > .block {{ margin-top: 16px; }}
  .report-fold > .card {{ margin-top: 4px; }}
  summary {{ cursor: pointer; color: var(--link); font-weight: 600; padding: 13px 0; }}
  summary:focus-visible {{ outline: 2px solid var(--link); }}
  .pl-tabs label {{
    min-height: 36px; border-radius: 8px; padding: 7px 12px; background: var(--surface2);
    font-weight: 600;
  }}
  .overview .pl-tabs label {{ flex: 1 0 auto; padding-inline: 5px; text-align: center; }}
  .player-grid {{ margin-top: 8px; }}
  .pl-team[data-team="1"] {{ --club: var(--t1-chart); }}
  .pl-team[data-team="2"] {{ --club: var(--t2-chart); }}
  .pl-team h3, .pl-team .pl-pts, .pl-num {{ color: var(--club); }}
  .pl-team h3 small {{ font-size: 12px; font-weight: 400; color: var(--muted); }}
  .pl-team h4 {{ margin: 16px 0 10px; }}
  .player-error {{ border-top: 1px solid var(--border); font-size: 14px; }}
  .player-error summary {{ padding: 10px 0; color: var(--fg); }}
  .player-error ol {{ list-style: none; padding: 0 0 8px 18px; margin: 0; color: var(--muted); }}
  .error-tags {{ display: flex; flex-wrap: wrap; gap: 5px; margin: 6px 0 0 18px; }}
  .error-tags span {{ background: var(--surface2); border-radius: 6px; font-size: 12px; font-weight: 400; padding: 3px 6px; }}
  .error-tags b {{ color: var(--link); }}
  .error-count {{ display: grid; grid-template-columns: 35% 30% 35%; gap: 0; text-align: center; padding: 5px 0; }}
  .error-count b:first-child {{ text-align: right; padding-right: 6px; }}
  .error-count b:last-child {{ text-align: left; padding-left: 6px; }}
  .timeline-set summary h3 {{ display: inline; color: var(--link); }}
  .timeline-set summary b {{ float: right; }}
  .timeline-set .rally-info {{ display: grid; flex: 1; min-width: 0; overflow-wrap: anywhere; }}
  .timeline-set .rally-info span {{ color: var(--muted); }}
  .timeline-set li .running {{ color: var(--fg); font-weight: 600; }}
  @media screen and (max-width: 580px) {{
    body {{ padding: 12px 10px 28px; }}
    .report-fold, .pl-team, .tc-card, .overview > section {{ padding-inline: 10px; }}
    .hero {{ padding: 14px 8px; gap: 10px; }}
    .hero-grid {{ gap: 5px; }}
    .set-chips {{ gap: 4px; }}
    .set-chips li {{ min-width: 0; padding: 5px; flex: 1 0 auto; }}
    .set-chips .sc {{ font-size: 14px; }}
    .set-chips .lbl {{ font-size: 10px; }}
    .winner-badge {{ font-size: 10px; padding: 2px 4px; }}
    .pl-tabs {{ gap: 4px; }}
    .pl-tabs label {{ padding-inline: 6px; font-size: 12px; }}
    .timeline {{ padding: 6px; }}
    .timeline-set li:has(.rally-info) {{ display: grid; grid-template-columns: 1fr auto; }}
    .timeline-set li:has(.rally-info) .chip-glyph {{ display: none; }}
    .rally-info {{ grid-column: 1; grid-row: 1 / 3; }}
    .timeline-set li:has(.rally-info) .ts {{ grid-column: 2; grid-row: 2; margin: 0; font-size: 11px; text-align: right; }}
    .rally-info + .running {{ grid-column: 2; grid-row: 1; text-align: right; }}
    .h2h th, .h2h td {{ padding: 8px 4px; overflow-wrap: anywhere; }}
  }}
  @media print {{
    body {{ padding: 0; max-width: none; background: #fff; }}
    .toolbar, .more-block, .print-ask, .watch-video {{ display: none; }}
    .video-print {{ display: block; }}
    .timeline {{ max-height: none; overflow: visible; }}
    .hero, .card, .highlights {{ break-inside: avoid; }}
    .pl-tabs label, .pl-tabs input {{ display: none; }}
    .pl-tabs, .player-grid {{ display: block; }}
    .player-grid > .card, .tc-card, .overview > .card {{ break-inside: auto; }}
    .player-error li, .timeline-set li, .pl-table tr {{ break-inside: avoid; }}
    .report-fold {{ padding: 0; border: none; }}
    .report-fold summary {{ list-style: none; break-after: avoid; }}
    details::details-content {{ content-visibility: visible; }}
    .pl-scroll {{ overflow: visible; }}
    /* A footer group would repeat the total on every page. */
    .pl-table tfoot {{ display: table-row-group; }}
    .pl-scope {{ display: block; margin: 0 0 4px; font-weight: 700; }}
    .chart-scroll {{ overflow: visible; }}
    .momentum-chart {{ min-width: 0; }}
    h2 {{ break-after: avoid; }}
    /* The Print toolbar can ask the operator to omit the timeline
       from the printout. The class is toggled around the
       ``window.print()`` call and only takes effect at print time. */
    .print-hidden {{ display: none !important; }}
    @page {{ margin: 16mm; }}
  }}
</style>
</head>
<body>
<header>
  <div class="toolbar" data-permalink="{permalink}">
    {tournament_back}
    <span class="spacer"></span>
    {edit_video_button}
    <button type="button" data-action="copy"
            data-default-label="{btn_copy}"
            data-ok-label="{btn_copy_ok}">{btn_copy}</button>
    <button type="button" data-action="print"{print_button_attrs}>{btn_print}</button>
    <a class="toolbar-link" href="{csv_href}" download>{btn_csv}</a>
  </div>
  {print_dialog}
  {video_dialog}
  <h1 class="sr-only">{match_label}</h1>
</header>

{hero_html}
{overview}
<details class="report-fold" id="report-details">
<summary>{details_heading}</summary>
{sections_html}

<section class="block">
<h2>{h_match_facts}</h2>
<div class="card"><table class="facts">
  <tbody>
    <tr><th scope="row">{h_match_id}</th><td>{match_id}</td></tr>
    <tr><th scope="row">{h_format}</th><td>{format_desc}</td></tr>
    <tr><th scope="row">{h_started}</th><td>{started_at_display}</td></tr>
    <tr><th scope="row">{h_ended}</th><td>{ended_at_display}</td></tr>
    <tr><th scope="row">{h_duration}</th><td>{duration_display}</td></tr>
    <tr><th scope="row">{h_audit_entries}</th><td>{audit_count}</td></tr>
  </tbody>
</table></div>
</section>

</details>
{player_section}
{timeline_section}
{more_matches}

<footer class="footer">
  <div class="footer-line">{footer_text}</div>
  <div class="footer-line">
    <strong>{permalink_label}:</strong>
    <a href="{footer_permalink}" class="footer-permalink">{permalink_display}</a>
  </div>
  <div class="footer-line">
    <strong>{generated_label}:</strong> {generated_at_display}
  </div>
</footer>

<script>
(function() {{
  // Progressive enhancement: rewrite the server-rendered UTC
  // timestamps into the viewer's locale/timezone. The UTC original
  // moves to the tooltip; without JS the UTC text simply stands.
  {local_time_js}

  // A report opened from an event page carries that event's share token
  // (``?t=``), and browsers print the page URL in their own header /
  // footer. Take the token off the address bar for the duration of the
  // print so one report on paper never hands out the whole event; it
  // comes back afterwards, so a reload keeps working.
  let tokenUrl = null;
  let folded = [];
  window.addEventListener('beforeprint', function () {{
    // Print folded sections too, then restore exactly the reader's choices.
    folded.push(...document.querySelectorAll('details:not([open])'));
    folded.forEach(el => {{ el.open = true; }});
    const url = new URL(window.location.href);
    if (!url.searchParams.has('t')) return;
    tokenUrl = window.location.href;
    url.searchParams.delete('t');
    window.history.replaceState(window.history.state, '', url);
  }});
  window.addEventListener('afterprint', function () {{
    folded.forEach(el => {{ el.open = false; }});
    folded = [];
    if (tokenUrl === null) return;
    window.history.replaceState(window.history.state, '', tokenUrl);
    tokenUrl = null;
  }});

  // A link is only useful whole: without ``OVERLAY_PUBLIC_URL`` the server
  // hands out a path, so resolve it against the address this page was
  // opened on — for the copy button and for the footer that gets printed.
  const absolute = (href) => new URL(href, window.location.href).href;
  const footerLink = document.querySelector('.footer-permalink');
  if (footerLink) {{
    footerLink.textContent = absolute(footerLink.getAttribute('href'));
  }}

  const toolbar = document.querySelector('.toolbar');
  if (!toolbar) return;
  const permalink = absolute(toolbar.getAttribute('data-permalink') || window.location.href);
  const timelineSection = document.getElementById('report-timeline-section');
  const ask = document.getElementById('print-ask');

  // Prints, leaving the timeline out of the paper copy when asked to:
  // the class only takes effect at print time and is removed afterwards.
  const printReport = (include) => {{
    if (!include && timelineSection) {{
      timelineSection.classList.add('print-hidden');
    }}
    try {{
      window.print();
    }} finally {{
      if (!include && timelineSection) {{
        timelineSection.classList.remove('print-hidden');
      }}
    }}
  }};
  if (ask) {{
    // Yes / No print; the close button and Escape leave without printing.
    ask.addEventListener('close', () => {{
      const answer = ask.returnValue;
      if (answer === 'yes' || answer === 'no') printReport(answer === 'yes');
    }});
  }}

  // Only on the owner's page: set, change or remove the match video link.
  const videoEdit = document.getElementById('video-edit');
  if (videoEdit) {{
    const form = videoEdit.querySelector('form');
    const input = videoEdit.querySelector('input');
    const error = videoEdit.querySelector('.video-error');
    const buttons = [...videoEdit.querySelectorAll('button')];
    const showError = (key) => {{
      error.textContent = key ? error.getAttribute(key) : '';
      error.hidden = !key;
      input.setAttribute('aria-invalid', key === 'data-invalid' ? 'true' : 'false');
    }};
    const save = async (url) => {{
      showError(null);
      buttons.forEach(b => {{ b.disabled = true; }});
      try {{
        const res = await fetch(videoEdit.getAttribute('data-endpoint'), {{
          method: 'PATCH',
          credentials: 'same-origin',
          headers: {{ 'Content-Type': 'application/json' }},
          body: JSON.stringify({{ video_url: url }}),
        }});
        if (res.ok) {{
          window.location.reload();
          return;
        }}
        showError(res.status === 422 ? 'data-invalid' : 'data-failed');
      }} catch (e) {{
        showError('data-failed');
      }}
      buttons.forEach(b => {{ b.disabled = false; }});
      input.focus();
    }};
    form.addEventListener('submit', (event) => {{
      event.preventDefault();
      save(input.value);
    }});
    videoEdit.addEventListener('click', (event) => {{
      const target = event.target.closest('button[data-video]');
      if (!target) return;
      if (target.getAttribute('data-video') === 'remove') save(null);
      else videoEdit.close();
    }});
    videoEdit.addEventListener('close', () => {{
      input.value = input.defaultValue;
      showError(null);
    }});
  }}
  toolbar.addEventListener('click', async (event) => {{
    const target = event.target.closest('button[data-action]');
    if (!target) return;
    const action = target.getAttribute('data-action');
    if (action === 'print') {{
      // No timeline on the page, nothing to ask.
      if (!ask) {{
        printReport(true);
      }} else if (typeof ask.showModal === 'function') {{
        ask.returnValue = '';
        ask.showModal();
      }} else {{
        // A browser without <dialog>: the plain question still decides.
        const question = ask.querySelector('.print-ask-q');
        printReport(window.confirm(question ? question.textContent : ''));
      }}
      return;
    }}
    if (action === 'edit-video') {{
      if (typeof videoEdit.showModal === 'function') videoEdit.showModal();
      else videoEdit.setAttribute('open', '');
      return;
    }}
    if (action === 'copy') {{
      const ok = target.getAttribute('data-ok-label');
      const def = target.getAttribute('data-default-label');
      const restore = () => {{ target.textContent = def; target.disabled = false; }};
      try {{
        if (navigator.clipboard && navigator.clipboard.writeText) {{
          await navigator.clipboard.writeText(permalink);
        }} else {{
          // Older browsers: fall back to a transient textarea so the
          // toolbar still reports something useful.
          const ta = document.createElement('textarea');
          ta.value = permalink;
          ta.setAttribute('readonly', 'true');
          ta.style.position = 'absolute';
          ta.style.left = '-9999px';
          document.body.appendChild(ta);
          ta.select();
          document.execCommand('copy');
          ta.remove();
        }}
        target.textContent = ok;
        target.disabled = true;
        setTimeout(restore, 1500);
      }} catch (e) {{
        // Browser denied the clipboard write — leave the label alone
        // rather than silently lying about success.
        console.warn('Copy failed', e);
      }}
    }}
  }});
}})();
</script>
</body>
</html>
"""
