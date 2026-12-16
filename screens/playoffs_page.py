# playoffs_page.py
# The Playoffs tab. During the regular season: the playoff picture (the seeds
# if the season ended today, the teams in the hunt, the tiebreaker between
# teams on the same record, and playoff chances from week 8). Once the field
# is set: the bracket, each remaining team's chances, and the seeds. Click a
# played game for its summary. (What it shows comes from engine/race.py and
# engine/odds.py; race_view.py draws it.)

from html import escape

from nicegui import ui

from engine import awards as A
from engine import odds
from engine import playoffs as po
from engine import race
from engine import season as S
from . import race_view as RV
from .popups import team_link
from .state import state


def build_playoffs_tab(on_open_summary=None):
    """Builds the Playoffs tab. Returns a function that refreshes it. (Game summaries open
    through their /game/ID links, popups.py.)"""
    league = state.league
    RV.install()

    @ui.refreshable
    def body():
        with ui.column().classes("w-full px-8 py-4 gap-3"):
            if league.playoff_seeds:
                bracket()
            elif S.in_regular_season(league) and any(g["played"] for g in league.schedule):
                picture()
            else:
                ui.label("The playoff field is set after the last regular-season week").classes("condensed text-2xl")
                rules()

    def rules():
        ui.label("7 teams per conference: the 4 division winners (seeds 1-4, by record) and the 3 best "
                 "other teams (wild cards, seeds 5-7). Only the #1 seed gets a first-round bye. Ties "
                 "are broken with the NFL's tiebreakers. Rounds: Wild Card, Divisional, Conference "
                 f"championship, a week off, then the {po.championship_name(league)}.").classes("legend")

    def picture():
        rec = S.records(league)
        ui.label(f"The playoff picture, Week {league.week}").classes("condensed text-2xl")
        if odds.playoff_odds(league):
            ui.label("Chances come from playing the rest of the season out 2,000 times, going by how strong each team "
                     "looks now (League section: Standings, Power rankings). 0% and 100% mean it's settled.") \
                .classes("legend")
        else:
            ui.label(f"Playoff chances are added from Week {odds.ODDS_FROM_WEEK}.").classes("legend")
        key = RV.mark_key(race.marks(league))
        if key:
            ui.html(key, sanitize=False).classes("legend")
        with ui.row().classes("w-full gap-6 no-wrap items-start"):
            for conf in sorted({t.conference for t in league.teams}):
                with ui.column().classes("gap-0").style("flex: 1 1 0; min-width: 0"):
                    ui.label(f"{conf} Conference").classes("depth-unit").style("margin-top:0")
                    ui.html(RV.picture_html(league, conf, rec), sanitize=False).classes("w-full")
        rules()

    def bracket():
        champ = po.champion(league)
        if champ:
            ui.label(f"{po.championship_name(league)} champion: {league.team(champ).name}") \
                .classes("condensed text-3xl").style("color: var(--turf)")
        ui.html(RV.bracket_html(league), sanitize=False).classes("w-full")
        pb = A.records(league, "pro_bowl_games", league.season)
        if pb:
            sc = pb[0]["score"]
            ui.label("Pro Bowl (the week off): " + ", ".join(f"{c} {v}" for c, v in
                                                              sorted(sc.items(), key=lambda kv: -kv[1]))
                     + "  ·  rosters, replacements and MVPs in the Awards tab").classes("legend")
        chances = RV.title_odds_html(league)
        if chances:
            ui.html(chances, sanitize=False).classes("w-full")
        rec = S.records(league)
        pic = race.picture(league)
        with ui.row().classes("w-full gap-6 no-wrap items-start"):
            for conf in sorted(league.playoff_seeds):
                with ui.column().classes("gap-0").style("flex: 1 1 0; min-width: 0"):
                    rows = []
                    for i, tid in enumerate(league.playoff_seeds[conf], start=1):
                        t = league.team(tid)
                        mine = ' class="mine"' if tid == league.user_team_id else ""
                        out = any(g["played"] and po.loser(g) == tid for g in league.playoffs)
                        name = f"<s>{team_link(t)}</s>" if out else team_link(t)
                        rows.append(f'<tr{mine}><td>{i}</td><td class="l">{name}</td><td>{S.record_text(rec[tid])}</td>'
                                    f'<td class="l">{"Division winner" if i <= 4 else "Wild card"}</td></tr>')
                    ties = [w for _t, _h, w in pic[conf]["seeds"] if w]
                    ui.html(f'<table class="standings"><caption>{escape(conf)} Conference seeds</caption><thead><tr>'
                            '<th>Seed</th><th class="l">Team</th><th>Record</th><th class="l">How</th></tr></thead>'
                            f'<tbody>{"".join(rows)}</tbody></table>'
                            + (f'<div class="rc-ties">{"<br>".join(escape(w) for w in ties)}</div>' if ties else ""),
                            sanitize=False).classes("w-full")

    body()
    return body.refresh
