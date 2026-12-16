# owner_goals.py
# Your years get stakes (Dec 16, docs/fun-design.md section 1; FOF8's pillar "you're
# judged"). Rules only: screens/report_card.py draws them.
#
#   1. Every team's owner has a name and a personality: how patient he is (his own
#      dice) and how he is with money (read from his staff budget, staff.py, so a
#      "big spender" really is one). Owners grow old; a family member or a buyer
#      takes over now and then.
#   2. When training camp opens, YOUR owner sets two or three goals for the season,
#      drawn from your team's real situation: last season's results, your roster
#      against the league's as your staff sees it, a young quarterback, last year's
#      defense, next year's payroll, the crowds, the books. The first one is always
#      about winning, and how much he asks depends on how good the team should be: a
#      rebuilding roster is asked to improve, never to win a title.
#   3. The moment the season is over, a report card is written and kept for good: each
#      goal met or not, how he feels about it in his own words, grades for your main
#      moves, and the season's best moments.
#
# What the grades use: ratings as your staff sees them (the ones on your screens), snaps
# played, awards and contracts. Never hidden ratings. Every move is measured against
# what the rest of the league got for the same pick or the same money that year, so a
# grade says how you did against the other 31 teams, not against a fixed table.
#
# AI teams aren't affected by any of this. With "Owner can fire you" off (the default)
# goals only change your owner's mood. With it on, they move the real odds a little
# (fire_factor, used by gm.py), up and down around no effect: an ordinary year of goals
# leaves the odds exactly where the real NFL's are.
#
# Saved as league.owner_goals (a JSON key, like league.awards):
#   "owners": {team: {"name", "born", "since", "patience", "from"}}
#   "now":    this season's goals {"season", "team", "expected", "goals": [...]}
#   "cards":  every season's report card, oldest first
#   "standing": {"team", "v"}: how his goals have gone lately (carries over, fading)

import functools
import math
import random
import re
import statistics

from . import formatting as fmt

# ---- Knobs (PROVISIONAL for Blake; docs/overnight/owner-goals.md) ----------------
# Owners
OWNER_AGE = (69, 10, 42, 89)       # age when a league starts: average, spread, lowest, highest
OWNER_LEAVES = ((75, 0.01), (82, 0.06), (88, 0.15), (200, 0.35))   # yearly odds of a new owner up to this age
                                   # (about one team a year league-wide, roughly the real NFL's pace)
FAMILY_SHARE = 0.65                # he leaves it to his family; otherwise the team is sold
TYPE_CUT = 0.45                    # below this many spreads on both traits he's "Even-handed"
SECOND_CUT = 0.8                   # a second trait this strong is named too
# What he expects (wins in a 17-game season; fitted on real-sim leagues, tools/owner_goals_check.py)
EXPECT_BASE = 8.3                  # an average-looking team (staffs like their own players a little: not 8.5)
EXPECT_LAST = 0.12                 # share of last season's wins above 8.5 he expects to carry over
EXPECT_ROSTER = 1.15               # wins per spread of roster strength (as your staff sees the league)
EXPECT_ROSTER_FIRST = 1.6          # in a new league's first season (startup drafts leave bigger gaps)
EXPECT_SD = 2.5                    # how far a season lands from that
WIN_NOW_PUSH = 0.6                 # a win-now owner asks for this many more wins per spread of impatience
# How many goals
THIRD_GOAL = 0.7                   # odds of a third goal (always at least two)
WEIGHTS = {"main": 1.0, "other": 0.5}    # how much each counts in his mood
# How he feels afterwards (spreads, 0 = as expected)
RESULT_K, RECORD_K, GOAL_K = 0.55, 0.30, 0.75
PLAYOFF_LIFT, FINAL_LIFT, TITLE_LIFT = 0.25, 0.6, 1.6
MOOD_CARRY = 0.25                  # share of last year's mood that lingers
MOOD_WORDS = ((1.6, "Delighted"), (0.6, "Pleased"), (-0.4, "Content"), (-1.1, "Concerned"), (-1.9, "Unhappy"),
              (-99, "Furious"))
# "Owner can fire you" (gm.py): the real odds times this, centered on 1
FIRE_GOAL_K = 0.25                 # a full goal's worth better or worse than expected moves the odds ~25%
FIRE_PATIENCE_K = 0.06             # a spread of patience: ~6% lower odds
FIRE_RANGE = (0.75, 1.30)
STANDING_CARRY = 0.35
# Grades: spreads better than the league -> letter
LETTERS = ((1.7, "A+"), (1.2, "A"), (0.85, "A-"), (0.55, "B+"), (0.2, "B"), (-0.1, "B-"), (-0.4, "C+"),
           (-0.7, "C"), (-1.0, "C-"), (-1.3, "D+"), (-1.7, "D"), (-99, "F"))
PROFIT_STRETCH = 1.06              # the profit goal against camp's forecast (seasons end about 5% above it)
GRADE_WEIGHTS = {"season": 0.40, "draft": 0.20, "startup": 0.20, "signings": 0.15, "contracts": 0.10, "trades": 0.15}
DEAL_MIN = 0.004                   # deals under this share of the cap a year (~$1.2M) aren't graded
SEASON_PLAYS = 62.4                # a team's plays a game (real), for seasons whose box scores are gone
PAST_CLASSES = 3                   # earlier drafts regraded on each card
# ---------------------------------------------------------------------------------


def _salt(league):
    return league.settings.get("salt", "")


def _rng(league, *parts):
    return random.Random("-".join(str(x) for x in ("owner", _salt(league)) + parts))


def _no_trace(fn):
    """Asking a staff for its view of a player notes when it first saw him (evaluation._known_since),
    which changes its later views. Goals and report cards only look: the notes are put back."""
    @functools.wraps(fn)
    def run(league, *args, **kw):
        staff = getattr(league, "staff", None)
        if not staff:
            return fn(league, *args, **kw)
        had, seen = "seen" in staff, dict(staff.get("seen") or {})
        try:
            return fn(league, *args, **kw)
        finally:
            if had:
                staff["seen"] = seen
            else:
                staff.pop("seen", None)
    return run


def _phi(z):
    return 0.5 * (1 + math.erf(z / math.sqrt(2)))


def _plural(n, word):
    return f"{n} {word}{'' if n == 1 else 's'}"


def _rec_text(w, l_, t=0):
    return f"{w}-{l_}" + (f"-{t}" if t else "")


def _games(league):
    return league.settings.get("season_games", 17)


def _link(p):
    """A player in a saved text: the screens turn it into a link (plain() for text)."""
    return f"[[p:{p.id}|{p.position} {p.name}]]"


def _player(league, pid):
    """The player, or None if the league no longer has him."""
    try:
        return league.player(pid)
    except KeyError:
        return None


def plain(text):
    return re.sub(r"\[\[\w:\d+\|(.*?)\]\]", r"\1", text)


# ---------------------------------------------------------------------------
# The owners
# ---------------------------------------------------------------------------

def ensure(league):
    """league.owner_goals with an owner for every team, made for a new league or an older
    save (seeded by the save's salt, so it's the same people every time it loads)."""
    og = getattr(league, "owner_goals", None)
    if not og:
        og = league.owner_goals = {}
    for k, v in (("owners", {}), ("now", None), ("cards", []), ("standing", None), ("mood", None),
                 ("stepped", league.season)):
        og.setdefault(k, v)
    for t in league.teams:
        if str(t.id) not in og["owners"]:
            og["owners"][str(t.id)] = _new_owner(league, t.id)
    return og


def _new_owner(league, tid):
    from . import names
    rng = _rng(league, "new", tid)
    first, last = names.elder(rng)
    m, sd, lo, hi = OWNER_AGE
    age = int(max(lo, min(hi, round(rng.gauss(m, sd)))))
    owned = int(max(0, min(age - 38, rng.expovariate(1 / 18))))
    first_season = league.settings.get("first_season", league.season)      # (an older save: the same man, older)
    return {"name": f"{first} {last}", "born": first_season - age, "since": first_season - owned,
            "patience": round(rng.gauss(0, 1), 3), "from": None}


def _step_owners(league):
    """A new season: now and then an old owner hands the team to his family or sells it."""
    og = ensure(league)
    from . import names
    if og["stepped"] >= league.season:
        return
    og["stepped"] = league.season
    for t in league.teams:
        o = og["owners"][str(t.id)]
        rng = _rng(league, "step", league.season, t.id)
        age = league.season - o["born"]
        if rng.random() >= next(p for top, p in OWNER_LEAVES if age <= top):
            continue
        first, last = names.elder(rng)
        family = rng.random() < FAMILY_SHARE
        if family:
            last = o["name"].split(" ", 1)[1]
            born = o["born"] + rng.randint(24, 34)
        else:
            born = league.season - rng.randint(44, 66)
        og["owners"][str(t.id)] = {"name": f"{first} {last}", "born": born, "since": league.season,
                                   "patience": round(rng.gauss(0, 1), 3),
                                   "from": [o["name"], "family" if family else "sale"]}


TYPE_TEXT = {
    "Patient": "Gives his people time and likes young players.",
    "Win-now": "Wants results this year, every year.",
    "Big spender": "Pays for a top staff and full houses, and expects something for it.",
    "Careful with money": "Watches the payroll and the books.",
    "Even-handed": "No strong leanings: win, and run a sound business.",
}


