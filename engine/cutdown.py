# cutdown.py
# Cut-down day for your team (Dec 16, 2026), and your waiver claims all season.
#
# After the last preseason game the calendar stops. In the real NFL's order:
#   1. "cuts"    you decide who makes the 53 (cut, cut but wanted back on the practice
#                squad, or injured reserve for the hurt); then every team's cuts are made
#   2. "claims"  everyone the league let go is listed. Players with fewer than 4 seasons
#                are on waivers: you put in claims, ranked; veterans are free agents and
#                can sign right away. Then claims are settled in the waiver order
#   3. "squad"   the players who cleared: you list who you want on your practice squad,
#                then all 32 squads are signed and week 1 is next
# Your staff can suggest at every step, finish the whole day for you (staff_finishes), or
# always do it without a stop (the "cutdown_staff" setting). A league without a team of
# yours, and the check tools, go straight through (transactions.final_cuts).
#
# Real cut-down days (checked Dec 16): claims are due at noon the day after the cuts, and
# practice squads open right after. Claimed: 44 players in 2017, 24 in 2023 (6 by one team),
# 27 in 2025 (14 teams, the most 4); "about 30" in a usual year. A team's place in line
# doesn't change when it wins a claim, and there's no limit on claims: each needs a roster
# spot and cap room. Of the players cut in 2025 and on no team in week 1, 75% had fewer than
# 4 seasons (nflverse weekly rosters).
#
# State (saved with the league): league.cutdown {"season", "step", "plan", "squad", ...} and
# league.claims {"list": [{"pid", "drop"}] best first, "results": [...]}.

import random

from . import transactions as T
from .teams import ROSTER_TEMPLATE, ROSTER_SIZE

LABEL = "Final cuts"            # how the day's moves are dated in the list of moves
STEPS = ("cuts", "claims", "squad")
STAFF_CLAIMS = 3                # your staff suggests at most this many claims
CHOICES = {"keep": "Keep", "cut": "Cut", "ps": "Cut, want him on the practice squad", "ir": "Injured reserve"}


# ---------------------------------------------------------------------------
# Where the day stands
# ---------------------------------------------------------------------------

def step(league):
    """"cuts", "claims" or "squad" while it's cut-down day for you, else None."""
    s = (getattr(league, "cutdown", None) or {}).get("step")
    return s if s in STEPS else None


def results_showing(league):
    """The day is over and week 1 hasn't been played: its page shows how it went."""
    cd = getattr(league, "cutdown", None) or {}
    return (cd.get("step") == "done" and cd.get("season") == league.season
            and league.stage == "regular_season" and league.week == 1)


def stops_for_you(league):
    """Does the calendar stop on cut-down day? Yes if you have a team, unless you've told
    your staff to always handle it."""
    return league.user_team_id is not None and not league.settings.get("cutdown_staff", False)


def open_day(league):
    """The last preseason game is played (season.end_week): your cuts come next."""
    league.cutdown = {"season": league.season, "step": "cuts",
                      "plan": {pid: "keep" for pid in T.camp_keeps(league)}, "squad": []}
    league.claims = {}


def _cal():
    from .season import PRESEASON_WEEKS
    return PRESEASON_WEEKS


def _rng(league, what):
    return random.Random(f"cutdown-{what}-{league.settings.get('salt', '')}-{league.season}")


def _name(p):
    return f"{p.position} {p.first_name} {p.last_name}"


def _money(league):
    return bool(getattr(league, "contracts", None))


def day_moves(league, *moves):
    """Cut-down day's moves of these kinds, in order, from the league's list of moves."""
    out = []
    for t in reversed(league.transactions):
        if t["season"] != league.season:
            break
        if t["when"] == LABEL and t["move"] in moves:
            out.append(t)
    return out[::-1]


# ---------------------------------------------------------------------------
# 1. Your cuts
# ---------------------------------------------------------------------------

def choice(league, p):
    """What you've decided for him; unmarked, a player out 4+ weeks goes on injured reserve
    and everyone else is kept."""
    mark = league.cutdown["plan"].get(p.id)
    if mark:
        return mark
    return "ir" if T.injured_weeks(league, league.injuries, p.id) >= T.IR_AT_WEEKS else "keep"


def choices(league, p):
    """The decisions open to you for him, in order."""
    hurt = T.injured_weeks(league, league.injuries, p.id) > 0
    return ["keep", "cut", "ir" if hurt else "ps"]


