"""The dashboard interface.

One page serves two modes. Exported with `jsa dashboard` it is a static file
you can archive or send to someone; served with `jsa serve` the same page can
write back — change a status, keep a note — straight into SQLite, so the
database stays the single source of truth instead of the browser holding a
second, divergent copy.
"""

from __future__ import annotations

import base64
import functools
import html
import json
import secrets
from importlib import resources
from pathlib import Path
from typing import Any

from .i18n import LANGUAGES, bundle
from .models import STATUSES

def _asset(name: str) -> str:
    """A stylesheet or script shipped in jsa/assets/. They live in their own files so editors, linters and
    tests can read them; the page still inlines them, so an exported dashboard is one self-contained file."""
    return "\n" + (resources.files("jsa") / "assets" / name).read_text(encoding="utf-8")


CSS = _asset("dashboard.css")

JS = _asset("dashboard.js")


ASSETS = Path(__file__).resolve().parent / "assets"
_LATIN = ("U+0000-00FF,U+0131,U+0152-0153,U+02BB-02BC,U+02C6,U+02DA,U+02DC,U+0304,U+0308,U+0329,"
          "U+2000-206F,U+20AC,U+2122,U+2191,U+2193,U+2212,U+2215,U+FEFF,U+FFFD")
_LATIN_EXT = ("U+0100-02BA,U+02BD-02C5,U+02C7-02CC,U+02CE-02D7,U+02DD-02FF,U+0304,U+0308,U+0329,"
              "U+1D00-1DBF,U+1E00-1E9F,U+1EF2-1EFF,U+2020,U+20A0-20AB,U+20AD-20C4,U+2113,U+2C60-2C7F,U+A720-A7FF")


@functools.lru_cache(maxsize=1)
def font_css() -> str:
    """Archivo, inlined: the site's typeface, with its width axis for the condensed figures. The page is often a
    file opened from disk, and its policy allows no network: the typeface has to travel inside it (SIL OFL,
    assets/OFL-Archivo.txt). Without the files the page falls back to the system font, unchanged otherwise."""
    faces = []
    for name, ranges in (("archivo-latin.woff2", _LATIN), ("archivo-latin-ext.woff2", _LATIN_EXT)):
        path = ASSETS / name
        if not path.exists():
            continue
        data = base64.b64encode(path.read_bytes()).decode("ascii")
        faces.append("@font-face{font-family:Archivo;font-style:normal;font-weight:100 900;font-stretch:62% 125%;"
                     f"font-display:swap;src:url(data:font/woff2;base64,{data}) format('woff2');unicode-range:{ranges}}}")
    return "".join(faces)


# The brand mark: one flap of a departures board on the A (docs/brand/mark.svg). The name beside it says it.
MARK = ('<svg viewBox="0 0 40 40" aria-hidden="true" focusable="false">'
        '<path d="M9 2h22a7 7 0 0 1 7 7v10.3H2V9a7 7 0 0 1 7-7z" fill="#2E343D"/>'
        '<path d="M2 20.7h36V31a7 7 0 0 1-7 7H9a7 7 0 0 1-7-7z" fill="#1C2026"/>'
        '<path fill="#F4F4F1" fill-rule="evenodd" d="M12.2 31.5 18 8.5h4l5.8 23h-4.1l-1.2-5h-5l-1.2 5zm5.6-8.6h4.4L20 14.6z"/>'
        '<path d="M2 20h36" stroke="#111418" stroke-width="1.4"/>'
        '<rect x="0" y="17.5" width="4" height="5" rx="1.2" fill="#D7261E"/>'
        '<rect x="36" y="17.5" width="4" height="5" rx="1.2" fill="#D7261E"/></svg>')


def _options(values: list[str], label: str, key: str, words: str = "") -> str:
    """A filter's choices. With `words`, each value's label is looked up as `words + value` in the page's language."""
    def named(value: str) -> str:
        return f' data-i18n="{html.escape(words + value)}"' if words else ""
    opts = "".join(f'<option value="{html.escape(v)}"{named(v)}>{html.escape(v)}</option>' for v in values)
    return f'<option value="" data-i18n="{key}">{html.escape(label)}</option>{opts}'


