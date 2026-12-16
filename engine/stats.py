# stats.py
# Season stats, built from the box score of every played game: each
# player's season totals, each team's totals, and league leaders.
#
# Regular season and playoffs are kept separate, as in the NFL. Preseason
# games never count (Blake). Finished seasons come from the archive
# (league.career, league.team_history); season_player_totals and
# season_team_totals give any season, finished or in progress. Team rankings
# and game logs are in stat_book.py.
#
# The totals these functions return are kept and handed out again until the
# next game is played (a full season took 0.1 s to add up, several times a
# page): read them, never change them.
#
# Leaders for rate stats (passer rating, yards per carry...) need a minimum
# amount of play, using the NFL's own rules scaled to games played:
#   passing: 14 attempts per team game; rushing: 6.25 carries per team game;
#   receiving: 1.875 catches per team game; field goals: 1 attempt per team
#   game; punting: 2.5 punts per team game (rounded the NFL way);
#   returns: 1 per team game.

import weakref
from collections import defaultdict

from .sim.stats import passer_rating

REGULAR = "regular"
PLAYOFFS = "playoffs"

_kept = {"league": None, "values": {}}


def _keep(league, name, version, make):
    """make(), remembered until version changes (one league at a time)."""
    kept = _kept["league"]
    if kept is None or kept() is not league:
        _kept["league"], _kept["values"] = weakref.ref(league), {}
    values = _kept["values"]
    hit = values.get(name)
    if hit is None or hit[0] != version:
        hit = values[name] = (version, make())
    return hit[1]


def _games(league, phase):
    pool = league.schedule if phase == REGULAR else getattr(league, "playoffs", [])
    return [g for g in pool if g["played"] and g["id"] in league.boxes]


def _now(league, phase):
    """Changes when a game is played (or a tool replays the season)."""
    return (league.season, tuple((g["id"], g["home_score"], g["away_score"], id(league.boxes[g["id"]]))
                                 for g in _games(league, phase)))


def _archive(league):
    """Changes when a season is archived."""
    return len(league.career), len(league.team_history)


def seasons(league):
    """Every season with stats to show, newest first: the one in progress (once it has games)
    and all the finished ones."""
    past = _keep(league, "seasons", _archive(league), lambda: {r["season"] for r in league.career})
    now = {league.season} if _games(league, REGULAR) else set()
    return sorted(past | now, reverse=True)


def season_player_totals(league, season, phase=REGULAR):
    """player_totals for any season, finished or in progress."""
    return player_totals(league, phase) if season == league.season else past_player_totals(league, season, phase)


def season_full_totals(league, season, phase=REGULAR):
    """season_player_totals with every derived number (derived) already in each line, for tables and
    leader lists that read many of them."""
    version = _now(league, phase) if season == league.season else _archive(league)
    return _keep(league, ("full", season, phase), version, lambda: {
        pid: {**derived(s), **s} for pid, s in season_player_totals(league, season, phase).items()})


def season_team_games(league, season, phase=REGULAR):
    return team_games(league, phase) if season == league.season else past_team_games(league, season, phase)


def season_team_totals(league, season, phase=REGULAR):
    """team_totals for any season (None: that season's weren't kept, see past_team_totals)."""
    return team_totals(league, phase) if season == league.season else past_team_totals(league, season, phase)


def deep_stats(league, season, phase=REGULAR):
    """Were starts, sacks allowed and coverage numbers counted this season? "yes", "part" (the save was
    made before Dec 16, 2026, so its first games don't have them) or "no"."""
    def look():
        if season != league.season:
            # Every team starts 22 men a game: fewer means some games came before the count.
            starts = sum(s.get("gs", 0) for s in past_player_totals(league, season, phase).values())
            games = sum(past_team_games(league, season, phase).values())
            return "no" if not starts else "yes" if starts >= 21.5 * games else "part"
        have = [any("gs" in line for line in league.boxes[g["id"]]["players"].values())
                for g in _games(league, phase)]
        return "yes" if all(have) else "part" if any(have) else "no"
    version = _now(league, phase) if season == league.season else _archive(league)
    return _keep(league, ("deep", season, phase), version, look)


