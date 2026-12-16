# report_card.py
# Your owner, his goals for the season, and the report card he gives you when it's over
# (Dec 16; rules in engine/owner_goals.py, this file only draws them):
#   home_card()   the "Your owner" card on Home: who he is, his mood, each goal and how it's going
#   open_card()   the season report card, a pop-up: his reaction, the goals, grades for your
#                 moves, the season in numbers, its best moments, and every past year's card
#   owner_html()  a team's owner in a few lines (the Staff and Finances pages)

import re
from html import escape

from nicegui import ui

from engine import owner_goals as OG
from engine import season
from . import popups
from .state import state, mark_changed

CSS = """
<style>
  .og-row { display: grid; grid-template-columns: 92px minmax(0, 1fr); gap: 10px; padding: 6px 0; align-items: start;
            border-bottom: 1px solid #EEF2F6; font-size: 13.5px; line-height: 1.35; }
  .og-row:last-child { border-bottom: none; }
  .og-chip { font-family: 'Barlow Condensed', sans-serif; font-weight: 700; font-size: 13px; text-align: center;
             border-radius: 3px; padding: 1px 6px; border: 1px solid; white-space: nowrap; }
  .og-chip.met { background: #1E6B34; border-color: #1E6B34; color: #FFFFFF; }
  .og-chip.missed { background: #9B1C1C; border-color: #9B1C1C; color: #FFFFFF; }
  .og-chip.on { background: #EBF5EC; border-color: #B7DFB9; color: #1E6B34; }
  .og-chip.behind { background: #FFF6CF; border-color: #E6CE6A; color: #7A5C00; }
  .og-chip.open, .og-chip.void { background: #F1F5F9; border-color: #CBD5E1; color: #475569; }
  .og-now { color: var(--ink-soft); font-size: 13px; }
  .og-who { font-size: 13.5px; margin-bottom: 4px; }
  .og-link { color: inherit; font-weight: 600; text-decoration: none; }
  .og-link:hover { color: var(--turf); text-decoration: underline; }
  .rc-grid { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1.1fr); gap: 18px; align-items: start;
             padding: 16px 24px; }
  @media (max-width: 1000px) { .rc-grid { grid-template-columns: minmax(0, 1fr); } }
  .rc-quote { border-left: 4px solid var(--turf); background: #F8FAFC; padding: 10px 14px; font-size: 15px;
              line-height: 1.5; }
  .rc-grade { display: grid; grid-template-columns: 54px minmax(0, 1fr); gap: 12px; padding: 9px 0;
              border-bottom: 1px solid #E2E8F0; }
  .rc-grade:last-child { border-bottom: none; }
  .rc-letter { font-family: 'Barlow Condensed', sans-serif; font-weight: 700; font-size: 34px; line-height: 1;
               text-align: center; }
  .rc-letter.a { color: #1E6B34; } .rc-letter.b { color: #2F6E8F; } .rc-letter.c { color: #7A5C00; }
  .rc-letter.d, .rc-letter.f { color: #9B1C1C; }
  .rc-label { font-family: 'Barlow Condensed', sans-serif; font-weight: 700; font-size: 18px; line-height: 1.2; }
  .rc-item { display: grid; grid-template-columns: minmax(0, 1fr) auto; gap: 10px; font-size: 13.5px; line-height: 1.35;
             padding: 3px 0; border-top: 1px solid #F1F5F9; }
  .rc-note { color: var(--ink-soft); white-space: nowrap; }
  .rc-note.good { color: #1E6B34; font-weight: 600; } .rc-note.bad { color: #9B1C1C; font-weight: 600; }
  .rc-facts { display: grid; grid-template-columns: auto minmax(0, 1fr); gap: 3px 16px; font-size: 14px; }
  .rc-facts .k { color: var(--ink-soft); }
  .rc-moment { display: grid; grid-template-columns: 130px minmax(0, 1fr); gap: 10px; padding: 4px 0; font-size: 14px;
               line-height: 1.4; border-bottom: 1px solid #F1F5F9; }
  .rc-moment .tag { font-family: 'Barlow Condensed', sans-serif; font-weight: 700; font-size: 14px;
                    text-transform: uppercase; letter-spacing: .03em; color: var(--ink-soft); }
  .rc-big { font-family: 'Barlow Condensed', sans-serif; font-weight: 700; font-size: 58px; line-height: .9; }
  .rc-years tr.here td { background: #FFF6CF !important; font-weight: 600; }
</style>
"""

