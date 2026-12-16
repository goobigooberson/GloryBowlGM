# postgame.py
# A finished game, all of it: the final score by quarter, the stars, the plays that
# decided it, the key team numbers, injuries, what it did to the standings and the
# week's other scores, with the play-by-play (your games), both box scores, the scoring
# and the drives a tab away.
#
# Drawn in two places from the same code: on Watch a game when your game is over (it
# stays until the next week), and in the Game summary pop-up (popups.open_game), so a
# simmed game has the same ending as one you watched. Games of past seasons open here
# too, out of the save's history file (open_past_games: Schedule, Team season).
#
# What counts as a star or a deciding play is worked out in engine/postgame.py.

import re
from html import escape

from nicegui import ui

from engine import playoffs as po
from engine import postgame as PG
from engine import saves
from engine import season as S
from engine import schedule as sched
from engine.database import read_history
from engine.sim import text as T
from . import game_page as G
from . import theme
from .popups import player_link, team_link
from .schedule_page import StoredGame, cal_name, result_text
from .state import state

CSS = """
<style>
  .pg { width: 100%; max-width: 1180px; }
  .pg-top { display: grid; grid-template-columns: minmax(0, 1fr) auto minmax(0, 1fr); background: #18222B; color: white;
            border-radius: 4px; overflow: hidden; }
  .pg-side { display: grid; grid-template-columns: 1fr auto; align-items: center; gap: 2px 14px; padding: 12px 18px;
             border-left: 7px solid var(--pg-c); }
  .pg-side.home { border-left: none; border-right: 7px solid var(--pg-c); grid-template-columns: auto 1fr; }
  .pg-side.home .pg-id { text-align: right; }
  .pg-ab { font-family: 'Barlow Condensed', sans-serif; font-weight: 700; font-size: 34px; line-height: 1; }
  .pg-nm { font-size: 13.5px; opacity: .85; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .pg-rec { font-size: 12.5px; opacity: .65; }
  .pg-pts { font-family: 'Barlow Condensed', sans-serif; font-weight: 700; font-size: 60px; line-height: 1; opacity: .6; }
  .pg-side.won .pg-pts { opacity: 1; color: #F5C518; }
  .pg-mid { padding: 10px 16px; background: rgba(255,255,255,.07); text-align: center; align-self: stretch; }
  .pg-final { font-family: 'Barlow Condensed', sans-serif; font-weight: 700; font-size: 18px; letter-spacing: .06em; }
  .pg-line { border-collapse: collapse; margin: 4px auto 0; font-size: 14px; font-variant-numeric: tabular-nums; }
  .pg-line th { font-weight: 500; opacity: .65; padding: 0 8px; }
  .pg-line td { padding: 1px 8px; text-align: center; }
  .pg-line td:first-child { text-align: left; font-weight: 600; }
  .pg-line td:last-child { font-weight: 700; }
  .pg-flow { font-size: 15.5px; margin: 10px 2px 2px; }
  .pg-h { font-family: 'Barlow Condensed', sans-serif; font-weight: 600; font-size: 19px; color: var(--turf);
          margin: 16px 0 6px; border-bottom: 1px solid var(--line); padding-bottom: 3px; }
  .pg-stars { display: grid; grid-template-columns: repeat(auto-fit, minmax(230px, 1fr)); gap: 10px; }
  .pg-star { background: var(--paper); border: 1px solid var(--line); border-top: 3px solid var(--pg-c);
             border-radius: 3px; padding: 8px 12px; }
  .pg-star .n { font-size: 12.5px; color: var(--ink-soft); }
  .pg-star .who { font-family: 'Barlow Condensed', sans-serif; font-weight: 700; font-size: 22px; line-height: 1.15; }
  .pg-star .ln { font-size: 14px; }
  .pg-cols { display: grid; grid-template-columns: minmax(0, 3fr) minmax(0, 2fr); gap: 0 22px; align-items: start; }
  .pg-play { display: grid; grid-template-columns: 62px minmax(0, 1fr); gap: 10px; padding: 7px 10px; font-size: 14px;
             background: var(--paper); border: 1px solid var(--line); border-left: 4px solid var(--pg-c);
             margin-bottom: 6px; border-radius: 3px; }
  .pg-play .t { color: var(--ink-soft); font-size: 13px; }
  .pg-play .k { font-weight: 700; }
  .pg-play .s { font-size: 13px; color: var(--ink-soft); margin-top: 2px; }
  .pg-play .s b { color: var(--ink); }
  .pg-tab { width: 100%; border-collapse: collapse; font-size: 14px; font-variant-numeric: tabular-nums; }
  .pg-tab th { font-family: 'Barlow Condensed', sans-serif; font-weight: 600; font-size: 14px; color: var(--ink-soft);
               padding: 2px 6px; border-bottom: 1px solid var(--line); text-align: right; }
  .pg-tab td { padding: 3px 6px; border-bottom: 1px solid #EEF1EC; text-align: right; }
  .pg-tab th:first-child, .pg-tab td:first-child { text-align: left; }
  .pg-tab td.edge { font-weight: 700; color: #23703A; }
  .pg-tab tr.in td { font-weight: 700; background: #FFFCEC; }
  .pg-note { font-size: 14px; margin: 3px 0; }
  .pg-week { display: grid; grid-template-columns: repeat(auto-fill, minmax(150px, 1fr)); gap: 8px; }
  .pg-week a, .pg-week span.wait { display: block; background: var(--paper); border: 1px solid var(--line);
             border-radius: 3px; padding: 4px 10px; font-size: 13.5px; color: inherit; text-decoration: none;
             font-variant-numeric: tabular-nums; }
  .pg-week a:hover { border-color: var(--turf); }
  .pg-week .r { display: flex; justify-content: space-between; }
  .pg-week .r.w { font-weight: 700; }
  .pg-week .f { font-size: 11.5px; color: var(--ink-soft); }
  .pg .pbp-yourcall { display: inline-block; font-size: 11.5px; font-weight: 700; letter-spacing: .05em;
                      background: var(--flag); color: var(--ink); border-radius: 2px; padding: 0 5px;
                      margin-right: 6px; text-transform: uppercase; }
  .pg-past { display: grid; grid-template-columns: 190px 1fr 110px; gap: 10px; padding: 5px 8px; font-size: 14px;
             border-bottom: 1px solid #EEF1EC; cursor: pointer; width: 100%; }
  .pg-past:hover { background: #F4F8F2; }
  .pg-past > div { display: contents; }
  .pg-past .w { color: #23703A; font-weight: 700; }
  .pg-past .l { color: #A3321F; }
  .pg .pbp-scroll { height: auto; max-height: none; }
  @media (max-width: 760px) { .pg-cols { grid-template-columns: 1fr; } }
</style>
"""