def shown_season(league):
    """The season the Stats pages show: this one once it has games, until then
    (the offseason and preseason) last season, if the league played one."""
    if _games(league, REGULAR) or not any(r["season"] == league.season - 1 for r in league.career[-1:]):
        return league.season
    return league.season - 1


def past_player_totals(league, season, phase=REGULAR):
    """player_totals for a finished season, from the archive."""
    return _keep(league, ("past", season, phase), _archive(league), lambda: _past_player_totals(league, season, phase))


def _past_player_totals(league, season, phase):
    by_pid = defaultdict(list)
    for r in league.career:
        if r["season"] == season and r["phase"] == phase:
            by_pid[r["pid"]].append(r)
    out = {}
    for pid, rows in by_pid.items():
        out[pid] = add_up([{k: v for k, v in r["stats"].items() if k != "team"} for r in rows])
        out[pid]["team"] = rows[-1]["team"]
    return out


def past_team_games(league, season, phase=REGULAR):
    if phase == REGULAR:
        return {r["team"]: r["w"] + r["l"] + r["t"] for r in league.team_history if r["season"] == season}
    n = defaultdict(int)
    for r in league.career:
        if r["season"] == season and r["phase"] == phase:
            n[r["team"]] = max(n[r["team"]], int(r["stats"].get("gp", 0)))
    return n


def past_team_totals(league, season, phase=REGULAR):
    """team_totals for a finished season, or None if it wasn't kept (seasons finished before Dec 15)."""
    out = {r["team"]: r["stats"][phase] for r in league.team_history if r["season"] == season and "stats" in r}
    if not out:
        return None
    return {tid: {**r, "off": defaultdict(float, r["off"]), "def": defaultdict(float, r["def"])}
            for tid, r in out.items()}


def player_totals(league, phase=REGULAR):
    """{player id: {"team": team id (latest), "gp": games, stat: total, ...}}."""
    return _keep(league, ("now", phase), _now(league, phase), lambda: _player_totals(league, phase))


def _player_totals(league, phase):
    out = defaultdict(lambda: defaultdict(float))
    for g in sorted(_games(league, phase), key=lambda g: g["week"]):
        for pid_s, line in league.boxes[g["id"]]["players"].items():
            t = out[int(pid_s)]
            t["team"] = line["team"]
            t["gp"] += 1
            for k, v in line.items():
                if k == "team":
                    continue
                if k.endswith("_long"):
                    t[k] = max(t[k], v)
                else:
                    t[k] += v
    return {pid: dict(t) for pid, t in out.items()}


def player_team_totals(league, phase=REGULAR):
    """Like player_totals, but split by team: {(player id, team id): totals}.
    A player traded mid-season gets one line per team (as on FOF8's cards)."""
    return _keep(league, ("now by team", phase), _now(league, phase), lambda: _player_team_totals(league, phase))


def _player_team_totals(league, phase):
    out = defaultdict(lambda: defaultdict(float))
    for g in _games(league, phase):
        for pid_s, line in league.boxes[g["id"]]["players"].items():
            t = out[(int(pid_s), line["team"])]
            t["gp"] += 1
            for k, v in line.items():
                if k == "team":
                    continue
                if k.endswith("_long"):
                    t[k] = max(t[k], v)
                else:
                    t[k] += v
    return {key: dict(t) for key, t in out.items()}


def season_lines(league):
    """Every player's lines for the season just played, ready to archive
    for good: [{"pid", "season", "phase", "team", "stats": {...}}]."""
    rows = []
    for phase in (REGULAR, PLAYOFFS):
        for (pid, tid), s in player_team_totals(league, phase).items():
            rows.append({"pid": pid, "season": league.season, "phase": phase, "team": tid,
                         "stats": {k: (round(v, 2) if isinstance(v, float) else v) for k, v in s.items() if v}})
    return rows


def add_up(lines):
    """Career (or multi-team) totals from several lines: counts added,
    longest plays kept as the best."""
    t = defaultdict(float)
    for s in lines:
        for k, v in s.items():
            if k.endswith("_long"):
                t[k] = max(t[k], v)
            else:
                t[k] += v
    return dict(t)


