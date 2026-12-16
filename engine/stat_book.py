# stat_book.py
# Deeper looks at the season stats in stats.py (Dec 16, 2026):
#   team_rankings: every team's numbers and league ranks on both sides of the
#     ball (offense, defense, third down and red zone, turnovers, penalties).
#   game_log: a player's season, one line per game, with his snaps, his starts
#     and the games he missed.
#   splits: the same games added up home / away and in wins / losses.
#   season_games, player_games: a finished season's games, from the save's
#     history file (database.write_history).
# Rules only: screens/stats_page.py and screens/player_card_page.py draw them.

import json
import sqlite3
from pathlib import Path

from . import stats as ST

# ---------------------------------------------------------------------------
# Team rankings
# ---------------------------------------------------------------------------

# {view: [(key, heading, how to show it, higher is better, what it is)]}
RANKINGS = {
    "Overview": [
        ("pf", "Pts/G", "1f", True, "Points scored per game"),
        ("pa", "Opp pts/G", "1f", False, "Points allowed per game"),
        ("diff", "Margin/G", "+1f", True, "Points scored minus points allowed, per game"),
        ("yds", "Yds/G", "1f", True, "Total yards gained per game (sack yards taken off)"),
        ("yds_a", "Opp yds/G", "1f", False, "Total yards allowed per game"),
        ("ypp", "Yds/play", "2f", True, "Yards gained per play"),
        ("ypp_a", "Opp yds/play", "2f", False, "Yards allowed per play"),
        ("third", "3rd down %", "1f", True, "Third downs converted"),
        ("rz", "Red zone TD %", "1f", True, "Trips inside the 20 that ended in a touchdown"),
        ("margin", "Turnover margin", "+int", True, "Takeaways minus giveaways"),
    ],
    "Offense": [
        ("pf", "Pts/G", "1f", True, "Points scored per game (all scores)"),
        ("yds", "Yds/G", "1f", True, "Total yards per game (sack yards taken off)"),
        ("ypp", "Yds/play", "2f", True, "Yards per play"),
        ("fd", "1st downs/G", "1f", True, "First downs per game, penalties included"),
        ("pass", "Pass yds/G", "1f", True, "Net passing yards per game (sack yards taken off)"),
        ("ypa", "Yds/att", "2f", True, "Passing yards per attempt"),
        ("cmp", "Cmp %", "1f", True, "Completion percentage"),
        ("ptd", "Pass TD", "int", True, "Touchdown passes"),
        ("sk", "Sacked", "int", False, "Times its quarterbacks were sacked"),
        ("rush", "Rush yds/G", "1f", True, "Rushing yards per game"),
        ("ypc", "Yds/carry", "2f", True, "Yards per carry"),
        ("rtd", "Rush TD", "int", True, "Rushing touchdowns"),
    ],
    "Defense": [
        ("pa", "Opp pts/G", "1f", False, "Points allowed per game (all scores)"),
        ("yds_a", "Opp yds/G", "1f", False, "Total yards allowed per game"),
        ("ypp_a", "Opp yds/play", "2f", False, "Yards allowed per play"),
        ("fd_a", "Opp 1st downs/G", "1f", False, "First downs allowed per game"),
        ("pass_a", "Opp pass yds/G", "1f", False, "Net passing yards allowed per game"),
        ("ypa_a", "Opp yds/att", "2f", False, "Passing yards allowed per attempt"),
        ("cmp_a", "Opp cmp %", "1f", False, "Completion percentage allowed"),
        ("ptd_a", "Opp pass TD", "int", False, "Touchdown passes allowed"),
        ("sk_a", "Sacks", "int", True, "Sacks by the defense"),
        ("rush_a", "Opp rush yds/G", "1f", False, "Rushing yards allowed per game"),
        ("ypc_a", "Opp yds/carry", "2f", False, "Yards allowed per carry"),
        ("rtd_a", "Opp rush TD", "int", False, "Rushing touchdowns allowed"),
    ],
    "Downs and red zone": [
        ("third", "3rd down %", "1f", True, "Third downs converted"),
        ("third_a", "Opp 3rd down %", "1f", False, "Third downs the defense allowed to be converted"),
        ("fourth_n", "4th down tries", "int", None, "Fourth downs it went for"),
        ("fourth", "4th down %", "1f", True, "Fourth downs converted"),
        ("fourth_a", "Opp 4th down %", "1f", False, "Fourth downs the defense allowed to be converted"),
        ("rz_n", "Red zone trips/G", "1f", True, "Drives that reached the opponent's 20, per game"),
        ("rz", "Red zone TD %", "1f", True, "Red zone trips that ended in a touchdown"),
        ("rz_n_a", "Opp red zone trips/G", "1f", False, "Opponents' drives that reached the 20, per game"),
        ("rz_a", "Opp red zone TD %", "1f", False, "Opponents' red zone trips that ended in a touchdown"),
    ],
    "Turnovers and penalties": [
        ("margin", "Turnover margin", "+int", True, "Takeaways minus giveaways"),
        ("give", "Giveaways", "int", False, "Interceptions thrown and fumbles lost"),
        ("int", "Int thrown", "int", False, "Interceptions thrown"),
        ("fum", "Fumbles lost", "int", False, "Fumbles lost to the other team"),
        ("take", "Takeaways", "int", True, "Interceptions made and fumbles recovered by the defense"),
        ("int_a", "Int made", "int", True, "Interceptions made"),
        ("fum_a", "Fumbles taken", "int", True, "Opponents' fumbles recovered"),
        ("pen", "Penalties/G", "1f", False, "Penalties against it per game"),
        ("pen_yds", "Penalty yds/G", "1f", False, "Yards lost to its penalties per game"),
        ("pen_a", "Opp penalties/G", "1f", None, "Penalties against its opponents per game"),
        ("top", "Possession", "clock", True, "Time of possession per game"),
    ],
}


