# standings_page.py
# The Standings tab. Two views:
#   Standings: every division, both conferences side by side, with the columns
#     fans expect (W, L, T, Pct, points for/against, home, away, division and
#     conference records, streak), the clinched and eliminated tags, and from
#     week 8 each team's playoff chances and the tiebreaker between division
#     rivals on the same record.
#   Power rankings: every team from strongest to weakest right now (odds.py).
# Your team is highlighted.

from html import escape

from nicegui import ui

from engine import odds
from engine import playoffs as po
from engine import race
from engine import season as S
from . import race_view as RV
from .popups import team_link
from .state import state


def _rec(x):
    w, l, t = x
    return f"{w}-{l}" + (f"-{t}" if t else "")


def _pct(r):
    p = r["pct"]
    return "1.000" if p >= 1 else f"{p:.3f}".lstrip("0") if r["w"] + r["l"] + r["t"] else ".000"


def division_table(league, name, team_ids, rec, marks=None, chances=None, why=None):
    """marks: race.marks; chances: odds.playoff_odds; why: race.division_reasons (all optional)."""
    seeded = bool(league.playoff_seeds)
    marks = marks or {}
    head = "".join(f"<th>{h}</th>" for h in ("Team", "W", "L", "T", "Pct", "PF", "PA", "Net", "Home", "Away", "Div",
                                             "Conf", "Streak") + (("Seed",) if seeded else ()))
    if chances and not seeded:
        head += '<th title="Chance to make the playoffs">Playoffs</th>'
    rows = []
    for tid in team_ids:
        r = rec[tid]
        team = league.team(tid)
        net = r["pf"] - r["pa"]
        mine = ' class="mine"' if tid == league.user_team_id else ""
        last = ""
        if seeded:
            s = po.seed_of(league, tid)
            last = f"<td>{s if s else '-'}</td>"
        elif chances:
            last = f"<td>{escape(odds.pct_text(chances[tid]['in']))}</td>"
        rows.append(f"<tr{mine}><td>{team_link(team)}{RV.mark_html(marks.get(tid))}</td>"
                    f"<td>{r['w']}</td><td>{r['l']}</td><td>{r['t']}</td>"
                    f"<td>{_pct(r)}</td><td>{r['pf']}</td><td>{r['pa']}</td><td>{net:+d}</td>"
                    f"<td>{_rec(r['home'])}</td><td>{_rec(r['away'])}</td><td>{_rec(r['div'])}</td>"
                    f"<td>{_rec(r['conf'])}</td><td>{r['streak']}</td>{last}</tr>")
    ties = [why[t] for t in team_ids if why and t in why]
    return (f'<table class="standings"><caption>{escape(name)}</caption><thead><tr>{head}</tr></thead>'
            f'<tbody>{"".join(rows)}</tbody></table>'
            + (f'<div class="rc-ties">{"<br>".join(escape(t) for t in ties)}</div>' if ties else ""))


def build_standings_tab():
    """Builds the Standings tab. Returns a function that refreshes it."""
    league = state.league
    RV.install()
    view = {"show": "Standings"}

    def show(e):
        view["show"] = e.value
        tables.refresh()

    @ui.refreshable
    def tables():
        rec = S.records(league)
        played = sum(g["played"] for g in league.schedule)
        power = view["show"] == "Power rankings"
        with ui.row().classes("w-full px-8 pt-4 items-center gap-4 no-wrap"):
            ui.toggle(["Standings", "Power rankings"], value=view["show"], on_change=show) \
                .props("no-caps unelevated toggle-color=green-10 color=white text-color=grey-9").style("flex: none")
            if power:
                ui.label("Strength is points better or worse than an average team: the healthy starters' ratings, "
                         "adjusted by how the team has played. It sets the point spreads. Bitter's weekly power "
                         "rankings go by record and recent form, so the two can differ.").classes("legend")
            elif played == 0:
                ui.label("No games played yet.").classes("legend")
            else:
                ui.label("Ties are broken with the NFL's tiebreakers: head-to-head, division record, "
                         "common games, conference record, strength of victory, strength of schedule, "
                         "net points." + (" Seed = playoff seed (1-4 division winners, 5-7 wild cards)."
                                          if league.playoff_seeds else "")).classes("legend")
        if power:
            with ui.column().classes("w-full px-8 py-3 gap-1"):
                if odds.available(league):
                    ui.html(RV.rankings_html(league, rec), sanitize=False).classes("w-full")
                    ui.label(RV.favorites_text(league)).classes("legend")
                else:
                    ui.label("The power rankings run from Week 1 to the end of the playoffs.").classes("legend")
            return
        marks = race.marks(league) if played else {}
        key = RV.mark_key(marks)
        if key:
            ui.html(key, sanitize=False).classes("px-8 pt-2 legend")
        chances = odds.playoff_odds(league) if S.in_regular_season(league) else None
        why = race.division_reasons(league) if chances or league.playoff_seeds else None
        with ui.row().classes("w-full px-8 py-3 gap-6 no-wrap items-start"):
            for conf, divs in S.division_standings(league, rec).items():
                with ui.column().classes("gap-0").style("flex: 1 1 0; min-width: 0"):
                    ui.label(f"{conf} Conference").classes("depth-unit").style("margin-top:0")
                    ui.html("".join(division_table(league, name, ids, rec, marks, chances, why)
                                    for name, ids in divs.items()), sanitize=False).classes("w-full")
    tables()
    return tables.refresh
