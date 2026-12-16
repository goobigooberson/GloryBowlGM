# benching.py
# Coaches bench players who keep playing badly (Dec 16, 2026; Blake's open item
# since Oct 24). After every regular-season week each head coach looks at what
# his starters have done lately, not only at how the staff rates them:
#
#   1. after_game() keeps each player's last games: passing value per dropback
#      for quarterbacks, yards per carry for backs, and the coaches' film for
#      offensive linemen (how often they were beaten) and defensive backs (what
#      was caught on them). Film comes from the plays themselves (sim/stats.py).
#   2. week() compares them with the league's average and decides, team by team.
#      The chance follows what gets real quarterbacks benched (2013-2025, 5,507
#      healthy starter-weeks, below): recent form most of all, then the team's
#      record, pedigree, how established he is, who's behind him and the coach.
#   3. An AI team makes the change on its depth chart and it sticks (apply());
#      the man who sat can win the job back the same way. Your coach only
#      suggests it (league.staff_requests: Home, Roster and Depth chart); you decide.
#
# Never one bad game (MIN_STARTS and two poor games of the last three), and
# nothing here reads a hidden rating: results and the staff's own view only.
# Saved as league.benching (JSON). It starts over every season: camp is a new
# competition. The log feeds the news (news_benching.py).

import math
import random

from . import depth

GROUP = {"QB": "QB", "RB": "RB", "T": "OL", "G": "OL", "C": "OL", "CB": "DB", "S": "DB"}
SLOTS = {"QB": ("QB",), "RB": ("RB",), "OL": ("LT", "LG", "C", "RG", "RT"), "DB": ("CB1", "CB2", "FS", "SS")}
KEEP_GAMES = 8
FADE = 0.8                  # each game back counts this much less

# ---- Quarterbacks -------------------------------------------------------------
# Real (nflverse 2013-2025, tools/benching_check.py): a healthy starter loses his job about
# 7 times a season (1 to 13), on 5.5 teams; 37% of them start again that season. By recent form
# (yards + 20 per TD - 45 per INT, per dropback, against the league average, recent games
# heavier): 16% of weeks under -2, 4-7% from -2 to -1, 1-3% to 0, almost never above 0.
# The numbers below are in log-odds: form set so the game's own benching rates match those by
# form, the rest from a fit to the same weeks, except the ones marked PROVISIONAL.
QB_BASE = -4.4
QB_STEADY = 35              # dropbacks of average play mixed into his form (small samples mean less)
QB_FORM = 1.10              # per yard a dropback below average...
QB_FORM_AWFUL = 0.30        # ...and this much more past 1 yard below
QB_FORM_MAX = -0.4          # a man playing better than this isn't the problem
QB_RATING_MAX = 87.0        # nor is one whose last games look fine on paper (league average ~91)
QB_RECORD = 2.15            # losing teams change quarterbacks (per 1.000 of winning percentage)
QB_WON_LAST = 0.41          # nobody likes changing after a win
QB_YOUNG_FIRST_ROUNDER = 0.95   # his first three seasons: they let him play through it
QB_LATE_PICK = 0.98         # drafted after round 3, or not at all
QB_FILL_IN = 0.28           # he has started under 60% of his team's games
QB_PAID = 0.80              # PROVISIONAL: paid 8%+ of the cap
QB_GAP = 0.08               # PROVISIONAL: per rating point the backup trails him by beyond QB_GAP_NORMAL (staff's view)
QB_GAP_NORMAL = 10
QB_HEIR = 0.90              # PROVISIONAL: a 1st or 2nd round pick in his first two seasons is waiting...
QB_HEIR_LOST_SEASON = 0.50  # ...and the season is lost (under .400 from week 9)
COACH_PATIENCE = 0.25       # PROVISIONAL: per standard deviation of the head coach's boldness (his 4th downs)
MIN_STARTS = 3              # starts before a starter can be benched...
MIN_STARTS_FILL_IN = 2      # ...and for a man who got the job during the season

# ---- Everyone else --------------------------------------------------------------
# Real (snap counts 2016-2025, regulars who drop to the bench while healthy, jobs handed back to
# men who were hurt left out as best they can be): about 10 a season, mostly offensive linemen
# and defensive backs. PROVISIONAL sizes.
OTHER_BASE = {"OL": -5.7, "DB": -5.6, "RB": -5.4}
OTHER_FORM = 1.30           # per standard deviation below the league's other starters
OTHER_GAP = 0.20            # per rating point the backup trails him by
OTHER_GAP_MAX = 8           # a backup further behind than this doesn't get the job
OTHER_FORM_MAX = -0.8       # only a man playing clearly worse than most starters
OTHER_MIN_GAMES = 4
STEADY = {"RB": 25, "OL": 60, "DB": 60}     # carries / pass-blocking snaps / coverage snaps

