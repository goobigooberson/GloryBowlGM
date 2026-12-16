# stats_page.py
# The Stats tab:
#   Team summary: one team's record, results, team and opponent stats with
#     league ranks, and every player's stats (like FOF8's Team Summary).
#   League leaders: the top 5 in every major stat, each one opens to the top
#     25 (rate stats need the NFL's minimum amount of play; engine/stats.py).
#   Player stats: every player's season line by category, sortable, with team,
#     position, name, rookie and "qualified only" filters and a per-game view.
#   Team rankings: every team's numbers and league ranks (engine/stat_book.py).
# One picker chooses the season (any finished one, or the one in progress) and a
# switch the regular season or the playoffs (the NFL keeps them apart).
# Preseason games never count.

from html import escape

from nicegui import ui

from engine import saves
from engine import stat_book as SB
from engine import stats as ST
from engine.positions import POSITIONS
from .state import state
from . import popups, theme

TOGGLE = "no-caps unelevated toggle-color=green-10 color=white text-color=grey-9"
SELECT = "dense outlined options-dense"
LINEMEN = {"T", "G", "C"}

# Player stats tables: (what it needs at least one of, [(column key, heading, format)]).
# Keys are raw totals or derived numbers from engine/stats.derived.
CATEGORY_COLUMNS = {
    "Passing": ("pass_att", [("pass_cmp", "Cmp", "int"), ("att", "Att", "int"), ("cmp_pct", "Cmp%", "1f"),
                             ("pass_yds", "Yds", "int"), ("ypa", "Y/A", "1f"), ("pass_td", "TD", "int"),
                             ("pass_int", "Int", "int"), ("sacked", "Sck", "int"), ("rating", "Rating", "1f"),
                             ("pass_long", "Long", "int")]),
    "Rushing": ("rush_att", [("rush_att", "Att", "int"), ("rush_yds", "Yds", "int"), ("ypc", "Y/C", "1f"),
                             ("rush_td", "TD", "int"), ("rush_1d", "1st dn", "int"), ("rush_long", "Long", "int"),
                             ("fum", "Fum", "int"), ("fum_lost", "Lost", "int")]),
    "Receiving": ("targets", [("targets", "Tgt", "int"), ("rec", "Rec", "int"), ("rec_yds", "Yds", "int"),
                              ("ypr", "Y/R", "1f"), ("rec_td", "TD", "int"), ("rec_long", "Long", "int"),
                              ("rec_yac", "YAC", "int"), ("drops", "Drops", "int")]),
    "Blocking": ("blocked", [("gs", "GS", "int"), ("off_snaps", "Snaps", "int"), ("sk_alw", "Sacks allowed", "int"),
                             ("sk_snaps", "Snaps per sack", "int"), ("pen", "Penalties", "int"),
                             ("pen_yds", "Pen yds", "int")]),
    "Defense": ("tackles", [("tackles", "Tkl", "int"), ("tkl", "Solo", "int"), ("ast", "Ast", "int"),
                            ("sacks", "Sacks", "1f"), ("tfl", "TFL", "1f"), ("qb_hits", "QB hits", "int"),
                            ("def_int", "Int", "int"), ("int_yds", "Int yds", "int"), ("pd", "PD", "int"),
                            ("ff", "FF", "int"), ("fr", "FR", "int"), ("def_td", "TD", "int")]),
    "Coverage": ("cov_tgt", [("cov_tgt", "Targets", "int"), ("cov_cmp", "Catches", "int"), ("cov_pct", "Catch%", "1f"),
                             ("cov_yds", "Yds", "int"), ("cov_ypt", "Y/Tgt", "1f"), ("cov_td", "TD", "int"),
                             ("def_int", "Int", "int"), ("pd", "PD", "int"), ("cov_rating", "Rating", "1f")]),
    "Kicking": ("fga", [("fgm", "FGM", "int"), ("fga", "FGA", "int"), ("fg_pct", "FG%", "1f"),
                        ("fgm_50", "50+ made", "int"), ("fga_50", "50+ tried", "int"),
                        ("fg_long", "Long", "int"), ("xpm", "XPM", "int"), ("xpa", "XPA", "int"),
                        ("points", "Pts", "int")]),
    "Punting": ("punts", [("punts", "Punts", "int"), ("punt_yds", "Yds", "int"), ("punt_avg", "Avg", "1f"),
                          ("punt_net", "Net", "1f"), ("punt_in20", "In 20", "int"), ("punt_tb", "TB", "int"),
                          ("punt_long", "Long", "int")]),
    "Returns": ("returns", [("kr", "KR", "int"), ("kr_yds", "KR yds", "int"), ("kr_avg", "KR avg", "1f"),
                            ("pr", "PR", "int"), ("pr_yds", "PR yds", "int"), ("pr_avg", "PR avg", "1f"),
                            ("ret_td", "TD", "int")]),
    "Starts and snaps": ("snaps", [("gs", "GS", "int"), ("snaps", "Snaps", "int"), ("off_snaps", "Offense", "int"),
                                   ("def_snaps", "Defense", "int"), ("pen", "Penalties", "int"),
                                   ("pen_yds", "Pen yds", "int")]),
}
# The column each category is sorted by.
SORT_KEY = {"Passing": "pass_yds", "Rushing": "rush_yds", "Receiving": "rec_yds", "Blocking": "off_snaps",
            "Defense": "tackles", "Coverage": "cov_tgt", "Kicking": "fgm", "Punting": "punts", "Returns": "kr_yds",
            "Starts and snaps": "snaps"}
