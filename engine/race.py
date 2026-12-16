# race.py
# The playoff race, worked out from results only (no odds, no dice):
#   marks(league)        who has clinched the bye, the division or a playoff spot,
#                        and who is eliminated
#   picture(league)      the seeds if the season ended today, with the tiebreaker
#                        that separates tied teams in plain words, and the teams
#                        still in the hunt
#   clinch_lines(league) what a win this week would settle ("Win and in")
# Seeding and tiebreakers are playoffs.py's own steps. Nothing here changes the
# league; answers are remembered until another game is played.
#
# Clinching is proved, never guessed. A team has clinched when no way of
# finishing the schedule (ties included) leaves it out:
#   * its own worst case (it loses every game left) is set against each rival's
#     best case, and rivals who still play each other can't both win that game;
#   * rivals who could only draw level are run through the real tiebreakers when
#     every result the tiebreaker needs is settled in that case;
#   * in the last week every possible set of results in the conference is tried.
# A tiebreak that could still go either way (strength of victory that depends on
# other games, net points, the coin toss) counts against the team, so in a rare
# case a mark can come a week later than it strictly could, but never too early
# (tools/odds_check.py plays thousands of seasons out to check).
# Results are counted in half-wins everywhere (win 2, tie 1) to stay exact.

from collections import defaultdict
from itertools import combinations, product

from . import playoffs as po

WILD_CARDS = po.SEEDS_PER_CONF - 4
EPS = 1e-9
MARK_TEXT = {"z": "Clinched the #1 seed and the first-round bye", "y": "Clinched the division",
             "x": "Clinched a playoff spot", "e": "Eliminated from the playoffs"}