def add_css():
    ui.add_head_html(CSS)


def _color(team):
    return theme.team_colors(team.abbrev)[0]


def _ord(n):
    return {1: "1st", 2: "2nd", 3: "3rd"}.get(n, f"{n}th")


# ---------------------------------------------------------------------------
# The pieces
# ---------------------------------------------------------------------------

def _when_where(league, g, game):
    """'Week 7 · Sun, Oct 18 · at Buffalo · Clear, 54°F ... · crowd 67,411'."""
    pre, post = S.is_preseason_game(g), S.is_playoff_game(g)
    name, when = cal_name(league, S.game_calendar(league, g))
    site = S.site_text(league, g) if g.get("neutral") else ""
    weather = game.weather_text.replace(site + ". ", "") if site else game.weather_text
    bits = [name + (" (preseason)" if pre and g.get("kind") != "hof" else ""), when,
            site or f"at {league.team(g['home']).name}", weather]
    crowd = ((getattr(league, "finances", None) or {}).get("games") or {}).get(league.season, {}).get(g["id"])
    if crowd and crowd.get("att") and not post:
        bits.append(f"crowd {crowd['att']:,}")
    return "  ·  ".join(b for b in bits if b)


def header_html(league, g, game, effect):
    """The final, with the score by quarter in the middle."""
    home, away = game.teams
    qp = game.box.quarter_points
    n = max(4, len(qp[0]))

    def rec(tid):
        return f'<div class="pg-rec">{S.record_text(effect["teams"][tid]["after"])}</div>' if effect else ""

    def side(view, idx, cls):
        mine, theirs = game.state.score[idx], game.state.score[1 - idx]
        ident = (f'<div class="pg-id"><div class="pg-ab">{escape(view.abbrev)}</div>'
                 f'<div class="pg-nm">{team_link(view)}</div>{rec(view.id)}</div>')
        pts = f'<div class="pg-pts num">{mine}</div>'
        inner = pts + ident if cls == "home" else ident + pts
        return (f'<div class="pg-side {cls}{" won" if mine > theirs else ""}" style="--pg-c:{_color(view)}">'
                f'{inner}</div>')

    def row(view, idx):
        cells = "".join(f"<td>{qp[idx][i] if i < len(qp[idx]) else 0}</td>" for i in range(n))
        return f"<tr><td>{escape(view.abbrev)}</td>{cells}<td>{game.state.score[idx]}</td></tr>"
    heads = "".join(f"<th>{i + 1 if i < 4 else 'OT'}</th>" for i in range(n))
    return (f'<div class="pg-top">{side(away, 1, "away")}'
            f'<div class="pg-mid"><div class="pg-final">FINAL{" (OT)" if g["overtime"] else ""}</div>'
            f'<table class="pg-line"><tr><th></th>{heads}<th>Total</th></tr>{row(away, 1)}{row(home, 0)}</table></div>'
            f'{side(home, 0, "home")}</div>')