def set_choice(league, pid, what):
    p = league.player(pid)
    if step(league) == "cuts" and league.rosters.get(pid) == league.user_team_id and what in choices(league, p):
        league.cutdown["plan"][pid] = what


def clear_plan(league):
    league.cutdown["plan"] = {}


def _planned(league):
    """Your roster split by your decisions: {"keep": [players], "cut":, "ps":, "ir":}."""
    out = {k: [] for k in CHOICES}
    for p in league.team_players(league.user_team_id):
        out[choice(league, p)].append(p)
    return out


def staff_cuts(league):
    """Who your staff would cut on top of the players you've already marked."""
    plan = _planned(league)
    going = {p.id for k in ("cut", "ps", "ir") for p in plan[k]}
    staying = {pid for pid, what in league.cutdown["plan"].items() if what == "keep"}
    return T.staff_cut_list(league, league.injuries, league.user_team_id, going, staying)


def use_staff_cuts(league):
    """Mark your staff's cuts, the best prospects among them as wanted on the practice
    squad. Your own marks stay. Returns how many it marked."""
    cuts = staff_cuts(league)
    back = {p.id for p in _best_squad(league, _planned(league)["ps"], T._healthy(league, league.injuries, cuts))}
    for p in cuts:
        league.cutdown["plan"][p.id] = "ps" if p.id in back else "cut"
    return len(cuts)


def cuts_summary(league):
    """{"keep", "cut", "ps", "ir": how many; "to_go": cuts still needed; "open": open spots;
    "short": [positions under the game-day minimum]; "counts": {position: kept}; "room": $K
    under the cap once every contract counts, in week 1 (None without contracts)}."""
    plan = _planned(league)
    n = len(plan["keep"])
    healthy = T._counts(T._healthy(league, league.injuries, plan["keep"]))
    kept = T._counts(plan["keep"])
    out = {k: len(v) for k, v in plan.items()}
    out.update(to_go=max(0, n - ROSTER_SIZE), open=max(0, ROSTER_SIZE - n),
               short=[pos for pos, need in T.GAME_DAY_MIN.items() if healthy[pos] < need],
               counts={pos: kept[pos] for pos in ROSTER_TEMPLATE}, room=None)
    if _money(league):
        from . import contracts as C
        saved = sum(C.release_preview(league, p.id)["savings"] for p in plan["cut"] + plan["ps"])
        out["room"] = T._cap_left(league, league.user_team_id) + saved
    return out


def submit_cuts(league, staff=False):
    """Your cuts are final: they're made, then every other team's. staff: your staff makes
    whatever cuts you haven't. Returns (done, message)."""
    if step(league) != "cuts":
        return False, "Your cuts are already in."
    cd, tid, cal = league.cutdown, league.user_team_id, _cal()
    yours = {p.id for k, group in _planned(league).items() if k != "keep" for p in group}
    if staff:
        use_staff_cuts(league)
    over = cuts_summary(league)["to_go"]
    if over and not staff:
        return False, f"{over} more player{'s' if over != 1 else ''} must go: {ROSTER_SIZE} make the team."
    plan = _planned(league)
    for p in plan["ir"]:
        lst = "PUP" if league.injuries[p.id].get("carryover") else "IR"
        T.place_on_reserve(league, league.injuries, p.id, cal, LABEL, lst, tid)
    for p in plan["cut"] + plan["ps"]:
        T.release(league, p.id, cal, LABEL, "final cuts" + ("" if p.id in yours else "; staff move"))
    released = T.make_final_cuts(league, league.injuries, cal, LABEL)
    cd.update(step="claims", plan={}, squad=[p.id for p in plan["ps"]],
              cuts=sum(len(v) for v in released.values()) + len(plan["cut"]) + len(plan["ps"]))
    ensure_claims(league)
    T.refresh_user_chart(league, tid)
    return True, "Your cuts are in."


# ---------------------------------------------------------------------------
# 2. Everyone the league let go, and your waiver claims
# ---------------------------------------------------------------------------

def ensure_claims(league):
    """league.claims with its lists (claims during the season use the same ones)."""
    if not getattr(league, "claims", None):
        league.claims = {}
    league.claims.setdefault("list", [])
    league.claims.setdefault("results", [])
    return league.claims


