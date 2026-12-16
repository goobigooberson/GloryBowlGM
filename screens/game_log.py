# game_log.py
# The player card's Game log: one row per game of a season (opponent, result,
# start, snaps and his numbers), the games he missed, the bye, season totals,
# and how he did at home and away, in wins and in losses. Any season of his:
# finished ones are read from the save's history file (engine/stat_book.py).

from html import escape

from nicegui import ui

from engine import playoffs as po
from engine import stat_book as SB
from engine import stats as ST
from . import popups
from .stats_page import CATEGORY_COLUMNS, SELECT, _fmt, _has, _val, history_path, season_name

# The columns each category takes in the log (shorter than its own table).
LOG_COLUMNS = {
    "Passing": ["pass_cmp", "att", "pass_yds", "pass_td", "pass_int", "sacked", "rating"],
    "Rushing": ["rush_att", "rush_yds", "ypc", "rush_td"],
    "Receiving": ["targets", "rec", "rec_yds", "rec_td", "rec_long"],
    "Blocking": ["sk_alw", "pen"],
    "Defense": ["tackles", "sacks", "tfl", "qb_hits", "def_int", "pd", "ff"],
    "Coverage": ["cov_tgt", "cov_cmp", "cov_yds", "cov_td"],
    "Kicking": ["fgm", "fga", "fg_long", "xpm", "xpa"],
    "Punting": ["punts", "punt_avg", "punt_net", "punt_in20"],
    "Returns": ["kr", "kr_yds", "pr", "pr_yds", "ret_td"],
}
# What a position is there to do: shown from his first one. Anything else (a quarterback's one
# catch, a tackle's one tackle after an interception) needs a few before it gets columns.
JOBS = {"QB": {"Passing", "Rushing"}, "RB": {"Rushing", "Receiving"}, "FB": {"Rushing", "Receiving"},
        "WR": {"Receiving"}, "TE": {"Receiving"}, "T": {"Blocking"}, "G": {"Blocking"}, "C": {"Blocking"},
        "K": {"Kicking"}, "P": {"Punting"}, "LS": set(),
        **{p: {"Defense", "Coverage"} for p in ("DE", "DT", "OLB", "ILB", "CB", "S")}}
OTHER_MIN = 3


_places = {}          # player id -> {"tab", "season"}: where you were on his card


def place(pid):
    return _places.setdefault(pid, {})


def _categories(totals, position):
    """[(category, its columns)] he did enough in."""
    out = []
    for cat, keys in LOG_COLUMNS.items():
        need, cols = CATEGORY_COLUMNS[cat]
        if not _has(totals, cat, position):
            continue
        if cat not in JOBS.get(position, ()) and (cat == "Blocking" or _val(totals, need) < OTHER_MIN):
            continue
        by_key = {k: (k, head, how) for k, head, how in cols}
        out.append((cat, [by_key[k] for k in keys]))
    return out


def _week(league, r, season):
    if r["phase"] == ST.REGULAR:
        return str(r["week"])
    return {1: "Wild Card", 2: "Divisional", 3: "Conf. champ.", 5: po.CHAMPIONSHIP}.get(r["week"], "")