def stars_html(league, g, box):
    by_id = {p.id: p for p in league.players}
    cards = []
    for i, s in enumerate(PG.stars(league, g, box)):
        p, t = by_id[s["pid"]], league.team(s["team"])
        cards.append(f'<div class="pg-star" style="--pg-c:{_color(t)}"><div class="n">{_ord(i + 1)} star</div>'
                     f'<div class="who">{player_link(p)}</div>'
                     f'<div class="n">{escape(p.position)}, {escape(t.name)}</div>'
                     f'<div class="ln">{escape(PG.star_line(s["line"]))}</div></div>')
    if not cards:
        return ""
    return f'<div class="pg-h">Stars of the game</div><div class="pg-stars">{"".join(cards)}</div>'


def _linker(game):
    """Turns the short names in a play's text (J.Smith) into links to the players' cards.
    A name two players in the game share stays plain."""
    ids = {}
    for team in game.teams:
        for pid, p in team.by_id.items():
            ids.setdefault(T.short_name(p), set()).add(pid)
    ids = {name: next(iter(s)) for name, s in ids.items() if len(s) == 1}
    if not ids:
        return escape
    rx = re.compile(r"(?<![\w.])(" + "|".join(re.escape(escape(n)) for n in sorted(ids, key=len, reverse=True))
                    + r")(?![\w'-])")
    by_html = {escape(n): pid for n, pid in ids.items()}
    return lambda text: rx.sub(lambda m: f'<a class="plink" href="/player/{by_html[m[1]]}">{m[1]}</a>', escape(text))