def price(league, pid):
    """What he'd cost you on this season's cap ($K): on waivers, the contract a claim takes
    over (his old team keeps the bonus money); a free agent, what he asks. None without
    contracts."""
    if not _money(league):
        return None
    from . import free_agency as FA
    w = next((w for w in league.waivers if w["pid"] == pid), None)
    hit = FA.claim_hit(league, pid, w["team"]) if w else None
    return FA.asking_hit(league, league.user_team_id, pid) if hit is None else hit


def let_go(league):
    """Everyone other teams let go who hasn't found a team: [{"p", "team" (that cut him),
    "waivers": on waivers (else a free agent: 4+ seasons), "price" ($K), "through" (last
    season of the contract a claim takes over)}]."""
    me = league.user_team_id
    out = {w["pid"]: (w["team"], True) for w in league.waivers}
    for t in day_moves(league, "Released"):
        out.setdefault(t["pid"], (t["team"], False))
    rows = []
    for pid, (team, waived) in out.items():
        p = league.player(pid)
        if team == me or p.retired is not None or T.team_of(league, pid)[0] is not None:
            continue
        c = (getattr(league, "contracts", None) or {}).get(pid)
        through = None
        if waived and c and c["team"] == team:
            from . import contracts as C
            through = C.last_season(c)
        rows.append({"p": p, "team": team, "waivers": waived, "price": price(league, pid), "through": through})
    return rows


def place_in_line(league):
    """(your place in the waiver order, 1 = first; how many teams)."""
    from . import season as S
    # (as season.end_week: from week 4 on, by this season's records)
    recs = S.records(league) if S.in_regular_season(league) and league.week >= 3 else None
    order = [t.id for t in T.waiver_order(league, recs)]
    return order.index(league.user_team_id) + 1, len(order)


def _on_the_day(league):
    """Cut-down day, after the cuts: 53 spots, and every contract counts."""
    return (getattr(league, "cutdown", None) or {}).get("step") in ("claims", "squad", "running")


def _limit(league):
    return ROSTER_SIZE if _on_the_day(league) else T.roster_limit(league)


def _room(league):
    """Your cap room ($K) for a claim: every contract counted once the cuts are made."""
    from . import contracts as C
    if T.in_camp(league) and not _on_the_day(league):
        return C.cap_room(league, league.user_team_id)
    return T._cap_left(league, league.user_team_id)


def claim_block(league, pid, drop, cost=None):
    """Why a claim couldn't go through right now ("" if it could): it needs a roster spot
    (an open one, or drop, the player you'd let go) and cap room."""
    me = league.user_team_id
    here = drop is not None and league.rosters.get(drop) == me
    if T._roster_count(league, me) - here >= _limit(league):
        return "there's no roster spot for him"
    if _money(league):
        from . import contracts as C
        cost = price(league, pid) if cost is None else cost
        freed = C.release_preview(league, drop)["savings"] if here else 0
        short = cost - freed - _room(league)
        if short > 0:
            return f"he'd put you {C.fmt_money(short)} over the salary cap"
    return ""


def drop_choices(league):
    """Who you could let go to make room for a claim: your healthy players, the ones your
    staff values least first."""
    me = league.user_team_id
    return sorted(T._healthy(league, league.injuries, league.team_players(me)), key=lambda p: T.value(p, league, me))


def last_men(league):
    """{position: your healthy player there your staff values least}."""
    out = {}
    for p in drop_choices(league):
        out.setdefault(p.position, p)
    return out


def can_claim(league, pid):
    return (league.user_team_id is not None and step(league) != "cuts"
            and any(w["pid"] == pid and w["team"] != league.user_team_id for w in league.waivers))


def claimed_by_you(league, pid):
    """Your claim on him, {"pid", "drop"}, or None."""
    return next((c for c in (getattr(league, "claims", None) or {}).get("list", ()) if c["pid"] == pid), None)


def put_in_claim(league, pid, drop=None):
    """Claim a player on waivers (or change who you'd let go for him). New claims go last
    in your ranking. Returns (done, message)."""
    if not can_claim(league, pid):
        return False, "He isn't on waivers."
    why = claim_block(league, pid, drop)
    if why:
        return False, f"That claim couldn't go through: {why}."
    old = claimed_by_you(league, pid)
    if old:
        old["drop"] = drop
    else:
        ensure_claims(league)["list"].append({"pid": pid, "drop": drop})
    n, of = place_in_line(league)
    return True, f"Claim in for {_name(league.player(pid))}. You're number {n} of {of} in line."