_TOKEN = re.compile(r"\[\[(\w):(\d+)\|(.*?)\]\]")


def rich(league, text, card_season=None):
    """A saved text as HTML: players become links to their cards, and games links to their
    summaries while the card's season is still in the save (older box scores have left it)."""
    out, at = [], 0
    for m in _TOKEN.finditer(text):
        out.append(escape(text[at:m.start()], quote=False))
        kind, ident, words = m.group(1), int(m.group(2)), escape(m.group(3), quote=False)
        href = (f"/player/{ident}" if kind == "p" else
                f"/game/{ident}" if card_season == league.season and ident in league.boxes else "")
        out.append(f'<a class="og-link" href="{href}">{words}</a>' if href else words)
        at = m.end()
    out.append(escape(text[at:], quote=False))
    return "".join(out)


def owner_html(league, tid, about=True):
    """A team's owner in a few lines."""
    o = OG.owner(league, tid)
    bits = [f"Age {o['age']}", f"owner since {o['since']}"]
    if o["from"]:
        bits.append(o["from"])
    return (f'<div class="condensed text-2xl">{escape(o["name"])}</div>'
            f'<div class="legend">{escape(", ".join(bits))}</div>'
            f'<div style="font-size:14px"><b>{escape(o["type"])}.</b>'
            + (f' {escape(o["about"])}' if about else "") + '</div>')


def _goal_row(league, g, status, words):
    main = ' <span class="og-now">(his main goal)</span>' if g["main"] else ""
    return (f'<div class="og-row"><span class="og-chip {status}">{OG.STATUS_WORDS[status]}</span>'
            f'<div>{rich(league, g["text"])}{main}'
            + (f'<div class="og-now">{escape(words)}</div>' if words else "") + '</div></div>')


MONEY_GOALS = ("payroll", "fill", "profit")


def goals_html(league, money=False):
    """This season's goals with how each is going, or "" when there are none. money: only the
    ones about money (the Finances page)."""
    now = OG.current(league)
    if not now:
        return ""
    tid = league.user_team_id
    card = OG.card_of(league, league.season)
    if card and card["team"] == tid:
        return "".join(_goal_row(league, g, g["status"], g["words"]) for g in card["goals"]
                       if not money or g["kind"] in MONEY_GOALS)
    return "".join(_goal_row(league, g, *OG.judge(league, tid, g)) for g in now["goals"]
                   if not money or g["kind"] in MONEY_GOALS)


def mood_html(league):
    m = OG.mood(league)
    if not m:
        return "He's new to you: his mood follows your first season together."
    return f'Mood: <b>{escape(m["word"])}</b> after the {m["season"]} season'


# ---------------------------------------------------------------------------
# Home
# ---------------------------------------------------------------------------

def home_card(card, body, main_button):
    """Home's "Your owner" card, drawn with Home's own card(), body() and main_button()."""
    league = state.league
    tid = league.user_team_id
    if tid is None or not getattr(league, "owner_goals", None):
        return
    o = OG.owner(league, tid)
    past = OG.cards(league)
    sec = card(f'Your owner, {escape(o["name"])}', ("Report cards", lambda: open_card()) if past else None, "Your owner")
    with body(sec):
        ui.html(f'<div class="og-who"><b>{escape(o["type"])}.</b> {mood_html(league)}.</div>', sanitize=False)
        goals = goals_html(league)
        if goals:
            ui.html(f'<div class="og-now" style="margin-top:2px">What he wants from {league.season}:</div>{goals}',
                    sanitize=False)
        elif season.in_offseason(league):
            ui.label("He sets this season's goals when training camp opens.").classes("legend")
        elif not season.season_over(league):
            ui.label("It was too late in the season for goals when this save was updated. He sets them when next "
                     "season's training camp opens.").classes("legend")
        if season.season_over(league) and OG.card_of(league, league.season):
            with ui.element("div").style("margin-top:8px"):
                main_button(f"Open your {league.season} report card", lambda: open_card(league.season))