ASK_AGAIN = 3               # weeks before your coach brings the same man up again


def ensure(league):
    b = getattr(league, "benching", None)
    if not b or b.get("season") != league.season:
        b = league.benching = {"season": league.season, "form": {}, "swaps": {}, "log": [], "asked": {}}
    return b


# ---------------------------------------------------------------------------
# What each player has done lately
# ---------------------------------------------------------------------------

def passing_value(line):
    return line.get("pass_yds", 0) + 20 * line.get("pass_td", 0) - 45 * line.get("pass_int", 0)


def after_game(league, g, game):
    """Add a finished regular-season game to its players' recent form."""
    form = ensure(league)["form"]
    film = getattr(game.box, "film", None) or {}
    for pid, line in game.box.players.items():
        grp = GROUP.get(league.player(pid).position)
        if grp == "QB":
            plays = line.get("pass_att", 0) + line.get("sacked", 0)
            val = passing_value(line)
            if plays < 10:          # mop-up duty isn't an audition
                continue
        elif grp == "RB":
            plays = line.get("rush_att", 0)
            val = line.get("rush_yds", 0) - 20 * line.get("fum_lost", 0)
            if plays < 5:
                continue
        elif grp:
            plays, val = film.get(pid, (0, 0))
            if plays < 10:
                continue
        else:
            continue
        games = form.setdefault(str(pid), [])
        games.append([g["week"], round(val, 1), round(plays)])
        del games[:-KEEP_GAMES]


def _averages(league):
    """{group: league average value per play} from everyone's recent games."""
    tot = {}
    for pid, games in ensure(league)["form"].items():
        t = tot.setdefault(GROUP.get(league.player(int(pid)).position), [0.0, 0.0])
        for _w, v, n in games:
            t[0] += v
            t[1] += n
    return {grp: v / n for grp, (v, n) in tot.items() if n}


def recent_form(games, average, steady):
    """Value per play above (+) or below (-) the league average, recent games heavier."""
    dev = weight = 0.0
    for k, (_w, v, n) in enumerate(reversed(games)):
        f = FADE ** k
        dev += f * (v - average * n)
        weight += f * n
    return dev / (weight + steady)


def poor_lately(games, average):
    """At least two of his last three games were below average (never one bad day)."""
    return sum(1 for _w, v, n in games[-3:] if v < average * n) >= 2


# ---------------------------------------------------------------------------
# The weekly decision
# ---------------------------------------------------------------------------

def week(league):
    """After a regular-season week (season.end_week, once the week has moved on):
    every head coach looks at his starters."""
    from . import season
    b = ensure(league)
    if not b["form"] or league.week >= season.n_weeks(league):
        return              # nobody changes for the last week alone
    avg = _averages(league)
    rec = season.records(league)
    spread = _spread(league, avg)
    for t in league.teams:
        rng = random.Random(f"bench-{league.settings.get('salt', '')}-{league.season}-{league.week}-{t.id}")
        out = season.unavailable(league, t.id)
        players = {p.id: p for p in league.team_players(t.id)}
        for grp, slots in SLOTS.items():
            for slot in slots:
                roll = rng.random()         # always drawn: one team's roster can't shift its own later dice
                found = _look(league, b, t.id, slot, grp, players, out, avg, spread, rec[t.id])
                if found and roll < found["chance"]:
                    _change(league, b, t.id, slot, found)


def _spread(league, avg):
    """{group: standard deviation of the starters' form} (not quarterbacks: theirs is in yards)."""
    b, out = ensure(league), {}
    for grp, slots in SLOTS.items():
        if grp == "QB" or grp not in avg:
            continue
        v = []
        for t in league.teams:
            chart = league.depth_charts.get(t.id, {})
            for slot in slots:
                games = b["form"].get(str((chart.get(slot) or [None])[0]))
                if games and len(games) >= OTHER_MIN_GAMES:
                    v.append(recent_form(games, avg[grp], STEADY[grp]))
        if len(v) >= 12:
            m = sum(v) / len(v)
            out[grp] = (m, math.sqrt(sum((x - m) ** 2 for x in v) / len(v)) or 1.0)
    return out