def traits(league, tid):
    """(patience, free with money) in spreads, 0 = an average owner. Money comes from the
    staff budget he already sets (staff.py), so what's written about him is true."""
    o = ensure(league)["owners"][str(tid)]
    money = 0.0
    st = getattr(league, "staff", None)
    if st:
        from . import staff as SF
        money = (st.get("owner", {}).get(str(tid), 1.0) - 1.0) / SF.BUDGET_SD
    return o["patience"], money


def owner(league, tid):
    """Everything a screen may show: {"name", "age", "since", "types": [...], "type", "about", "from"}."""
    o = ensure(league)["owners"][str(tid)]
    pat, money = traits(league, tid)
    lean = sorted((("Patient" if pat > 0 else "Win-now", abs(pat)),
                   ("Big spender" if money > 0 else "Careful with money", abs(money))), key=lambda x: -x[1])
    types = [lean[0][0]] if lean[0][1] >= TYPE_CUT else ["Even-handed"]
    if lean[1][1] >= SECOND_CUT:
        types.append(lean[1][0])
    came = ""
    if o.get("from"):
        came = (f"took over from {o['from'][0]}, his family's owner before him" if o["from"][1] == "family"
                else f"bought the team from {o['from'][0]}")
    return {"name": o["name"], "age": league.season - o["born"], "since": o["since"], "types": types,
            "type": types[0] + (f", {types[1].lower()}" if len(types) > 1 else ""),
            "about": " ".join(TYPE_TEXT[t] for t in types), "from": came}


# ---------------------------------------------------------------------------
# What he can expect: last season and the roster
# ---------------------------------------------------------------------------

STRENGTH_WEIGHT = {"QB": 4.0, "FB": 0.2, "K": 0.4, "P": 0.2, "LS": 0.0}    # (the rest 1 a starter)


def roster_strength(league, view):
    """{team: spreads above the league's average roster}: each team's best players at every
    starting spot, rated as `view`'s staff sees them (what your screens show)."""
    from . import evaluation as EV
    from .trades import STARTERS
    by = {}
    for p in league.players:
        tid = league.rosters.get(p.id)
        if tid is None:
            r = getattr(league, "reserve", {}).get(p.id)
            tid = r["team"] if r else None
        if tid is not None:
            by.setdefault((tid, p.position), []).append(EV.overall(league, view, p))
    total = {t.id: 0.0 for t in league.teams}
    for pos, n in STARTERS.items():
        w = STRENGTH_WEIGHT.get(pos, 1.0)
        if not w:
            continue
        for k in range(n):
            vals = {}
            for t in league.teams:
                v = sorted(by.get((t.id, pos), ()), reverse=True)
                vals[t.id] = v[k] if k < len(v) else 30.0
            m, sd = statistics.mean(vals.values()), statistics.pstdev(vals.values()) or 1.0
            for tid, v in vals.items():
                total[tid] += w * (v - m) / sd
    m, sd = statistics.mean(total.values()), statistics.pstdev(total.values()) or 1.0
    return {tid: (v - m) / sd for tid, v in total.items()}


def _last(league, tid):
    return next((r for r in reversed(league.team_history) if r["team"] == tid
                 and r["season"] == league.season - 1), None)


def _wins17(r):
    g = r["w"] + r["l"] + r["t"]
    return (r["w"] + 0.5 * r["t"]) * 17 / g if g else 8.5


def expected_wins(league, tid, strength=None):
    """Wins (of 17) a fair owner would expect from this team this season."""
    s = (strength or roster_strength(league, tid))[tid]
    last = _last(league, tid)
    carry = EXPECT_LAST * (_wins17(last) - 8.5) if last else 0.0
    return max(2.5, min(14.0, EXPECT_BASE + carry + (EXPECT_ROSTER if last else EXPECT_ROSTER_FIRST) * s))


# ---------------------------------------------------------------------------
# Setting the goals
# ---------------------------------------------------------------------------

def _goal(kind, text, p, main=False, **kw):
    return {"kind": kind, "text": text, "p": round(max(0.05, min(0.95, p)), 2), "main": main, **kw}


def _main_goal(league, tid, exp_, push, rng):
    """The football goal: how much he asks follows how good the team should be."""
    last = _last(league, tid)
    G = _games(league)
    ask = exp_ + push
    res = (last.get("result") or "") if last else ""
    deep = res.startswith("Won") or "Glory Bowl" in res or "conference" in res

    def p_wins(n):
        return _phi((exp_ * G / 17 - n + 0.5) / EXPECT_SD)
    if ask >= 11.6 and deep:
        return _goal("glory_bowl", "Reach the Glory Bowl", _phi((exp_ - 14.5) / 3.2), True)
    if ask >= 10.9:
        return _goal("playoff_win", "Win a playoff game", _phi((exp_ - 12.0) / 3.2), True)
    if ask >= 9.4:
        if last and last.get("div_rank", 4) <= 2 and not last.get("div_rank") == 1 and rng.random() < 0.5:
            return _goal("division", "Win the division", _phi((exp_ - 10.7) / 3.0), True)
        return _goal("playoffs", "Make the playoffs", _phi((exp_ - 8.9) / EXPECT_SD), True)
    if ask >= 8.3:
        n = G // 2 + 1
        return _goal("wins", f"Finish with a winning record ({n} wins or more)", p_wins(n), True, n=n, winning=True)
    if last and _wins17(last) < 8 and last["w"] + 1 <= round(exp_ + 1.5):
        n = max(last["w"] + 1, min(round(exp_ * G / 17), last["w"] + 4), 4)
        return _goal("wins", f"Improve on last year's {_rec_text(last['w'], last['l'], last['t'])}: win at least "
                             f"{n} games", p_wins(n), True, n=n)
    n = max(4, round(exp_ * G / 17 - 0.4))
    if n == G // 2 + 1:
        return _goal("wins", f"Finish with a winning record ({n} wins or more)", p_wins(n), True, n=n, winning=True)
    return _goal("wins", ("Stay competitive while you build: win" if n <= 6 else "Win") + f" at least {n} games",
                 p_wins(n), True, n=n)


def _rank_last(league, key, tid, low_is_good):
    """Where last season's points per game ranked (1 = best), or None."""
    rows = [r for r in league.team_history if r["season"] == league.season - 1]
    if len(rows) < len(league.teams):
        return None
    vals = sorted(rows, key=lambda r: (r[key] / max(1, r["w"] + r["l"] + r["t"])) * (1 if low_is_good else -1))
    return next(i for i, r in enumerate(vals, start=1) if r["team"] == tid)


def _young_qb(league, tid):
    """(player, is he your best quarterback) for a quarterback worth building around, or None."""
    from . import scale
    from datetime import date
    qbs = [p for p in league.players if p.position == "QB" and league.rosters.get(p.id) == tid]
    if not qbs:
        return None
    now = {p.id: scale.seen(league, p, viewer=tid) for p in qbs}
    pot = {p.id: scale.seen(league, p, "potential", viewer=tid) for p in qbs}
    best = max(qbs, key=lambda p: now[p.id])
    kids = [p for p in qbs if p.experience <= 3 and p.age(date(league.season, 9, 1)) < 26
            and pot[p.id] >= 55 and pot[p.id] - now[p.id] >= 4]
    if not kids:
        return None
    kid = max(kids, key=lambda p: pot[p.id])
    return kid, kid.id == best.id, now[best.id] - now[kid.id]


def _last_rating(league, pid):
    """(passer rating, attempts) last season, or (None, 0)."""
    from . import stats as ST
    lines = [r["stats"] for r in league.career if r["pid"] == pid and r["season"] == league.season - 1
             and r["phase"] == ST.REGULAR]
    if not lines:
        return None, 0
    t = ST.add_up(lines)
    att = ST.pass_att(t)
    return (ST.derived(t)["rating"] if att else None), att


def _out_long(league, pid, weeks=4):
    from . import season as SE
    inj = league.injuries.get(pid)
    left = inj.get("weeks", 0) if inj else 0
    if inj and SE.in_preseason(league):
        left -= max(0, SE.PRESEASON_WEEKS - league.pre_week)
    return left >= weeks