def _pct(made, tries):
    return 100 * made / tries if tries else 0.0


def _side(o, g, tail=""):
    """One side's numbers: a team's own offense, or (tail "_a") what its defense allowed."""
    get = lambda k: o.get(k, 0)
    att = get("pass_att") - get("spikes")
    net = get("pass_yds") - get("sacked_yds")
    fourth, rz = get("fourth_att"), get("rz_trips")
    return {k + tail: v for k, v in {
        "yds": (get("rush_yds") + net) / g, "ypp": (get("rush_yds") + net) / get("plays") if get("plays") else 0.0,
        "fd": (get("fd_rush") + get("fd_pass") + get("fd_pen")) / g,
        "pass": net / g, "ypa": get("pass_yds") / att if att else 0.0, "cmp": _pct(get("pass_cmp"), att),
        "ptd": get("pass_td"), "sk": get("sacked"), "rush": get("rush_yds") / g,
        "ypc": get("rush_yds") / get("rush_att") if get("rush_att") else 0.0, "rtd": get("rush_td"),
        "third": _pct(get("third_conv"), get("third_att")), "fourth_n": fourth,
        "fourth": _pct(get("fourth_conv"), fourth) if fourth else None,
        "rz_n": rz / g, "rz": _pct(get("rz_td"), rz) if rz else None,
        "int": get("int_thrown"), "fum": get("fum_lost"), "pen": get("penalties") / g,
        "pen_yds": get("penalty_yds") / g, "top": get("top") / g,
    }.items()}


def team_rankings(league, season, phase=ST.REGULAR):
    """{team id: {"g": games, key: (value, rank, tied?)}} for every team that played; rank 1 = best
    (None where no side of it is better), value None where it never came up (no fourth down tries).
    None if the season's team stats weren't kept."""
    totals = ST.season_team_totals(league, season, phase)
    if totals is None:
        return None
    values = {}
    for tid, r in totals.items():
        g = r["g"]
        if not g:
            continue
        v = {**_side(r["off"], g), **_side(r["def"], g, "_a"), "pf": r["pf"] / g, "pa": r["pa"] / g,
             "diff": (r["pf"] - r["pa"]) / g}
        v["give"], v["take"] = v["int"] + v["fum"], v["int_a"] + v["fum_a"]
        v["margin"] = v["take"] - v["give"]
        values[tid] = v
    out = {tid: {"g": totals[tid]["g"]} for tid in values}
    for key, higher in {k: hi for cols in RANKINGS.values() for k, _h, _f, hi, _t in cols}.items():
        ranks = ST._ranks({t: v[key] for t, v in values.items() if v[key] is not None}, higher) \
            if higher is not None else {}
        for tid, v in values.items():
            rank, tied = ranks.get(tid, (None, False))
            out[tid][key] = (v[key], rank, tied)
    return out


# ---------------------------------------------------------------------------
# Finished seasons' games (the save's history file)
# ---------------------------------------------------------------------------

_GAME = "season, phase, game_id, week, home, away, kind, home_score, away_score, overtime, neutral"


def _read(path, columns, where, args):
    if not path or not Path(path).exists():
        return []
    db = sqlite3.connect(path)
    try:
        return db.execute(f"SELECT {columns} FROM games WHERE {where} ORDER BY game_id", args).fetchall()
    except sqlite3.Error:
        return []
    finally:
        db.close()


def _game(r):
    return r[1], {"id": r[2], "week": r[3], "home": r[4], "away": r[5], "kind": r[6], "home_score": r[7],
                  "away_score": r[8], "overtime": bool(r[9]), "neutral": bool(r[10]), "played": True}


def season_games(path, season):
    """[(phase, game)]: a finished season's regular-season and playoff games, without box scores."""
    return [_game(r) for r in _read(path, _GAME, "season = ? AND phase != 'preseason'", (season,))]


def player_games(path, season, pid):
    """[(phase, game, box or None)] for a finished season: the box scores he's in (only those are
    read, so it's quick however long the history is)."""
    rows = _read(path, _GAME + ", CASE WHEN box LIKE ? THEN box END", "season = ? AND phase != 'preseason'",
                 (f'%"{int(pid)}":{{%', season))
    out = []
    for r in rows:
        box = json.loads(r[11]) if r[11] else None
        out.append((*_game(r), box if box and str(pid) in box["players"] else None))
    return out