# ---------------------------------------------------------------------------
# The report card
# ---------------------------------------------------------------------------

def _letter(g):
    return f'<div class="rc-letter {g[0].lower()}">{escape(g)}</div>'


def _note_class(note):
    if note in ("Steal", "Better than expected", "You won this one", "Ahead so far"):
        return "good"
    if note in ("Disappointing", "Below what you paid for", "Below average so far", "They won this one"):
        return "bad"
    return ""


def _player(league, pid):
    p = league.player(pid)
    return f'<a class="og-link" href="/player/{pid}">{p.position} {escape(p.name)}</a>'


def _grade_html(league, g, season_):
    rows = []
    for i in g["items"]:
        who = f'{_player(league, i["pid"])}, ' if i["pid"] is not None else ""
        rows.append(f'<div class="rc-item"><span>{who}{rich(league, i["text"], season_)}</span>'
                    f'<span class="rc-note {_note_class(i["note"])}">{escape(i["note"])}</span></div>')
    if g.get("more"):
        rows.append(f'<div class="legend">and {g["more"]} more</div>')
    return (f'<div class="rc-grade">{_letter(g["grade"])}<div style="min-width:0"><div class="rc-label">'
            f'{escape(g["label"])}</div><div style="font-size:14px;margin-bottom:3px">{escape(g["summary"])}</div>'
            f'{"".join(rows)}</div></div>')