class Board:
    """The season as whole numbers. assume: {game id: home half-wins} for what-ifs."""

    def __init__(self, league, assume=None):
        self.league = league
        self.teams = {t.id: t for t in league.teams}
        self.conf = {t.id: t.conference for t in league.teams}
        self.div = {t.id: (t.conference, t.division) for t in league.teams}
        self.games, self.kind, self.res, self.gid = [], [], [], []
        self.by = defaultdict(list)            # team -> [(opponent, game index, at home)]
        self.meet = defaultdict(list)          # (team, opponent) -> [(game index, at home)]
        for g in league.schedule:
            h, a = g["home"], g["away"]
            i = len(self.games)
            self.games.append((h, a))
            self.gid.append(g["id"])
            self.kind.append(2 if self.div[h] == self.div[a] else 1 if self.conf[h] == self.conf[a] else 0)
            if g["played"]:
                r = 2 if g["home_score"] > g["away_score"] else 1 if g["home_score"] == g["away_score"] else 0
            else:
                r = (assume or {}).get(g["id"])
            self.res.append(r)
            self.by[h].append((a, i, True))
            self.by[a].append((h, i, False))
            self.meet[h, a].append((i, True))
            self.meet[a, h].append((i, False))
        self.cur, self.left = {}, {}
        for t in self.teams:
            rs = [self.mine(self.res, i, home) for _o, i, home in self.by[t]]
            self.cur[t] = sum(r for r in rs if r is not None)
            self.left[t] = sum(r is None for r in rs)
        self.open = [i for i, r in enumerate(self.res) if r is None]
        self._common = {}

    @staticmethod
    def mine(res, i, home):
        r = res[i]
        return None if r is None else r if home else 2 - r

    def mates(self, t):
        return [o for o in self.teams if o != t and self.div[o] == self.div[t]]

    def rivals(self, t):
        return [o for o in self.teams if o != t and self.conf[o] == self.conf[t]]

    def play_out(self, res, t, wins):
        """t's open games in `res`, all won or all lost."""
        for _o, i, home in self.by[t]:
            if self.res[i] is None:
                res[i] = 2 if home == wins else 0

    # ---- Tiebreakers when some results are still unknown ------------------
    # (playoffs._division_steps and _wildcard_steps in the same order; every game
    # of the tied teams is settled, other teams' games may not be)
    def _h2h(self, res, t, others):
        got = [self.mine(res, i, home) for o in others for i, home in self.meet[t, o]]
        return sum(got) / len(got) if got else None

    def _share(self, res, t, least):
        got = [self.mine(res, i, home) for _o, i, home in self.by[t] if self.kind[i] >= least]
        return sum(got) / len(got) if got else None

    def _common_share(self, res, t, group, need):
        key = (t, frozenset(group))
        idx = self._common.get(key)
        if idx is None:
            opps = set.intersection(*({o for o, _i, _h in self.by[u]} for u in group)) - set(group)
            idx = self._common[key] = [(i, home) for o, i, home in self.by[t] if o in opps]
        if len(idx) < max(1, need):
            return None
        return sum(self.mine(res, i, home) for i, home in idx) / len(idx)

    def _sweep(self, res, group):
        def all_of(u, want):
            return all(self.meet[u, o] and all(self.mine(res, i, h) == want for i, h in self.meet[u, o])
                       for o in group if o != u)
        for u in group:
            if all_of(u, 2):
                return {t: float(t == u) for t in group}
        losers = [u for u in group if all_of(u, 0)]
        if losers:
            return {t: float(t not in losers) for t in group}
        return None

    def _weights(self, res, t, victory):
        """{opponent: weight} of strength of victory (or schedule)."""
        w = defaultdict(float)
        for o, i, home in self.by[t]:
            w[o] += self.mine(res, i, home) if victory else 1
        total = sum(w.values())
        return {o: x / total for o, x in w.items()} if total else {}

    def _gap(self, res, wt, wu):
        """(least, most) that a weighted opponents' record can lead another's by."""
        c = defaultdict(float)
        for o, x in wt.items():
            c[o] += x
        for o, x in wu.items():
            c[o] -= x
        # (settled games are in self.cur; only the open ones can still move it)
        lo = hi = sum(x * self.cur[o] for o, x in c.items())
        for i in self.open:
            h, a = self.games[i]
            ch, ca = c.get(h, 0.0), c.get(a, 0.0)
            if not ch and not ca:
                continue
            r = res[i]
            if r is None:
                lo += 2 * min(ch, ca)
                hi += 2 * max(ch, ca)
            else:
                x = ch * r + ca * (2 - r)
                lo += x
                hi += x
        return lo, hi

    def possible(self, res, group, division):
        """Every team that might win this tie (one team when it's settled)."""
        group = list(group)
        while len(group) > 1:
            others = {t: [o for o in group if o != t] for t in group}
            if division:
                steps = [lambda: {t: self._h2h(res, t, others[t]) for t in group},
                         lambda: {t: self._share(res, t, 2) for t in group},
                         lambda: {t: self._common_share(res, t, group, 1) for t in group},
                         lambda: {t: self._share(res, t, 1) for t in group}]
            else:
                steps = [lambda: ({t: self._h2h(res, t, others[t]) for t in group} if len(group) == 2
                                  else self._sweep(res, group)),
                         lambda: {t: self._share(res, t, 1) for t in group},
                         lambda: {t: self._common_share(res, t, group, 4) for t in group}]
            for step in steps:
                vals = step()
                if vals is None or any(v is None for v in vals.values()):
                    continue
                top = max(vals.values())
                best = [t for t in group if abs(vals[t] - top) < EPS]
                if len(best) < len(group):
                    group = best
                    break
            else:
                for victory in (True, False):
                    w = {t: self._weights(res, t, victory) for t in group}
                    beaten, level = set(), True
                    for t in group:
                        for u in group:
                            if t != u:
                                lo, hi = self._gap(res, w[t], w[u])
                                if lo > EPS:
                                    beaten.add(u)
                                if hi > EPS or lo < -EPS:
                                    level = False
                    if not level:
                        return {t for t in group if t not in beaten}
                return set(group)              # net points, the coin toss: anyone
        return set(group)