def withdraw_claim(league, pid):
    c = ensure_claims(league)
    c["list"] = [x for x in c["list"] if x["pid"] != pid]


def _shift(lst, i, by):
    j = i + by
    if 0 <= i < len(lst) and 0 <= j < len(lst):
        lst[i], lst[j] = lst[j], lst[i]


def move_claim(league, pid, by):
    """Move a claim up (-1) or down (+1) your ranking."""
    lst = ensure_claims(league)["list"]
    _shift(lst, next((i for i, c in enumerate(lst) if c["pid"] == pid), -1), by)


def staff_claims(league):
    """The claims your staff would put in, by the rule AI teams use: clearly better than your
    last man at his position, who'd go (never an important player). Best first, one a
    position: [(player, the one you'd let go)]."""
    me, last, out = league.user_team_id, last_men(league), []
    for w in league.waivers:
        p = league.player(w["pid"])
        worst = last.get(p.position)
        if (w["team"] == me or p.retired is not None or worst is None
                or T.injured_weeks(league, league.injuries, p.id)):
            continue
        gain = T.value(p, league, me) - T.value(worst, league, me)
        if gain > T.CLAIM_MARGIN and not T.important_reason(league, me, worst) \
                and not claim_block(league, p.id, worst.id):
            out.append((gain, p, worst))
    best = {}
    for _gain, p, worst in sorted(out, key=lambda r: -r[0]):
        best.setdefault(p.position, (p, worst))
    return list(best.values())[:STAFF_CLAIMS]


def settle_claims(league, injuries, recovering, up, yours, cal, label):
    """The waiver run has reached your claims (transactions.process_waivers). up: the ids of
    everyone whose waivers are settled now; yours: {pid: waiver record} of the players you
    claimed whom no team ahead of you took. In the order you ranked them, each is yours if he
    still fits. Writes the results; returns the players you couldn't take [(pid, record)]."""
    me, claims = league.user_team_id, ensure_claims(league)
    waiting, results, passed = [], [], []
    for c in claims["list"]:
        pid, drop = c["pid"], c.get("drop")
        if pid not in up:
            waiting.append(c)
            continue
        won, by = False, None
        if pid not in yours:
            by = T.team_of(league, pid)[0]
            why = "a team ahead of you in line claimed him" if by else "he isn't available any more"
        else:
            old = yours[pid]["team"]
            cost = None
            if _money(league):
                from . import free_agency as FA
                cost = FA.claim_hit(league, pid, old)
                cost = FA.asking_hit(league, me, pid) if cost is None else cost
            why = claim_block(league, pid, drop, cost)
            if why:
                passed.append((pid, yours[pid]))
            else:
                if drop is not None and league.rosters.get(drop) == me:
                    T.release(league, drop, int(cal), label, "to make room for a waiver claim")
                T.award_claim(league, injuries, recovering, pid, me, old, label)
                won = True
        results.append({"pid": pid, "won": won, "why": why, "by": by, "season": league.season, "cal": int(cal)})
    claims["list"], claims["results"] = waiting, results
    if any(r["won"] for r in results):
        T.refresh_user_chart(league, me)
    return passed


def recent_results(league):
    """How your last claims went, while it's still news (until the next week is played)."""
    from .season import calendar
    return [r for r in (getattr(league, "claims", None) or {}).get("results", ())
            if r["season"] == league.season and calendar(league) - r["cal"] <= 1]


def run_claims(league):
    """Noon the day after: every claim is settled; the players who clear are free agents."""
    if step(league) != "claims":
        return
    cd = league.cutdown
    cd["step"] = "running"
    cd["claimed"] = T.final_cut_claims(league, league.injuries, league.recovering, _cal(), _rng(league, "claims"), LABEL)
    cd["step"] = "squad"
    cd["squad"] = [pid for pid in cd["squad"] if T.team_of(league, pid)[0] is None]


def all_claims(league):
    """Every claim of the day: [(player, the team that got him, the abbreviation of the team
    that cut him)]."""
    return [(league.player(t["pid"]), t["team"], t["note"].split(";")[0].replace("from ", "").strip())
            for t in day_moves(league, "Claimed off waivers")]