# What a column means where the heading can't say it.
COLUMN_HELP = {
    "gs": "Games started: on the field for his unit's first play", "sk_alw": "The man he was blocking got the sack",
    "sk_snaps": "Snaps played for each sack allowed (- = none allowed)",
    "cov_tgt": "Passes thrown at the man he was covering", "cov_cmp": "Catches by the man he was covering",
    "cov_yds": "Yards on those catches", "cov_td": "Touchdowns on those catches",
    "cov_rating": "Quarterbacks' passer rating when throwing at him", "rush_1d": "First downs made running",
    "tfl": "Tackles for loss", "pd": "Passes defensed", "ff": "Forced fumbles", "fr": "Fumbles recovered",
    "rec_yac": "Yards after the catch", "punt_net": "Yards per punt minus returns and 20 for each touchback",
    "punt_in20": "Punts that pinned the other team inside its 20", "punt_tb": "Touchbacks",
    "pen": "Penalties against him", "sacked": "Times sacked", "fum": "All fumbles", "fum_lost": "Fumbles lost",
}
# Counted since Dec 16, 2026 only: shown as "-" for seasons before that, never as a false 0.
DEEP_KEYS = {"gs", "sk_alw", "sk_snaps"}
# These divide by things counted all season: only right when the whole season was counted.
WHOLE_SEASON_KEYS = {"sk_snaps", "cov_rating"}
DEEP_CATEGORIES = {"Blocking", "Coverage", "Starts and snaps"}
DEEP_NOTE = {"no": "Starts, sacks allowed and coverage weren't counted yet that season (-).",
             "part": "Starts, sacks allowed and coverage were only counted for part of that season."}
# Rates and bests: the same in the per-game view.
NOT_PER_GAME = {"gs", "sk_snaps", "cmp_pct", "ypa", "rating", "ypc", "ypr", "cov_pct", "cov_ypt", "cov_rating",
                "fg_pct", "punt_avg", "punt_net", "kr_avg", "pr_avg"}
QUALIFY_TEXT = {
    "Passing": "14 attempts", "Rushing": "6.25 carries", "Receiving": "1.875 catches", "Defense": "25 snaps",
    "Coverage": "2.5 passes thrown at him", "Blocking": "25 snaps", "Kicking": "1 field goal try",
    "Punting": "2.5 punts", "Returns": "1 kick return or 1 punt return every two games",
    "Starts and snaps": "25 snaps"}


def _val(s, key):
    if key == "att":
        return ST.pass_att(s)
    if key == "returns":
        return s.get("kr", 0) + s.get("pr", 0)
    if key == "sk_snaps":
        return s.get("off_snaps", 0) / s["sk_alw"] if s.get("sk_alw") else None
    return ST.value(s, key)


def _fmt(v, how):
    return "-" if v is None else ST.fmt_value(v, how)


def _has(s, cat, position):
    """Does he have anything in this category?"""
    if cat == "Blocking":
        return s.get("sk_alw", 0) > 0 or (position in LINEMEN and s.get("off_snaps", 0) > 0)
    return _val(s, CATEGORY_COLUMNS[cat][0]) > 0