def log_html(league, p, season):
    games = (SB.current_games(league) if season == league.season
             else SB.player_games(history_path(), season, p.id))
    rows = SB.game_log(league, p.id, season, games)
    if not rows:
        return ('<div class="legend">The week-by-week games of this season aren\'t in this save '
                '(his season totals are on the Career tab).</div>')
    totals = SB.add_log(rows)
    cats = _categories(totals, p.position)
    cols = [c for _cat, cs in cats for c in cs]
    counted = any(r.get("started") is not None for r in rows)      # starts, sacks allowed, coverage

    # A thin line starts each category's columns.
    line = " style='border-left:1px solid var(--line)'"
    edge = {cs[0][0] for _cat, cs in cats}

    def numbers(s, deep=True):
        def text(key, how):
            blank = not deep and (key == "sk_alw" or key.startswith("cov_"))
            return "-" if blank else _fmt(_val(s, key), how)
        return "".join(f"<td{line if key in edge else ''}>{text(key, how)}</td>" for key, _h, how in cols)

    head1 = "<th colspan='6'></th>" + "".join(
        f"<th colspan='{len(cs)}' style='text-align:center;border-left:1px solid var(--line)'>{escape(cat)}</th>"
        for cat, cs in cats)
    head2 = ("<th class='l'>Week</th><th class='l'>Opp</th><th class='l'>Result</th>"
             "<th title='Started: on the field for his unit&#39;s first play'>Start</th>"
             "<th title='Plays he was in for'>Snaps</th><th title='Share of his unit&#39;s plays'>%</th>"
             + "".join(f"<th{line if k in edge else ''}>{escape(h)}</th>" for k, h, _f in cols))
    wide = len(cols) + 3
    body = []

    def total_row(label, s, top=False):
        gs = str(int(s.get("gs", 0))) if counted else "-"
        snaps = s.get("off_snaps", 0) + s.get("def_snaps", 0)
        style = " style='font-weight:700;border-top:2px solid var(--line)'" if top else ""
        body.append(f"<tr{style}><td class='l' colspan='2'>{label}</td><td class='l'>{int(s['gp'])} "
                    f"game{'s' if s['gp'] != 1 else ''}</td><td>{gs}</td><td>{int(snaps):,}</td><td></td>"
                    f"{numbers(s, counted)}</tr>")
    for phase in (ST.REGULAR, ST.PLAYOFFS):
        part = [r for r in rows if r["phase"] == phase]
        if not part or (phase == ST.PLAYOFFS and not any(r.get("line") for r in part)):
            continue
        if phase == ST.PLAYOFFS:
            body.append(f"<tr><td class='l' colspan='{wide + 3}' style='font-weight:700;padding-top:10px'>"
                        "Playoffs</td></tr>")
        for r in part:
            week = escape(_week(league, r, season))
            if r.get("bye"):
                body.append(f"<tr><td class='l'>{week}</td><td class='l legend' colspan='{wide + 2}'>Bye</td></tr>")
                continue
            opp = league.team(r["opp"])
            where = "vs" if r["home"] or r["neutral"] else "at"
            color = {"W": "#1B5E20", "L": "#B71C1C", "T": "#555"}[r["result"]]
            score = (f"<span style='color:{color};font-weight:700'>{r['result']}</span> {r['pf']}-{r['pa']}"
                     + (" OT" if r["ot"] else ""))
            if season == league.season:
                score = popups.game_link(r["id"], score)
            first = (f"<td class='l'>{week}</td><td class='l' style='white-space:nowrap'>{where} "
                     f"{popups.team_link(opp, opp.abbrev)}</td><td class='l' style='white-space:nowrap'>{score}</td>")
            if r["line"] is None:
                body.append(f"<tr>{first}<td class='l legend' colspan='{wide}'>Did not play</td></tr>")
                continue
            start = "-" if r["started"] is None else "Yes" if r["started"] else ""
            share = f"{100 * r['share']:.0f}%" if r["snaps"] else ""
            body.append(f"<tr>{first}<td>{start}</td><td>{int(r['snaps'])}</td><td>{share}</td>"
                        f"{numbers(r['line'], r['started'] is not None)}</tr>")
        total_row("Season" if phase == ST.REGULAR else "Playoffs", SB.add_log(part), top=True)
        if phase == ST.REGULAR:
            for label, s in SB.splits(part):
                total_row(label, s)
    uncounted = any(r.get("line") and r["started"] is None for r in rows)
    note = " - = starts, sacks allowed and coverage weren't counted yet then." if uncounted else ""
    if any(cat == "Coverage" for cat, _c in cats):
        note += " Coverage: passes thrown at the man he was covering, and what came of them."
    return (f'<table class="box-table"><thead><tr>{head1}</tr><tr>{head2}</tr></thead><tbody>{"".join(body)}</tbody>'
            f'</table><div class="legend" style="margin-top:6px">%: his share of his unit\'s plays. Plays on special '
            f'teams aren\'t counted as snaps.{note}</div>')


def draw(league, p):
    """The Game log tab of the player card."""
    years = sorted({r["season"] for phase in (ST.REGULAR, ST.PLAYOFFS) for r in ST.career_lines(league, p.id, phase)},
                   reverse=True)
    if not years:
        ui.label("No regular-season or playoff games yet (preseason games don't count).").classes("legend mt-3")
        return
    view = place(p.id)
    if view.get("season") not in years or view.get("latest") != years[0]:
        view.update(season=years[0], latest=years[0])        # a new season has started: show it

    @ui.refreshable
    def table():
        ui.html(log_html(league, p, view["season"]), sanitize=False).classes("w-full")

    def pick(e):
        view["season"] = e.value
        table.refresh()
    ui.select({y: season_name(league, y) for y in years}, value=view["season"], label="Season", on_change=pick) \
        .props(SELECT).classes("w-40 mb-2")
    table()