# ---------------------------------------------------------------------------
# Can these teams all get there? (rivals who still play each other)
# ---------------------------------------------------------------------------

def _share_out(games, room):
    """Can every game between these teams (2 half-wins each) be shared out so no
    team takes more than its `room`? Returns None if so, else a set of teams
    whose games don't fit. games: {(a, b): number}; room: {team: half-wins}."""
    left = dict(room)
    given = {}                                        # (pair, team) -> half-wins
    for pair, n in games.items():
        for _ in range(2 * n):
            # Give one half-win to a team with room, moving earlier ones along if needed.
            seen, stack, came = set(pair), list(pair), {t: None for t in pair}
            start = {t: pair for t in pair}
            found = None
            while stack:
                t = stack.pop()
                if left[t] > 0:
                    found = t
                    break
                for p in games:
                    if t in p and given.get((p, t), 0) > 0:
                        o = p[0] if p[1] == t else p[1]
                        if o not in seen:
                            seen.add(o)
                            came[o] = (t, p)
                            stack.append(o)
            if found is None:
                return seen
            t = found
            left[t] -= 1
            while came[t] is not None:
                prev, p = came[t]
                given[p, t] = given.get((p, t), 0) + 1
                given[p, prev] -= 1
                t = prev
            given[start[t], t] = given.get((start[t], t), 0) + 1
    return None


def _mutual(b, teams):
    """{(a, b): open games} between these teams."""
    out = defaultdict(int)
    for i in b.open:
        h, a = b.games[i]
        if h in teams and a in teams:
            out[min(h, a), max(h, a)] += 1
    return dict(out)


def _all_reach(b, group, target):
    """Can every team in `group` finish with at least target[t] half-wins?"""
    mutual = _mutual(b, group)
    inside = defaultdict(int)
    for (x, y), n in mutual.items():
        inside[x] += n
        inside[y] += n
    # Losing a game inside the group costs 2: share the LOSSES out within each team's slack.
    slack = {t: b.cur[t] + 2 * b.left[t] - target[t] for t in group}
    return all(s >= 0 for s in slack.values()) and _share_out(mutual, slack) is None


# ---------------------------------------------------------------------------
# Clinched
# ---------------------------------------------------------------------------

def _level_wins(b, t, level, division):
    """t lost out and every team in a subset of `level` won out, all tied: does t win
    every such tie? (subsets whose members still play each other can't happen)"""
    for k in range(1, len(level) + 1):
        for sub in combinations(level, k):
            if not division and len({b.div[r] for r in sub}) < len(sub):
                continue                              # one team per division takes part
            if _mutual(b, sub):
                continue
            res = list(b.res)
            for r in sub:
                b.play_out(res, r, True)
            b.play_out(res, t, False)
            if b.possible(res, (t,) + sub, division) != {t}:
                return False
    return True


def _clinched_division(b, t):
    low = b.cur[t]
    best = {o: b.cur[o] + 2 * b.left[o] for o in b.mates(t)}
    if max(best.values()) > low:
        return False
    return _level_wins(b, t, [o for o, v in best.items() if v == low], True)


def _clinched_bye(b, t):
    low = b.cur[t]
    best = {o: b.cur[o] + 2 * b.left[o] for o in b.rivals(t)}
    if max(best.values()) > low or not _clinched_division(b, t):
        return False
    return _level_wins(b, t, [o for o, v in best.items() if v == low and b.div[o] != b.div[t]], False)