def _look(league, b, tid, slot, grp, players, out, avg, spread, record):
    """The man who would start here next week and the one who could take his place:
    {"out", "in", "chance"} or None."""
    listed = [pid for pid in league.depth_charts.get(tid, {}).get(slot, []) if pid in players and pid not in out]
    if len(listed) < 2 or grp not in avg:
        return None
    man = players[listed[0]]
    if GROUP.get(man.position) != grp:
        return None
    changed = max((c["week"] for c in b["log"] if c["team"] == tid and c["slot"] == slot), default=0)
    games = [x for x in b["form"].get(str(man.id), ()) if x[0] > changed]
    need = MIN_STARTS if grp == "QB" else OTHER_MIN_GAMES
    if changed and grp == "QB":
        need = MIN_STARTS_FILL_IN
    played = record["w"] + record["l"] + record["t"]
    if len(games) < need or not played or not poor_lately(games, avg[grp]):
        return None
    starters = {ids[0] for s, ids in league.depth_charts[tid].items()
                if ids and s in depth.STARTING_SPOTS and s != slot}
    backups = [players[pid] for pid in listed[1:] if players[pid].position == man.position and pid not in starters]
    if not backups:
        return None
    from . import evaluation
    view = lambda p: evaluation.overall(league, tid, p)      # noqa: E731
    if grp == "QB":
        if passer_rating_of(recent_passing(league, man.id)) > QB_RATING_MAX:
            return None
        heirs = [p for p in backups if _heir(p)]
        back = max(heirs or backups, key=view)
        x = _qb_odds(league, b, tid, man, back, games, avg["QB"], record, played, view)
    else:
        if grp not in spread:
            return None
        m, sd = spread[grp]
        z = (recent_form(games, avg[grp], STEADY[grp]) - m) / sd
        back = max(backups, key=view)
        gap = view(man) - view(back)
        if z > OTHER_FORM_MAX or gap > OTHER_GAP_MAX:
            return None
        x = OTHER_BASE[grp] - OTHER_FORM * z - OTHER_GAP * (gap - OTHER_GAP_MAX / 2) + _boldness(league, tid)
    return {"out": man.id, "in": back.id, "chance": 1 / (1 + math.exp(-x)), "games": len(games)}


def _heir(p):
    return p.draft_round in (1, 2) and p.experience <= 1


def _boldness(league, tid):
    from . import staff
    st = staff.style(league, tid) if getattr(league, "staff", None) else None
    return COACH_PATIENCE * st["aggr"] if st else 0.0


def _qb_odds(league, b, tid, man, back, games, average, record, played, view):
    form = recent_form(games, average, QB_STEADY)
    pct = (record["w"] + record["t"] / 2 + 1.5) / (played + 3)
    x = QB_BASE - QB_FORM * form + QB_FORM_AWFUL * max(0.0, -1 - form) - QB_RECORD * (pct - 0.5)
    if form > QB_FORM_MAX:
        return -99.0
    if _won_last(league, tid):
        x -= QB_WON_LAST
    if man.draft_round == 1 and man.experience <= 2:
        x -= QB_YOUNG_FIRST_ROUNDER
    elif man.draft_round == 0 or man.draft_round > 3:
        x += QB_LATE_PICK
    if len(b["form"].get(str(man.id), ())) < 0.6 * min(played, KEEP_GAMES):
        x += QB_FILL_IN
    c = (getattr(league, "contracts", None) or {}).get(man.id)
    if c:
        from . import contracts as C
        if C.cap_hit(league, c) >= 0.08 * C.cap_for(league, league.season):
            x -= QB_PAID
    x -= QB_GAP * (max(-3.0, min(30.0, view(man) - view(back))) - QB_GAP_NORMAL)
    if _heir(back):
        x += QB_HEIR
        if league.week > 9 and pct < 0.400:
            x += QB_HEIR_LOST_SEASON
    return x + _boldness(league, tid)


def _won_last(league, tid):
    from . import season
    g = season.last_team_game(league, tid)
    if not g:
        return False
    mine, theirs = ("home_score", "away_score") if g["home"] == tid else ("away_score", "home_score")
    return g[mine] > g[theirs]


# ---------------------------------------------------------------------------
# Making the change
# ---------------------------------------------------------------------------

def _change(league, b, tid, slot, found):
    if tid == league.user_team_id:
        _suggest(league, b, tid, slot, found)
        return
    swaps = b["swaps"].setdefault(str(tid), [])
    undone = [s for s in swaps if s["slot"] == slot and s["in"] == found["out"] and s["out"] == found["in"]]
    if undone:
        swaps.remove(undone[0])         # he won his job back: the staff's own order again
    else:
        swaps.append({"slot": slot, "out": found["out"], "in": found["in"]})
    _move_up(league.depth_charts[tid][slot], found["in"], found["out"])
    _log(league, b, tid, slot, found)