def open_card(which=None, then=None):
    """The report card of a season (the latest by default). then: (button text, function), a button
    that goes on from here (starting the offseason)."""
    league = state.league
    all_cards = OG.cards(league)
    if not all_cards:
        ui.notify("Your first report card comes when the season is over.", position="top")
        return
    view = {"season": which if OG.card_of(league, which) else all_cards[0]["season"]}
    if OG.mark_seen(league, all_cards[0]["season"]):
        mark_changed()
    box = {}

    def pick(y):
        view["season"] = y
        head.refresh()
        body.refresh()

    @ui.refreshable
    def head():
        c = OG.card_of(league, view["season"])
        team = league.team(c["team"])
        w, l_, t = c["record"]
        with ui.row().classes("w-full items-center justify-between no-wrap"):
            with ui.column().classes("gap-0"):
                ui.label(f"{team.name}, {c['season']}").classes("team-name")
                ui.label(f"{w}-{l_}" + (f"-{t}" if t else "") + f". {c['result']}.").classes("opacity-80")
            with ui.row().classes("items-center gap-3 no-wrap"):
                ui.label("Your year").classes("condensed text-lg opacity-80")
                ui.html(f'<div class="rc-big">{escape(c["grades"]["overall"])}</div>', sanitize=False)

    @ui.refreshable
    def body():
        c = OG.card_of(league, view["season"])
        y = c["season"]
        with ui.element("div").classes("rc-grid"):
            with ui.element("div").classes("flex flex-col gap-4"):
                with ui.element("div").classes("report px-5 py-4 w-full"):
                    ui.label(f"Your owner, {c['owner']['name']}").classes("panel-heading").style("margin-top:0")
                    ui.html(f'<div style="font-size:14px;margin-bottom:6px">{escape(c["owner"]["type"])}. Mood: '
                            f'<b>{escape(c["mood"]["word"])}</b>.</div>'
                            f'<div class="rc-quote">{escape(c["reaction"], quote=False)}</div>', sanitize=False)
                    if c.get("can_fire"):
                        ui.label("He has decided to make a change: you've been let go." if c["fired"] else
                                 "He's keeping you as his general manager.") \
                            .style("font-weight:600; margin-top:8px")
                    ui.label("His goals").classes("panel-heading")
                    if c["goals"]:
                        ui.html("".join(_goal_row(league, g, g["status"], g["words"]) for g in c["goals"]), sanitize=False)
                    else:
                        ui.label("He hadn't set any this season.").classes("legend")
                with ui.element("div").classes("report px-5 py-4 w-full"):
                    ui.label("The season").classes("panel-heading").style("margin-top:0")
                    if c["recap"]["arc"]:
                        ui.label(c["recap"]["arc"]).style("font-size:15px; margin-bottom:8px")
                    ui.html('<div class="rc-facts">' + "".join(
                        f'<span class="k">{escape(k)}</span><span>{escape(v)}</span>' for k, v in c["recap"]["facts"])
                        + "".join(f'<span class="k">{escape(k)}</span><span>{rich(league, v)}</span>'
                                  for k, v in c["recap"]["leaders"]) + '</div>', sanitize=False)
                    if c["moments"]:
                        ui.label("Moments").classes("panel-heading")
                        ui.html("".join(f'<div class="rc-moment"><span class="tag">{escape(m["tag"])}</span>'
                                        f'<span>{rich(league, m["text"], y)}</span></div>' for m in c["moments"]),
                                sanitize=False)
            with ui.element("div").classes("flex flex-col gap-4"):
                with ui.element("div").classes("report px-5 py-4 w-full"):
                    ui.label("Grades").classes("panel-heading").style("margin-top:0")
                    ui.label("Each move is measured against what the other 31 teams got for the same pick or the same "
                             "money this year, by snaps played, honors and your staff's ratings so far. "
                             "Time may change them.").classes("legend")
                    ui.html("".join(_grade_html(league, g, y) for g in c["grades"]["list"]), sanitize=False)
                    if c["grades"]["earlier"]:
                        ui.label("Your earlier drafts, as they look now").classes("panel-heading")
                        ui.html("".join(
                            f'<div class="rc-grade" style="padding:5px 0">{_letter(g["grade"])}'
                            f'<div><div class="rc-label">{g["season"]} draft</div><div style="font-size:13.5px">Best so far: '
                            f'{_player(league, g["best"])}, {escape(g["best_text"])}</div></div></div>'
                            for g in c["grades"]["earlier"]), sanitize=False)
        with ui.element("div").classes("px-6 pb-4"):
            years()
        if then:
            with ui.row().classes("w-full justify-end px-6 pb-5"):
                def go_on():
                    box["dialog"].close()
                    then[1]()
                ui.button(then[0], icon="skip_next", on_click=go_on).props("no-caps unelevated color=green-10")

    def years():
        """Every season on this job and the ones before it: a career to look back on."""
        cs = OG.cards(league)
        k = OG.career(league)
        with ui.element("div").classes("report px-5 py-4 w-full"):
            ui.label("Your career so far").classes("panel-heading").style("margin-top:0")
            text = f"{k['seasons']} season{'s' if k['seasons'] != 1 else ''}"
            if k["judged"]:
                text += f", {k['met']} of {k['judged']} goals met"
            text += (f", {k['playoffs']} playoff trip{'s' if k['playoffs'] != 1 else ''}"
                     f", {k['titles']} title{'s' if k['titles'] != 1 else ''}.")
            if len(cs) > 1:
                text += " Open any season's card again:"
            ui.label(text).classes("legend")
            with ui.element("table").classes("ledger-table rc-years"):
                ui.html("<tr><th>Season</th><th>Team</th><th>Record</th><th>How it ended</th><th>Goals met</th>"
                        "<th>Owner's mood</th><th>Your year</th></tr>", sanitize=False, tag="thead")
                with ui.element("tbody"):
                    for c in cs:
                        w, l_, t = c["record"]
                        done = [g for g in c["goals"] if g["status"] in ("met", "missed")]
                        met = sum(1 for g in done if g["status"] == "met")
                        with ui.element("tr").classes("here" if c["season"] == view["season"] else ""):
                            with ui.element("td"):
                                ui.element("button").classes("home-textlink").props('type="button"') \
                                    .on("click", lambda _e, s=c["season"]: pick(s))._text = str(c["season"])
                            for v in (league.team(c["team"]).name, f"{w}-{l_}" + (f"-{t}" if t else ""), c["result"],
                                      f"{met} of {len(done)}" if done else "-", c["mood"]["word"],
                                      c["grades"]["overall"]):
                                ui.element("td")._text = str(v)

    box["dialog"] = popups.open_window("Season report card", 1240, body, head)


def continue_to_offseason(then_text, then):
    """Before the offseason starts: show this season's card if you haven't looked at it yet (its
    button goes on). True if it opened."""
    league = state.league
    c = OG.card_of(league, league.season)
    if not c or c.get("seen"):
        return False
    open_card(league.season, (then_text, then))
    return True