def _clinched_berth(b, t):
    low = b.cur[t]
    best = {o: b.cur[o] + 2 * b.left[o] for o in b.rivals(t)}
    own = [o for o in b.mates(t) if best[o] >= low]
    # A team that can only draw level and would lose that tie for certain is no threat, as long as
    # no division rival can hold this team back in a tie (then someone else could slip in front).
    free = len(own) == 1 and sum(b.mine(b.res, i, h) or 0 for i, h in b.meet[t, own[0]]) == 4
    safe = set()
    for r, v in best.items():
        if v == low and free and b.div[r] != b.div[t]:
            res = list(b.res)
            b.play_out(res, r, True)
            b.play_out(res, t, False)
            h2h = b._h2h(res, t, [r])
            if (h2h is None or h2h >= 1) and b._share(res, t, 1) > b._share(res, r, 1) + EPS:
                safe.add(r)
    by_div = defaultdict(list)
    for r, v in best.items():
        if v >= low and r not in safe:
            by_div[b.div[r]].append(r)
    if not by_div.get(b.div[t]):
        return False            # (it wins its division or ties for it: _clinched_division decides)
    # One team per division takes the division (unless a "safe" team might), the others take wild cards.
    free_one = {d: 0 if any(b.div[r] == d for r in safe) else 1 for d in by_div}
    if sum(max(0, len(x) - free_one[d]) for d, x in by_div.items()) < WILD_CARDS:
        return True
    target = defaultdict(lambda: low)
    for d in by_div:
        by_div[d].sort(key=lambda r: -b.cur[r])
    mine = b.div[t]
    others = [d for d in by_div if d != mine]
    for sizes in product(range(1, len(by_div[mine]) + 1), *(range(0, len(by_div[d]) + 1) for d in others)):
        used = list(zip([mine] + others, sizes))
        if sum(max(0, n - free_one[d]) for d, n in used if n) != WILD_CARDS \
                or any(n == 1 and free_one[d] and d != mine for d, n in used):
            continue
        for picks in product(*(combinations(by_div[d], n) for d, n in used)):
            if _all_reach(b, [r for p in picks for r in p], target):
                return False
    return True


# ---------------------------------------------------------------------------
# Eliminated
# ---------------------------------------------------------------------------

def _room(b, t):
    """t wins out: how many half-wins each rival can still take and not pass it."""
    cap = b.cur[t] + 2 * b.left[t]
    return {o: cap - b.cur[o] for o in b.rivals(t)}


def _held(b, teams, room):
    """None if these teams can all be held to their room, else the teams that can't be."""
    over = {o for o in teams if room[o] < 0}
    if over:
        return over
    return _share_out(_mutual(b, teams), {o: room[o] for o in teams})


def _can_win_division(b, t):
    room = _room(b, t)
    mates = b.mates(t)
    if _held(b, mates, room) is not None:
        return False
    # Exactly one rival can reach it, and only a lost tiebreaker is left.
    level = [o for o in mates if 2 * b.left[o] >= room[o]]
    if len(level) == 1 and room[level[0]] == 0:
        res = list(b.res)
        b.play_out(res, level[0], False)
        b.play_out(res, t, True)
        return t in b.possible(res, (t, level[0]), True)
    return True


def _can_get_bye(b, t):
    return _held(b, b.rivals(t), _room(b, t)) is None and _can_win_division(b, t)


def _can_make_it(b, t, can_div):
    room = _room(b, t)
    rivals = b.rivals(t)
    if can_div:
        return True
    seen, budget = set(), [400]

    def spots(over):
        n = defaultdict(int)
        for o in over:
            n[b.div[o]] += 1
        return sum(k - 1 for k in n.values())

    def search(over):
        """`over`: the teams allowed to finish ahead."""
        if spots(over) >= WILD_CARDS:
            return False
        if over in seen:
            return False
        seen.add(over)
        budget[0] -= 1
        if budget[0] <= 0:
            return True                               # can't prove it: not eliminated
        bad = _held(b, [o for o in rivals if o not in over], room)
        if bad is None:
            return True
        forced = [o for o in bad if room[o] < 0]
        if forced:
            return search(over | frozenset(forced))
        return any(search(over | {o}) for o in sorted(bad, key=lambda o: room[o]))
    return search(frozenset())