def plays_html(league, g, box, game, link):
    """The plays that decided it, each with what it did to a team's chance to win."""
    home, away = game.teams
    plays = PG.key_plays(g, box)
    tip = ("How likely a team was to win at that moment, from the score, the clock, the down and where the ball is "
           "(fitted to real NFL games). It doesn't count how good the teams are.")
    out = [f'<div class="pg-h" title="{escape(tip)}">The plays that decided it</div>']
    if not plays:
        out.append('<div class="legend">No single play swung this one.</div>')
    for p in plays:
        helped = home if p["after"] > p["before"] else away
        b, a = (p["before"], p["after"]) if helped is home else (1 - p["before"], 1 - p["after"])
        q = f"Q{p['qtr']}" if p["qtr"] <= 4 else "OT"
        where = ""
        if p["down"]:
            off = game.teams[p["poss"]]
            where = (f'<span class="t">{T.down_text(p["down"], p["togo"], p["yl"])} at '
                     f'{escape(T.spot(p["yl"], off.abbrev, game.teams[1 - p["poss"]].abbrev))}</span> ')
        mine = f'<span class="pbp-yourcall">Your call: {escape(p["call"])}</span>' if p["call"] else ""
        score = (f' · {escape(away.abbrev)} {p["score"][1]}, {escape(home.abbrev)} {p["score"][0]}'
                 if p["scoring"] else "")
        out.append(f'<div class="pg-play" style="--pg-c:{_color(helped)}"><div class="t num">{q}<br>'
                   f'{T.clock_text(p["clock"])}</div><div><span class="k">{escape(p["label"])}</span> {where}'
                   f'<div>{mine}{link(p["text"])}</div>'
                   f'<div class="s" title="{escape(tip)}">{escape(helped.abbrev)}&#39;s chance to win: '
                   f'{_pct(b)} to <b>{_pct(a)}</b>{score}</div></div></div>')
    return "".join(out)


def _pct(x):
    """A chance in whole percent; never 0% or 100% while the game is still going."""
    if x in (0.0, 1.0):
        return f"{x * 100:.0f}%"
    return f"{min(99, max(1, round(x * 100)))}%"


def numbers_html(game):
    """Key team numbers side by side, the better one in green."""
    home, away = game.teams
    a, h = game.box.team[1], game.box.team[0]

    def top(s):
        s = int(round(s))
        return f"{s // 60}:{s % 60:02d}"

    def share(t, c, n):
        return t[c] / t[n] if t[n] else None
    rows = [("Total yards", a["total_yds"], h["total_yds"], "{:.0f}", 1),
            ("Yards per play", share(a, "total_yds", "plays"), share(h, "total_yds", "plays"), "{:.1f}", 1),
            ("Passing yards", a["pass_yds"] - a["sacked_yds"], h["pass_yds"] - h["sacked_yds"], "{:.0f}", 1),
            ("Rushing yards", a["rush_yds"], h["rush_yds"], "{:.0f}", 1),
            ("Turnovers", a["int_thrown"] + a["fum_lost"], h["int_thrown"] + h["fum_lost"], "{:.0f}", -1),
            ("Times sacked", a["sacked"], h["sacked"], "{:.0f}", -1),
            ("Penalty yards", a["penalty_yds"], h["penalty_yds"], "{:.0f}", -1)]
    out = []

    def add(label, ta, th, va, vh, better):
        ea = eh = ""
        if va is not None and vh is not None and round(va, 3) != round(vh, 3) and better:
            ea, eh = (' class="edge"', "") if (va > vh) == (better > 0) else ("", ' class="edge"')
        out.append(f"<tr><td>{label}</td><td{ea}>{ta}</td><td{eh}>{th}</td></tr>")
    for label, va, vh, fmt, better in rows:
        add(label, fmt.format(va) if va is not None else "-", fmt.format(vh) if vh is not None else "-", va, vh, better)
    for label, c, n in (("Third downs", "third_conv", "third_att"), ("Red zone touchdowns", "rz_td", "rz_trips")):
        add(label, f"{a[c]:.0f} of {a[n]:.0f}", f"{h[c]:.0f} of {h[n]:.0f}", share(a, c, n), share(h, c, n), 1)
    add("Time with the ball", top(a["top"]), top(h["top"]), a["top"], h["top"], 1)
    return (f'<div class="pg-h">Team numbers</div><table class="pg-tab"><tr><th></th><th>{escape(away.abbrev)}</th>'
            f'<th>{escape(home.abbrev)}</th></tr>{"".join(out)}</table>')