# ---------------------------------------------------------------------------
# Game log
# ---------------------------------------------------------------------------

_JOINED = {"Signed", "Signed to practice squad", "Acquired in trade"}
_LEFT = {"Released", "Waived", "Released from practice squad", "Traded"}


def current_games(league):
    """player_games' shape for the season in progress."""
    return [(phase, g, league.boxes[g["id"]]) for phase in (ST.REGULAR, ST.PLAYOFFS) for g in ST._games(league, phase)]


def game_log(league, pid, season, games):
    """A player's season, oldest game first: [{"phase", "week", "id", "team", "opp", "home", "neutral", "pf",
    "pa", "result", "ot", "line" (his box score line, None = he didn't play), "started" (None = starts
    weren't counted yet), "side" ("off"/"def"/None), "snaps", "share" (of his unit's plays)}].
    games: current_games(league) or player_games(...). A week off is {"phase", "week", "bye": True}."""
    key = str(pid)
    mine = [(phase, g, box) for phase, g, box in games if box and key in box["players"]]
    if not mine:
        return []
    order = lambda phase, g: (phase == ST.PLAYOFFS, g["week"])
    lines = sorted(((order(phase, g), g, box) for phase, g, box in mine), key=lambda x: x[0])
    team_at = [(when, box["players"][key]["team"]) for when, _g, box in lines]
    # Weeks before his first game and after his last count as missed, unless he changed teams then.
    moves = {r["move"] for r in league.transactions
             if r["pid"] == pid and r["season"] == season and str(r["when"]).startswith("Week")}
    first = team_at[0][0] if moves & _JOINED else (False, 0)
    last = team_at[-1][0] if moves & _LEFT else (True, 99)

    def team_then(when):
        before = [t for w, t in team_at if w <= when]
        return before[-1] if before else team_at[0][1]
    rows = []
    for phase, g, box in sorted(games, key=lambda x: order(x[0], x[1])):
        when = order(phase, g)
        line = box["players"].get(key) if box else None
        tid = line["team"] if line else team_then(when)
        if tid not in (g["home"], g["away"]) or (line is None and not first <= when <= last):
            continue
        home = g["home"] == tid
        pf, pa = (g["home_score"], g["away_score"]) if home else (g["away_score"], g["home_score"])
        row = {"phase": phase, "week": g["week"], "id": g["id"], "team": tid, "opp": g["away"] if home else g["home"],
               "home": home, "neutral": bool(g.get("neutral")), "pf": pf, "pa": pa, "ot": bool(g.get("overtime")),
               "result": "W" if pf > pa else "L" if pf < pa else "T", "line": line, "started": None,
               "side": None, "snaps": 0, "share": 0.0}
        if line:
            off, deff = line.get("off_snaps", 0), line.get("def_snaps", 0)
            if off or deff:
                row["side"] = "off" if off >= deff else "def"
                row["snaps"] = max(off, deff)
                # His unit's plays: the most any teammate was in for (some played every snap).
                unit = "off_snaps" if off >= deff else "def_snaps"
                most = max(x.get(unit, 0) for x in box["players"].values() if x["team"] == tid)
                row["share"] = row["snaps"] / most if most else 0.0
            if any("gs" in x for x in box["players"].values()):
                row["started"] = bool(line.get("gs"))
        rows.append(row)
    # The bye: the one regular-season week between his games that his team didn't play.
    weeks = {r["week"] for r in rows if r["phase"] == ST.REGULAR}
    if weeks:
        gaps = [w for w in range(min(weeks), max(weeks)) if w not in weeks]
        for w in gaps:
            tid = team_then((False, w))
            if not any(tid in (g["home"], g["away"]) for phase, g, _b in games
                       if phase == ST.REGULAR and g["week"] == w):
                rows.append({"phase": ST.REGULAR, "week": w, "bye": True})
        rows.sort(key=lambda r: (r["phase"] == ST.PLAYOFFS, r["week"]))
    return rows


def add_log(rows):
    """Games he played in, added up like a season line (with "gp")."""
    lines = [r["line"] for r in rows if r.get("line")]
    out = ST.add_up([{k: v for k, v in s.items() if k != "team"} for s in lines])
    out["gp"] = len(lines)
    return out


def splits(rows):
    """[(label, totals)] of the same regular-season games cut two ways; only cuts with games on both sides."""
    played = [r for r in rows if r.get("line") and r["phase"] == ST.REGULAR]
    out = []
    for (a, keep_a), (b, keep_b) in (
            (("Home", lambda r: r["home"]), ("Away", lambda r: not r["home"])),
            (("In wins", lambda r: r["result"] == "W"), ("In losses", lambda r: r["result"] == "L"))):
        one, two = [r for r in played if keep_a(r)], [r for r in played if keep_b(r)]
        if one and two:
            out += [(a, add_log(one)), (b, add_log(two))]
    return out