def career_lines(league, pid, phase=REGULAR):
    """A player's season-by-season lines, oldest first: archived seasons plus
    the season in progress: [{"season", "team", "stats", "current"}]."""
    def by_player():
        out = defaultdict(list)
        for r in league.career:
            out[r["pid"]].append(r)
        return out
    archive = _keep(league, "by player", _archive(league), by_player)
    rows = [{"season": r["season"], "team": r["team"], "stats": r["stats"], "current": False}
            for r in archive.get(pid, ()) if r["phase"] == phase]
    for (p, tid), s in player_team_totals(league, phase).items():
        if p == pid:
            rows.append({"season": league.season, "team": tid, "stats": s, "current": True})
    rows.sort(key=lambda r: (r["season"], r["current"]))
    return rows


def team_games(league, phase=REGULAR):
    """{team id: games played}."""
    n = defaultdict(int)
    for g in _games(league, phase):
        n[g["home"]] += 1
        n[g["away"]] += 1
    return n


def team_totals(league, phase=REGULAR):
    """{team id: {"g": games, "pf", "pa", "off": {stat: total}, "def": {stat: total allowed}}}."""
    return _keep(league, ("teams", phase), _now(league, phase), lambda: _team_totals(league, phase))


def _team_totals(league, phase):
    out = {t.id: {"g": 0, "pf": 0, "pa": 0, "off": defaultdict(float), "def": defaultdict(float)}
           for t in league.teams}
    for g in _games(league, phase):
        box = league.boxes[g["id"]]
        for idx, tid, opp, pf, pa in ((0, g["home"], g["away"], g["home_score"], g["away_score"]),
                                      (1, g["away"], g["home"], g["away_score"], g["home_score"])):
            r = out[tid]
            r["g"] += 1
            r["pf"] += pf
            r["pa"] += pa
            for k, v in box["team"][idx].items():
                r["off"][k] += v
            for k, v in box["team"][1 - idx].items():
                r["def"][k] += v
    return out


# ---------------------------------------------------------------------------
# Team summary (Blake, Oct 21: one page with a team's record, results, team
# and opponent stats with league ranks, and every player's stats, like
# FOF8's Team Summary)
# ---------------------------------------------------------------------------

# (key, label, how to read it, higher is better for the offense)
TEAM_SUMMARY_STATS = [
    ("pts", "Points per game", "1f", True),
    ("yds", "Total yards per game", "1f", True),
    ("rush_g", "Rushes per game", "1f", True),
    ("rush_yds_g", "Rushing yards per game", "1f", True),
    ("ypc", "Yards per carry", "2f", True),
    ("att_g", "Pass attempts per game", "1f", True),
    ("cmp_g", "Completions per game", "1f", True),
    ("cmp_pct", "Completion %", "1f", True),
    ("pass_yds_g", "Passing yards per game", "1f", True),
    ("ypa", "Yards per pass attempt", "2f", True),
    ("ypr", "Yards per catch", "2f", True),
    ("sacked", "Sacks", "int", False),
    ("third", "3rd down conversion %", "1f", True),
    ("rz_pct", "Red zone touchdown %", "1f", True),
    ("giveaways", "Turnovers", "int", False),
]


def _side_numbers(o, g, pts):
    """Per-game and rate numbers for one side of the ball (a team's offense,
    or what it allowed)."""
    att = o.get("pass_att", 0) - o.get("spikes", 0)
    return {
        "pts": pts / g, "yds": (o.get("rush_yds", 0) + o.get("pass_yds", 0) - o.get("sacked_yds", 0)) / g,
        "rush_g": o.get("rush_att", 0) / g, "rush_yds_g": o.get("rush_yds", 0) / g,
        "ypc": o.get("rush_yds", 0) / o["rush_att"] if o.get("rush_att") else 0.0,
        "att_g": att / g, "cmp_g": o.get("pass_cmp", 0) / g,
        "cmp_pct": 100 * o.get("pass_cmp", 0) / att if att else 0.0,
        "pass_yds_g": (o.get("pass_yds", 0) - o.get("sacked_yds", 0)) / g,
        "ypa": o.get("pass_yds", 0) / att if att else 0.0,
        "ypr": o.get("pass_yds", 0) / o["pass_cmp"] if o.get("pass_cmp") else 0.0,
        "sacked": o.get("sacked", 0),
        "third": 100 * o.get("third_conv", 0) / o["third_att"] if o.get("third_att") else 0.0,
        "rz_pct": 100 * o.get("rz_td", 0) / o["rz_trips"] if o.get("rz_trips") else 0.0,
        "giveaways": o.get("int_thrown", 0) + o.get("fum_lost", 0),
    }