# ---------------------------------------------------------------------------
# The last week: every possible set of results
# ---------------------------------------------------------------------------

LAST_WEEK_GAMES = 8        # at most this many open games in a conference, all inside it


def _every_result(b, conf):
    """{team: {own result (2/1/0/None): [always in, ever in, always first in division,
    ever, always the top seed, ever]}} over every way this conference's open games can
    end. None if too many are open (or one is against the other conference)."""
    teams = [t for t in b.teams if b.conf[t] == conf]
    open_ = [i for i in b.open if b.conf[b.games[i][0]] == conf or b.conf[b.games[i][1]] == conf]
    if len(open_) > LAST_WEEK_GAMES or any(not b.kind[i] for i in open_):
        return None
    divs = sorted({b.div[t] for t in teams})
    by_div = {d: [t for t in teams if b.div[t] == d] for d in divs}
    own = {}                                          # team -> its open game (index, at home)
    for i in open_:
        h, a = b.games[i]
        if h in own or a in own or b.kind[i] != 2:
            return None                               # (two open games, or not inside a division)
        own[h], own[a] = (i, True), (i, False)
    out = {t: {} for t in teams}
    div_games = {d: [i for i in open_ if b.div[b.games[i][0]] == d] for d in divs}
    res = list(b.res)

    mine_now = {}                                     # team -> its result in the outcome being tried

    def note(inside, firsts, top):
        for t in teams:
            rec = out[t].get(mine_now.get(t))
            if rec is None:
                rec = out[t][mine_now.get(t)] = [True, False, True, False, True, False]
            rec[1 if t in inside else 0] = t in inside
            rec[3 if t in firsts else 2] = t in firsts
            rec[5 if t == top else 4] = t == top

    memo = {}

    def tie(group, division):
        # What the tiebreakers read of the open games: the tied teams' own (and, for strength of
        # victory, everybody's: only remembered when the answer didn't need them).
        key = (group, division, tuple([mine_now.get(t) for t in group]))
        hit = memo.get(key)
        if hit is None:
            part = list(b.res)
            for t in group:
                if t in own:
                    part[own[t][0]] = res[own[t][0]]
            got = b.possible(part, group, division)
            hit = memo[key] = tuple(got)
        if len(hit) > 1:
            return tuple(b.possible(res, group, division))
        return hit

    def run(choices):
        """Seed the conference once, taking choices[k] at the k-th open tiebreak.
        Returns the number of options at each."""
        sizes = []

        def pick(group, division):
            if len(group) == 1:
                return group[0]
            opts = tie(tuple(sorted(group)), division)
            if len(opts) == 1:
                return opts[0]
            opts = sorted(opts)
            k = len(sizes)
            sizes.append(len(opts))
            return opts[choices[k] if k < len(choices) else 0]
        pts = {t: b.cur[t] + mine_now.get(t, 0) for t in teams}
        order, left = {}, set(teams)
        firsts = []
        for d in divs:
            top = max(pts[t] for t in by_div[d])
            w = pick([t for t in by_div[d] if pts[t] == top], True)
            firsts.append(w)
            left.discard(w)
        top = max(pts[t] for t in firsts)
        first = pick([t for t in firsts if pts[t] == top], False)
        inside = set(firsts)
        for _ in range(WILD_CARDS):
            top = max(pts[t] for t in left)
            tied = defaultdict(list)
            for t in left:
                if pts[t] == top:
                    tied[b.div[t]].append(t)
            reps = []
            for d, g in sorted(tied.items()):
                if (d, frozenset(g)) not in order:
                    order[d, frozenset(g)] = pick(sorted(g), True)
                reps.append(order[d, frozenset(g)])
            w = pick(reps, False)
            inside.add(w)
            left.discard(w)
        note(inside, set(firsts), first)
        return sizes

    for combo in product((2, 0, 1), repeat=len(open_)):
        for i, r in zip(open_, combo):
            res[i] = r
            h, a = b.games[i]
            mine_now[h], mine_now[a] = r, 2 - r
        choices = []
        while True:
            sizes = run(choices)
            choices = choices + [0] * (len(sizes) - len(choices))
            while choices and choices[-1] + 1 >= sizes[len(choices) - 1]:
                choices.pop()
            if not choices:
                break
            choices[-1] += 1
    return out