def _cell(s, key, how, deep):
    """One number as text; deep: stats.deep_stats for its season."""
    return "-" if _uncounted(key, deep) else _fmt(_val(s, key), how)


def _uncounted(key, deep):
    return (key in DEEP_KEYS and deep == "no") or (key in WHOLE_SEASON_KEYS and deep != "yes")


def history_path():
    """The open save's history file (finished seasons' box scores), or None."""
    return saves.history_path(state.save_path) if state.save_path else None


def season_name(league, season):
    return f"{season} (so far)" if season == league.season and not _finished(league) else str(season)


def _finished(league):
    from engine import season as S
    return S.season_over(league) or S.in_offseason(league)


def player_stat_lines(league, pid):
    """A player's season lines for the player report: [(phase title,
    category, [(heading, value text)])] for every category he has stats in
    (last season's until this one has games)."""
    out = []
    season = ST.shown_season(league)
    position = next((p.position for p in league.players if p.id == pid), None)
    for phase, title in ((ST.REGULAR, f"{season} regular season"), (ST.PLAYOFFS, f"{season} playoffs")):
        s = ST.season_player_totals(league, season, phase).get(pid)
        if not s:
            continue
        deep = ST.deep_stats(league, season, phase)
        for cat, (_need, cols) in CATEGORY_COLUMNS.items():
            # (Starts and snaps: on the player card; here only for men with nothing else.)
            if _has(s, cat, position) and not (cat == "Starts and snaps" and out):
                out.append((title, cat, [("G", str(int(s["gp"])))] +
                            [(head, _cell(s, key, how, deep)) for key, head, how in cols]))
    return out


def player_stats_html(league, pid):
    lines = player_stat_lines(league, pid)
    if not lines:
        return '<div class="legend">No regular-season or playoff stats yet (preseason games don\'t count).</div>'
    html = []
    for title, cat, cells in lines:
        head = "".join(f"<th>{escape(h)}</th>" for h, _v in cells)
        body = "".join(f"<td>{escape(v)}</td>" for _h, v in cells)
        html.append(f'<div class="box-title">{escape(cat)} · {escape(title)}</div>'
                    f'<table class="box-table"><thead><tr>{head}</tr></thead><tbody><tr>{body}</tr></tbody></table>')
    return "".join(html)


def _rank_text(rank):
    r, tied = rank
    return f"{r}{' (T)' if tied else ''}"


def _game_label(league, row):
    from engine import playoffs as po
    if row["kind"] == "playoffs":
        return {1: "Wild Card", 2: "Divisional", 3: "Conf. champ.", 5: po.championship_name(league)}.get(row["week"], "")
    return f"Week {row['week']}"