def _ranks(values, higher_better):
    """{team id: (rank, tied?)}: 1 = best in the league."""
    out = {}
    for tid, v in values.items():
        better = sum(1 for w in values.values() if (w > v if higher_better else w < v) and abs(w - v) > 1e-9)
        tied = sum(1 for w in values.values() if abs(w - v) <= 1e-9) > 1
        out[tid] = (better + 1, tied)
    return out


def team_player_totals(league, team_id, phase=REGULAR, season=None):
    """{player id: his totals for this team only} (a player who changed
    teams counts only his games here)."""
    if season not in (None, league.season):
        return {r["pid"]: r["stats"] for r in league.career
                if r["season"] == season and r["phase"] == phase and r["team"] == team_id}
    return {pid: s for (pid, tid), s in player_team_totals(league, phase).items() if tid == team_id}


def team_summary(league, team_id, phase=REGULAR, season=None, past_games=None):
    """Everything on the Team summary page for one team. season: a finished one (its games,
    [(phase, game)], come from the save's history file: stat_book.season_games)."""
    from . import playoffs as po, season as se
    if season is None:
        season = league.season
    now = season == league.season
    tt = season_team_totals(league, season, phase) or {}
    played = {tid: r for tid, r in tt.items() if r["g"]}
    offense = {tid: _side_numbers(r["off"], r["g"], r["pf"]) for tid, r in played.items()}
    defense = {tid: _side_numbers(r["def"], r["g"], r["pa"]) for tid, r in played.items()}
    margin = {tid: (r["def"].get("int_thrown", 0) + r["def"].get("fum_lost", 0)
                    - r["off"].get("int_thrown", 0) - r["off"].get("fum_lost", 0)) for tid, r in played.items()}
    lines_off, lines_def = [], []
    if team_id in played:
        for key, label, how, higher in TEAM_SUMMARY_STATS:
            r_off = _ranks({t: v[key] for t, v in offense.items()}, higher)[team_id]
            # A defense is better when the opponent's number is lower (sacks: higher).
            r_def = _ranks({t: v[key] for t, v in defense.items()}, not higher)[team_id]
            lines_off.append((label, offense[team_id][key], how, r_off))
            lines_def.append((label if key != "giveaways" else "Takeaways", defense[team_id][key], how, r_def))
        lines_off.append(("Turnover margin", margin[team_id], "+int", _ranks(margin, True)[team_id]))

    line = None if now else next((h for h in league.team_history
                                  if h["team"] == team_id and h["season"] == season), None)
    rec = se.records(league)[team_id] if now else {k: (line or {}).get(k, 0) for k in ("w", "l", "t", "pf", "pa")}
    pool = ([(REGULAR, g) for g in league.schedule] + [(PLAYOFFS, g) for g in getattr(league, "playoffs", [])]
            if now else past_games or [])
    games = [(kind, g) for kind, g in sorted(pool, key=lambda x: (x[0] == PLAYOFFS, x[1]["week"]))
             if team_id in (g["home"], g["away"])]
    log = []
    for kind, g in games:
        home = g["home"] == team_id
        opp = g["away"] if home else g["home"]
        row = {"kind": kind, "week": g["week"], "opp": opp, "home": home, "neutral": bool(g.get("neutral")),
               "played": g["played"], "id": g["id"]}
        if g["played"]:
            pf, pa = (g["home_score"], g["away_score"]) if home else (g["away_score"], g["home_score"])
            row.update(pf=pf, pa=pa, result="W" if pf > pa else "L" if pf < pa else "T", ot=bool(g.get("overtime")))
        log.append(row)

    past = [h for h in league.team_history if h["team"] == team_id and h["season"] < season]
    history = {"seasons": len(past), "w": sum(h["w"] for h in past), "l": sum(h["l"] for h in past),
               "t": sum(h["t"] for h in past), "playoffs": sum(1 for h in past if h.get("seed")),
               "titles": sum(1 for s, tid in league.champions.items() if tid == team_id and s < season)}
    return {
        "record": rec, "games_played": played.get(team_id, {}).get("g", 0),
        "season": season,
        "seed": ((line or {}).get("seed") if not now
                 else po.seed_of(league, team_id) if getattr(league, "playoff_seeds", None) else None),
        "playoff_result": ((line or {}).get("result") if not now
                           else se.playoff_result(league, team_id) if getattr(league, "playoffs", None) else None),
        "offense": lines_off, "defense": lines_def, "log": log, "history": history,
        "players": team_player_totals(league, team_id, phase, season),
    }