# ---------------------------------------------------------------------------
# The marks
# ---------------------------------------------------------------------------

def _memo(league, name, build):
    """Remembered until another game is played."""
    box = league.__dict__.setdefault("_race_memo", {})
    key = (league.season, league.stage, sum(g["played"] for g in league.schedule), len(league.schedule),
           bool(league.playoff_seeds))
    if box.get("key") != key:
        box.clear()
        box["key"] = key
    if name not in box:
        box[name] = build()
    return box[name]


def _quick(b, t):
    """This team's status by the proofs above: {"bye", "div", "berth" (clinched),
    "can_bye", "can_div", "can"}."""
    div = _clinched_division(b, t)
    berth = div or _clinched_berth(b, t)
    bye = div and _clinched_bye(b, t)
    can_div = div or _can_win_division(b, t)
    can = berth or _can_make_it(b, t, can_div)
    return {"bye": bye, "div": div, "berth": berth, "can": can, "can_div": can_div and can,
            "can_bye": bye or (can and can_div and _can_get_bye(b, t))}


def status(league):
    """{team: {"bye", "div", "berth", "can", "can_div", "can_bye", "if": ...}}. "if" (last week
    only): {own result: the same marks if its game ends that way}."""
    def build():
        b = Board(league)
        out = {}
        if not b.open and b.games:
            seeds = league.playoff_seeds or po.seeds(league)
            for ids in seeds.values():
                for i, t in enumerate(ids):
                    out[t] = {"bye": i == 0, "div": i < 4, "berth": True, "can": True, "can_div": i < 4,
                              "can_bye": i == 0}
            for t in b.teams:
                out.setdefault(t, dict.fromkeys(("bye", "div", "berth", "can", "can_div", "can_bye"), False))
            return out
        # Nothing can be settled while everyone still has plenty of games left.
        early = sum(b.left.values()) > 0.6 * 2 * len(b.games)
        for t in b.teams:
            out[t] = ({"bye": False, "div": False, "berth": False, "can": True, "can_div": True, "can_bye": True}
                      if early else _quick(b, t))
        if early:
            return out
        for conf in sorted(set(b.conf.values())):
            rec = _every_result(b, conf)
            if rec is None:
                continue
            for t, by in rec.items():
                def marks_of(rs):
                    return {"berth": all(r[0] for r in rs), "can": any(r[1] for r in rs),
                            "div": all(r[2] for r in rs), "can_div": any(r[3] for r in rs),
                            "bye": all(r[4] for r in rs), "can_bye": any(r[5] for r in rs)}
                out[t] = marks_of(list(by.values()))
                out[t]["if"] = {r: marks_of([x]) for r, x in by.items() if r is not None}
        return out
    return _memo(league, "status", build)


def mark_of(st):
    """'z', 'y', 'x', 'e' or ''."""
    return "z" if st["bye"] else "y" if st["div"] else "x" if st["berth"] else "e" if not st["can"] else ""


def marks(league):
    """{team: 'z' (clinched the bye), 'y' (division), 'x' (playoff spot), 'e' (eliminated) or ''}."""
    if not league.schedule or league.stage == "preseason":
        return {t.id: "" for t in league.teams}
    return {t: mark_of(st) for t, st in status(league).items()}


# ---------------------------------------------------------------------------
# What a win settles this week
# ---------------------------------------------------------------------------