def _other_goals(league, tid, exp_, pat, money, rng):
    """Every other goal that makes sense for this team now: [(weight, goal)]."""
    out = []
    S, G = league.season, _games(league)
    # A young quarterback (patient owners and rebuilding teams most of all).
    qb = _young_qb(league, tid)
    if qb and not _out_long(league, qb[0].id):
        p, first, gap = qb
        if first:
            starts = 12 if G >= 17 else 11
            before, att = _last_rating(league, p.id)
            target = 80 if p.experience == 0 else 84
            if before and att >= 200:
                target = int(5 * round(min(95, max(target, before + 1)) / 5))
            else:
                target = int(5 * round(target / 5))
            out.append((2.6 + 0.6 * max(0, pat), _goal(
                "qb", f"Develop {_link(p)}: start him at least {starts} games, with a passer rating of {target} or "
                      "better", 0.57, pid=p.id, starts=starts, rating=target)))
        elif exp_ < 8.5 and gap <= 8:
            out.append((1.8 + 0.8 * max(0, pat), _goal(
                "qb", f"Give {_link(p)} a real look: start him at least 6 games", 0.45, pid=p.id, starts=6,
                rating=None)))
    # This year's first-round pick should play.
    for d in league.draft_history:
        if d["season"] != S or d["team"] != tid or d["round"] != 1:
            continue
        p = _player(league, d["pid"])
        if p is None or p.position in ("QB", "K", "P", "LS") or league.rosters.get(p.id) != tid \
                or _out_long(league, p.id):
            continue
        out.append((1.0 + 0.5 * max(0, pat) + (0.6 if exp_ < 8 else 0), _goal(
            "rookie", f"Play your first-round pick: {_link(p)} on the field for at least half of his unit's snaps",
            0.68, pid=p.id, share=0.5)))
    # Last year's weak side of the ball.
    for kind, key, low, name in (("defense", "pa", True, "Fix the defense"), ("offense", "pf", False, "Fix the offense")):
        rank = _rank_last(league, key, tid, low)
        if rank and rank >= 23:
            words = "points allowed" if low else "scoring"
            out.append((1.3 + 0.1 * (rank - 23), _goal(
                kind, f"{name}: finish in the top 20 in {words} (last year: {fmt_rank(rank)})", 0.46 if low else 0.38, rank=20)))
    # The division.
    if exp_ >= 7.3:
        n = 4 if exp_ >= 9 else 3
        out.append((0.7, _goal("division_games", f"Win at least {n} of your 6 division games",
                               _phi((6 * (0.5 + (exp_ - 8.5) / 17) - n + 0.5) / 1.3), n=n)))
    # Next year's payroll.
    from . import contracts as C
    cap1 = C.cap_for(league, S + 1)
    share = C.commitments(league, tid, S + 1) / cap1
    if share >= 0.78:
        top = round((share - 0.04) * cap1 / 1000) * 1000
        out.append((0.8 + 3.0 * (share - 0.78) + 1.0 * max(0, -money), _goal(
            "payroll", f"Get next year's payroll under {fmt.money(top)} by the end of the season "
                       f"({fmt.money(share * cap1)} was committed in training camp)", 0.45, top=top)))
    # The crowds and the books.
    if getattr(league, "finances", None):
        from . import finances as F
        cap_ = F.stadium(league, tid)["capacity"]
        before = F.attendance(league, tid, S - 1)["fill"] if S - 1 in league.finances.get("books", {}) else None
        seen = F.forecast(league, tid)["attendance"] / cap_
        base = seen if before is None else 0.5 * before + 0.5 * seen
        if base < 0.975:
            want = min(98, math.floor(100 * base) + 2)
            out.append((0.9 + 0.5 * max(0, money), _goal(
                "fill", f"Fill the stadium: sell at least {want}% of the seats" + (
                    f" (last year: {math.floor(100 * before)}%)" if before else ""), 0.40, share=want / 100)))
        line = F.books(league, tid)["lines"]["profit"] + _camp_pay(league, tid)
        if line > 0.06 * F.cap_k(league):
            want = max(5000, 5000 * round(line * PROFIT_STRETCH / 5000))
            out.append((0.6 + 1.0 * max(0, -money), _goal(
                "profit", f"Turn a profit of at least {fmt.money(want)}", 0.50, profit=want)))
    return out


def _camp_pay(league, tid):
    """In camp the projected books still pay all 90 men: the salaries of those who won't make the
    53 (the cheapest), less a practice squad's, so the profit goal isn't a gift ($K)."""
    from . import contracts as C
    from . import season as SE
    if not SE.in_preseason(league):
        return 0
    pay = sorted((C.cap_hit(league, league.contracts[pid], league.season) - y["bonus"]
                  for pid, t in league.rosters.items() if t == tid and pid in league.contracts
                  for y in league.contracts[pid]["years"] if y["season"] == league.season), reverse=True)
    return max(0, sum(pay[53:]) - 0.014 * C.cap_for(league, league.season))


@_no_trace
def make_goals(league, tid, strength=None):
    """This season's goals for a team: {"season", "team", "expected", "goals": [...]}. Same
    team, same season, same save: the same goals."""
    pat, money = traits(league, tid)
    rng = _rng(league, "goals", league.season, tid)
    exp_ = expected_wins(league, tid, strength)
    push = max(-1.2, min(1.2, -WIN_NOW_PUSH * pat))
    goals = [_main_goal(league, tid, exp_, push, rng)]
    pool = _other_goals(league, tid, exp_, pat, money, rng)
    # (a goal he set last year comes up half as often, so seasons differ)
    old = {g["kind"] for c in (getattr(league, "owner_goals", None) or {}).get("cards", ())[-1:]
           if c["team"] == tid for g in c["goals"]}
    pool = [(w * (0.5 if g["kind"] in old else 1.0), g) for w, g in pool]
    want = 2 + (rng.random() < THIRD_GOAL) - 1
    while pool and len(goals) < 1 + want:
        _w, g = rng.choices(pool, weights=[w for w, _g in pool])[0]
        goals.append(g)
        group = {"defense": "unit", "offense": "unit", "fill": "books", "profit": "books", "payroll": "books",
                 "qb": "kid", "rookie": "kid"}
        pool = [(w, x) for w, x in pool if group.get(x["kind"], x["kind"]) != group.get(g["kind"], g["kind"])]
    return {"season": league.season, "team": tid, "expected": round(exp_, 1), "goals": goals}


@_no_trace
def season_starts(league):
    """Training camp opens (season.start_season): owners a year older, and your owner's
    goals for the season."""
    ensure(league)
    _step_owners(league)
    set_goals(league)