def injuries_html(league, g):
    by_id = {p.id: p for p in league.players}
    rows = [r for r in PG.injuries(league, g) if r["pid"] in by_id]
    out = ['<div class="pg-h">Injuries</div>']
    if not rows:
        return out[0] + '<div class="legend">Nobody was hurt.</div>'
    for r in rows:
        if r["weeks"] > 0:
            p = by_id[r["pid"]]
            how = f" ({escape(r['how'])})" if r["how"] else ""
            out.append(f'<div class="pg-note">{escape(league.team(r["team"]).abbrev)} {escape(p.position)} '
                       f'{player_link(p)}: {escape(r["what"])}{how}, <b>{PG.weeks_text(r)}</b></div>')
    minor = [r for r in rows if r["weeks"] <= 0]
    if minor:
        names = ", ".join(f'{escape(league.team(r["team"]).abbrev)} {player_link(by_id[r["pid"]])}' for r in minor)
        out.append(f'<div class="legend">Shaken up, no games missed: {names}</div>')
    return "".join(out)


def standings_html(league, g, effect, past=False):
    """What the result did: places and records before and after, or what it means in the playoffs."""
    out = ['<div class="pg-h">What it did to the standings</div>']
    if S.is_preseason_game(g):
        return out[0] + '<div class="legend">Nothing: preseason games don&#39;t count.</div>'
    if S.is_playoff_game(g):
        w, lo = league.team(po.winner(g)), league.team(po.loser(g))
        if g["week"] == 5:
            txt = f"{w.name} are {po.championship_name(league)} champions."
        else:
            nxt = {1: "the Divisional round", 2: f"the {w.conference} Conference championship",
                   3: po.championship_name(league)}[g["week"]]
            txt = f"{w.name} move on to {nxt}. {lo.name}&#39; season is over." if lo.name.endswith("s") else \
                f"{w.name} move on to {nxt}. The season is over for {lo.name}."
        return '<div class="pg-h">What it means</div>' + f'<div class="pg-note">{txt}</div>'
    for tid, e in effect["teams"].items():
        t = league.team(tid)
        before, after = e["place_before"], e["place_after"]
        if not (e["before"]["w"] + e["before"]["l"] + e["before"]["t"]):
            move = f"{_ord(after)} in the {t.division}"
        elif after < before:
            move = f"up from {_ord(before)} to <b>{_ord(after)}</b> in the {t.division}"
        elif after > before:
            move = f"down from {_ord(before)} to <b>{_ord(after)}</b> in the {t.division}"
        else:
            move = f"still {_ord(after)} in the {t.division}"
        seed = ""
        if effect["week"] >= PG.SEED_TALK_FROM:
            s0, s1 = e["seed_before"], e["seed_after"]
            seed = (f" The #{s1} seed if the season ended now" + (" (was out of the playoffs)." if s0 is None else
                                                                    f" (was #{s0})." if s0 != s1 else ".")
                    if s1 else " Out of the playoffs if the season ended now"
                    + (f" (was the #{s0} seed)." if s0 else "."))
        out.append(f'<div class="pg-note"><b>{escape(t.abbrev)}</b> {S.record_text(e["after"])}, {move}.{seed}</div>')
    # The division table(s): yours if you played, both teams' otherwise.
    both = {g["home"], g["away"]}
    user = league.user_team_id if league.user_team_id in both else None
    for (conf, div), rows in effect["tables"].items():
        if user is not None and user not in [tid for tid, _r in rows]:
            continue
        body = "".join(f'<tr{" class=in" if tid in both else ""}><td>{team_link(league.team(tid))}</td>'
                       f'<td>{S.record_text(r)}</td><td>{r["pf"]}</td><td>{r["pa"]}</td><td>{r["streak"]}</td></tr>'
                       for tid, r in rows)
        out.append(f'<table class="pg-tab"><tr><th>{escape(conf)} {escape(div)}</th><th>W-L</th><th>Points for</th>'
                   f'<th>Against</th><th>Streak</th></tr>{body}</table>')
    if not effect["done"]:
        out.append('<div class="legend">This week&#39;s other games haven&#39;t all been played yet.</div>')
    if user is not None and not past:
        n = PG.next_game(league, g, user)
        if n is not None and not n["played"]:
            opp = league.team(n["away"] if n["home"] == user else n["home"])
            out.append(f'<div class="pg-note">Next: {escape(S.game_label(league, n))} '
                       f'{"vs" if n["home"] == user else "at"} {team_link(opp)}</div>')
    return "".join(out)