def clinch_lines(league, week):
    """{team: text} for this week's games, whatever happens elsewhere: "clinches the division with
    a win", "is out with a loss". Empty until something is near."""
    def build():
        out = {}
        now = status(league)
        games = [g for g in league.schedule if g["week"] == week and not g["played"]]
        if not games or sum(g["played"] for g in league.schedule) < 0.6 * len(league.schedule):
            return out
        for g in games:
            for t, home in ((g["home"], True), (g["away"], False)):
                st = now[t]
                if st["bye"] or not st["can"]:
                    continue
                if "if" in st:
                    win, lose = st["if"][2], st["if"][0]
                else:
                    win = _quick(Board(league, {g["id"]: 2 if home else 0}), t)
                    lose = {"can": st["berth"] or _quick(Board(league, {g["id"]: 0 if home else 2}), t)["can"]}
                said = []
                for key, words in (("bye", "the #1 seed and the bye"), ("div", "the division"),
                                   ("berth", "a playoff spot")):
                    if win[key] and not st[key]:
                        said.append(f"clinches {words} with a win")
                        break
                if not lose["can"]:
                    said.append("is out with a loss")
                if said:
                    out[t] = " and ".join(said)
        return out
    return _memo(league, f"clinch-{week}", build)


# ---------------------------------------------------------------------------
# Ties in plain words
# ---------------------------------------------------------------------------

_DIV_NAMES = ["head-to-head", "division record", "record in common games", "conference record",
              "strength of victory", "strength of schedule", "net points in conference games",
              "net points in all games"]
_WC_NAMES = ["head-to-head", "conference record", "record in common games", "strength of victory",
             "strength of schedule", "net points in conference games", "net points in all games"]


def _wlt(rs):
    w, l, t = sum(r == 1.0 for r in rs), sum(r == 0.0 for r in rs), sum(r == 0.5 for r in rs)
    return f"{w}-{l}" + (f"-{t}" if t else "")


def _value(res, name, t, group, division):
    """One team's number at a step, as a fan would write it."""
    games = res.games[t]
    others = set(group) - {t}
    if name == "head-to-head":
        return _wlt([r for o, r, *_ in games if o in others])
    if name == "division record":
        return _wlt([r for o, r, *_ in games if res.same_div(t, o)])
    if name == "conference record":
        return _wlt([r for o, r, *_ in games if res.same_conf(t, o)])
    if name == "record in common games":
        common = set.intersection(*({o for o, *_ in res.games[u]} for u in group)) - set(group)
        return _wlt([r for o, r, *_ in games if o in common])
    if name in ("strength of victory", "strength of schedule"):
        v = res.sov(t) if name.endswith("victory") else res.sos(t)
        return f"{v:.3f}".lstrip("0") if v < 1 else f"{v:.3f}"
    v = res.net_conf(t) if "conference" in name else res.net_all(t)
    return f"{v:+d}"


def _traced(group, res, division):
    """playoffs._best_of with its reasons: (winner, {dropped team: (step, group then, winner's side)})."""
    group = list(group)
    why = {}
    names = _DIV_NAMES if division else _WC_NAMES
    while len(group) > 1:
        steps = po._division_steps(group, res) if division else po._wildcard_steps(group, res)
        for name, step in zip(names, steps):
            vals = {t: step(t) for t in group}
            if any(v is None for v in vals.values()):
                continue
            top = max(vals.values())
            best = [t for t in group if abs(vals[t] - top) < EPS]
            if len(best) < len(group):
                for t in group:
                    if t not in best:
                        why[t] = (name, list(group))
                group = best
                break
        else:
            w = max(group, key=lambda t: res.coin_order[t])
            why.update({t: ("coin toss", list(group)) for t in group if t != w})
            return w, why
    return group[0], why