def script_json(value: Any) -> str:
    """JSON that is safe to place inside a <script> element.

    `json.dumps` leaves "</script>" alone, and the HTML parser ends the element
    there whatever the JavaScript thinks: a posting titled
    `</script><script>...` would run in the dashboard. Escaping <, > and & as
    JSON unicode escapes keeps the value identical once parsed. U+2028/9 are
    line terminators to older JavaScript engines.
    """
    text = json.dumps(value, ensure_ascii=False)
    for char, escaped in (("<", "\\u003c"), (">", "\\u003e"), ("&", "\\u0026"),
                          ("\u2028", "\\u2028"), ("\u2029", "\\u2029")):
        text = text.replace(char, escaped)
    return text


def content_security_policy(nonce: str) -> str:
    """What the page may do: run its own two scripts, talk to its own server.

    With scripts pinned to a nonce, a `javascript:` link or an injected
    <script> is refused by the browser even if an escaping bug lets one through.
    """
    return ("default-src 'none'; "
            f"script-src 'nonce-{nonce}'; "
            "style-src 'unsafe-inline'; "
            "img-src data:; "
            "font-src data:; "
            "connect-src 'self'; "
            "base-uri 'none'; "
            "form-action 'none'")


def render_page(data: dict[str, Any], charts: dict[str, str], *, nonce: str | None = None) -> str:
    """Full HTML document. `charts` holds pre-rendered inline SVG."""
    nonce = nonce or secrets.token_urlsafe(16)
    jobs = data["jobs"]
    counts, stats = data["counts"], data["stats"]
    kpis = [
        ("kpi_seen", "postings seen", counts["jobs"]),
        ("kpi_cleared", "cleared gates", len([j for j in jobs if j["verdict"] != "reject"])),
        ("kpi_tracked", "in tracker", counts["applications"]),
        ("kpi_submitted", "submitted", stats["submitted"]),
        ("kpi_replies", "replies", stats["responded"]),
        ("kpi_rate", "response rate",
         f"{stats['response_rate']:.0%}" if stats["response_rate"] is not None else "–"),
        ("kpi_median", "median reply",
         f"{stats['median_response_days']}d" if stats["median_response_days"] is not None else "–"),
    ]
    kpi_html = "".join(
        f'<div class="kpi"><div class="n">{html.escape(str(v))}</div>'
        f'<div class="k" data-i18n="{key}">{html.escape(k)}</div></div>'
        for key, k, v in kpis
    )
    tracks = sorted({j["track"] for j in jobs})
    countries = sorted({j["country"] or "–" for j in jobs})
    sources = sorted({j["source"] for j in jobs})
    live = ('<span class="livedot"></span><span data-i18n="live" data-i18n-title="live_title" '
            'title="Live: edits save to the database">live</span>'
            if data["interactive"]
            else '<span class="livedot off"></span><span data-i18n="static">static export</span>')
    lang_options = "".join(
        f'<option value="{code}">{name}</option>' for code, name in LANGUAGES.items()
    )
    run_disabled = "" if data["interactive"] else " disabled"
    run_title = "" if data["interactive"] else ' data-i18n-title="run_title_static"'

    icon = {
        "today": '<path d="M12 3v2M12 19v2M3 12h2M19 12h2M5.6 5.6l1.4 1.4M17 17l1.4 1.4M5.6 18.4 7 17M17 7l1.4-1.4"/>'
                 '<circle cx="12" cy="12" r="4"/>',
        "shortlist": '<rect x="3" y="7" width="18" height="13" rx="3"/><path d="M9 7V5a2 2 0 0 1 2-2h2a2 2 0 0 1 2 2v2"/>',
        "pipeline": '<path d="M4 5h16M4 12h10M4 19h6"/>',
        "countries": '<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3a14 14 0 0 1 0 18M12 3a14 14 0 0 0 0 18"/>',
        "insights": '<path d="M4 20V10M10 20V4M16 20v-7M22 20H2"/>',
    }

    def tab(target: str, key: str, label: str, selected: bool = False) -> str:
        return (f'<button class="tab" role="tab" aria-selected="{str(selected).lower()}" data-target="{target}">'
                f'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" '
                f'stroke-linejoin="round" aria-hidden="true">{icon[target]}</svg>'
                f'<span data-i18n="{key}">{label}</span></button>')

    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="{content_security_policy(nonce)}">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<meta name="theme-color" content="#F4F5F6" media="(prefers-color-scheme: light)">