# ---------------------------------------------------------------------------
# 3. Your practice squad
# ---------------------------------------------------------------------------

def own_cuts(league):
    """Ids of the players you let go on cut-down day."""
    return {t["pid"] for t in day_moves(league, "Waived", "Released") if t["team"] == league.user_team_id}


def squad_pool(league):
    """Who you can list for your practice squad: healthy free agents."""
    return T.free_agent_pool(league, league.injuries)


def wanted_squad(league):
    return [league.player(pid) for pid in league.cutdown["squad"]]


def squad_add(league, pid):
    """Put him on your practice squad list. (done, message)."""
    p, lst = league.player(pid), wanted_squad(league)
    if p in lst:
        return False, "He's already on your list."
    if len(lst) >= T.PRACTICE_SQUAD_SIZE:
        return False, f"Your list is full ({T.PRACTICE_SQUAD_SIZE}): take someone off first."
    if not T.ps_eligible(p, lst):
        return False, (f"He has {p.experience} seasons, and your list already has {T.PRACTICE_SQUAD_VETERANS} "
                       f"players with more than {T.PRACTICE_SQUAD_MAX_EXPERIENCE}.")
    league.cutdown["squad"].append(pid)
    return True, f"{_name(p)} is on your practice squad list."


def squad_remove(league, pid):
    if pid in league.cutdown["squad"]:
        league.cutdown["squad"].remove(pid)


def squad_move(league, pid, by):
    lst = league.cutdown["squad"]
    _shift(lst, lst.index(pid) if pid in lst else -1, by)


def _best_squad(league, have, pool):
    """Who'd fill a practice squad from pool, with these players already on it: positions
    shortest of a real squad's mix first, the best prospect there (the rule in
    transactions.fill_practice_squad)."""
    me, squad, out = league.user_team_id, list(have), []
    pool = sorted(pool, key=lambda p: T.camp_value(p, league, me), reverse=True)
    while len(squad) < T.PRACTICE_SQUAD_SIZE:
        n = T._counts(squad)
        for position in sorted(T.PS_TEMPLATE, key=lambda x: n[x] - T.PS_TEMPLATE[x]):
            if n[position] >= T.PS_TEMPLATE[position] + T.PS_POSITION_FLEX:
                continue
            p = next((p for p in pool if p.position == position and p not in squad and T.ps_eligible(p, squad)), None)
            if p:
                squad.append(p)
                out.append(p)
                break
        else:
            break
    return out


def use_staff_squad(league):
    """Your staff fills the open places on your list. Returns how many it added."""
    added = _best_squad(league, wanted_squad(league), squad_pool(league))
    league.cutdown["squad"] += [p.id for p in added]
    return len(added)


def finish(league):
    """All 32 practice squads are signed: your own cuts come back to you first, then the
    teams take turns in a random order, yours taking from the rest of your list when its turn
    comes (a team before you may have signed him), your staff filling what's left. Then
    every team gets to 53 under the cap, and week 1 is next."""
    if step(league) != "squad":
        return
    from . import season
    cd, me, rng = league.cutdown, league.user_team_id, _rng(league, "squad")
    released = {}
    for t in day_moves(league, "Waived", "Released"):
        if t["note"].startswith("final cuts"):
            released.setdefault(t["team"], []).append(league.player(t["pid"]))
    listed, mine = list(cd["squad"]), own_cuts(league)
    cd["step"] = "running"
    T.sign_listed(league, league.injuries, league.recovering, me, [pid for pid in listed if pid in mine], LABEL)
    T.settle_week1_rosters(league, league.injuries, league.recovering, released, rng, LABEL, listed=listed)
    cd["missed"] = [[pid, T.team_of(league, pid)[0]] for pid in listed if league.practice.get(pid) != me]
    cd["step"] = "done"
    league.final_cuts = {"cuts": cd.get("cuts", 0), "claims": cd.get("claimed", 0)}
    season.leave_preseason_week(league, _cal(), LABEL, rng, final=True)


def staff_finishes(league):
    """Your staff does the rest of the day: the cuts you haven't made, the claims you've put
    in (it adds none of its own: your staff never touched your 53 that way), and your
    practice squad around your list."""
    if step(league) == "cuts":
        submit_cuts(league, staff=True)
    if step(league) == "claims":
        run_claims(league)
    if step(league) == "squad":
        finish(league)
