# draft_history.py
# Looking back at past drafts (Dec 16): every class, where each player is now, and who
# turned out to be a steal or a bust. Judged only by what happened on the field: seasons as
# a starter, Pro Bowls and first-team All-Pros, against what real players picked in that
# spot had done after as many seasons. Never by ratings (true or hidden).
# The screen is screens/draft_history_page.py. Nothing here is saved, except the extras
# keep() stores with the trades (league.trades["drafts"]): whose pick it was, the media's
# rank, and the draft-day trades, which the drafts table in the save has no room for.

from collections import defaultdict

from . import awards as A
from . import stats as ST

# ---- Knobs ------------------------------------------------------------------
PRO_BOWL = 1.5               # a Pro Bowl counts as this many seasons as a starter
ALL_PRO = 2.0                # ...and a first-team All-Pro this many more
STARTER_SHARE = 0.5          # a starter: at least this share of his team's snaps that season
SPECIALISTS = ("K", "P", "LS")
# What real picks had done (seasons as a starter + 1.5 x Pro Bowls + 2 x first-team All-Pros), from
# nflverse draft_picks (PFR): the career total by pick, averaged and smoothed over the classes of
# 2014-18, and how much of it they had after each season.
CAREER = [(1, 12.5), (5, 11.0), (12, 9.4), (20, 7.8), (32, 6.1), (48, 5.2), (64, 4.2), (100, 2.8),
          (140, 2.0), (180, 1.3), (220, 0.75), (262, 0.6)]
BY_SEASON = [0.0, 0.08, 0.21, 0.35, 0.48, 0.58, 0.69, 0.79, 0.88, 0.95, 1.0]
EARLY = 2                    # no verdict before this many seasons
BUST_AFTER = 3               # ...and nobody is called a bust before this many
STEAL_BY = 2.0               # a steal did this much more than expected there (seasons as a starter)...
STEAL_RATIO = 2.0            # ...and at least this many times as much (or STEAL_STAR more)
STEAL_STAR = 5.0
STEAL_FROM = 11              # nobody picked before this is a steal, however good he is (a good pick)
GOOD_BY = 0.9                # a good pick did this much more
DOWN_FROM = 1.2              # (a pick expected to do less than this can't disappoint)
DOWN_SHARE = 0.50            # disappointing: at most this share of what's expected there
BUST_SHARE = 0.25            # a bust: at most this share, for a pick expected to do at least...
BUST_FROM = 1.6              # ...this much by now
# -----------------------------------------------------------------------------

STEAL, GOOD, FAIR, DOWN, BUST, WAIT = ("Steal", "Good pick", "As expected", "Disappointing", "Bust",
                                       "Too early")


def keep(league, room):
    """The draft is over: keep what the save's drafts table doesn't (draft_day.finish)."""
    from . import trades as T
    T.ensure(league).setdefault("drafts", {})[str(room.season)] = {
        "trades": list(room.trades),
        "from": {str(pk["pick"]): pk["from"] for pk in room.picks if pk.get("from") not in (None, pk["team"])},
        "media": {str(pk["pick"]): pk["board_rank"] for pk in room.picks if pk.get("board_rank")},
        "comp": [pk["pick"] for pk in room.picks if pk.get("comp")]}


def extras(league, season):
    return ((getattr(league, "trades", None) or {}).get("drafts") or {}).get(str(season)) or {}


def seasons(league):
    """The drafts held so far, latest first."""
    return sorted({d["season"] for d in league.draft_history}, reverse=True)


def expected(pick, n):
    """What real players picked there had done after n seasons."""
    from .draft import _interp
    return _interp(CAREER, pick) * BY_SEASON[min(n, len(BY_SEASON) - 1)]


def seasons_done(league, season):
    """Finished seasons since (and including) that draft's rookie year."""
    # A season counts once its lines are archived (season.begin_offseason).
    last = league.season if league.stage != "offseason" and any(
        r["season"] == league.season for r in league.career[-1:]) else league.season - 1
    return max(0, last - season + 1)