# ---------------------------------------------------------------------------
# Derived numbers (the way the NFL computes them)
# ---------------------------------------------------------------------------

def pass_att(s):
    """Pass attempts, not counting spikes."""
    return s.get("pass_att", 0) - s.get("spikes", 0)


def derived(s):
    """Rates and combined stats for one player's totals."""
    att = pass_att(s)
    d = {
        "tackles": s.get("tkl", 0) + s.get("ast", 0),
        "cmp_pct": 100 * s.get("pass_cmp", 0) / att if att else 0.0,
        "ypa": s.get("pass_yds", 0) / att if att else 0.0,
        "rating": passer_rating(att, s.get("pass_cmp", 0), s.get("pass_yds", 0), s.get("pass_td", 0),
                                s.get("pass_int", 0)) if att else 0.0,
        "ypc": s.get("rush_yds", 0) / s["rush_att"] if s.get("rush_att") else 0.0,
        "ypr": s.get("rec_yds", 0) / s["rec"] if s.get("rec") else 0.0,
        "fg_pct": 100 * s.get("fgm", 0) / s["fga"] if s.get("fga") else 0.0,
        "punt_avg": s.get("punt_yds", 0) / s["punts"] if s.get("punts") else 0.0,
        "kr_avg": s.get("kr_yds", 0) / s["kr"] if s.get("kr") else 0.0,
        "pr_avg": s.get("pr_yds", 0) / s["pr"] if s.get("pr") else 0.0,
        "scrim_yds": s.get("rush_yds", 0) + s.get("rec_yds", 0),
        "ret_td": s.get("kr_td", 0) + s.get("pr_td", 0),
        "punt_net": (s.get("punt_yds", 0) - s.get("punt_ret_yds", 0) - 20 * s.get("punt_tb", 0)) / s["punts"]
        if s.get("punts") else 0.0,
        "snaps": s.get("off_snaps", 0) + s.get("def_snaps", 0),
        # In coverage: passes thrown at the man he was covering.
        "cov_pct": 100 * s.get("cov_cmp", 0) / s["cov_tgt"] if s.get("cov_tgt") else 0.0,
        "cov_ypt": s.get("cov_yds", 0) / s["cov_tgt"] if s.get("cov_tgt") else 0.0,
        "cov_rating": passer_rating(s["cov_tgt"], s.get("cov_cmp", 0), s.get("cov_yds", 0), s.get("cov_td", 0),
                                    s.get("def_int", 0)) if s.get("cov_tgt") else 0.0,
    }
    d["total_td"] = s.get("rush_td", 0) + s.get("rec_td", 0) + d["ret_td"] + s.get("def_td", 0)
    d["points"] = 6 * d["total_td"] + 3 * s.get("fgm", 0) + s.get("xpm", 0) + 2 * s.get("two_pt", 0) \
        + 2 * s.get("safeties", 0)
    return d


# ---------------------------------------------------------------------------
# League leaders
# ---------------------------------------------------------------------------