def _reason_text(league, res, winner, loser, why, division):
    name, group = why
    city = lambda t: league.team(t).city
    if name == "coin toss":
        return f"{city(winner)} is ahead of {city(loser)} on a coin toss: every tiebreaker before it is even."
    a, c = _value(res, name, winner, group, division), _value(res, name, loser, group, division)
    if name == "head-to-head" and len(group) > 2:
        if not division:
            if all(r == 1.0 for o, r, *_ in res.games[winner] if o in group):
                return f"{city(winner)} beat every team it's tied with."
            return f"{city(loser)} lost to every team it's tied with."
        return (f"{city(winner)} is ahead of {city(loser)} on games among the {len(group)} tied teams: "
                f"{a} to {c}.")
    if name == "head-to-head":
        if a.startswith("1-0"):
            return f"{city(winner)} is ahead of {city(loser)} because it won their game."
        return f"{city(winner)} is ahead of {city(loser)} on head-to-head: {a}."
    return f"{city(winner)} is ahead of {city(loser)} on {name}: {a} to {c}."


def _ordered(league, teams, res, division):
    """playoffs.order() with, for each team, why it is ahead of the next one it's tied with:
    [(team, reason or "")]."""
    remaining, picks = list(teams), []
    while remaining:
        top = max(res.pct(t) for t in remaining)
        tied = [t for t in remaining if abs(res.pct(t) - top) < EPS]
        why = {}
        reps = tied
        if not division:
            by_div = defaultdict(list)
            for t in tied:
                by_div[res.teams[t].conference, res.teams[t].division].append(t)
            reps = []
            for g in by_div.values():
                w, y = _traced(g, res, True)
                reps.append(w)
                why.update({t: (w, x, True) for t, x in y.items()})
        pick, y = _traced(reps, res, division)
        why.update({t: (pick, x, division) for t, x in y.items()})
        picks.append((pick, why))
        remaining.remove(pick)
    out = []
    for k, (t, why) in enumerate(picks):
        text = ""
        if k + 1 < len(picks):
            nxt = picks[k + 1][0]
            if nxt in why and why[nxt][0] == t:
                text = _reason_text(league, res, t, nxt, why[nxt][1], why[nxt][2])
        out.append((t, text))
    return out


def division_reasons(league):
    """{team: why it stands ahead of the division rival right below it on the same record}."""
    def build():
        res = po.Results(league)
        out = {}
        for by_div in po.division_order(league, res).values():
            for ids in by_div.values():
                out.update({t: txt for t, txt in _ordered(league, ids, res, True) if txt})
        return out
    return _memo(league, "division_reasons", build)


# ---------------------------------------------------------------------------
# The playoff picture
# ---------------------------------------------------------------------------

def picture(league):
    """If the season ended today: {conference: {"seeds": [(team, how, reason)], "rest": [(team, games
    behind the last spot, reason)]}}. how: 'division leader' / 'wild card'; reason: the tiebreaker
    that keeps it ahead of the next team on the same record, in words."""
    def build():
        res = po.Results(league)
        out = {}
        for conf, by_div in po.division_order(league, res).items():
            winners = _ordered(league, [ids[0] for ids in by_div.values()], res, False)
            rest = _ordered(league, [t for ids in by_div.values() for t in ids[1:]], res, False)
            wild, out_ = rest[:WILD_CARDS], rest[WILD_CARDS:]
            last = wild[-1][0]

            def halves(t):
                rs = [r for _o, r, *_ in res.games[t]]
                return sum(rs), len(rs) - sum(rs)
            lw, ll = halves(last)
            behind = []
            for t, why in out_:
                w, l = halves(t)
                behind.append((t, ((lw - w) + (l - ll)) / 2, why))
            # (why the last team in beats the first team out, if they're level)
            out[conf] = {"seeds": [(t, "division leader", why) for t, why in winners]
                         + [(t, "wild card", why) for t, why in wild], "rest": behind}
        return out
    return _memo(league, "picture", build)