def team_summary_html(league, team_id, phase, season=None):
    """FOF8-style Team Summary: record and history, game log, team and
    opponent stats with league ranks, and every player's stats for this team.
    season: any season with stats (default: this one, or last season until this one has games)."""
    if season is None:
        season = ST.shown_season(league)
    past = SB.season_games(history_path(), season) if season != league.season else None
    s = ST.team_summary(league, team_id, phase, season, past)
    team = league.team(team_id)
    rec = s["record"]
    h = s["history"]
    # ---- Left: the season, history, game log
    rows = [("Season", season_name(league, season)),
            ("Record", f"{rec['w']}-{rec['l']}" + (f"-{rec['t']}" if rec["t"] else "")),
            ("Points for / against", f"{rec['pf']} / {rec['pa']}")]
    if s["seed"]:
        rows.append(("Playoff seed", f"#{s['seed']}"))
    if s["playoff_result"] and s["seed"]:
        rows.append(("Playoffs", s["playoff_result"]))
    if h["seasons"]:
        rows += [("Seasons before", str(h["seasons"])),
                 ("Record through then" if past is not None else "All-time record",
                  f"{h['w'] + rec['w']}-{h['l'] + rec['l']}"
                                     + (f"-{h['t'] + rec['t']}" if h["t"] + rec["t"] else "")),
                 ("Earlier playoff trips", str(h["playoffs"])),
                 ("Earlier Glory Bowl titles", str(h["titles"]))]
    facts = "".join(f'<tr><td class="l">{escape(k)}</td><td>{escape(v)}</td></tr>' for k, v in rows)
    log = []
    for g in s["log"]:
        opp = league.team(g["opp"]).abbrev
        where = "vs" if g["home"] or g["neutral"] else "at"
        if g["played"]:
            color = {"W": "#1B5E20", "L": "#B71C1C", "T": "#555"}[g["result"]]
            score = (f'<span style="color:{color};font-weight:700">{g["result"]}</span> '
                     f'{g["pf"]}-{g["pa"]}{" OT" if g["ot"] else ""}')
        else:
            score = '<span class="legend">-</span>'
        log.append(f'<tr><td class="l">{escape(_game_label(league, g))}</td><td class="l">{where} '
                   f'{popups.team_link(league.team(g["opp"]), opp)}</td>'
                   f'<td class="l">{score}</td></tr>')
    left = (f'<div class="box-title" style="margin-top:0">{escape(team.name)}</div>'
            f'<table class="box-table"><tbody>{facts}</tbody></table>'
            f'<div class="box-title">Games</div>'
            + (f'<table class="box-table"><thead><tr><th class="l">Week</th><th class="l">Opponent</th>'
               f'<th class="l">Result</th></tr></thead><tbody>{"".join(log)}</tbody></table>' if log else
               '<div class="legend">This save has no game results from that season.</div>' if past is not None
               else '<div class="legend">The schedule comes out after training camp opens.</div>'))

    # ---- Middle: team and opponent stats, league rank (1 = best)
    def side(title, lines):
        body = "".join(
            f'<tr><td class="l">{escape(label)}</td>'
            f'<td>{(f"{v:+.0f}" if how == "+int" else ST.fmt_value(v, how))}</td>'
            f'<td>{_rank_text(rank)}</td></tr>' for label, v, how, rank in lines)
        return (f'<div class="box-title">{escape(title)}</div><table class="box-table"><thead><tr>'
                f'<th class="l">Stat</th><th>Value</th><th>Rank</th></tr></thead><tbody>{body}</tbody></table>')
    if s["offense"]:
        middle = (side(f"{team.abbrev} offense", s["offense"]) + side("Opponents (what the defense allowed)", s["defense"])
                  + '<div class="legend" style="margin-top:6px">Rank among the league\'s teams (in the playoffs '
                    'view, among playoff teams), 1 = best (for the defense, 1 = allowed the least; sacks and '
                    'takeaways: the most). (T) = tied.</div>')
    elif past is not None and phase == ST.REGULAR:
        middle = '<div class="legend">Team stats weren\'t kept for this season.</div>'
    elif past is not None:
        middle = '<div class="legend">Not in the playoffs that season, or its team stats weren\'t kept.</div>'
    else:
        middle = '<div class="legend">No games played yet.</div>'

    # ---- Right: every player's stats for this team
    by_id = {p.id: p for p in league.players}
    right = []
    deep = ST.deep_stats(league, season, phase)
    for cat, (_need, cols) in CATEGORY_COLUMNS.items():
        lines = [(pid, st) for pid, st in s["players"].items()
                 if pid in by_id and _has(st, cat, by_id[pid].position)]
        if not lines or cat == "Starts and snaps":
            continue
        lines.sort(key=lambda x: -_val(x[1], SORT_KEY[cat]))
        head = "".join(f'<th title="{escape(COLUMN_HELP.get(k, ""))}">{escape(hd)}</th>' for k, hd, _h in cols)
        body = []
        for pid, st in lines:
            p = by_id[pid]
            cells = "".join(f"<td>{_cell(st, k, how, deep)}</td>" for k, _hd, how in cols)
            body.append(f'<tr><td class="l"><span class="pos-tag" style="{theme.position_style(p.position)}">'
                        f'{p.position}</span> <a href="/player/{pid}" class="plink">{escape(p.name)}</a></td>'
                        f'<td>{int(st["gp"])}</td>{cells}</tr>')
        right.append(f'<div class="box-title">{escape(cat)}</div><table class="box-table"><thead><tr>'
                     f'<th class="l">Player</th><th>G</th>{head}</tr></thead><tbody>{"".join(body)}</tbody></table>')
    if not right:
        right = ['<div class="legend">No player stats yet.</div>']
    return (f'<div style="display:grid;grid-template-columns:minmax(260px,300px) minmax(340px,400px) 1fr;'
            f'gap:18px;width:100%;align-items:start">'
            f'<div class="menu-panel" style="padding:10px 14px">{left}</div>'
            f'<div class="menu-panel" style="padding:10px 14px">{middle}</div>'
            f'<div class="menu-panel" style="padding:10px 14px;overflow-x:auto">{"".join(right)}'
            f'<div class="legend" style="margin-top:6px">Click a player for his card.</div></div></div>')