# (key, label, how to read it, minimum per team game for rate stats, what the minimum counts, higher is better)
LEADER_CATEGORIES = {
    "Passing": [
        ("pass_yds", "Passing yards", "int", None, None, True),
        ("pass_td", "Passing TDs", "int", None, None, True),
        ("rating", "Passer rating", "1f", 14, "att", True),
        ("cmp_pct", "Completion %", "1f", 14, "att", True),
        ("ypa", "Yards per attempt", "2f", 14, "att", True),
        ("pass_int", "Interceptions thrown", "int", None, None, True),
    ],
    "Rushing": [
        ("rush_yds", "Rushing yards", "int", None, None, True),
        ("rush_td", "Rushing TDs", "int", None, None, True),
        ("ypc", "Yards per carry", "2f", 6.25, "rush_att", True),
        ("rush_att", "Carries", "int", None, None, True),
    ],
    "Receiving": [
        ("rec_yds", "Receiving yards", "int", None, None, True),
        ("rec", "Receptions", "int", None, None, True),
        ("rec_td", "Receiving TDs", "int", None, None, True),
        ("ypr", "Yards per catch", "1f", 1.875, "rec", True),
    ],
    "Defense": [
        ("tackles", "Tackles", "int", None, None, True),
        ("sacks", "Sacks", "1f", None, None, True),
        ("def_int", "Interceptions", "int", None, None, True),
        ("tfl", "Tackles for loss", "1f", None, None, True),
        ("ff", "Forced fumbles", "int", None, None, True),
        ("pd", "Passes defensed", "int", None, None, True),
        ("cov_ypt", "Yards allowed per target (lowest)", "1f", 2.5, "cov_tgt", False),
        ("cov_rating", "Passer rating allowed (lowest)", "1f", 2.5, "cov_tgt", False),
    ],
    "Kicking": [
        ("fgm", "Field goals made", "int", None, None, True),
        ("fg_pct", "Field goal %", "1f", 1, "fga", True),
        ("points", "Points", "int", None, None, True),
        ("punt_avg", "Punting average", "1f", 2.5, "punts", True),
    ],
    "Returns": [
        ("kr_avg", "Kick return average", "1f", 1, "kr", True),
        ("pr_avg", "Punt return average", "1f", 0.5, "pr", True),
        ("scrim_yds", "Yards from scrimmage", "int", None, None, True),
        ("total_td", "Total touchdowns", "int", None, None, True),
    ],
}


# "Qualified only" on the Player stats table: the least play per team game, (how much, of what). The
# NFL's own minimums where it has one. It has none for defenders, blockers or snaps; those are ours:
# about 40% of a unit's plays, and 2.5 passes thrown at him a game (43 over a season, which leaves
# about the 100 most targeted cover men in the league, as the sites that track coverage show).
QUALIFY = {
    "Passing": [(14, "att")], "Rushing": [(6.25, "rush_att")], "Receiving": [(1.875, "rec")],
    "Defense": [(25, "def_snaps")], "Coverage": [(2.5, "cov_tgt")], "Blocking": [(25, "off_snaps")],
    "Kicking": [(1, "fga")], "Punting": [(2.5, "punts")], "Returns": [(1, "kr"), (0.5, "pr")],
    "Starts and snaps": [(25, "snaps")],
}


def qualified(s, category, team_games_played):
    """Did he play enough to rank in this category (QUALIFY; any one of its minimums)?"""
    return any((pass_att(s) if of == "att" else value(s, of)) >= max(1, need * team_games_played)
               for need, of in QUALIFY[category])


def value(s, key):
    if key in s:
        return s[key]
    return derived(s).get(key, 0)


def leaders(league, key, phase=REGULAR, n=10, per_game_min=None, min_of=None, totals=None, games=None, higher=True):
    """Top n players for one stat: [(player, team id, value)]. totals, games: a past season's
    (past_player_totals, past_team_games) instead of this one's. higher=False: the lowest is best."""
    totals = player_totals(league, phase) if totals is None else totals
    games = team_games(league, phase) if games is None else games
    by_id = {p.id: p for p in league.players}
    rows = []
    for pid, s in totals.items():
        p = by_id.get(pid)
        if p is None:
            continue
        if per_game_min:
            need = per_game_min * games.get(s["team"], 0)
            have = pass_att(s) if min_of == "att" else s.get(min_of, 0)
            if have < max(1, need):
                continue
        v = value(s, key)
        if v or not higher:
            rows.append((p, s["team"], v))
    rows.sort(key=lambda r: -r[2] if higher else r[2])
    return rows[:n]


def fmt_value(v, how):
    if how == "int":
        return f"{int(round(v)):,}"
    if how == "1f":
        return f"{v:.1f}"
    return f"{v:.2f}"
