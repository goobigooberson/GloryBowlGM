# medical_page.py
# The Medical page (Team section, Dec 16): everyone on the team who is hurt,
# with his status, expected return, the reserve-list rules that apply and the
# chance it comes back; players just back from an injury; this season's injury
# totals against the league; and the head trainer and strength coach. Other
# teams: view only.
#
# Rules and numbers live in engine/medical.py; this file only draws them. The
# two staff members are shown by reputation, never their true ratings.

from html import escape

from nicegui import ui

from engine import formatting as fmt
from engine import medical as M
from engine import season
from . import popups, theme
from .state import state, FREE_AGENTS, injury_tag

CSS = """
<style>
  .med-grid { display: grid; grid-template-columns: minmax(0, 1fr) 400px; gap: 20px; align-items: start; }
  @media (max-width: 1250px) { .med-grid { grid-template-columns: minmax(0, 1fr); } }
  .med-table td.num, .med-table th.num { text-align: right; font-variant-numeric: tabular-nums; }
  .med-table { margin-top: 8px; }
  .med-table td.wrap { min-width: 150px; line-height: 1.3; }
  .med-risk { font-weight: 600; cursor: help; }
  .med-risk.high { color: #B4471F; }
  .med-risk.moderate { color: #8A6A00; }
  .med-risk.low { color: #2E7D44; }
  .med-person { padding: 10px 0; border-bottom: 1px solid var(--line); }
  .med-person:last-child { border-bottom: none; }
</style>
"""


def _viewing(league):
    return league.user_team_id if state.team_id == FREE_AGENTS else state.team_id


def _risk(row):
    w = row["risk"]
    if w == "-":
        return "-"
    return f'<span class="med-risk {w.lower()}" title="{escape(row["risk_tip"])}">{w}</span>'


def _rank(r):
    """'12th', 'Tied 3rd' (1st = fewest), or '-' when every team is the same."""
    if r["ties"] + 1 == r["teams"]:
        return "-"
    n = r["rank"]
    suffix = "th" if 10 <= n % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return ("Tied " if r["ties"] else "") + f"{n}{suffix}"


