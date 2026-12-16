# comp_picks.py
# Compensatory draft picks (Dec 16): a team that lost more (or better) free agents than it
# signed gets extra picks at the ends of rounds 3-7 of the NEXT year's draft. The real
# rules (CBA Appendix V, as explained by Over the Cap):
#   - Only unrestricted free agents whose contract ran out count, and only if they signed
#     with a new team before the Monday after the draft (here: free agency waves 1-4).
#     Players who were cut don't count; nor does one his new team cut before week 10.
#   - A player's value: where his new contract's yearly average ranks among every player in
#     the league (first = as many points as there are players), plus a point per percent of
#     his team's snaps (from 25% up), plus 20 for first-team All-Pro (5 for the second team).
#   - Top 5% of the league's players = a 3rd-round pick, to 10% a 4th, to 15% a 5th, to 25%
#     a 6th, to 35% a 7th. A player with 10+ seasons is worth a 5th at most (not QBs).
#   - Each player signed cancels one lost: the best one lost of the same round, else the
#     best of a later round, else one of an earlier round. Those left earn picks, 4 a team
#     at most.
#   - As many signed as lost, but the players lost were worth a lot more (300+ points): a
#     7th-round pick after the others.
#   - 32 picks in all. Too many: the last ones aren't given. Too few: extra picks at the
#     very end, in draft order.
# Left out: the extra 3rd-round picks for losing a minority coach or executive to a bigger
# job (Resolution JC-2A, since 2021; 1-5 a draft).
#
# Saved with the trades (plain JSON): league.trades["comp_moves"] = {"2027": [{"pid", "from",
# "to", "share"}]}: who counted that spring; league.trades["comp"] = {"2028": [{"round",
# "team", "pid", "to", "kind"}]}: that draft's picks in the order they come within the draft.
# A pick's key (trades.py) is "2028-3-12c5": season, round, the team it was given to, and
# its place in the list. They can be traded like any other pick once they're announced.

import re
from collections import defaultdict

from . import contracts as C
from . import stats as ST

# ---- Real rules ---------------------------------------------------------------
MOST = 32                    # compensatory picks a draft
MOST_PER_TEAM = 4
ROUND_CUTS = [(0.05, 3), (0.10, 4), (0.15, 5), (0.25, 6), (0.35, 7)]   # share of the league's players -> round
MIN_SNAPS = 0.25             # snaps count from this share of his team's
SNAP_POINTS = 100            # ...a point per percent
HONOR_POINTS = {1: 20, 2: 5}  # All-Pro first and second team
VETERAN_SEASONS, VETERAN_ROUND = 10, 5      # 10+ seasons: no better than a 5th (QBs excepted)
NET_VALUE = 300              # as many signed as lost: the players lost were worth this much more in all
CUT_BEFORE_WEEK = 10         # cut by his new team before this week: he doesn't count
# -------------------------------------------------------------------------------


def _store(league):
    from . import trades as T
    t = T.ensure(league)
    t.setdefault("comp", {})
    t.setdefault("comp_moves", {})
    return t


# ---------------------------------------------------------------------------
# 1. Who counts (as the draft starts: free agency waves 1-4 are over)
# ---------------------------------------------------------------------------

def note_moves(league):
    """Keep this spring's qualifying signings (offseason.py, as the draft phase starts)."""
    fa = getattr(league, "fa", None) or {}
    former, status = fa.get("former") or {}, fa.get("status") or {}
    moves = {}
    for e in reversed(league.contract_log):
        if e["season"] != league.season:
            break
        pid = e["pid"]
        if ((e.get("phase") or "").lower().startswith(("fa wave", "free agency")) and e.get("new_team") and status.get(pid) == "UFA"
                and former.get(pid) not in (None, e["team"])):
            moves[pid] = {"pid": pid, "from": former[pid], "to": e["team"], "share": e["apy_share"]}
    _store(league)["comp_moves"][str(league.season)] = [moves[k] for k in sorted(moves)]


# ---------------------------------------------------------------------------
# 2. The picks (as the next offseason starts)
# ---------------------------------------------------------------------------

def snap_shares(league, season):
    """{pid: share of his team's snaps that regular season}, every team he played for;
    kickers, punters and snappers: the share of the games."""
    from .draft_history import season_shares
    rows = [r for r in league.career if r["season"] == season and r["phase"] == ST.REGULAR]
    return {pid: v for (pid, _s), v in season_shares(league, rows).items()}


def _cut_early(league, season):
    """{(pid, team)} let go by that team before week 10 of that season."""
    out = set()
    for t in league.transactions:
        if t["season"] == season and t["move"] in ("Released", "Waived"):
            m = re.search(r"Week (\d+)", t["when"] or "")
            if m is None or int(m.group(1)) < CUT_BEFORE_WEEK:
                out.add((t["pid"], t["team"]))
    return out