def _cache(league):
    key = (league.season, league.stage, len(league.career), len(league.awards.get("pro_bowl", ())),
           len(league.awards.get("all_pro", ())))
    c = league.__dict__.get("_draft_results")
    if c is None or c["key"] != key:
        c = {"key": key}
        league.__dict__["_draft_results"] = c
    return c


def season_shares(league, rows):
    """{(pid, season): share of his team's snaps that season} from season lines (league.career
    rows of one phase): offense or defense, whichever he played more of, measured against the
    team's busiest player. Kickers, punters and snappers: the share of the games."""
    snaps = defaultdict(lambda: [0.0, 0.0])          # (season, team): the most any player had, offense and defense
    for r in rows:
        m = snaps[(r["season"], r["team"])]
        m[0] = max(m[0], r["stats"].get("off_snaps", 0))
        m[1] = max(m[1], r["stats"].get("def_snaps", 0))
    share = defaultdict(float)
    games = league.settings.get("season_games", 17)
    for r in rows:
        s = r["stats"]
        if league.player(r["pid"]).position in SPECIALISTS:
            share[(r["pid"], r["season"])] += s.get("gp", 0) / games
        else:
            m = snaps[(r["season"], r["team"])]
            share[(r["pid"], r["season"])] += max(s.get("off_snaps", 0) / (m[0] or 1),
                                                  s.get("def_snaps", 0) / (m[1] or 1))
    return share


def careers(league):
    """{pid: {"starts": seasons as a starter, "games", "pb", "ap1", "seasons", "titles"}}
    from the finished seasons' records."""
    A.ensure(league)
    c = _cache(league)
    if "careers" in c:
        return c["careers"]
    reg = [r for r in league.career if r["phase"] == ST.REGULAR]
    out = defaultdict(lambda: {"starts": 0, "games": 0, "pb": 0, "ap1": 0, "seasons": 0, "titles": 0})
    years = defaultdict(set)
    for r in reg:
        out[r["pid"]]["games"] += int(r["stats"].get("gp", 0))
        years[r["pid"]].add(r["season"])
    for (pid, _s), v in season_shares(league, reg).items():
        out[pid]["starts"] += v >= STARTER_SHARE
    for pid, ys in years.items():
        out[pid]["seasons"] = len(ys)
    for r in league.career:
        if r["phase"] == ST.PLAYOFFS and league.champions.get(r["season"]) == r["team"]:
            out[r["pid"]]["titles"] += 1
    for r in league.awards["pro_bowl"]:
        if A.played_pro_bowl(r):
            out[r["pid"]]["pb"] += 1
    for r in league.awards["all_pro"]:
        if r["team_no"] == 1:
            out[r["pid"]]["ap1"] += 1
    c["careers"] = dict(out)
    return c["careers"]


NOTHING = {"starts": 0, "games": 0, "pb": 0, "ap1": 0, "seasons": 0, "titles": 0}


def score(career):
    return career["starts"] + PRO_BOWL * career["pb"] + ALL_PRO * career["ap1"]


def verdict(done, should, n, pick=STEAL_FROM):
    """Steal ... bust: what he's done, what real players picked there had done by now,
    and how many seasons it has been."""
    if n < EARLY:
        return WAIT
    if pick >= STEAL_FROM and done - should >= STEAL_BY and (done >= STEAL_RATIO * should or done - should >= STEAL_STAR):
        return STEAL
    if done - should >= GOOD_BY:
        return GOOD
    if n >= BUST_AFTER and should >= BUST_FROM and done <= BUST_SHARE * should:
        return BUST
    if should >= DOWN_FROM and done <= DOWN_SHARE * should:
        return DOWN
    return FAIR