def _move_up(ids, pid, over):
    """Put pid just ahead of over in a depth chart list."""
    if pid in ids and over in ids and ids.index(pid) > ids.index(over):
        ids.remove(pid)
        ids.insert(ids.index(over), pid)


def apply(league, tid):
    """The staff has set this team's chart from its ratings again (league.auto_depth_chart):
    this season's benchings still stand."""
    b = getattr(league, "benching", None)
    if not b or b.get("season") != league.season or league.stage not in ("regular_season", "playoffs"):
        return
    chart = league.depth_charts.get(tid, {})
    starters = {ids[0] for s, ids in chart.items() if ids and s in depth.STARTING_SPOTS}
    for s in b["swaps"].get(str(tid), ()):
        if s["in"] not in starters and s["slot"] in chart:
            _move_up(chart[s["slot"]], s["in"], s["out"])


def _log(league, b, tid, slot, found):
    """One change for the news. week: the week just played."""
    earlier = [c for c in b["log"] if c["team"] == tid and c["slot"] == slot]
    entry = {"week": league.week - 1, "team": tid, "slot": slot, "out": found["out"], "in": found["in"],
             "back": any(c["out"] == found["in"] for c in earlier), "games": found["games"]}
    if slot == "QB":
        entry["line"] = recent_passing(league, found["out"])
    from . import staff
    hc = staff.staff_of(league, tid).get("HC") if getattr(league, "staff", None) else None
    if hc:
        entry["coach"] = hc["name"]
    b["log"].append(entry)


def recent_passing(league, pid, n=4):
    """His last n games this season: {"g", "cmp", "att", "yds", "td", "int"}."""
    out = {"g": 0, "cmp": 0, "att": 0, "yds": 0, "td": 0, "int": 0}
    for g in sorted((g for g in league.schedule if g["played"]), key=lambda g: -g["week"]):
        line = league.boxes.get(g["id"], {}).get("players", {}).get(str(pid))
        if not line or line.get("pass_att", 0) < 8:
            continue
        for k, s in (("cmp", "pass_cmp"), ("att", "pass_att"), ("yds", "pass_yds"), ("td", "pass_td"),
                     ("int", "pass_int")):
            out[k] += int(line.get(s, 0))
        out["g"] += 1
        if out["g"] == n:
            break
    return out


def passer_rating_of(line):
    from .sim.stats import passer_rating
    return passer_rating(line["att"], line["cmp"], line["yds"], line["td"], line["int"])


def passing_text(line):
    """'a 61.2 passer rating, 3 touchdowns and 7 interceptions over his last 4 games'"""
    many = lambda n, word: f"{n or 'no'} {word}{'' if n == 1 else 's'}"      # noqa: E731
    return (f"a {passer_rating_of(line):.1f} passer rating, {many(line['td'], 'touchdown')} and "
            f"{many(line['int'], 'interception')} over his last {line['g']} games")


# ---------------------------------------------------------------------------
# Your team: your head coach asks, you decide
# ---------------------------------------------------------------------------

def _suggest(league, b, tid, slot, found):
    man, back = league.player(found["out"]), league.player(found["in"])
    if league.week - b["asked"].get(str(man.id), -99) < ASK_AGAIN:
        return
    b["asked"][str(man.id)] = league.week
    if slot == "QB":
        why = passing_text(recent_passing(league, man.id))
    else:
        why = {"OL": "he keeps getting beaten in pass protection", "DB": "too much is being caught on him",
               "RB": "he isn't getting the yards"}[GROUP[man.position]]
    league.staff_requests.append({
        "why": f"Your head coach would bench {man.position} {man.name} ({why}) and start {back.name}.",
        "team": tid, "pid": man.id,
        "then": {"bench": {"slot": slot, "out": man.id, "in": back.id, "games": found["games"]}}})


def requests(league):
    """[(index in league.staff_requests, request)] of your coach's benching suggestions."""
    return [(i, r) for i, r in enumerate(getattr(league, "staff_requests", None) or [])
            if "bench" in r.get("then", {})]


def answer(league, index, approve):
    """You answered one (season.answer_staff_request). (done, message)."""
    r = league.staff_requests.pop(index)
    d = r["then"]["bench"]
    man, back = league.player(d["out"]), league.player(d["in"])
    if not approve:
        return True, f"{man.name} keeps his job."
    ids = league.depth_charts.get(r["team"], {}).get(d["slot"], [])
    if d["in"] not in ids or d["out"] not in ids:
        return False, "Your depth chart has changed since then: nothing changed."
    _move_up(ids, d["in"], d["out"])
    _log(league, ensure(league), r["team"], d["slot"], d)
    return True, f"{back.name} starts ahead of {man.name}."