<meta name="theme-color" content="#101317" media="(prefers-color-scheme: dark)">
<title>Job pipeline · Abroadway</title>
<style>{font_css()}{CSS}</style></head><body>

<header class="top"><div class="top-in">
  <div class="brand">{MARK}<div><b>Abroadway</b><small><span data-i18n="brand">Job pipeline</span> · {live}</small></div></div>
  <nav class="tabs" role="tablist" aria-label="Views">
    {tab("today", "tab_today", "Start here", True)}
    {tab("shortlist", "tab_all", "All postings")}
    {tab("pipeline", "tab_pipeline", "Pipeline")}
    {tab("countries", "tab_countries", "Countries")}
    {tab("insights", "tab_insights", "Insights")}
  </nav>
  <div class="tools">
    <button class="run" id="run"{run_disabled}{run_title}><svg width="16" height="16" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M7 4.5v15l13-7.5z"/></svg><span class="lbl" data-i18n="run">Run pipeline</span></button>
    <button class="round" id="reload" data-i18n-title="refresh" title="Refresh" aria-label="Refresh"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><path d="M20 11a8 8 0 1 0-2.3 5.7M20 4v7h-7"/></svg></button>
    <select class="langsel" id="lang" aria-label="Language">{lang_options}</select>
    <button class="round" id="theme" data-i18n-title="theme" title="Theme" aria-label="Theme"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><circle cx="12" cy="12" r="8"/><path d="M12 4a8 8 0 0 0 0 16z" fill="currentColor"/></svg></button>
  </div>
</div></header>

<div class="runlog" id="runlog" hidden><div class="inner">
  <h4><span data-i18n="run_head">Pipeline run</span><span id="runstate"></span></h4>
  <pre id="runout"></pre>
</div></div>