def week_html(league, g, linked=True):
    """The week's other scores; each opens its own summary."""
    games = PG.same_week(league, g)
    if not games:
        return ""
    played = [x for x in games if x["played"]]
    if not played:
        return ('<div class="pg-h">Around the league</div><div class="legend">The other games haven&#39;t been played '
                'yet. Sim week plays them, and their scores show up here and on the Schedule page.</div>')

    def card(x):
        def r(tid, mine, theirs):
            return (f'<span class="r{" w" if mine > theirs else ""}"><span>{escape(league.team(tid).abbrev)}</span>'
                    f'<span>{mine}</span></span>')
        inner = (r(x["away"], x["away_score"], x["home_score"]) + r(x["home"], x["home_score"], x["away_score"])
                 + f'<span class="f">Final{" (OT)" if x["overtime"] else ""}</span>')
        return f'<a href="/game/{x["id"]}">{inner}</a>' if linked else f'<span class="wait">{inner}</span>'
    waiting = len(games) - len(played)
    note = (f'<div class="legend">{waiting} more {"game" if waiting == 1 else "games"} still to play.</div>'
            if waiting else "")
    return (f'<div class="pg-h">Around the league</div><div class="pg-week">{"".join(card(x) for x in played)}</div>'
            f'{note}')


def play_by_play_html(game, log, link):
    """The whole game, play by play, as it looked while you watched."""
    out, drive = [], None
    for ev in log:
        if ev.kind in ("play", "penalty", "punt", "fg") and ev.drive != drive:
            drive = ev.drive
            out.append(G.drive_header_html(game, ev))
        out.append(G.event_html(game, ev, link=link, call=ev.call))
    return f'<div class="pbp-scroll">{"".join(out)}</div>'


# ---------------------------------------------------------------------------
# The whole view
# ---------------------------------------------------------------------------