def build_medical_tab(go=None):
    """Builds the Medical page. Returns a function that refreshes it."""
    league = state.league
    ui.add_head_html(CSS)

    def who(pid):
        p = league.player(pid)
        tag = "" if season.in_offseason(league) else injury_tag(pid)       # (game-day tags mean nothing then)
        return f'<td>{escape(p.position)}</td><td>{popups.player_link(p)}{tag}</td>'

    with ui.element("div").classes("w-full px-8 pt-3"):
        @ui.refreshable
        def banner():
            tid = _viewing(league)
            if tid is None:
                ui.label("Pick your team first.").classes("legend")
                return
            hurt = M.hurt_players(league, tid)
            tot = {r["key"]: r for r in M.season_totals(league, tid)}["missed"]
            good = tot["team"] <= tot["league"]
            pills = (f'<span class="stat-pill"><b>{len(hurt)}</b> Hurt or on a reserve list</span>'
                     f'<span class="stat-pill {"is-good" if good else "is-warn"}" title="{escape(tot["tip"])}">'
                     f'<b>{tot["team"]}</b> Games missed this season (league average {tot["league"]:.0f})</span>')
            with ui.element("div").classes("page-toolbar"):
                with ui.element("div").classes("toolbar-group"):
                    ui.html(f'<span class="staff-banner"><span class="big">{escape(league.team(tid).name)} medical '
                            f'report</span></span>', sanitize=False)
                    ui.html(f'<div class="stat-pill-row">{pills}</div>', sanitize=False)
            if tid != league.user_team_id:
                ui.label("Another team's injuries: view only.").classes("legend")
        banner()

    with ui.element("div").classes("w-full px-8 py-3"):
        with ui.element("div").classes("med-grid"):
            with ui.column().classes("gap-4").style("min-width:0"):
                @ui.refreshable
                def hurt_view():
                    tid = _viewing(league)
                    if tid is None:
                        return
                    rows = M.hurt_players(league, tid)
                    mine = tid == league.user_team_id
                    with ui.element("div").classes("report px-5 py-4 w-full"):
                        ui.label("Injured players").classes("panel-heading").style("margin-top:0")
                        if not rows:
                            ui.label("Nobody is hurt.").classes("legend")
                            return
                        if season.in_offseason(league) or season.season_over(league):
                            ui.label("As they stood when the season ended. Everyone heals through the offseason; "
                                     "you'll know who is still out when training camp opens.").classes("legend")
                        body = "".join(
                            f'<tr>{who(r["pid"])}<td class="wrap">{escape(r["injury"])}</td>'
                            f'<td class="wrap">{escape(r["status"])}</td><td class="wrap">{escape(r["back"])}</td>'
                            f'<td class="wrap">{escape(r["reserve"])}</td><td>{_risk(r)}</td>'
                            f'<td class="num">{r["missed"]}</td></tr>' for r in rows)
                        ui.html('<div style="overflow-x:auto"><table class="ledger-table med-table"><thead><tr>'
                                '<th>Pos</th><th>Player</th><th>Injury</th><th>Status</th>'
                                '<th title="Your trainers&#39; timetable. It can slip: injuries get aggravated and '
                                'flare up">Expected return</th>'
                                '<th title="Injured reserve and PUP rules as they apply to him now">Reserve list</th>'
                                '<th title="The chance this injury comes back, from how often it does in the real NFL. '
                                'Point at a word for the number">Re-injury risk</th>'
                                '<th class="num" title="Regular season and playoff games missed for this team this '
                                'season">Games missed</th></tr></thead>'
                                f'<tbody>{body}</tbody></table></div>', sanitize=False)
                        if mine and go and season.user_moves_open(league) and not season.in_offseason(league):
                            ui.button("Make a roster move", icon="groups", on_click=lambda: go("Roster")) \
                                .props("no-caps outline dense color=green-10").classes("mt-3") \
                                .tooltip("The Roster page: click a player there to place him on injured reserve or "
                                         "activate him")
                hurt_view()

                @ui.refreshable
                def back_view():
                    tid = _viewing(league)
                    if tid is None:
                        return
                    rows = M.back_players(league, tid)
                    with ui.element("div").classes("report px-5 py-4 w-full"):
                        ui.label("Just back").classes("panel-heading").style("margin-top:0")
                        ui.label(f"Cleared to play, and in their first {M.I.COMEBACK_GAMES} games back, when an injury "
                                 f"is most likely to flare up again.").classes("legend")
                        if not rows:
                            ui.label("Nobody right now.").classes("legend")
                            return
                        body = "".join(
                            f'<tr>{who(r["pid"])}<td class="wrap">{escape(r["injury"])}</td>'
                            f'<td class="wrap">{escape(r["status"])}</td>'
                            f'<td class="num">{r["games_back"]}</td><td class="num">{r["games_left"]}</td>'
                            f'<td>{_risk(r)}</td><td class="num">{r["missed"]}</td></tr>' for r in rows)
                        ui.html('<div style="overflow-x:auto"><table class="ledger-table med-table"><thead><tr>'
                                '<th>Pos</th><th>Player</th><th>Back from</th><th>Status</th>'
                                '<th class="num" title="Games played since he came back">Games since</th>'
                                '<th class="num" title="Games left in which it can flare up">Games to watch</th>'
                                '<th title="The chance it flares up in the games left to watch, from how often it does '
                                'in the real NFL">Re-injury risk</th><th class="num" title="Regular season and playoff '
                                'games missed for this team this season">Games missed</th></tr></thead>'
                                f'<tbody>{body}</tbody></table></div>', sanitize=False)
                back_view()

            with ui.element("div").classes("report inspector px-6 py-5"):
                @ui.refreshable
                def side():
                    tid = _viewing(league)
                    if tid is None:
                        return
                    ui.label(f"Injuries in {M.injury_season(league)}").classes("panel-heading").style("margin-top:0")
                    body = "".join(
                        f'<tr><td class="wrap" title="{escape(r["tip"])}">{escape(r["label"])}</td>'
                        f'<td class="num"><b>{r["team"]}</b></td><td class="num">{r["league"]:.1f}</td>'
                        f'<td class="wrap" style="min-width:0">{_rank(r)}</td></tr>'
                        for r in M.season_totals(league, tid))
                    ui.html('<table class="ledger-table med-table"><thead><tr><th></th><th class="num">Team</th>'
                            '<th class="num">League average</th><th title="Among the 32 teams: 1st has the fewest">Rank</th></tr></thead>'
                            f'<tbody>{body}</tbody></table>', sanitize=False)
                    ui.label("Mostly luck in any one season.").classes("legend")
                    ui.label("Medical staff").classes("panel-heading")
                    for r in M.staff_people(league, tid):
                        rep = ""
                        if r["reputation"] is not None:
                            word = fmt.skill_word(r["reputation"])
                            rep = (f'<div>{escape(r["rating_name"])}: <span style="color:{theme.RATING_COLORS[word]};'
                                   f'font-weight:600">{word} ({r["reputation"]})</span></div>')
                        ui.html(f'<div class="med-person"><div class="legend">{escape(r["title"])}</div>'
                                f'<div class="condensed text-xl">{escape(r["name"])}</div>{rep}'
                                f'<div>{escape(r["known"])}.</div></div>'.replace("..", "."), sanitize=False)
                    ui.label("Ratings are reputations: what the league believes, which can be off. A good trainer "
                             "gets players back a little sooner with fewer setbacks; a good strength coach means "
                             "fewer pulled muscles.").classes("legend")
                side()

    def refresh():
        banner.refresh()
        hurt_view.refresh()
        back_view.refresh()
        side.refresh()

    return refresh