<main class="wrap">
  <section data-view="today">
    <div class="hero">
      <div class="now"><b id="herocount">0</b><span data-i18n="hero_label">postings still to triage</span></div>
      <div class="kpis">{kpi_html}</div>
    </div>
    <div class="steps" id="steps">
      <button class="dismiss" id="hidesteps" data-i18n-title="hide" aria-label="Hide">&times;</button>
      <div class="step"><i>1</i><b data-i18n="step1_t">Triage</b><span data-i18n-html="step1_b">Read the cards below. Keep the ones worth an
        hour, dismiss the rest. That is the whole job of this screen.</span></div>
      <div class="step"><i>2</i><b data-i18n="step2_t">Prepare</b><span data-i18n-html="step2_b">For anything you keep, run
        <code>jsa apply &lt;id&gt;</code>: CV, letter and packet in one go.</span></div>
      <div class="step"><i>3</i><b data-i18n="step3_t">Send, then log it</b><span data-i18n-html="step3_b">You press send. Then mark it
        submitted here, so the Pipeline tab can tell you what actually works.</span></div>
    </div>
    <div class="lead"><h2 id="todayhead"></h2><span id="todaysub"></span></div>
    <div class="deck" id="deck"></div>
  </section>

  <section data-view="shortlist" hidden>
    <div class="filters">
      <div class="search">
        <svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="11" cy="11" r="7"/><path d="M20 20l-3.5-3.5"/></svg>
        <input id="q" data-i18n-ph="search" autocomplete="off" aria-label="Search">
      </div>
      <label class="toggle"><input type="checkbox" id="fItalian"><span data-i18n="f_italian">Italian only</span></label>
      <label class="toggle"><input type="checkbox" id="fPay"><span data-i18n="f_pay">Pay stated</span></label>
      <label class="toggle"><input type="checkbox" id="fFresh"><span data-i18n="f_fresh">Hide old and talent pools</span></label>
      <select id="fCountry" aria-label="Country">{_options(countries, "Anywhere", "f_countries")}</select>
      <select id="fVerdict" aria-label="Verdict"><option value="" data-i18n="f_verdicts">All verdicts</option><option value="pass" data-i18n="v_pass">pass</option>
        <option value="review" data-i18n="v_review">review</option><option value="reject" data-i18n="v_reject">reject</option></select>
      <select id="fTrack" aria-label="Track">{_options(tracks, "All tracks", "f_tracks")}</select>
      <select id="fSource" aria-label="Source">{_options(sources, "All sources", "f_sources")}</select>
      <select id="fStatus" aria-label="Status">{_options(STATUSES, "Any status", "f_statuses", "s_")}<option value="__none" data-i18n="f_untracked">Not yet tracked</option></select>
      <span class="count" id="count"></span>
    </div>
    <div class="card"><div class="tablewrap" tabindex="0" role="region" aria-label="All postings" data-i18n-aria="tab_all"><table>
      <thead><tr>
        <th data-sort="score" data-i18n="th_fit">Fit</th><th data-sort="title" data-i18n="th_role">Role</th>
        <th data-sort="location" class="hide" data-i18n="th_location">Location</th><th data-sort="track" class="hide" data-i18n="th_track">Track</th>
        <th data-sort="source" class="hide" data-i18n="th_source">Source</th><th data-sort="status" data-i18n="th_status">Status</th>
        <th data-sort="first_seen" class="hide" data-i18n="th_seen">Seen</th>
      </tr></thead><tbody id="tbody"></tbody>
    </table></div></div>
  </section>

  <section data-view="pipeline" hidden><div class="board" id="board"></div></section>

  <section data-view="countries" hidden>
    <div class="lead"><h2 data-i18n="countries_head">Where your salary goes further</h2>
      <span data-i18n="countries_sub">Purchasing power against Italy, with your open postings in each country.</span></div>
    <div class="lands" id="lands"></div>
    <p class="note" id="landnote"></p>
  </section>

  <section data-view="insights" hidden>
    <div class="grid">
      <div class="card"><div class="panelhead"><h2 data-i18n="panel_funnel">Application funnel</h2></div>
        <div class="panelbody">{charts['funnel']}</div></div>
      <div class="card"><div class="panelhead"><h2 data-i18n="panel_tracks">Replies by positioning track</h2></div>
        <div class="panelbody">{charts['tracks']}</div></div>
      <div class="card"><div class="panelhead"><h2 data-i18n="panel_sources">Where postings come from</h2></div>
        <div class="panelbody">{charts['sources']}</div></div>
      <div class="card"><div class="panelhead"><h2 data-i18n="panel_scores">Fit score, cleared postings</h2></div>
        <div class="panelbody">{charts['scores']}</div></div>
    </div>
  </section>

  <footer id="foot"></footer>
</main>

<div class="scrim" id="scrim"></div>
<aside class="drawer" id="drawer" aria-label="Job detail">
  <div class="dhead">
    <div class="dtop">
      <div class="dscore" id="dscore"></div>
      <button class="round" id="dclose" data-i18n-title="close" title="Close" aria-label="Close"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><path d="M6 6l12 12M18 6 6 18"/></svg></button>
    </div>
    <div><h2 id="dtitle"></h2><div class="co" id="dco"></div></div>
  </div>
  <div class="dbody" id="dbody"></div>
</aside>
<div class="toast" id="toast" role="status"></div>

<script nonce="{nonce}">window.__JSA__ = {script_json(data)};
window.__I18N__ = {script_json(bundle())};</script>
<script nonce="{nonce}">{JS}</script>
</body></html>"""