def draw(league, g, past=False):
    """Everything about one played game. league: the League, or a postgame.PastSeason."""
    box = league.boxes.get(g["id"])
    if box is None:
        ui.label("This game's box score isn't in the save.").classes("legend")
        return
    game = StoredGame(league, g)
    home, away = game.teams
    effect = PG.standings(league, g)
    link = _linker(game)
    log = PG.unpack_log(box.get("log"))
    with ui.element("div").classes("pg"):
        ui.html(header_html(league, g, game, effect), sanitize=False)
        ui.label(_when_where(league, g, game)).classes("legend").style("margin-top:6px")
        with ui.tabs().props("no-caps dense align=left active-color=green-10 indicator-color=green-10") as tabs:
            t_post = ui.tab("Postgame")
            t_log = ui.tab("Play-by-play") if log else None
            t_team = ui.tab("Team stats")
            t_away = ui.tab(f"{away.abbrev} box")
            t_home = ui.tab(f"{home.abbrev} box")
            t_score = ui.tab("Scoring")
            t_drives = ui.tab("Drives")
        with ui.tab_panels(tabs, value=t_post, animated=False).classes("w-full").style("background:transparent"):
            with ui.tab_panel(t_post).classes("p-0"):
                ui.html(f'<div class="pg-flow">{escape(PG.flow_text(g, box, lambda tid: league.team(tid).name))}</div>'
                        + stars_html(league, g, box)
                        + f'<div class="pg-cols"><div>{plays_html(league, g, box, game, link)}</div>'
                          f'<div>{numbers_html(game)}</div></div>'
                        + f'<div class="pg-cols"><div>{standings_html(league, g, effect, past)}</div>'
                          f'<div>{injuries_html(league, g)}</div></div>'
                        + week_html(league, g, linked=not past), sanitize=False)
            if log:
                with ui.tab_panel(t_log).classes("p-0 pt-2"):
                    ui.html(play_by_play_html(game, log, link), sanitize=False)
            with ui.tab_panel(t_team).classes("p-0"):
                ui.html(G.line_score_html(game) + G.team_stats_html(game), sanitize=False)
            with ui.tab_panel(t_away).classes("p-0"):
                ui.html(G.box_score_html(game, 1), sanitize=False)
            with ui.tab_panel(t_home).classes("p-0"):
                ui.html(G.box_score_html(game, 0), sanitize=False)
            with ui.tab_panel(t_score).classes("p-0"):
                ui.html(G.scoring_html(game), sanitize=False)
            with ui.tab_panel(t_drives).classes("p-0"):
                ui.html(G.drives_html(game), sanitize=False)


# ---------------------------------------------------------------------------
# Games of past seasons (the save's history file)
# ---------------------------------------------------------------------------

def past_season(season):
    """A finished season's games, or None if the history file doesn't have it."""
    path = saves.history_path(state.save_path) if state.save_path else None
    rows = read_history(path, season) if path else []
    return PG.PastSeason(state.league, season, rows) if rows else None


def open_past_game(view, g):
    from . import popups
    h, a = view.team(g["home"]), view.team(g["away"])

    def body():
        with ui.element("div").classes("report px-6 py-5 m-4"):
            draw(view, g, past=True)
    popups.open_window(f"{view.season} season: {a.name} at {h.name}" if not g.get("neutral")
                       else f"{view.season} season: {a.name} vs {h.name}", 980, body)


def open_past_games(tid):
    """A team's games in any past season: pick the season, click a game for its summary."""
    from . import popups
    league = state.league
    seasons = sorted({r["season"] for r in league.team_history if r["team"] == tid}, reverse=True)
    team = league.team(tid)

    def body():
        with ui.column().classes("px-6 py-4 w-full gap-2"):
            if not seasons:
                ui.label("No finished seasons yet. After the Glory Bowl, every game of the season is kept here.") \
                    .classes("legend")
                return
            ui.select({s: f"{s} season" for s in seasons}, value=seasons[0], label="Season",
                      on_change=lambda e: games.refresh(e.value)).props("dense outlined options-dense").classes("w-48")
            ui.label("Click a game for its summary. Your own games have their play-by-play too, from the first "
                     "season it was kept.").classes("legend")

            @ui.refreshable
            def games(season):
                view = past_season(season)
                if view is None:
                    ui.label("This season's games aren't in the save's history file.").classes("legend")
                    return
                for g in S.all_games(view):
                    if tid not in (g["home"], g["away"]):
                        continue
                    at_home = g["home"] == tid
                    opp = view.team(g["away"] if at_home else g["home"])
                    k, res = result_text(g, tid)
                    with ui.element("div").classes("pg-past").on("click", lambda _e, g=g: open_past_game(view, g)):
                        ui.html(f'<span>{escape(S.game_label(view, g))}</span>'
                                f'<span>{"vs" if at_home or g.get("neutral") else "at"} {escape(opp.name)}</span>'
                                f'<span class="{k.lower()}">{escape(res)}</span>', sanitize=False)
            games(seasons[0])
    popups.open_window(f"{team.name}: past seasons' games", 640, body)
