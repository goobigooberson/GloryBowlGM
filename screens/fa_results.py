# fa_results.py
# The free agency results window (Dec 16): after each wave, who signed where, for how much
# and how long, the biggest deals first; your offers, won and lost, with who he chose and
# why; and where your old players went. Opens by itself when you press Next on a wave
# (main_page.py); the Contracts page's Wave results button opens it again.
#
# The reasons are the ones the engine wrote down as he chose (free_agency._note_choice),
# put into words by news_contracts.why_lines. Nothing here changes the league.

from html import escape

from nicegui import ui

from engine import news_contracts as NC
from engine.free_agency import WAVES
from engine.scale import seen
from . import popups, theme
from .state import state

CSS = """
<style>
  .far-offer { display: grid; grid-template-columns: 46px 210px 190px 1fr; gap: 2px 12px; align-items: baseline;
               padding: 7px 4px; border-bottom: 1px solid var(--line); }
  .far-label { font-weight: 700; }
  .far-won { color: #23703A; }
  .far-lost { color: #A3321F; }
  .far-table td, .far-table th { padding: 4px 8px !important; }
  .far-table tr.mine td { background: #FFF6CF; }
</style>
"""


def _pos(p):
    return f'<span class="pos-tag" style="{theme.position_style(p.position)}">{p.position}</span>'


def _terms(d):
    yrs = d["years"]
    gtd = f', {NC.money(d["guaranteed"])} guaranteed' if d["guaranteed"] else ""
    return f'{yrs} year{"s" if yrs != 1 else ""}, {NC.money(d["apy"])} a year{gtd}'


def _offers_html(league, wave):
    """Your offers this wave and what became of each."""
    rows = []
    for r in NC.your_offers(league, wave):
        p = league.player(r["pid"])
        label, text = NC.why_lines(league, r)
        won = r["result"] == "signed"
        theirs = ("" if won or not r["deal"] else
                  f'<div class="legend">Signed with {popups.team_link(league.team(r["to"]))}: {_terms(r["deal"])}</div>')
        rows.append(f'<div class="far-offer">{_pos(p)}<span>{popups.player_link(p)}</span>'
                    f'<span class="legend">You offered {_terms(r)}</span>'
                    f'<span><span class="far-label {"far-won" if won else "far-lost"}">{escape(label)}.</span> '
                    f'{escape(text)}{theirs}</span></div>')
    return "".join(rows)


def _table_html(league, deals):
    me = league.user_team_id
    rows = []
    for i, d in enumerate(deals, 1):
        p = league.player(d["pid"])
        former = d["former"]
        frm = ("Stayed" if former == d["team"] else popups.team_link(league.team(former)) if former else "")
        rows.append(f'<tr class="{"mine" if d["team"] == me else ""}"><td>{i}</td><td class="l">{_pos(p)}</td>'
                    f'<td class="l">{popups.player_link(p)}</td><td>{d["age"]}</td><td>{seen(league, p)}</td>'
                    f'<td class="l">{popups.team_link(league.team(d["team"]))}</td><td class="l">{frm}</td>'
                    f'<td>{d["years"]}</td><td>{NC.money(d["apy"])}</td><td>{NC.money(d["value"])}</td>'
                    f'<td>{NC.money(d["guaranteed"]) if d["guaranteed"] else "None"}</td></tr>')
    return ('<table class="box-table far-table"><thead><tr><th>#</th><th class="l">Pos</th><th class="l">Player</th>'
            '<th>Age</th><th>Overall</th><th class="l">Signed with</th><th class="l">Old team</th><th>Years</th>'
            '<th>Per year</th><th>Total</th><th>Guaranteed</th></tr></thead><tbody>' + "".join(rows)
            + '</tbody></table>')


def available(league):
    """Is there a wave to look back on?"""
    return bool(NC.waves_played(league))


def open_results(wave=None):
    """Open the window on a wave (the latest one, if none is given)."""
    league = state.league
    waves = NC.waves_played(league)
    if not waves:
        ui.notify("No free agency wave has been played yet this year.")
        return
    ui.add_head_html(CSS)
    pick = {"wave": wave if wave in waves else waves[-1]}

    @ui.refreshable
    def content():
        w = pick["wave"]
        me = league.user_team_id
        deals = NC.wave_deals(league, w)
        n, spent = len(deals), sum(d["value"] for d in deals)
        mine = [d for d in deals if d["team"] == me]
        gone = [d for d in deals if me is not None and d["former"] == me and d["team"] != me]
        ui.html(f'<div class="condensed text-2xl">{escape(WAVES.get(w, ""))}</div>'
                f'<div class="legend">{n} player{"s" if n != 1 else ""} signed for {NC.money(spent)} in all. '
                f'You signed {len(mine) or "no one"}.</div>', sanitize=False)
        offers = _offers_html(league, w)
        with ui.element("div").classes("report px-5 py-3 mt-2"):
            ui.html('<h3 style="margin-top:0">Your offers</h3>' + (
                offers or '<div class="legend">You had no offers out this wave.</div>'), sanitize=False)
            if gone:
                lines = "".join(f'<div style="padding:3px 4px">{_pos(p)} &nbsp;{popups.player_link(p)} to '
                                f'{popups.team_link(league.team(d["team"]))}: {_terms(d)}</div>'
                                for d in gone for p in [league.player(d["pid"])])
                ui.html('<h3>Your old players who signed elsewhere</h3>' + lines, sanitize=False)
        with ui.element("div").classes("report px-5 py-3 mt-3"):
            ui.html('<h3 style="margin-top:0">Every signing, biggest yearly pay first</h3>'
                    + (_table_html(league, deals) if deals else '<div class="legend">Nobody signed this wave.</div>'),
                    sanitize=False)

    def choose(w):
        pick["wave"] = w
        content.refresh()

    def body():
        with ui.element("div").classes("px-6 py-4"):
            if len(waves) > 1:
                ui.toggle({w: f"{w}. {WAVES.get(w, '')}" for w in waves}, value=pick["wave"],
                          on_change=lambda e: choose(e.value)) \
                    .props("no-caps unelevated dense toggle-color=green-10 color=white text-color=grey-9") \
                    .classes("mb-3")
            content()
            with ui.row().classes("w-full justify-end mt-3"):
                ui.button("Close", on_click=lambda: dialog.close()).props("no-caps unelevated color=green-10")
    dialog = popups.open_window("Free agency results", 1120, body)