def where_now(league, pid):
    """(short word for sorting, words, team id or None): where he is today."""
    p = league.player(pid)
    if p.retired is not None:
        return "Out of the league", f"Out of the league ({p.retired})", None
    if pid in league.rosters:
        tid = league.rosters[pid]
        chart = league.depth_charts.get(tid) or {}
        starts = any(ids and ids[0] == pid for ids in chart.values())
        return ("Starter" if starts else "Roster"), ("Starter" if starts else "Roster"), tid
    if pid in league.practice:
        return "Practice squad", "Practice squad", _team_of(league.practice[pid])
    if pid in league.reserve:
        return "Injured reserve", "Injured reserve", _team_of(league.reserve[pid])
    return "Free agent", "Free agent", None


def _team_of(v):
    return v.get("team") if isinstance(v, dict) else v


def draft_class(league, season):
    """One draft: [{"pick", "round", "team" (that drafted him), "from", "comp", "pid", "media", "career",
    "score", "expected", "over" (score minus expected), "verdict", "now", "now_team"}], in order."""
    car = careers(league)
    ex = extras(league, season)
    n = seasons_done(league, season)
    comp = set(ex.get("comp") or ())
    out = []
    for d in league.draft_history:
        if d["season"] != season:
            continue
        c = car.get(d["pid"], NOTHING)
        done, should = score(c), expected(d["pick"], n)
        _k, words, tid = where_now(league, d["pid"])
        out.append({"pick": d["pick"], "round": d["round"], "team": d["team"], "pid": d["pid"],
                    "from": d.get("from") if d.get("from") is not None
                    else (ex.get("from") or {}).get(str(d["pick"]), d["team"]),
                    "comp": d["pick"] in comp,
                    "media": d.get("board_rank") or (ex.get("media") or {}).get(str(d["pick"])),
                    "career": c, "score": done, "expected": should, "over": done - should,
                    "verdict": verdict(done, should, n, d["pick"]), "now": words, "now_team": tid})
    out.sort(key=lambda r: r["pick"])
    return out


def undrafted(league, season, most=5):
    """The class's best players nobody drafted: [{"pid", "career", "score", "now", "now_team"}]."""
    car = careers(league)
    out = []
    for p in league.players:
        if p.draft_year == season and not p.draft_round and p.id in car:
            c = car[p.id]
            if score(c) > 0:
                _k, words, tid = where_now(league, p.id)
                out.append({"pid": p.id, "career": c, "score": score(c), "now": words, "now_team": tid})
    out.sort(key=lambda r: (-r["score"], -r["career"]["games"]))
    return out[:most]


def highlights(rows, most=5):
    """(steals, busts) of a class: the biggest of each, clearest first."""
    steals = sorted((r for r in rows if r["verdict"] == STEAL), key=lambda r: -r["over"])[:most]
    busts = sorted((r for r in rows if r["verdict"] in (BUST, DOWN)),
                   key=lambda r: (r["verdict"] != BUST, r["over"]))[:most]
    return steals, busts


def team_classes(rows):
    """Each team's class: [{"team", "picks", "over" (total above what its picks should have
    given), "starts", "pb"}], best first."""
    by = defaultdict(lambda: {"picks": 0, "over": 0.0, "starts": 0, "pb": 0})
    for r in rows:
        t = by[r["team"]]
        t["picks"] += 1
        t["over"] += r["over"]
        t["starts"] += r["career"]["starts"]
        t["pb"] += r["career"]["pb"]
    return sorted(({"team": k, **v} for k, v in by.items()), key=lambda t: -t["over"])


def startup_picks(league):
    """The startup draft that began this league, if it had one: rows like draft_class
    (no verdicts: veterans and rookies went in one pool)."""
    out = []
    car = careers(league)
    n = len(league.teams)
    for pick, tid, pid in league.settings.get("startup_picks") or ():
        c = car.get(pid, NOTHING)
        _k, words, now = where_now(league, pid)
        out.append({"pick": pick, "round": (pick - 1) // n + 1, "team": tid, "from": tid, "pid": pid, "media": None,
                    "career": c, "score": score(c), "expected": None, "over": None, "verdict": "", "now": words,
                    "now_team": now})
    return out