@_no_trace
def set_goals(league):
    """Your owner's goals, if this season has none yet (a new season, a new team of yours,
    or a save from before goals existed, up to the middle of the season)."""
    from . import season as SE
    og = ensure(league)
    tid = league.user_team_id
    now = og.get("now")
    if now and now["season"] == league.season and now["team"] == tid:
        return now
    early = SE.in_preseason(league) or (SE.in_regular_season(league) and league.week <= _games(league) // 2)
    if tid is None or not early:
        return None
    og["now"] = make_goals(league, tid)
    return og["now"]


def current(league):
    """This season's goals for your team, or None (the offseason, a late start)."""
    now = (getattr(league, "owner_goals", None) or {}).get("now")
    if now and now["season"] == league.season and now["team"] == league.user_team_id:
        return now
    return None


# ---------------------------------------------------------------------------
# How a goal is going
# ---------------------------------------------------------------------------

def fmt_rank(n):
    return f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


STATUS_WORDS = {"met": "Met", "missed": "Missed", "on": "On track", "behind": "Behind", "open": "Not started",
                "void": "Set aside"}


@_no_trace
def judge(league, tid, g):
    """(status, words) of one goal right now. status: met / missed (settled), on / behind (so
    far), open (too early to say), void (he sets it aside: the player was hurt or left hurt)."""
    from . import playoffs as po
    from . import season as SE
    over = SE.season_over(league)
    post = over or SE.in_playoffs(league)
    G = _games(league)
    k = g["kind"]
    recs = SE.records(league)
    r = recs[tid]
    done = r["w"] + r["l"] + r["t"]
    so_far = _rec_text(r["w"], r["l"], r["t"])

    def pace(now, need, settled=False):
        """Counting toward a number by the end of the regular season."""
        if now >= need:
            return "met"
        if settled or post:
            return "missed"
        if done < 3:
            return "open"
        return "on" if now >= need * done / G - 0.5 else "behind"

    if k == "wins":
        st = pace(r["w"], g["n"], r["w"] + (G - done) < g["n"])
        return st, f"{so_far}" + (f", {_plural(g['n'] - r['w'], 'win')} to go" if st in ("on", "behind") else "")
    if k == "division_games":
        w, l_, t = r["div"]
        st = "met" if w >= g["n"] else "missed" if post or w + (6 - w - l_ - t) < g["n"] else \
            "open" if w + l_ + t == 0 else "on" if w >= l_ else "behind"
        return st, f"{_rec_text(w, l_, t)} in the division"
    if k in ("playoffs", "division", "playoff_win", "glory_bowl"):
        if not post:
            if done < 4:
                return "open", f"{so_far} so far" if done else "The season hasn't started"
            seeds = po.seeds(league)
            seed = next((ids.index(tid) + 1 for ids in seeds.values() if tid in ids), None)
            ok = seed is not None and (k != "division" or seed <= 4)
            return ("on" if ok else "behind"), (f"{so_far}, " + (f"the {fmt_rank(seed)} seed if the season ended today"
                                                                 if seed else "outside the playoff places"))
        seed = po.seed_of(league, tid)
        if seed is None:
            return "missed", f"{so_far}, missed the playoffs"
        if k == "playoffs":
            return "met", f"{so_far}, the {fmt_rank(seed)} seed"
        if k == "division":
            return ("met" if seed <= 4 else "missed"), f"{so_far}, " + ("division champions" if seed <= 4 else
                                                                       f"a wild card (the {fmt_rank(seed)} seed)")
        games = [x for x in league.playoffs if x["played"] and tid in (x["home"], x["away"])]
        won = sum(1 for x in games if po.winner(x) == tid)
        out = any(po.loser(x) == tid for x in games)
        if k == "playoff_win":
            if won:
                return "met", f"won {_plural(won, 'playoff game')}"
            return ("missed" if out or over else "on"), ("lost the first one" if out else f"in, as the {fmt_rank(seed)} seed")
        final = any(x["week"] == 5 and tid in (x["home"], x["away"]) for x in league.playoffs)
        if final:
            return "met", "won it" if po.champion(league) == tid else ("lost the game" if over else "you're in it")
        return ("missed" if out or over else "on"), (SE.playoff_result(league, tid).lower() if out else "still alive")
    if k in ("defense", "offense"):
        if done < 3:
            return "open", "Too early to say"
        key, sign = ("pa", 1) if k == "defense" else ("pf", -1)
        rate = {t: x[key] / max(1, x["w"] + x["l"] + x["t"]) for t, x in recs.items()}
        rank = 1 + sum(1 for t, v in rate.items() if sign * v < sign * rate[tid])
        ok = rank <= g["rank"]
        return (("met" if ok else "missed") if post else ("on" if ok else "behind")), (
            f"{fmt_rank(rank)} ({rate[tid]:.1f} points a game)")
    if k == "qb":
        return _judge_qb(league, tid, g, done, post, G)
    if k == "rookie":
        p = league.player(g["pid"])
        share = _share_with(league, p.id, tid)
        missed = _games_hurt(league, p.id)
        words = f"{round(100 * share)}% of the snaps"
        if share >= g["share"] and post:
            return "met", words
        if missed >= 5 and share < g["share"]:
            return "void", f"{words}; he missed {missed} games hurt"
        if post:
            return "missed", words + ("" if league.rosters.get(p.id) == tid else "; he's no longer on the team")
        if done < 3:
            return "open", "Too early to say"
        return ("on" if share >= g["share"] - 0.03 else "behind"), words
    if k == "payroll":
        from . import contracts as C
        now = C.commitments(league, tid, league.season + 1)
        ok = now <= g["top"]
        return (("met" if ok else "missed") if over else ("on" if ok else "behind")), f"{fmt.money(now)} committed"
    if k == "fill":
        from . import finances as F
        a = F.attendance(league, tid)
        if not a["games"]:
            return "open", "No home games yet"
        ok = a["fill"] >= g["share"]
        left = F.books(league, tid).get("games_left", 0)
        words = f"{100 * a['fill']:.1f}% of the seats sold"
        return (("met" if ok else "missed") if post or not left else ("on" if ok else "behind")), words
    if k == "profit":
        from . import finances as F
        v = F.books(league, tid)["lines"]["profit"]
        ok = v >= g["profit"]
        if over:
            return ("met" if ok else "missed"), f"{'a profit of' if v >= 0 else 'a loss of'} {fmt.money(abs(v))}"
        cuts = _camp_pay(league, tid)
        v += cuts
        return (("on" if v >= g["profit"] * 0.93 else "behind"),
                f"heading for about {fmt.money(v)}" + (" after the final cuts" if cuts else ""))
    return "void", ""


def _judge_qb(league, tid, g, done, post, G):
    from . import stats as ST
    p = league.player(g["pid"])
    starts = _qb_starts(league, p.id, tid)
    s = ST.player_totals(league).get(p.id) or {}
    att = ST.pass_att(s) if s else 0
    rating = ST.derived(s)["rating"] if att else None
    words = _plural(starts, "start") + (f", {rating:.1f} passer rating" if rating is not None else "")
    hurt = _games_hurt(league, p.id)
    if g["rating"] and starts and not att:
        return "void", words                      # (test leagues with made-up games keep no passing stats)
    if starts >= g["starts"] and (not g["rating"] or post):
        return ("met" if not g["rating"] or rating >= g["rating"] else "missed"), words
    if starts + hurt >= g["starts"] and starts < g["starts"] and hurt >= 3 and (post or starts + G - done < g["starts"]):
        return "void", f"{words}; he missed {hurt} games hurt"
    if post or starts + (G - done) < g["starts"]:
        return "missed", words + ("" if league.rosters.get(p.id) == tid else "; he's no longer on the team")
    if done < 3:
        return "open", "Too early to say"
    ok = starts >= g["starts"] * done / G - 0.5 and (not g["rating"] or (rating or 0) >= g["rating"])
    return ("on" if ok else "behind"), words


def _unit_boxes(league, tid):
    """[(box score, which side the team was)] of its regular-season games."""
    out = []
    for g in league.schedule:
        if g["played"] and tid in (g["home"], g["away"]) and g["id"] in league.boxes:
            out.append((league.boxes[g["id"]], 0 if g["home"] == tid else 1))
    return out


def _share_with(league, pid, tid):
    """His share of this team's snaps this regular season (his unit's)."""
    off = def_ = ours = theirs = 0
    for box, side in _unit_boxes(league, tid):
        line = box["players"].get(str(pid))
        ours += box["team"][side].get("plays", 0)
        theirs += box["team"][1 - side].get("plays", 0)
        if line and line["team"] == tid:
            off += line.get("off_snaps", 0)
            def_ += line.get("def_snaps", 0)
    return max(off / ours if ours else 0, def_ / theirs if theirs else 0)


def _qb_starts(league, pid, tid):
    """Games he played at least half of the offense's snaps in (the game keeps no 'started')."""
    n = 0
    for box, side in _unit_boxes(league, tid):
        line = box["players"].get(str(pid))
        if line and line["team"] == tid and line.get("off_snaps", 0) >= 0.5 * box["team"][side].get("plays", 1):
            n += 1
    return n


def _games_hurt(league, pid, season=None):
    """About how many games he has missed hurt this season, counting an injury he has now only
    as far as it has gone."""
    from . import season as SE
    season = league.season if season is None else season
    n = 0
    for r in league.injury_history:
        if r["pid"] != pid or r["season"] != season or not r.get("weeks"):
            continue
        label = str(r.get("game", ""))
        m = re.match(r"(Preseason week|Week) (\d+)", label)
        # (weeks before week 1 don't cost games)
        start = (int(m.group(2)) - (5 if m.group(1) != "Week" else 0)) if m else -4 if "amp" in label else 18
        n += max(0, min(_games(league) + 1, start + r["weeks"]) - max(0, start))
    if season == league.season and SE.in_regular_season(league):
        n = min(n, max(0, league.week - 1))
    return min(_games(league), n)


# ---------------------------------------------------------------------------
# Grades for your moves
# ---------------------------------------------------------------------------

def letter(z):
    return next(g for cut, g in LETTERS if z >= cut)


class _Season:
    """What every player did this season, for the grades: share of the snaps, his rating as
    your staff sees him, honors. One number per player (value): a full season of good play
    is about 1."""

    def __init__(self, league, view):
        from . import season as SE
        from . import stats as ST
        self.league, self.view = league, view
        self.share = SE.snap_shares(league)
        self.tot = ST.player_totals(league)
        self.honors = {}
        from . import awards as A
        A.ensure(league)
        a = league.awards
        for rows, lift in ((a["pro_bowl"], 0.15), (a["all_pro"], 0.25), (a["season"], 0.35)):
            for r in rows:
                if rows is a["pro_bowl"] and not A.played_pro_bowl(r):
                    continue
                key = (r["pid"], r["season"])
                self.honors[key] = min(0.6, self.honors.get(key, 0) + lift)
        self._past = None
        self._rating = {}

    def rating(self, p):
        if p.id not in self._rating:
            from . import scale
            self._rating[p.id] = scale.seen(self.league, p, viewer=self.view)
        return self._rating[p.id]

    def part(self, p):
        """His share of the season's work (kickers and the like: games, at a smaller job)."""
        if p.position in ("K", "P", "LS"):
            return 0.35 * min(1.0, (self.tot.get(p.id) or {}).get("gp", 0) / _games(self.league))
        return min(1.0, self.share.get(p.id, 0.0))

    def past_part(self, p, season):
        if season == self.league.season:
            return self.part(p)
        from . import stats as ST
        if self._past is None:
            self._past = {}
            for r in self.league.career:
                if r["phase"] == ST.REGULAR:
                    d = self._past.setdefault((r["pid"], r["season"]), [0, 0, 0])
                    s = r["stats"]
                    d[0] += s.get("off_snaps", 0)
                    d[1] += s.get("def_snaps", 0)
                    d[2] += s.get("gp", 0)
        d = self._past.get((p.id, season))
        if not d:
            return 0.0
        G = _games(self.league)
        if p.position in ("K", "P", "LS"):
            return 0.35 * min(1.0, d[2] / G)
        return min(1.0, max(d[0], d[1]) / (SEASON_PLAYS * G))

    def value(self, p, since=None):
        """How much he has given his team(s) since a season (this one by default), a season."""
        S = self.league.season
        since = S if since is None else since
        r = max(0.0, min(1.2, (self.rating(p) - 25) / 55))
        years = range(since, S + 1)
        part = sum(self.past_part(p, y) for y in years) / len(years)
        honor = sum(self.honors.get((p.id, y), 0) for y in years) / len(years)
        here = p.retired is None and (p.id in self.league.rosters or p.id in self.league.reserve)
        return part * (0.35 + 0.65 * r) + (0.30 if here else 0.10) * r + honor


def _around(points, x, width):
    """What the rest got near x: (average, spread) of the (x, value) points, nearest counting most."""
    sw = sv = 0.0
    ws = []
    for a, v in points:
        w = math.exp(-0.5 * ((a - x) / width) ** 2)
        ws.append((w, v))
        sw += w
        sv += w * v
    if sw < 1e-9:
        vs = [v for _a, v in points]
        return statistics.mean(vs), statistics.pstdev(vs) or 0.15
    m = sv / sw
    var = sum(w * (v - m) ** 2 for w, v in ws) / sw
    return m, max(0.10, math.sqrt(var))


VERDICTS = ((1.0, "Steal"), (0.4, "Better than expected"), (-0.5, "As expected"), (-1.1, "Below what you paid for"),
            (-99, "Disappointing"))


def _verdict(z, draft=False):
    w = next(v for cut, v in VERDICTS if z >= cut)
    if draft and w.startswith("Below"):
        return "Below average so far"
    return w


def _year_words(sn, p, since=None):
    """'62% of the snaps, 14 games' for the card."""
    L = sn.league
    since = L.season if since is None else since
    if since < L.season:
        n = L.season - since + 1
        part = sum(sn.past_part(p, y) for y in range(since, L.season + 1)) / n
        if p.position in ("K", "P", "LS"):
            return f"rated {sn.rating(p)}"
        return f"rated {sn.rating(p)}, {round(100 * part)}% of the snaps over {n} seasons"
    gp = int((sn.tot.get(p.id) or {}).get("gp", 0))
    if not gp:
        return f"rated {sn.rating(p)}, didn't play"
    if p.position in ("K", "P", "LS"):
        return f"rated {sn.rating(p)}, {_plural(gp, 'game')}"
    return f"rated {sn.rating(p)}, {_plural(gp, 'game')}, {round(100 * sn.part(p))}% of the snaps"


def _against_league(by_team, tid):
    """A team's score among the others: by_team {team: [(weight, spreads better than expected)]}
    -> spreads better than the average team. (Averages of many moves bunch up, so each team's
    is first stretched back to the size of one move: a nine-pick class can still earn an A.)"""
    score = {t: sum(w * z for w, z in rows) / math.sqrt(sum(w * w for w, _z in rows))
             for t, rows in by_team.items() if rows}
    if tid not in score:
        return None
    if len(score) < 8:
        return score[tid]
    m, sd = statistics.mean(score.values()), statistics.pstdev(score.values())
    return (score[tid] - m) / max(0.6, sd)


class _Curve:
    """_around worked out at 60 points and read in between (a startup draft has 1,696 picks)."""

    def __init__(self, points, width):
        lo, hi = min(x for x, _v in points), max(x for x, _v in points)
        self.lo, self.step = lo, max(1e-6, (hi - lo) / 59)
        self.at = [_around(points, lo + i * self.step, width) for i in range(60)]

    def __call__(self, x):
        f = max(0.0, min(58.999, (x - self.lo) / self.step))
        i = int(f)
        (m0, s0), (m1, s1) = self.at[i], self.at[i + 1]
        return m0 + (m1 - m0) * (f - i), s0 + (s1 - s0) * (f - i)


def grade_draft(sn, tid, season):
    """A draft class graded against every other pick made around the same spots, by what
    they've all done since."""
    L = sn.league
    picks = [d for d in L.draft_history if d["season"] == season]
    mine = [d for d in picks if d["team"] == tid]
    if not mine:
        return None
    return _grade_picks(sn, [(d["pick"], d["team"], d["pid"]) for d in picks], tid, season,
                        "draft", f"{season} draft", lambda n: f"pick {n}")


def grade_startup(sn, tid):
    """Your startup draft (a new league's first season only)."""
    L = sn.league
    rows = L.settings.get("startup_picks")
    if not rows or L.season != L.settings.get("first_season"):
        return None
    return _grade_picks(sn, [tuple(r) for r in rows], tid, L.season, "startup", "Startup draft",
                        lambda n: f"pick {n}", best=6)


def _grade_picks(sn, picks, tid, season, key, label, where, best=None):
    L = sn.league
    rows = []
    for n, team, pid in sorted(picks):
        p = _player(L, pid)
        if p is not None:
            rows.append((math.log(n + 4), n, team, p, sn.value(p, season)))
    if len(rows) < 8:
        return None
    curve = _Curve([(x, v) for x, _n, _t, _p, v in rows], 0.30)
    by_team, items = {}, []
    for x, n, team, p, v in rows:
        m, sd = curve(x)
        z = (v - m) / sd
        hurt = _games_hurt(L, p.id) if season == L.season and z < 0 else 0
        by_team.setdefault(team, []).append(((n + 4) ** -0.45 * (0.5 if hurt >= 8 else 1.0), z))
        if team == tid:
            items.append({"pid": p.id, "text": f"{where(n)}: {_year_words(sn, p, season)}",
                          "note": f"Hurt: missed {hurt} games" if hurt >= 8 else _verdict(z, True), "z": round(z, 2)})
    z = _against_league(by_team, tid)
    if z is None:
        return None
    if best and len(items) > best:
        keep = sorted(items, key=lambda i: -i["z"])
        items = keep[:best - 2] + keep[-2:]
    return {"key": key, "label": label, "grade": letter(z), "z": round(z, 2), "items": items, "season": season,
            "summary": _summary(z, "draft")}


def _price_level(L):
    """{position: what a starter there earns a year ($K)}: prices are compared position by position."""
    from .trades import STARTERS
    by = {}
    for pid, c in L.contracts.items():
        if pid in L.rosters and c["kind"] not in ("practice", "futures"):
            by.setdefault(L.player(pid).position, []).append(c["apy"])
    return {pos: statistics.mean(sorted(v, reverse=True)[:32 * STARTERS.get(pos, 1)]) for pos, v in by.items()}


def _season_deals(sn):
    """This league year's market deals worth grading, every team: [(entry, player, price point, value)]."""
    if hasattr(sn, "_deals"):
        return sn._deals
    L = sn.league
    level = _price_level(L)
    last = {}
    for e in L.contract_log:
        if e["season"] == L.season and e["kind"] in ("veteran", "extension", "tag") and e["apy_share"] >= DEAL_MIN:
            last[(e["pid"], e["team"], bool(e["new_team"]))] = e
    out = []
    for e in last.values():
        p = _player(L, e["pid"])
        if p is None or not level.get(p.position):
            continue
        out.append((e, p, math.log(e["apy"] / level[p.position]), sn.value(p)))
    sn._deals = out
    return out


def _grade_deals(sn, tid, new_team):
    """(score, items) of a team's deals this league year: with players from elsewhere
    (new_team) or its own."""
    deals = _season_deals(sn)
    if len(deals) < 8:
        return None, []
    curve = _Curve([(x, v) for _e, _p, x, v in deals], 0.45)
    by_team, items = {}, []
    for e, p, x, v in sorted(deals, key=lambda d: -d[0]["apy"]):
        if bool(e["new_team"]) != new_team:
            continue
        m, sd = curve(x)
        z = (v - m) / sd
        hurt = _games_hurt(sn.league, p.id) if z < 0 else 0
        by_team.setdefault(e["team"], []).append((e["apy"] ** 0.5 * (0.5 if hurt >= 8 else 1.0), z))
        if e["team"] == tid:
            kind = "franchise tag, " if e["kind"] == "tag" else ""
            items.append({"pid": p.id, "text": f"{kind}{fmt.money(e['apy'])} a year for {_plural(e['years'], 'year')}: "
                                               f"{_year_words(sn, p)}",
                          "note": f"Hurt: missed {hurt} games" if hurt >= 8 else _verdict(z), "z": round(z, 2)})
    return _against_league(by_team, tid), items


def grade_signings(sn, tid):
    z, items = _grade_deals(sn, tid, True)
    if z is None:
        return None
    return {"key": "signings", "label": "Free agent signings", "grade": letter(z), "z": round(z, 2),
            "items": items[:8], "more": max(0, len(items) - 8), "summary": _summary(z, "signings")}


def grade_contracts(sn, tid):
    """Deals for your own players, with a nudge for dead money (players you paid to leave)."""
    from . import contracts as C
    from . import gm as G
    L = sn.league
    z, items = _grade_deals(sn, tid, False)
    dead = {t.id: C.charges(L, t.id, L.season) for t in L.teams}
    avg, sd = statistics.mean(dead.values()), statistics.pstdev(dead.values()) or 1.0
    y = G.you(L) if getattr(L, "staff", None) else None
    yours = bool(y and y.get("since", L.season) < L.season and L.season > L.settings.get("first_season", L.season))
    if z is None:
        return None
    if yours:
        z = 0.9 * z - 0.35 * (dead[tid] - avg) / sd
    return {"key": "contracts", "label": "Contracts for your own players", "grade": letter(z), "z": round(z, 2),
            "items": items[:8], "more": max(0, len(items) - 8),
            "summary": _summary(z, "contracts") + f" Dead money on this year's cap: {fmt.money(dead[tid])} "
                                                  f"(an average team: {fmt.money(avg)})."}


def grade_trades(sn, tid):
    """This league year's trades: what came in against what went out, by what everyone has
    done since and what they and the picks are worth now."""
    from . import draft as D
    from . import trades as T
    L = sn.league
    S = L.season
    if not getattr(L, "trades", None):
        return None
    ctx = T._ctx(L)
    entries = T.log(L, S, tid)
    total = size = 0.0
    items = []
    drafted = {(d["season"], d["pick"]): d["pid"] for d in L.draft_history}
    later = {}
    for e in T.log(L, S):
        for side in e["gave"].values():
            for pid in side["players"]:
                later.setdefault(pid, []).append(e["id"])

    def player_points(e, pid, team):
        """Play this season for the team that got him, plus the years still under contract."""
        p = _player(L, pid)
        if p is None:
            return 0.0
        score = ctx.proj(sn.view, p, 5)
        m = re.match(r"Week (\d+)", str(e.get("when", "")))
        left = 1.0 if not m else max(0.0, 1 - int(m.group(1)) / (_games(L) + 1))
        info = (e.get("info") or {}).get(str(pid)) or {}
        pay = max(0.0, info.get("cap", 0.0) - ctx.minimum) * left
        v = min(left, _share_with(L, pid, team) / 0.85) * ctx.worth(p.position, score[0]) - pay
        c = L.contracts.get(pid)
        moved_on = any(i > e["id"] for i in later.get(pid, ()))
        if c and (moved_on or pid in L.rosters or pid in L.reserve) and (c["team"] == team or moved_on):
            for t, (season, base, _b) in enumerate(T._contract_years(L, c, S + 1), start=1):
                if t < len(score):
                    v += 0.85 ** t * (ctx.worth(p.position, score[t]) - T._base_left(ctx, c, season, base))
        return v * T.POINTS_PER_CAP

    def pick_points(e, key):
        season, _r, _o = T.parse_key(key)
        num = ((e.get("picks") or {}).get(key) or {}).get("num")
        pid = drafted.get((season, num)) if num else None
        if pid is None:
            return 0.85 * T.expected_points(L, key)
        # Used already: half what the pick was worth, half how that player has done for his spot.
        p = L.player(pid)
        pts = [(math.log(d["pick"] + 4), sn.value(L.player(d["pid"]))) for d in L.draft_history
               if d["season"] == season and _player(L, d["pid"])]
        m, sd = _around(pts, math.log(num + 4), 0.30)
        return D.jj_value(num) * max(0.3, 1 + 0.45 * (sn.value(p) - m) / sd)

    for e in entries:
        mine = "a" if e["teams"][0] == tid else "b"
        other = e["teams"][1] if mine == "a" else e["teams"][0]
        gave, got = e["gave"][mine], e["gave"]["b" if mine == "a" else "a"]
        v_out = sum(player_points(e, pid, other) for pid in gave["players"]) + sum(pick_points(e, k) for k in gave["picks"])
        v_in = sum(player_points(e, pid, tid) for pid in got["players"]) + sum(pick_points(e, k) for k in got["picks"])
        big = max(abs(v_in), abs(v_out), 60.0)
        total += v_in - v_out
        size += big
        d = v_in - v_out
        items.append({"pid": None, "text": f"{e['when']}: {_side_text(L, got)} from the {L.team(other).name} for "
                                           f"{_side_text(L, gave)}",
                      "note": _trade_words(d, big), "z": round(d / big, 2)})
    if not items:
        return None
    z = max(-2.2, min(2.2, 2.4 * total / (size + 120)))
    return {"key": "trades", "label": "Trades", "grade": letter(z), "z": round(z, 2), "items": items[-8:],
            "more": max(0, len(items) - 8), "summary": _summary(z, "trades")}


def _side_text(L, side):
    from . import trades as T
    bits = [_link(L.player(pid)) for pid in side["players"]] + [T.pick_label(L, k) for k in side["picks"]]
    return ", ".join(bits) if bits else "nothing"


def _trade_words(d, big):
    r = d / (big + 40)
    if r >= 0.45:
        return "You won this one"
    if r >= 0.12:
        return "Ahead so far"
    if r > -0.12:
        return "Even so far"
    if r > -0.45:
        return "Behind so far"
    return "They won this one"


SUMMARIES = {
    "draft": ("One of the league's best hauls for where you picked.", "Better than most teams did with picks like yours.",
              "About what teams get from picks like yours.", "Less than most teams got from picks like yours.",
              "Other teams did far more with picks like yours."),
    "signings": ("You got far more play for your money than most.", "Good value for the money.",
                 "About what that money buys.", "Other teams got more for the same money.",
                 "A lot of money for very little."),
    "contracts": ("Your own deals look like bargains.", "Good value for the money.", "Fair prices for what you got.",
                  "You paid more than the play was worth.", "Expensive deals that haven't paid off."),
    "trades": ("You came out well ahead.", "A little ahead so far.", "About even so far.", "A little behind so far.",
               "The other side got the better of you."),
    "season": ("Far better than this team had any right to expect.", "Better than expected.", "About what was expected.",
               "Short of what this team should have done.", "Far below what this team should have done."),
}


def _summary(z, key):
    i = 0 if z >= 1.2 else 1 if z >= 0.35 else 2 if z > -0.4 else 3 if z > -1.2 else 4
    return SUMMARIES[key][i]


def _season_score(wins17, expected, line):
    """The season itself, in spreads: half against what was expected, half against the league."""
    res = line.get("result") or ""
    v = 0.6 * (wins17 - expected) / EXPECT_SD + 0.5 * (wins17 - 8.5) / 3.0
    if line.get("seed"):
        v += 0.15
    if res.startswith("Won"):
        v += 1.3
    elif "Glory Bowl" in res:
        v += 0.75
    elif "conference" in res:
        v += 0.45
    elif "divisional" in res:
        v += 0.2
    return v


def grades(league, tid, line, expected, since=None):
    """Every grade this season earned, the overall one first."""
    sn = _Season(league, tid)
    S = league.season
    z = _season_score(_wins17(line), expected, line)
    out = [{"key": "season", "label": "The season", "grade": letter(z), "z": round(z, 2), "items": [],
            "summary": _summary(z, "season") + f" (About {round(expected)} wins looked fair in training camp; you won "
                                               f"{line['w']}.)"}]
    for g in (grade_startup(sn, tid), grade_draft(sn, tid, S), grade_signings(sn, tid), grade_contracts(sn, tid),
              grade_trades(sn, tid)):
        if g:
            out.append(g)
    earlier = []
    first = max(since if since is not None else S, S - PAST_CLASSES)
    for y in range(S - 1, first - 1, -1):
        g = grade_draft(sn, tid, y)
        if g:
            best = max(g["items"], key=lambda i: i["z"])
            earlier.append({"season": y, "grade": g["grade"], "best": best["pid"], "best_text": best["text"]})
    w = sum(GRADE_WEIGHTS[g["key"]] for g in out)
    avg = sum(GRADE_WEIGHTS[g["key"]] * g["z"] for g in out) / w
    # (an average of several grades bunches up in the middle: stretched back a little)
    overall = avg * (1.0 + 0.12 * (len(out) - 1))
    return {"overall": letter(overall), "z": round(overall, 2), "list": out, "earlier": earlier}


# ---------------------------------------------------------------------------
# The season in short
# ---------------------------------------------------------------------------

def _my_games(league, tid, games):
    out = []
    for g in games:
        if not g["played"] or tid not in (g["home"], g["away"]):
            continue
        home = g["home"] == tid
        us, them = (g["home_score"], g["away_score"]) if home else (g["away_score"], g["home_score"])
        out.append({"g": g, "opp": league.team(g["away"] if home else g["home"]), "us": us, "them": them, "home": home})
    return sorted(out, key=lambda x: x["g"]["week"])


def _comeback(league, tid, x):
    """(biggest deficit in a game you won, when the winning points came): from the scoring plays."""
    box = league.boxes.get(x["g"]["id"]) or {}
    side = 1 if x["home"] else 0           # (a scoring play's score is away, home)
    worst, last = 0, None
    ahead = False
    for s in box.get("scoring") or ():
        us, them = s["score"][side], s["score"][1 - side]
        worst = max(worst, them - us)
        if us > them and not ahead:
            last = (s["qtr"], s["clock"])
        ahead = us > them
    return worst, last


def _game_link(x, text):
    return f"[[g:{x['g']['id']}|{text}]]"


def moments(league, tid, line):
    """The season's best moments (and its low point): [{"tag", "text"}], from the games,
    awards and the record book."""
    from . import awards as A
    from . import history as H
    from . import playoffs as po
    from . import season as SE
    from .news import stat_line
    S = league.season
    out = []
    recs = SE.records(league)
    reg = _my_games(league, tid, league.schedule)
    post = _my_games(league, tid, league.playoffs)
    used = set()

    def game_text(x):
        where = "" if x["g"].get("neutral") else " at home" if x["home"] else " on the road"
        return f"{_game_link(x, _rec_text(x['us'], x['them']))} over the {x['opp'].name}{where}"

    def when(x):
        return SE.game_label(league, x["g"]).replace("championships", "championship")
    if (line.get("result") or "").startswith("Won"):
        x = next((x for x in post if x["g"]["week"] == 5), None)
        mvp = next(iter(A.records(league, "gb_mvp", S)), None)
        out.append({"tag": "Champions", "text": f"{po.championship_name(league)}: " + (game_text(x) if x else "won it all")
                    + (f". {_link(league.player(mvp['pid']))} was the MVP" if mvp and mvp["team"] == tid else "") + "."})
        if x:
            used.add(x["g"]["id"])
    wins = [x for x in post if x["us"] > x["them"] and x["g"]["id"] not in used]
    if wins:
        x = wins[-1]
        out.append({"tag": "Playoff win", "text": f"{when(x)}: {game_text(x)}."})
        used.add(x["g"]["id"])
    won = [x for x in reg if x["us"] > x["them"]]
    # The best scalp: the strongest team you beat (a playoff team, or 10 wins).
    best = max((x for x in won), key=lambda x: (recs[x["opp"].id]["pct"], x["us"] - x["them"]), default=None)
    if best and recs[best["opp"].id]["w"] >= 10:
        r = recs[best["opp"].id]
        out.append({"tag": "Best win", "text": f"{when(best)}: {game_text(best)}, who finished "
                                               f"{_rec_text(r['w'], r['l'], r['t'])}."})
        used.add(best["g"]["id"])
    # A comeback or a last-minute win.
    thrill = []
    for x in won + [x for x in post if x["us"] > x["them"]]:
        if x["g"]["id"] in used:
            continue
        down, last = _comeback(league, tid, x)
        late = last and last[0] >= 4 and (last[0] > 4 or last[1] <= 120)
        score = down + (9 if late else 0) + (4 if x["g"].get("overtime") else 0)
        if down >= 10 or late:
            thrill.append((score, down, late, x))
    if thrill:
        _s, down, late, x = max(thrill, key=lambda t: (t[0], -t[3]["g"]["id"]))
        how = (f"came back from {down} down" if down >= 10 else "") + (" and " if down >= 10 and late else "") + \
              (("won it in overtime" if x["g"].get("overtime") else "won it in the last two minutes") if late else "")
        out.append({"tag": "Comeback" if down >= 10 else "Thriller", "text": f"{when(x)}: {how}, {game_text(x)}."})
        used.add(x["g"]["id"])
    big = max((x for x in won if x["g"]["id"] not in used), key=lambda x: x["us"] - x["them"], default=None)
    if big and big["us"] - big["them"] >= 17:
        out.append({"tag": "Biggest win", "text": f"{when(big)}: {game_text(big)}."})
    # Streaks.
    results = [(x, "W" if x["us"] > x["them"] else "L" if x["us"] < x["them"] else "T") for x in reg]

    def longest(k):
        best_, cur = [], []
        for x, r in results:
            cur = cur + [x] if r == k else []
            if len(cur) > len(best_):
                best_ = cur
        return best_
    run = longest("W")
    if len(run) >= 4:
        out.append({"tag": "Winning streak", "text": f"{len(run)} in a row, weeks {run[0]['g']['week']} to "
                                                     f"{run[-1]['g']['week']}."})
    # Honors.
    names = {k: name for k, name, _s in A.SEASON_AWARDS}
    for r in A.records(league, "season", S):
        if r["team"] == tid:
            out.append({"tag": "Award", "text": f"{_link(league.player(r['pid']))} won {names[r['award']]}."})
    pro = sorted({(r["team_no"], r["pid"]) for r in A.records(league, "all_pro", S) if r["team"] == tid})
    seen = []
    for _n, pid in pro:
        if pid not in seen:
            seen.append(pid)
    if seen:
        out.append({"tag": "All-Pro", "text": ", ".join(_link(league.player(pid)) for pid in seen[:5]) + "."})
    bowl = [r["pid"] for r in A.records(league, "pro_bowl", S) if r.get("team") == tid and A.played_pro_bowl(r)]
    if bowl:
        out.append({"tag": "Pro Bowl", "text": f"{_plural(len(set(bowl)), 'player')} from your team went."})
    # The week someone was the league's best.
    weeks = [r for r in A.records(league, "weekly", S) if r["team"] == tid]
    if weeks:
        r = max(weeks, key=lambda r: ({"off": 2, "def": 1, "st": 0}.get(r["kind"], 0), r["pf"] - r["pa"]))
        s = stat_line(r["line"])
        out.append({"tag": "Player of the Week", "text": f"{_link(league.player(r['pid']))}, Week {r['week']} against the "
                    f"{league.team(r['opp']).name}" + (f": {s}" if s else "") +
                    (f" (one of {len(weeks)} for your team)" if len(weeks) > 1 else "") + "."})
    # Franchise records (once there's a history to beat).
    if sum(1 for h in league.team_history if h["team"] == tid) >= 2:
        for key, label in (("pass_yds", "passing yards"), ("rush_yds", "rushing yards"), ("rec_yds", "receiving yards"),
                           ("sacks", "sacks"), ("def_int", "interceptions")):
            top = H.records(league, key, "season", n=2, team=tid)
            if top and top[0]["season"] == S and (len(top) < 2 or top[0]["value"] > top[1]["value"]):
                v = top[0]["value"]
                out.append({"tag": "Team record", "text": f"{_link(league.player(top[0]['pid']))}: "
                            f"{v:,.1f}".replace(".0", "") + f" {label}, the most in a season for this team."})
                break
    # The low point.
    skid = longest("L")
    worst = max((x for x in reg if x["us"] < x["them"]), key=lambda x: x["them"] - x["us"], default=None)
    if len(skid) >= 4:
        out.append({"tag": "Low point", "text": f"{len(skid)} losses in a row, weeks {skid[0]['g']['week']} to "
                                                f"{skid[-1]['g']['week']}."})
    elif worst and worst["them"] - worst["us"] >= 17:
        score = _game_link(worst, _rec_text(worst["them"], worst["us"]))
        out.append({"tag": "Low point", "text": f"Week {worst['g']['week']}: lost {score} to the {worst['opp'].name}."})
    return out


def _arc(results):
    """How the season went, in a sentence, from its results in order."""
    n = len(results)
    if n < 8:
        return ""
    w = results.count("W")
    best = None
    for cut in range(4, n - 3):
        a, b = results[:cut], results[cut:]
        pa, pb = a.count("W") / len(a), b.count("W") / len(b)
        gap = (pb - pa) * math.sqrt(len(a) * len(b)) / n
        if best is None or abs(gap) > abs(best[0]):
            best = (gap, a, b)
    gap, a, b = best

    def rec(x):
        return _rec_text(x.count("W"), x.count("L"), x.count("T"))
    if gap >= 0.20:
        return f"You started {rec(a)}, then went {rec(b)} the rest of the way."
    if gap <= -0.20:
        return f"You started {rec(a)}, then faded: {rec(b)} the rest of the way."
    if w / n >= 0.65:
        return "You were strong from start to finish."
    if w / n <= 0.35:
        return "It was a long year from start to finish."
    return "You were up and down all year."


def recap(league, tid, line):
    """The season in numbers: {"arc", "facts": [(label, value)], "leaders": [(label, text)]}."""
    from . import season as SE
    from . import stats as ST
    recs = SE.records(league)
    r = recs[tid]
    G = max(1, r["w"] + r["l"] + r["t"])
    pf = 1 + sum(1 for x in recs.values() if x["pf"] > r["pf"])
    pa = 1 + sum(1 for x in recs.values() if x["pa"] < r["pa"])
    facts = [["Record", _rec_text(r["w"], r["l"], r["t"])],
             ["Division", f"{fmt_rank(line['div_rank'])} in the {league.team(tid).division}"],
             ["Season ended", line["result"]],
             ["Scoring", f"{r['pf'] / G:.1f} points a game ({fmt_rank(pf)})"],
             ["Points allowed", f"{r['pa'] / G:.1f} a game ({fmt_rank(pa)})"],
             ["At home / away", f"{_rec_text(*r['home'])} / {_rec_text(*r['away'])}"]]
    if getattr(league, "finances", None):
        from . import finances as F
        b, a = F.books(league, tid)["lines"], F.attendance(league, tid)
        if a["avg"]:
            facts.append(["Crowds", f"{fmt.crowd(a['avg'])} a game ({round(100 * a['fill'])}% full)"])
        facts.append(["Profit" if b["profit"] >= 0 else "Loss", fmt.money(abs(b["profit"]))])
    leaders = []
    totals = ST.team_player_totals(league, tid)
    for label, key in (("Passing", "pass_yds"), ("Rushing", "rush_yds"), ("Receiving", "rec_yds"), ("Sacks", "sacks"),
                       ("Interceptions", "def_int")):
        pid, s = max(totals.items(), key=lambda kv: kv[1].get(key, 0), default=(None, None))
        if pid is None or not s.get(key):
            continue
        p = league.player(pid)
        text = {"pass_yds": lambda: f"{s['pass_yds']:,.0f} yards, {s.get('pass_td', 0):.0f} TD, "
                                    f"{s.get('pass_int', 0):.0f} INT",
                "rush_yds": lambda: f"{s['rush_yds']:,.0f} yards, {s.get('rush_td', 0):.0f} TD",
                "rec_yds": lambda: f"{s.get('rec', 0):.0f} catches, {s['rec_yds']:,.0f} yards, {s.get('rec_td', 0):.0f} TD",
                "sacks": lambda: f"{s['sacks']:g} sacks", "def_int": lambda: f"{s['def_int']:.0f} interceptions"}[key]()
        leaders.append([label, f"{_link(p)}: {text}"])
    return {"arc": _arc(r["results"]), "facts": facts, "leaders": leaders}


# ---------------------------------------------------------------------------
# The owner's reaction
# ---------------------------------------------------------------------------

OPENERS = {
    "Delighted": ["\"This is why I own a football team. Enjoy it, you earned it.\"",
                  "\"I've been waiting a long time for a season like that.\"",
                  "\"I have nothing to complain about, and I looked.\""],
    "Pleased": ["\"That's a good year's work.\"", "\"I like where this is going.\"",
                "\"I slept well this season. That isn't always true.\""],
    "Content": ["\"Some good, some bad. I can live with it.\"", "\"It wasn't a bad year. It wasn't a great one either.\"",
                "\"I've seen worse and I've seen better.\""],
    "Concerned": ["\"I expected more, and I think you did too.\"", "\"I'm not angry. I'm not happy either.\"",
                  "\"We need to talk about where this is headed.\""],
    "Unhappy": ["\"That was hard to watch.\"", "\"I don't pay for seasons like that.\"",
                "\"I had to answer for this team all winter. I didn't enjoy it.\""],
    "Furious": ["\"I'm embarrassed, and I don't embarrass easily.\"", "\"I've owned this team a long time. That was as bad as it gets.\"",
                "\"Don't tell me about bad luck. Not this year.\""],
}
ASKS = {   # what he asked for, as he'd say it; what he says when he got it / didn't (None: the plain line)
    "glory_bowl": ("the Glory Bowl", "\"I asked for the Glory Bowl and you took us there.\"",
                   "\"This team was built to play in the Glory Bowl, and it didn't.\""),
    "playoff_win": ("a playoff win", "\"We won in January. That's what I asked for.\"",
                    "\"I asked for a playoff win and we don't have one.\""),
    "division": ("the division", "\"That division banner looks good.\"",
                 "\"I wanted the division. Someone else is hanging the banner.\""),
    "playoffs": ("the playoffs", "\"I asked for the playoffs and you got us there.\"",
                 "\"I asked for the playoffs and we watched them on television.\""),
    "wins": ("more wins", "\"You got the wins I asked for.\"", "\"I asked for {n} wins. You can count as well as I can.\""),
    "qb": ("the young quarterback", "\"The kid can play. You were right to stay with him.\"",
           "\"I still don't know what we have at quarterback.\""),
    "rookie": ("the rookie", "\"I liked seeing the rookie out there.\"",
               "\"We spent a first-round pick on him. I'd like to see him play.\""),
    "defense": ("the defense", "\"The defense finally stopped somebody.\"", "\"The defense is still a problem.\""),
    "offense": ("the offense", "\"It's nice to see us score again.\"", "\"I'm tired of watching us punt.\""),
    "division_games": ("the division games", "\"You took care of the teams in our own division.\"",
                       "\"We can't keep losing to the neighbors.\""),
    "payroll": ("the payroll", "\"Thank you for getting the payroll in order.\"",
                "\"Next year's payroll is still too high.\""),
    "fill": ("the crowds", "\"The building was full. It sounded like football again.\"",
             "\"I could see too many empty seats from my box.\""),
    "profit": ("the books", "\"The accountants are smiling, which is rare.\"", "\"The books didn't come in where I wanted them.\""),
}
CLOSERS = {
    "Patient": {"up": "He says he's in no hurry, and means it.", "down": "He still believes in giving people time, but he's counting the years."},
    "Win-now": {"up": "He already wants to know how next year gets better.", "down": "He wants it fixed this spring, not in three years."},
    "Big spender": {"up": "He says the money is there if you need it.", "down": "He wonders out loud what all that money bought."},
    "Careful with money": {"up": "He also noticed what it cost.", "down": "He adds that losing is expensive, too."},
    "Even-handed": {"up": "He shakes your hand and gets back to work.", "down": "He shakes your hand, but he doesn't smile."},
}


def mood_word(v):
    return next(w for cut, w in MOOD_WORDS if v >= cut)


def goal_score(goals):
    """How the goals went against how likely they were: 0 = an ordinary year, so over many
    seasons goals neither help nor hurt anyone."""
    v = 0.0
    for g in goals:
        if g.get("status") in ("met", "missed"):
            v += WEIGHTS["main" if g["main"] else "other"] * ((1 - g["p"]) if g["status"] == "met" else -g["p"])
    return v


def _reaction(league, tid, card):
    rng = _rng(league, "words", card["season"], tid)
    word = card["mood"]["word"]
    o = owner(league, tid)
    said = []
    prev = {s for c in league.owner_goals["cards"][-4:] for s in c.get("said", ())}
    pool = [s for s in OPENERS[word] if s not in prev] or OPENERS[word]
    said.append(rng.choice(pool))
    good = word in ("Delighted", "Pleased", "Content")
    settled = [g for g in card["goals"] if g["status"] in ("met", "missed")]
    main = next((g for g in settled if g["main"]), None)
    title = (card["result"] or "").startswith("Won")
    lines = []
    if title:
        lines.append("\"A championship. Nothing else on this list matters much today.\"")
    elif main:
        lines.append(ASKS[main["kind"]][1 if main["status"] == "met" else 2].format(n=main.get("n")))
    rest = [g for g in settled if not g["main"]]
    # (the one that fits his mood first; a second only if it went the other way)
    rest.sort(key=lambda g: (g["status"] == "met") != good)
    for g in rest[:1 if title else 2]:
        line = ASKS[g["kind"]][1 if g["status"] == "met" else 2].format(n=g.get("n"))
        if len(lines) > 1 and rest[0]["status"] == g["status"]:
            break
        lines.append(line)
    closer = CLOSERS[o["types"][0]]["up" if good else "down"]
    card["said"] = said + lines
    return '"' + " ".join(x.strip('"') for x in said + lines) + '" ' + closer


# ---------------------------------------------------------------------------
# The report card
# ---------------------------------------------------------------------------

@_no_trace
def build_card(league, tid, now, since=None, prev_mood=None):
    """The season is complete: everything on its report card. Reads only; nothing is kept."""
    from . import season as SE
    line = next(r for r in SE.team_season_summary(league) if r["team"] == tid)
    exp_ = now["expected"] if now else expected_wins(league, tid)
    goals = []
    for g in (now["goals"] if now else ()):
        st, words = judge(league, tid, g)
        if st not in ("met", "missed"):
            st = "void" if st == "void" else ("met" if st == "on" else "missed")
        goals.append({**g, "status": st, "words": words})
    w17 = _wins17(line)
    res = line["result"] or ""
    gs = goal_score(goals)
    v = RESULT_K * (w17 - exp_) / EXPECT_SD + RECORD_K * (w17 - 8.5) / 3 + GOAL_K * gs
    if line.get("seed"):
        v += PLAYOFF_LIFT
    v += TITLE_LIFT if res.startswith("Won") else FINAL_LIFT if "Glory Bowl" in res else 0
    if prev_mood is not None:
        v += MOOD_CARRY * max(-2.0, min(2.0, prev_mood))
    o = owner(league, tid)
    card = {"season": league.season, "team": tid, "record": [line["w"], line["l"], line["t"]], "result": res,
            "seed": line.get("seed"), "expected": round(exp_, 1), "owner": {k: o[k] for k in ("name", "type")},
            "goals": goals, "goal_score": round(gs, 2), "mood": {"v": round(v, 2), "word": mood_word(v)},
            "grades": grades(league, tid, line, exp_, since), "recap": recap(league, tid, line),
            "moments": moments(league, tid, line), "fired": False}
    card["reaction"] = _reaction(league, tid, card)
    return card


@_no_trace
def season_ended(league):
    """The Glory Bowl has been played (season.end_week): write your report card and keep it.
    Also used for a save from before report cards that is sitting at a finished season."""
    from . import gm as G
    from . import season as SE
    tid = league.user_team_id
    if tid is None or not SE.season_over(league):
        return None
    og = ensure(league)
    old = card_of(league, league.season)
    if old:
        return old
    y = G.you(league) if getattr(league, "staff", None) else None
    since = y.get("since") if y else None
    mood = og["mood"]
    card = build_card(league, tid, current(league), since,
                      mood["v"] if mood and mood["team"] == tid else None)
    og["cards"].append(card)
    og["mood"] = {"team": tid, **card["mood"], "season": league.season}
    was = og["standing"]["v"] if og["standing"] and og["standing"]["team"] == tid else 0.0
    og["standing"] = {"team": tid, "v": round(STANDING_CARRY * was + card["goal_score"], 3)}
    return card


def cards(league):
    """Every report card so far, newest first."""
    return list(reversed((getattr(league, "owner_goals", None) or {}).get("cards", ())))


def card_of(league, season):
    return next((c for c in cards(league) if c["season"] == season), None)


def mark_seen(league, season):
    """You've looked at this season's card (so it isn't put in front of you again). True if new."""
    c = card_of(league, season)
    if not c or c.get("seen"):
        return False
    c["seen"] = True
    return True


def mood(league):
    """Your owner's mood after the last finished season ({"word", "v", "season"}), or None
    (your first season with him)."""
    m = (getattr(league, "owner_goals", None) or {}).get("mood")
    return m if m and m["team"] == league.user_team_id else None


def career(league):
    """Your years as a GM at a glance: {"seasons", "met", "judged", "playoffs", "titles"}."""
    cs = cards(league)
    settled = [g for c in cs for g in c["goals"] if g["status"] in ("met", "missed")]
    return {"seasons": len(cs), "met": sum(1 for g in settled if g["status"] == "met"), "judged": len(settled),
            "playoffs": sum(1 for c in cs if c.get("seed")),
            "titles": sum(1 for c in cs if (c["result"] or "").startswith("Won"))}


# ---------------------------------------------------------------------------
# "Owner can fire you" (gm.py: only your team, only when the setting is on)
# ---------------------------------------------------------------------------

def fire_factor(league):
    """(factor on the odds your owner lets you go, plain words or None): how his goals have
    gone with you lately, and his patience. Centered on 1."""
    tid = league.user_team_id
    og = getattr(league, "owner_goals", None)
    if tid is None or not og or str(tid) not in og.get("owners", {}):
        return 1.0, None
    st = og.get("standing")
    v = st["v"] if st and st["team"] == tid else 0.0
    f = math.exp(-FIRE_GOAL_K * v - FIRE_PATIENCE_K * traits(league, tid)[0])
    f = max(FIRE_RANGE[0], min(FIRE_RANGE[1], f))
    word = ("missed goals count against you" if v <= -0.4 else "he likes how you've met his goals" if v >= 0.4 else None)
    return f, word


def note_review(league, rv):
    """Your owner's verdict (gm.owner_review) goes on the season's report card."""
    card = season_ended(league) or card_of(league, rv["season"])
    if card and card["season"] == rv["season"]:
        card["fired"] = bool(rv["fired"])
        card["can_fire"] = True