def values(league, season, moves):
    """({pid: final value}, {pid: round or None}) of the players who moved, ranked against
    every player under contract at the season's end."""
    cap = C.cap_for(league, season)
    pay = {pid: c["apy"] / cap for pid, c in league.contracts.items()}
    pay.update({m["pid"]: m["share"] for m in moves})      # what he signed for, whatever happened since
    n = len(pay)
    snaps = snap_shares(league, season)
    honors = defaultdict(int)
    for r in (league.awards or {}).get("all_pro", ()):
        if r["season"] == season:
            honors[r["pid"]] = max(honors[r["pid"]], HONOR_POINTS.get(r["team_no"], 0))
    final = {}
    for i, pid in enumerate(sorted(pay, key=lambda k: (-pay[k], k))):
        s = min(1.0, snaps.get(pid, 0.0))
        final[pid] = n - i + (round(SNAP_POINTS * s) if s >= MIN_SNAPS else 0) + honors.get(pid, 0)
    ladder = sorted(final.values(), reverse=True)
    place = {}
    for i, v in enumerate(ladder):
        place.setdefault(v, i)
    rounds = {}
    for m in moves:
        share = place[final[m["pid"]]] / n
        rnd = next((r for cut, r in ROUND_CUTS if share < cut), None)
        p = league.player(m["pid"])
        if rnd is not None and p.experience >= VETERAN_SEASONS and p.position != "QB":
            rnd = max(rnd, VETERAN_ROUND)
        rounds[m["pid"]] = rnd
    return {m["pid"]: final[m["pid"]] for m in moves}, rounds


def net(lost, gained):
    """The players lost who earn a pick after each player signed has cancelled one.
    lost, gained: [(round, value, pid)]."""
    left = sorted(lost, key=lambda x: (x[0], -x[1]))
    for rnd, _v, _pid in sorted(gained, key=lambda x: (x[0], -x[1])):
        if not left:
            break
        same = [x for x in left if x[0] == rnd]
        later = [x for x in left if x[0] > rnd]
        left.remove(same[0] if same else later[0] if later else left[-1])
    return left[:MOST_PER_TEAM]


def award(league, order):
    """This year's compensatory picks, from last spring's free agency (offseason_start,
    before the new league year: contracts and records are still last season's). order: the
    draft order. A league's first draft has none: nobody has moved in free agency yet."""
    store = _store(league)
    last = league.season - 1
    moves = store["comp_moves"].get(str(last))
    if moves is None:
        return []
    cut = _cut_early(league, last)
    moves = [m for m in moves if (m["pid"], m["to"]) not in cut]
    value, rounds = values(league, last, moves)
    lost, gained = defaultdict(list), defaultdict(list)
    to = {}
    for m in moves:
        r = rounds[m["pid"]]
        if r is not None:
            to[m["pid"]] = m["to"]
            lost[m["from"]].append((r, value[m["pid"]], m["pid"]))
            gained[m["to"]].append((r, value[m["pid"]], m["pid"]))
    picks, extra = [], []
    for tid in sorted(lost):
        for r, v, pid in net(lost[tid], gained[tid]):
            picks.append({"round": r, "team": tid, "pid": pid, "to": to[pid], "kind": "lost", "value": v})
        over = sum(x[1] for x in lost[tid]) - sum(x[1] for x in gained[tid])
        if len(lost[tid]) == len(gained[tid]) and over >= NET_VALUE:
            best = max(lost[tid], key=lambda x: x[1])
            extra.append({"round": 7, "team": tid, "pid": best[2], "to": to[best[2]], "kind": "net value", "value": over})
    picks.sort(key=lambda x: (x["round"], -x["value"], x["team"]))
    extra.sort(key=lambda x: (-x["value"], x["team"]))
    picks = (picks + extra)[:MOST]
    store["comp_earned"] = len(picks)
    for tid in order:
        if len(picks) >= MOST:
            break
        picks.append({"round": 7, "team": tid, "pid": None, "to": None, "kind": "extra", "value": 0})
    store["comp"][str(league.season)] = picks
    for k in [k for k in store["comp_moves"] if int(k) < last]:
        del store["comp_moves"][k]
    return picks


def picks(league, season):
    """That draft's compensatory picks: [(key, record)], in the order they're made ([] if none)."""
    t = getattr(league, "trades", None) or {}
    return [(f"{season}-{r['round']}-{r['team']}c{i}", r)
            for i, r in enumerate((t.get("comp") or {}).get(str(season)) or ())]


def why(league, rec):
    """'for losing CB Joe Smith to DAL' in words."""
    if rec["pid"] is None:
        return "one of the extra picks that bring the league's total to 32"
    p = league.player(rec["pid"])
    words = f"{p.position} {p.name} to {league.team(rec['to']).name}"
    return (f"for losing better free agents than they signed, led by {words}" if rec["kind"] == "net value"
            else f"for losing {words}")