POSITION_GROUPS = {"all": ("All positions", set(POSITIONS)), "ol": ("Offensive line (T, G, C)", {"T", "G", "C"}),
                   "dl": ("Defensive line (DE, DT)", {"DE", "DT"}), "lb": ("Linebackers (OLB, ILB)", {"OLB", "ILB"}),
                   "db": ("Defensive backs (CB, S)", {"CB", "S"}),
                   **{p: (f"{p} - {name}", {p}) for p, (name, _skills) in POSITIONS.items()}}


def build_stats_tab():
    """Builds the Stats tab. Returns a function that refreshes it (nothing is drawn until the first
    refresh: main_page draws it when you open the page)."""
    league = state.league
    view = {"mode": "Team summary", "phase": ST.REGULAR, "category": "Passing", "team": "all",
            "summary_team": league.user_team_id or league.teams[0].id, "season": None, "position": "all",
            "name": "", "qualified": False, "per_game": False, "rookies": False, "ranking": "Overview"}
    team_opts = {"all": "All teams", **{t.id: t.name for t in sorted(league.teams, key=lambda t: t.name)}}
    one_team_opts = {t.id: t.name + (" (your team)" if t.id == league.user_team_id else "")
                     for t in sorted(league.teams, key=lambda t: t.name)}
    ready = {"yes": False}
    table = {"fill": None}          # Player stats: refills the table when a filter changes

    def season():
        """The season picked; until you pick one, this one (last season until this one has games)."""
        return view["season"] if view["season"] is not None else ST.shown_season(league)

    def has_playoffs():
        return any(ST.season_team_games(league, season(), ST.PLAYOFFS).values())

    @ui.refreshable
    def controls():
        if not ready["yes"]:
            return
        years = sorted({*ST.seasons(league), league.season}, reverse=True)
        with ui.element("div").classes("page-toolbar"):
            with ui.element("div").classes("toolbar-group"):
                ui.toggle(["Team summary", "League leaders", "Player stats", "Team rankings"], value=view["mode"],
                          on_change=lambda e: set_view(mode=e.value)).props(TOGGLE)
                ui.select({y: season_name(league, y) for y in years}, value=season(), label="Season",
                          on_change=lambda e: set_view(season=e.value)).props(SELECT).classes("w-40")
                ui.toggle({ST.REGULAR: "Regular season", ST.PLAYOFFS: "Playoffs"}, value=view["phase"],
                          on_change=lambda e: set_view(phase=e.value)) \
                    .props(TOGGLE + ("" if has_playoffs() else " disable"))
            with ui.element("div").classes("toolbar-group"):
                if view["mode"] == "Team summary":
                    ui.select(one_team_opts, value=view["summary_team"], label="Team",
                              on_change=lambda e: set_view(summary_team=e.value)).props(SELECT).classes("w-64")
                elif view["mode"] == "Player stats":
                    ui.select(list(CATEGORY_COLUMNS), value=view["category"], label="Category",
                              on_change=lambda e: set_view(category=e.value)).props(SELECT).classes("w-44")
                    ui.select(team_opts, value=view["team"], label="Team",
                              on_change=lambda e: set_filter(team=e.value)).props(SELECT).classes("w-56")
                    ui.select({k: name for k, (name, _set) in POSITION_GROUPS.items()}, value=view["position"],
                              label="Position", on_change=lambda e: set_filter(position=e.value)) \
                        .props(SELECT).classes("w-52")
                    ui.input("Player name", value=view["name"], on_change=lambda e: set_filter(name=e.value or "")) \
                        .props("dense outlined clearable debounce=250").classes("w-44")
                    ui.checkbox("Qualified only", value=view["qualified"],
                                on_change=lambda e: set_filter(qualified=e.value)) \
                        .props("dense").tooltip("Only players with enough play to rank (the line under the table "
                                                "says how much)")
                    ui.checkbox("Per game", value=view["per_game"],
                                on_change=lambda e: set_filter(per_game=e.value)).props("dense")
                    ui.checkbox("Rookies only", value=view["rookies"],
                                on_change=lambda e: set_filter(rookies=e.value)).props("dense")
                elif view["mode"] == "Team rankings":
                    ui.toggle(list(SB.RANKINGS), value=view["ranking"],
                              on_change=lambda e: set_view(ranking=e.value)).props(TOGGLE)
                else:
                    ui.label("Rate stats (rating, yards per carry...) need the NFL's minimum: 14 pass attempts, "
                             "6.25 carries or 1.875 catches per team game.").classes("legend")

    @ui.refreshable
    def body():
        if not ready["yes"]:
            return
        table["fill"] = None
        if view["mode"] == "Team summary":
            # Shown even before any games: the schedule and franchise history.
            ui.html(team_summary_html(league, view["summary_team"], view["phase"], season()), sanitize=False) \
                .classes("w-full")
            return
        if not any(ST.season_team_games(league, season(), view["phase"]).values()):
            ui.label("No games played yet." if view["phase"] == ST.REGULAR else "No playoff games yet.") \
                .classes("condensed text-2xl")
            ui.label("Stats count regular-season and playoff games only; preseason games don't count. "
                     "Pick another season above to look back.").classes("legend")
            return
        if view["mode"] == "League leaders":
            leaders_view()
        elif view["mode"] == "Player stats":
            players_view()
        else:
            teams_view()

    # ---- League leaders --------------------------------------------------
    def leader_rows(stat, n):
        key, _label, how, per_game, min_of, higher = stat
        rows = ST.leaders(league, key, view["phase"], n=n, per_game_min=per_game, min_of=min_of,
                          totals=ST.season_full_totals(league, season(), view["phase"]),
                          games=ST.season_team_games(league, season(), view["phase"]), higher=higher)
        lines = []
        for i, (p, tid, v) in enumerate(rows, start=1):
            team = league.team(tid)
            cls = ' style="background:#FFF6CF;font-weight:600"' if tid == league.user_team_id else ""
            lines.append(f'<tr{cls}><td>{i}</td><td class="l"><span class="pos-tag" '
                         f'style="{theme.position_style(p.position)}">{p.position}</span> '
                         f'{popups.player_link(p)}</td><td class="l">{popups.team_link(team, team.abbrev)}</td>'
                         f'<td><b>{ST.fmt_value(v, how)}</b></td></tr>')
        return "".join(lines) or '<tr><td colspan="4" class="l legend">Nobody qualifies yet</td></tr>'

    def show_more(stat):
        key, label, _how, per_game, min_of, _hi = stat
        what = {"att": "pass attempts", "rush_att": "carries", "rec": "catches", "fga": "field goal tries",
                "punts": "punts", "kr": "kick returns", "pr": "punt returns", "cov_tgt": "passes thrown at him"}
        when = f"{season_name(league, season())} {'regular season' if view['phase'] == ST.REGULAR else 'playoffs'}"

        def draw():
            note = f" At least {per_game:g} {what[min_of]} per team game." if per_game else ""
            ui.html(f'<div class="px-5 py-4"><div class="legend" style="margin-bottom:6px">{escape(when)}. Top 25.'
                    f'{escape(note)}</div><table class="box-table"><tbody>{leader_rows(stat, 25)}</tbody></table></div>',
                    sanitize=False).classes("w-full")
        popups.open_window(label, 560, draw)

    def leaders_view():
        deep = ST.deep_stats(league, season(), view["phase"])
        with ui.element("div").style("display:grid; grid-template-columns: repeat(auto-fill, minmax(330px, 1fr)); "
                                     "gap: 14px; width:100%"):
            for stats in ST.LEADER_CATEGORIES.values():
                for stat in stats:
                    if stat[0].startswith("cov_") and (deep == "no" or _uncounted(stat[0], deep)):
                        continue
                    with ui.element("div").classes("menu-panel").style("padding:10px 14px"):
                        with ui.row().classes("w-full items-center justify-between no-wrap gap-2"):
                            ui.label(stat[1]).classes("box-title").style("margin-top:0")
                            ui.button("Top 25", on_click=lambda _e, st=stat: show_more(st)) \
                                .props("flat dense no-caps size=sm color=green-10")
                        ui.html(f'<table class="box-table"><tbody>{leader_rows(stat, 5)}</tbody></table>',
                                sanitize=False).classes("w-full")

    # ---- Player stats ----------------------------------------------------
    def player_rows():
        """The table's rows with every filter applied."""
        cat = view["category"]
        _need, cols = CATEGORY_COLUMNS[cat]
        yr = season()
        totals = ST.season_full_totals(league, yr, view["phase"])
        games = ST.season_team_games(league, yr, view["phase"])
        deep = ST.deep_stats(league, yr, view["phase"])
        positions = POSITION_GROUPS[view["position"]][1]
        name = view["name"].strip().lower()
        by_id = {p.id: p for p in league.players}
        abbrev = {t.id: t.abbrev for t in league.teams}
        rows = []
        for pid, s in totals.items():
            p = by_id.get(pid)
            if (p is None or p.position not in positions or not _has(s, cat, p.position)
                    or (view["team"] != "all" and s["team"] != view["team"])
                    or (name and name not in p.name.lower())
                    or (view["rookies"] and p.draft_year != yr)
                    or (view["qualified"] and not ST.qualified(s, cat, games.get(s["team"], 0)))):
                continue
            row = {"id": pid, "name": p.name, "pos": p.position, "pos_style": theme.position_style(p.position),
                   "team": abbrev[s["team"]], "gp": int(s["gp"]), "mine": s["team"] == league.user_team_id}
            for key, _head, how in cols:
                v = None if _uncounted(key, deep) else _val(s, key)
                if v is None:
                    row[key] = None
                elif view["per_game"] and key not in NOT_PER_GAME and not key.endswith("_long"):
                    row[key] = round(v / s["gp"], 2)
                else:
                    row[key] = int(round(v)) if how == "int" else round(v, 1)
            rows.append(row)
        return rows

    def player_columns():
        columns = [{"name": "name", "label": "Player", "field": "name", "sortable": True, "align": "left"},
                   {"name": "team", "label": "Team", "field": "team", "sortable": True, "align": "left"},
                   {"name": "gp", "label": "G", "field": "gp", "sortable": True, "sortOrder": "da"}]
        for key, head, how in CATEGORY_COLUMNS[view["category"]][1]:
            per = view["per_game"] and key not in NOT_PER_GAME and not key.endswith("_long")
            places = 1 if per or how != "int" else 0
            columns.append({"name": key, "label": head + ("/G" if per else ""), "field": key, "sortable": True,
                            "sortOrder": "da",        # the first click puts the most on top
                            ":format": "v => v == null ? '-' : v.toLocaleString('en-US', "
                                       f"{{minimumFractionDigits: {places}, maximumFractionDigits: {places}}})"})
        return columns

    def players_view():
        cat = view["category"]
        deep = ST.deep_stats(league, season(), view["phase"])
        if cat == "Coverage" and deep == "no":
            ui.label("Coverage wasn't counted yet that season.").classes("condensed text-2xl")
            ui.label("Passes thrown at each defender are counted in every game played since the December 16, 2026 "
                     "version of the game.").classes("legend")
            return
        grid = ui.table(rows=[], columns=player_columns(), row_key="id",
                        pagination={"rowsPerPage": 0, "sortBy": SORT_KEY[cat], "descending": True}) \
            .props("flat dense virtual-scroll hide-bottom").classes("roster-table w-full") \
            .style("height: calc(100vh - 340px)")
        grid.add_slot("body-cell-name", r"""
            <q-td :props="props" :style="props.row.mine ? 'background:#FFF6CF;font-weight:600' : ''">
              <span class="pos-tag" :style="props.row.pos_style">{{ props.row.pos }}</span>
              <a class="plink pname" :href="'/player/' + props.row.id">{{ props.row.name }}</a>
            </q-td>""")
        grid.on("rowClick", lambda e: popups.show_player(e.args[1]["id"]))
        count = ui.label().classes("legend")
        helps = [f"{head}: {COLUMN_HELP[key][0].lower()}{COLUMN_HELP[key][1:]}"
                 for key, head, _how in CATEGORY_COLUMNS[cat][1] if key in COLUMN_HELP]
        notes = [". ".join(helps) + "." if helps else "",
                 DEEP_NOTE.get(deep, "") if cat in DEEP_CATEGORIES else ""]
        if any(notes):
            ui.label(" ".join(n for n in notes if n)).classes("legend")

        def fill():
            grid.columns = player_columns()
            grid.rows = player_rows()
            grid.update()
            count.text = (
                f"{len(grid.rows)} player{'s' if len(grid.rows) != 1 else ''}. "
                + (f"Qualified: at least {QUALIFY_TEXT[cat]} per team game. " if view["qualified"] else "")
                + "Click a column heading to sort, a player for his card. Your team's players are highlighted.")
        table["fill"] = fill
        fill()

    # ---- Team rankings ---------------------------------------------------
    def teams_view():
        ranks = SB.team_rankings(league, season(), view["phase"])
        if ranks is None:
            ui.label("Team stats weren't kept for this season.").classes("condensed text-2xl")
            ui.label("The game keeps them for every season finished since its December 15, 2026 version.").classes("legend")
            return
        cols = SB.RANKINGS[view["ranking"]]
        n = len(ranks)
        few = 5 if n >= 20 else 0          # shade the league's best and worst five

        def text(v, how):
            if v is None:
                return "-"
            if how == "clock":
                return f"{int(v) // 60}:{int(v) % 60:02d}"
            return f"{v:+.1f}" if how == "+1f" else f"{v:+.0f}" if how == "+int" else ST.fmt_value(v, how)
        rows = []
        for t in league.teams:
            r = ranks.get(t.id)
            if r is None:
                continue
            row = {"id": t.id, "team": t.name, "g": r["g"], "mine": t.id == league.user_team_id}
            for key, _head, how, _hi, _tip in cols:
                v, rank, tied = r[key]
                row[key] = None if v is None else round(v, 4)
                row[key + "_t"] = text(v, how)
                row[key + "_r"] = "" if rank is None else f"{'T' if tied else ''}{rank}"
                row[key + "_c"] = ("" if rank is None or not few else "background:#E3F1DF" if rank <= few
                                   else "background:#F9E4E1" if rank > n - few else "")
            rows.append(row)
        columns = [{"name": "team", "label": "Team", "field": "team", "sortable": True, "align": "left"},
                   {"name": "g", "label": "G", "field": "g", "sortable": True}]
        columns += [{"name": key, "label": head, "field": key, "sortable": True, "align": "right",
                     "sortOrder": "ad" if hi is False else "da"}      # the first click puts the best on top
                    for key, head, _how, hi, _tip in cols]
        grid = ui.table(rows=rows, columns=columns, row_key="id",
                        pagination={"rowsPerPage": 0, "sortBy": cols[0][0], "descending": cols[0][3] is not False}) \
            .props("flat dense hide-bottom").classes("roster-table w-full")
        grid.add_slot("body-cell", r"""
            <q-td :props="props" :style="props.row[props.col.name + '_c'] || ''">
              {{ props.row[props.col.name + '_t'] ?? props.value }}
              <span v-if="props.row[props.col.name + '_r']" style="display:inline-block;min-width:26px;
                    font-size:12px;color:#6B756B">{{ props.row[props.col.name + '_r'] }}</span></q-td>""")
        grid.add_slot("body-cell-team", r"""
            <q-td :props="props" :style="props.row.mine ? 'background:#FFF6CF;font-weight:600' : ''">
              <a class="tlink pname" :href="'/team/' + props.row.id">{{ props.row.team }}</a></q-td>""")
        grid.on("rowClick", lambda e: popups.open_team(e.args[1]["id"]))
        ui.label("The small number is the rank, 1 = best, T = tied"
                 + (f"; green = the league's best {few}, red = its worst {few}" if few else "")
                 + ". Opp = what the defense allowed. Click a heading to sort, a team for its window.").classes("legend")
        ui.label(" ".join(f"{head}: {tip[0].lower()}{tip[1:]}." for _k, head, _f, _h, tip in cols)).classes("legend")

    # ---- Changes ---------------------------------------------------------
    def set_view(**kw):
        view.update(kw)
        if view["phase"] == ST.PLAYOFFS and not has_playoffs():
            view["phase"] = ST.REGULAR
        controls.refresh()
        body.refresh()

    def set_filter(**kw):
        """A Player stats filter: only the table's rows change (the name box keeps the cursor)."""
        view.update(kw)
        if table["fill"]:
            table["fill"]()

    def refresh():
        ready["yes"] = True
        if view["season"] is not None and view["season"] not in {*ST.seasons(league), league.season}:
            view["season"] = None
        if view["phase"] == ST.PLAYOFFS and not has_playoffs():
            view["phase"] = ST.REGULAR
        controls.refresh()
        body.refresh()

    with ui.column().classes("w-full px-8 py-4 gap-3"):
        controls()
        body()
    return refresh
