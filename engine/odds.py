# odds.py
# The league's oddsmakers: how strong every team is right now, the point spread
# and win chance of each game, playoff odds, power rankings and a short preview
# of a game. Who has clinched and the seeds today are race.py (no odds there).
#
# What the oddsmakers go by is only what everybody can see:
#   the healthy starters' ratings   as the league as a whole rates them
#                                   (evaluation.public_overall: every staff's shared
#                                   view, mistakes included; never the true ratings,
#                                   and no hidden rating is read)
#   the results so far              how much better or worse than its lineup a team
#                                   has played, given who it played and where
# So a spread can be wrong about a team the way a real one can.
#
# Nothing here changes the league. The playoff odds roll their own dice (seeded by
# the league, season and week), so looking at them moves nothing else; everything is
# remembered until a game is played or a lineup changes.
#
# The numbers below were fitted on games the sim played (tools/odds_check.py; see
# tools/README.md). Refit them if the sim's balance between positions changes.

import math
import random

from . import evaluation
from . import playoffs as po
from . import race
from . import season as S

# ---- Knobs -------------------------------------------------------------------
# Points of margin for each rating point (internal scale) a starter is better than the league's average starter at his
# spot. Least squares on 13,680 games the sim played (Dec 16: 12 leagues x 4 seasons, half of them drafted at the
# start; the league's view of the ratings costs only about 0.15 points a game against the true ones).
SPOT_POINTS = {"QB": 0.225, "RB": 0.074, "WR1": 0.077, "WR2": 0.077, "WR3": 0.077, "TE1": 0.032,
               "LT": 0.037, "LG": 0.034, "C": 0.034, "RG": 0.034, "RT": 0.037,
               "LE": 0.038, "LDT": 0.024, "RDT": 0.024, "RE": 0.038, "WLB": 0.055, "MLB": 0.055, "SLB": 0.055,
               "CB1": 0.058, "CB2": 0.058, "NB": 0.058, "FS": 0.049, "SS": 0.049, "K": 0.053, "P": 0.043}
HOME_POINTS = 2.0            # what playing at home is worth (fitted too; real NFL 2015-25: 1.7)
GAME_SD = 12.6               # how far final margins scatter around the spread (real NFL 2015-25: 12.7)
FORM_SD = 2.0                # how much better or worse than its lineup a team can really be, in points (tried 0.5 to 3:
                             # 2 predicts the next games best)
DRIFT_SD = 1.5               # how much a team can still change by the end of the season (injuries, form)
ODDS_FROM_WEEK = 8           # playoff odds are shown from this week on
SIMS_WORLDS, SIMS_EACH = 100, 20    # playoff odds: 100 guesses at how good everyone really is x 20 seasons each
# ------------------------------------------------------------------------------

SPOTS = list(SPOT_POINTS)
_EVAL_NOTES = ("_eval_priors", "_eval_growth", "_eval_public", "_eval_chart_tape")
UNITS = {                    # for previews: unit -> its spots
    "quarterback": ["QB"], "ground game": ["RB", "LT", "LG", "C", "RG", "RT"],
    "receivers": ["WR1", "WR2", "WR3", "TE1"], "offensive line": ["LT", "LG", "C", "RG", "RT"],
    "pass rush": ["LE", "LDT", "RDT", "RE"], "run defense": ["LDT", "RDT", "WLB", "MLB", "SLB"],
    "secondary": ["CB1", "CB2", "NB", "FS", "SS"]}


def _phi(z):
    return 0.5 * (1.0 + math.erf(z / math.sqrt(2.0)))


def available(league):
    """Are there spreads right now? (the regular season and the playoffs)"""
    return league.stage in (S.REGULAR_SEASON, S.PLAYOFFS) and bool(league.schedule)


def odds_open(league):
    """Are there playoff odds right now? (from week 8 to the Glory Bowl)"""
    return (league.stage == S.PLAYOFFS
            or (league.stage == S.REGULAR_SEASON and league.week >= ODDS_FROM_WEEK))


# ---------------------------------------------------------------------------
# Who plays, and how good the lineup is
# ---------------------------------------------------------------------------

def line_up(league, tid, out):
    """[player id or None] for each of SPOTS: the first man on the depth chart who is on the
    roster and not in `out`."""
    chart = league.depth_charts.get(tid, {})
    used, picks = set(), []
    for spot in SPOTS:
        pid = next((p for p in chart.get(spot, ()) if p not in used and p not in out
                    and league.rosters.get(p) == tid), None)
        picks.append(pid)
        if pid is not None:
            used.add(pid)
    return tuple(picks)


def _out_for(league, tid, ahead):
    """Players hurt too long to play `ahead` weeks from now (0 = this week)."""
    cal = S.calendar(league)
    return {pid for pid, inj in league.injuries.items()
            if inj.get("team") == tid and inj.get("weeks", 0) > ahead and inj.get("week", 0) < cal}


class Ratings:
    """Every team's strength in points against an average team, as of this week."""

    def __init__(self, league, line_ups, before=None):
        """before: only results from weeks before this one (default: before the current week)."""
        self.league = league
        self.ids = [t.id for t in league.teams]
        self.line_ups = line_ups
        self._roster, self._notes = {}, {}
        now = {t: self._spot_ratings(line_ups[t]) for t in self.ids}
        self.spot_avg = []
        for k in range(len(SPOTS)):
            vals = [r[k] for r in now.values() if r[k] is not None]
            self.spot_avg.append(sum(vals) / len(vals) if vals else 50.0)
        self.now = now
        self.today = {t: self._points(now[t]) for t in self.ids}
        full = {t: self._points(self._spot_ratings(line_up(league, t, ()))) for t in self.ids}
        self.full = full
        self._results(full, before)

    def _spot_ratings(self, picks):
        # Evaluation remembers what it works out (the typical player at each position) the first time
        # anyone asks in a season, and every staff's decisions use that. So the oddsmakers keep notes
        # of their own: otherwise looking at a spread would change what teams do later.
        lg, d = self.league, self.league.__dict__
        theirs = {k: d.pop(k) for k in _EVAL_NOTES if k in d}
        d.update(self._notes)
        try:
            return [evaluation.public_overall(lg, lg.player(p)) if p is not None else None for p in picks]
        finally:
            self._notes = {k: d.pop(k) for k in _EVAL_NOTES if k in d}
            d.update(theirs)

    def _points(self, ratings):
        # (A spot nobody is left for counts as a man 12 points under the average starter.)
        return sum(w * ((r - m) if r is not None else -12.0)
                   for w, r, m in zip(SPOT_POINTS.values(), ratings, self.spot_avg))

    def _results(self, full, before):
        """How much better or worse than its lineup each team has played (points): the margins so
        far against what the lineups said, everybody's opponents counted, pulled toward zero
        while there are few games (least squares with a FORM_SD prior)."""
        lg, ids = self.league, self.ids
        n = len(ids)
        at = {t: i for i, t in enumerate(ids)}
        week = before if before is not None else (lg.week if lg.stage == S.REGULAR_SEASON else 99)
        a = [[0.0] * n for _ in range(n)]
        y = [0.0] * n
        for i in range(n):
            a[i][i] = GAME_SD ** 2 / FORM_SD ** 2
        for g in lg.schedule:
            if not g["played"] or g["week"] >= week:
                continue
            h, v = at[g["home"]], at[g["away"]]
            e = g["home_score"] - g["away_score"] - HOME_POINTS - (full[g["home"]] - full[g["away"]])
            a[h][h] += 1
            a[v][v] += 1
            a[h][v] -= 1
            a[v][h] -= 1
            y[h] += e
            y[v] -= e
        inv = _inverse(a)
        self.form = {t: sum(x * b for x, b in zip(inv[at[t]], y)) for t in ids}
        self.unsure = {t: GAME_SD * math.sqrt(max(0.0, inv[at[t]][at[t]])) for t in ids}

    def points(self, tid, ahead=0):
        """Strength `ahead` weeks from now (who is back from injury by then counts)."""
        if ahead <= 0:
            return self.today[tid] + self.form[tid]
        key = (tid, ahead)
        if key not in self._roster:
            picks = line_up(self.league, tid, _out_for(self.league, tid, ahead))
            self._roster[key] = (self.today[tid] if picks == self.line_ups[tid]
                                 else self._points(self._spot_ratings(picks)))
        return self._roster[key] + self.form[tid]


def _inverse(a):
    n = len(a)
    m = [row[:] + [1.0 if i == j else 0.0 for j in range(n)] for i, row in enumerate(a)]
    for c in range(n):
        p = max(range(c, n), key=lambda r: abs(m[r][c]))
        m[c], m[p] = m[p], m[c]
        d = m[c][c]
        top = m[c] = [x / d for x in m[c]]
        for r in range(n):
            f = m[r][c]
            if r != c and f:
                m[r] = [x - f * t for x, t in zip(m[r], top)]
    return [row[n:] for row in m]


def ratings(league):
    """This week's Ratings, remembered until the week or somebody's lineup changes."""
    ups = {t.id: line_up(league, t.id, S.unavailable(league, t.id)) for t in league.teams}
    key = (league.season, league.stage, S.calendar(league), ups)
    memo = league.__dict__.get("_odds_ratings")
    if memo is None or memo[0] != key:
        memo = league.__dict__["_odds_ratings"] = (key, Ratings(league, ups))
    return memo[1]


# ---------------------------------------------------------------------------
# Spreads
# ---------------------------------------------------------------------------

def _ahead(league, g):
    """Weeks from now until this game."""
    return max(0, S.game_calendar(league, g) - S.calendar(league))


def margin(league, g, r=None):
    """The home team's expected margin."""
    r = r or ratings(league)
    k = _ahead(league, g)
    return r.points(g["home"], k) - r.points(g["away"], k) + (0.0 if g.get("neutral") else HOME_POINTS)


def line(league, g, r=None):
    """The line on a game still to be played: {"fav": team id (None: pick 'em), "spread": points,
    "home": the home team's number (-3.5 = favored by 3.5), "p": {team: chance to win}}.
    None for preseason games and games already played."""
    if g["played"] or S.is_preseason_game(g) or not available(league):
        return None
    m = margin(league, g, r)
    spread = math.floor(abs(m) * 2 + 0.5) / 2
    ph = _phi(m / GAME_SD)
    return {"fav": None if not spread else g["home"] if m > 0 else g["away"], "spread": spread,
            "home": -spread if m > 0 else spread, "p": {g["home"]: ph, g["away"]: 1.0 - ph}}


def line_text(league, ln):
    """'PIT by 3.5', 'Pick \\'em'."""
    if ln["fav"] is None:
        return "Pick 'em"
    return f"{league.team(ln['fav']).abbrev} by {ln['spread']:g}"


def pct_text(x):
    """A chance as a fan reads it: '64%', '<1%', '>99%' (0% and 100% only when it's settled)."""
    if x <= 0:
        return "0%"
    if x >= 1:
        return "100%"
    if x < 0.01:
        return "<1%"
    if x > 0.99:
        return ">99%"
    return f"{round(100 * x)}%"


def closing_line(league, g):
    """The home team's number as a game goes in the books (season.record_game), kept in its box
    score ("line") so spreads can be checked against results. Results of the same week don't
    count in it yet. Only in leagues with a team of yours: the check tools don't need it."""
    if league.user_team_id is None or S.is_preseason_game(g) or not available(league):
        return None
    ln = line(league, {**g, "played": False})
    return ln and ln["home"]


def favorites_record(league):
    """This season's favorites against the results: {"w", "l", "t", "cover": (won by more than the
    spread, less, exactly it), "miss": average points between spread and margin, "games"}, or None."""
    w = l = t = over = under = push = n = 0
    miss = 0.0
    for g in league.schedule + league.playoffs:
        home = (league.boxes.get(g["id"]) or {}).get("line") if g["played"] else None
        if home is None:
            continue
        m = g["home_score"] - g["away_score"]
        n += 1
        miss += abs(m + home)
        if not home:
            continue
        fm = m if home < 0 else -m
        w, l, t = w + (fm > 0), l + (fm < 0), t + (fm == 0)
        d = fm - abs(home)
        over, under, push = over + (d > 0), under + (d < 0), push + (d == 0)
    return {"w": w, "l": l, "t": t, "cover": (over, under, push), "miss": miss / n, "games": n} if n else None


# ---------------------------------------------------------------------------
# Playoff odds: the rest of the season, played out many times
# ---------------------------------------------------------------------------

class _Played(po.Results):
    """A finished season made of game results (race.Board's half-wins), for playoffs.py's own
    tiebreakers. Margins aren't played out: net points count the games already played."""

    def __init__(self, league, board):
        po.Results.__init__(self, league)
        self.b = board
        self.real = self.games               # (the games really played, for net points)
        self.res = list(board.res)
        self.n = {t: len(board.by[t]) for t in board.teams}
        self._of = {t: [(i, home) for _o, i, home in board.by[t]] for t in board.teams}
        self._div = {t: [(i, h) for _o, i, h in board.by[t] if board.kind[i] == 2] for t in board.teams}
        self._conf = {t: [(i, h) for _o, i, h in board.by[t] if board.kind[i]] for t in board.teams}
        self._cross = {t: [x for x in board.by[t] if board.kind[x[1]] == 1] for t in board.teams}
        self._opps = {t: [o for o, _i, _h in board.by[t]] for t in board.teams}
        self._shared = {}
        self._net = {t: (po.Results.net_conf(self, t), po.Results.net_all(self, t)) for t in board.teams}
        self.games = self
        self.half = {}

    def __getitem__(self, t):                # res.games[t], as the wild card sweep reads it (only teams of other
        # divisions in the conference can be in that tie)
        res = self.res
        return [(o, (res[i] if home else 2 - res[i]) / 2) for o, i, home in self._cross[t]]

    def _mean(self, idx):
        res = self.res
        return sum([res[i] if h else 2 - res[i] for i, h in idx]) / (2 * len(idx)) if idx else None

    def pct(self, t):
        return self.half[t] / (2 * self.n[t])

    def vs(self, t, opps):
        meet = self.b.meet
        return self._mean([x for o in opps for x in meet.get((t, o), ())])

    def div_pct(self, t):
        return self._mean(self._div[t])

    def conf_pct(self, t):
        return self._mean(self._conf[t])

    def common_pct(self, t, group):
        key = (t, frozenset(group))
        idx = self._shared.get(key)
        if idx is None:
            opps = set.intersection(*(set(self._opps[u]) for u in group)) - set(group)
            idx = self._shared[key] = [(i, h) for o, i, h in self.b.by[t] if o in opps]
        return self._mean(idx), len(idx)

    def sov(self, t):
        res, half, n = self.res, self.half, self.n
        top = low = 0.0
        for o, i, home in self.b.by[t]:
            r = res[i] if home else 2 - res[i]
            if r:
                top += r * half[o] / n[o]
                low += 2 * r
        return top / low if low else 0.0

    def sos(self, t):
        half, n = self.half, self.n
        return sum([half[o] / n[o] for o in self._opps[t]]) / (2 * self.n[t])

    def net_conf(self, t):
        return self._net[t][0]

    def net_all(self, t):
        return self._net[t][1]


def _first(teams, half, res, division):
    """The best of these teams: most half-wins, ties by the real tiebreakers."""
    top = max([half[t] for t in teams])
    tied = [t for t in teams if half[t] == top]
    if len(tied) == 1:
        return tied[0]
    if not division:
        by = {}
        div = res.b.div
        for t in tied:
            by.setdefault(div[t], []).append(t)
        tied = [g[0] if len(g) == 1 else po._best_of(g, res, True) for g in by.values()]
        if len(tied) == 1:
            return tied[0]
    return po._best_of(tied, res, division)


def _seed(divs, half, res):
    """One conference's 7 seeds (the same as playoffs.seeds)."""
    winners = [_first(d, half, res, True) for d in divs]
    rest = [t for d in divs for t in d if t not in winners]
    out = []
    for pool, n in ((winners, 4), (rest, po.SEEDS_PER_CONF - 4)):
        pool = list(pool)
        for _ in range(n):
            t = _first(pool, half, res, False)
            out.append(t)
            pool.remove(t)
    return out


def _play_bracket(seeds, pts, gauss, known):
    """Plays the rest of the playoffs: (conference champions, Glory Bowl winner). known:
    {(round, team, team): winner} of games already played. pts: each team's strength."""
    def play(rnd, hi, lo, home):
        w = known.get((rnd, min(hi, lo), max(hi, lo)))
        if w is not None:
            return w
        return hi if pts[hi] - pts[lo] + home + GAME_SD * gauss() > 0 else lo
    champs = []
    for s in seeds:
        rank = {t: i for i, t in enumerate(s)}
        alive = [s[0]] + [play(1, s[i], s[j], HOME_POINTS) for i, j in ((1, 6), (2, 5), (3, 4))]
        alive.sort(key=rank.get)
        alive = [play(2, alive[0], alive[3], HOME_POINTS), play(2, alive[1], alive[2], HOME_POINTS)]
        alive.sort(key=rank.get)
        champs.append(play(3, alive[0], alive[1], HOME_POINTS))
    return champs, play(5, champs[0], champs[1], 0.0)


def playoff_odds(league):
    """{team: {"in", "div", "bye", "conf", "title": chances 0-1, "wins": expected final wins,
    "if_win", "if_loss": chance to get in after this week's game, or None}}, or None before
    week 8 and outside the season. Worked out once, then remembered until a game is played or a
    lineup changes."""
    if not odds_open(league):
        return None
    r = ratings(league)
    key = (id(r), sum(g["played"] for g in league.schedule), sum(g["played"] for g in league.playoffs))
    memo = league.__dict__.get("_odds_race")
    if memo is None or memo[0] != key:
        memo = league.__dict__["_odds_race"] = (key, _work_out(league, r), r)
    return memo[1]


def _work_out(league, r):
    rng = random.Random(f"odds-{league.settings.get('salt', '')}-{league.season}-{S.calendar(league)}")
    b = race.Board(league)
    ids = list(b.teams)
    confs = sorted(set(b.conf.values()))
    divs = {c: [[t for t in ids if b.div[t] == d] for d in sorted({b.div[t] for t in ids if b.conf[t] == c})]
            for c in confs}
    n_in, n_div, n_bye, n_conf, n_title, wins = ({t: 0 for t in ids} for _ in range(6))
    open_ = list(b.open)
    by_id = {g["id"]: g for g in league.schedule}
    games = [(i, *b.games[i], margin(league, by_id[b.gid[i]], r)) for i in open_]
    this_week = {}                              # team -> (game index, at home) of its game this week
    for i in open_:
        if by_id[b.gid[i]]["week"] == league.week and league.stage == S.REGULAR_SEASON:
            h, a = b.games[i]
            this_week[h], this_week[a] = (i, True), (i, False)
    won = {t: [0, 0] for t in this_week}        # [seasons it won this week, and then got in]
    res = _Played(league, b)
    res.half = dict(b.cur)
    fixed = None
    known = {}
    if league.playoff_seeds:
        fixed = [league.playoff_seeds[c] for c in confs]
        known = {(g["week"], min(g["home"], g["away"]), max(g["home"], g["away"])): po.winner(g)
                 for g in league.playoffs if g["played"]}
    elif not open_:
        fixed = [po.seeds(league)[c] for c in confs]
    # How strong a team will be late in the season, for playoff games: healthy again by then.
    late = {t: r.points(t, 0 if fixed else max(1, S.n_weeks(league) + 1 - league.week)) for t in ids}
    total = SIMS_WORLDS * SIMS_EACH
    rand, gauss = rng.random, rng.gauss
    draw = lambda: gauss(0.0, 1.0)
    hres, half = res.res, res.half
    for _ in range(SIMS_WORLDS):
        # One guess at how good everyone really is.
        off = {t: gauss(0.0, math.hypot(r.unsure[t], DRIFT_SD)) for t in ids}
        pts = {t: late[t] + off[t] for t in ids}
        chance = [(i, h, a, _phi((m + off[h] - off[a]) / GAME_SD)) for i, h, a, m in games]
        for _ in range(SIMS_EACH):
            if fixed:
                seeds = fixed
            else:
                half.update(b.cur)
                for i, h, a, p in chance:
                    if rand() < p:
                        hres[i] = 2
                        half[h] += 2
                    else:
                        hres[i] = 0
                        half[a] += 2
                seeds = [_seed(divs[c], half, res) for c in confs]
            for s in seeds:
                n_bye[s[0]] += 1
                for t in s[:4]:
                    n_div[t] += 1
                for t in s:
                    n_in[t] += 1
            for t in ids:
                wins[t] += half[t]
            if won:
                inside = {t for s in seeds for t in s}
                for t, (i, home) in this_week.items():
                    if (hres[i] == 2) == home:
                        won[t][0] += 1
                        won[t][1] += t in inside
            champs, best = _play_bracket(seeds, pts, draw, known)
            for t in champs:
                n_conf[t] += 1
            n_title[best] += 1
    sure = race.status(league)
    out = {}
    for t in ids:
        st = sure[t]

        def chance_of(n, yes, can):
            # Settled only when it's really settled (race.py): 2,000 seasons can miss a long shot.
            return 1.0 if yes else 0.0 if not can else min(max(n / total, 0.5 / total), 1 - 0.5 / total)
        o = {"in": chance_of(n_in[t], st["berth"], st["can"]), "div": chance_of(n_div[t], st["div"], st["can_div"]),
             "bye": chance_of(n_bye[t], st["bye"], st["can_bye"]), "conf": n_conf[t] / total,
             "title": n_title[t] / total, "wins": wins[t] / total / 2, "if_win": None, "if_loss": None}
        if t in won and 0 < won[t][0] < total:
            o["if_win"] = won[t][1] / won[t][0]
            o["if_loss"] = (n_in[t] - won[t][1]) / (total - won[t][0])
            if "if" in st:                       # the last week: what's certain is known exactly
                for k, rr in (("if_win", 2), ("if_loss", 0)):
                    s = st["if"].get(rr)
                    if s:
                        o[k] = 1.0 if s["berth"] else 0.0 if not s["can"] else min(0.995, max(0.005, o[k]))
        out[t] = o
    return out


# ---------------------------------------------------------------------------
# Power rankings
# ---------------------------------------------------------------------------

def power_rankings(league):
    """The teams from strongest to weakest right now: [{"team", "rank", "was" (last week, None
    before week 2), "points" (better than an average team), "lineup" (what its healthy starters'
    ratings say), "form" (how much better it has played than that), "left" (average strength of
    the opponents it still plays, None if none), "left_rank" (1 = hardest)}]. None outside the season."""
    if not available(league):
        return None
    r = ratings(league)
    memo = league.__dict__.get("_odds_power")
    if memo is not None and memo[0] is r:
        return memo[1]
    order = sorted(r.ids, key=lambda t: (-r.points(t), t))
    was = {}
    if league.stage == S.PLAYOFFS or league.week >= 2:
        last = Ratings(league, r.line_ups,
                       before=(S.n_weeks(league) if league.stage == S.PLAYOFFS else league.week - 1))
        was = {t: i for i, t in enumerate(sorted(r.ids, key=lambda t: (-last.points(t), t)), start=1)}
    left = {}
    for t in r.ids:
        opp = [g["away"] if g["home"] == t else g["home"] for g in league.schedule
               if not g["played"] and t in (g["home"], g["away"])]
        if opp:
            left[t] = sum(r.points(o) for o in opp) / len(opp)
    hard = {t: i for i, t in enumerate(sorted(left, key=lambda t: -left[t]), start=1)}
    out = [{"team": t, "rank": i, "was": was.get(t), "points": r.points(t), "lineup": r.today[t],
            "form": r.form[t], "left": left.get(t), "left_rank": hard.get(t)}
           for i, t in enumerate(order, start=1)]
    league.__dict__["_odds_power"] = (r, out)
    return out


# ---------------------------------------------------------------------------
# A short preview of a game
# ---------------------------------------------------------------------------

def _ordinal(n):
    return f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def _s(name):
    """Boston's, Dallas' (as the news writes it)."""
    return name + ("'" if name.endswith("s") else "'s")


def _unit_ranks(league, r):
    memo = league.__dict__.get("_odds_units")
    if memo is None or memo[0] is not r:
        ranks = {}
        for unit, spots in UNITS.items():
            ks = [SPOTS.index(s) for s in spots]
            score = {t: sum((r.now[t][k] if r.now[t][k] is not None else r.spot_avg[k] - 12) - r.spot_avg[k]
                            for k in ks) for t in r.ids}
            ranks[unit] = {t: i for i, t in enumerate(sorted(r.ids, key=lambda t: (-score[t], t)), start=1)}
        memo = league.__dict__["_odds_units"] = (r, ranks)
    return memo[1]


# (offense's unit, the defense's unit it meets, how an edge reads, how a defensive edge reads)
_MATCHUPS = [
    ("receivers", "secondary", "{a_s} receivers (ranked {ra}) get {b_s} secondary (ranked {rb})",
     "{b_s} secondary (ranked {rb}) should have the better of {a_s} receivers (ranked {ra})"),
    ("offensive line", "pass rush", "{a_s} line (ranked {ra}) should keep {b_s} pass rush (ranked {rb}) off the quarterback",
     "{b_s} pass rush (ranked {rb}) goes after {a_s} line (ranked {ra})"),
    ("ground game", "run defense", "{a_s} ground game (ranked {ra}) runs at {b_s} front (ranked {rb})",
     "{b_s} run defense (ranked {rb}) faces {a_s} ground game (ranked {ra})")]
PREVIEW_GAP = 14             # places between two units before a preview calls it an edge


def preview(league, g, most=3):
    """A few plain sentences on a game still to be played, the weightiest first: what's at stake,
    who's hurt, the biggest mismatch, streaks, the first meeting. [] when there is nothing to say."""
    ln = line(league, g)
    if ln is None:
        return []
    r = ratings(league)
    h, a = g["home"], g["away"]
    city = lambda t: league.team(t).city
    rec = S.records(league)
    said = []                                  # (weight, order, sentence)

    def say(weight, text):
        said.append((weight, -len(said), text))
    now = S.game_calendar(league, g) == S.calendar(league)
    # What's at stake.
    if S.is_playoff_game(g):
        prize = {1: "a place in the divisional round", 2: "a place in the conference championship",
                 3: f"a trip to the {po.CHAMPIONSHIP}", 5: "the championship"}[g["week"]]
        say(100, f"The winner gets {prize}.")
    elif now:
        lines = race.clinch_lines(league, g["week"])
        both = lines.get(h) if lines.get(h) == lines.get(a) else None
        if both == "clinches the division with a win" and league.team(h).division == league.team(a).division:
            say(95, f"The winner takes the {league.team(h).division} Division.")
        elif both:
            say(95, {"is out with a loss": "The loser is out of the playoff race."}.get(
                both, f"{city(h)} and {city(a)} each {both.replace('clinches', 'clinch').replace('is out', 'are out')}."))
        else:
            for t in (h, a):
                if t in lines:
                    say(95, f"{city(t)} {lines[t]}.")
        if league.week >= ODDS_FROM_WEEK and not lines.keys() & {h, a}:
            same_div = league.team(h).division == league.team(a).division \
                and league.team(h).conference == league.team(a).conference
            marks = race.marks(league)
            if same_div and not marks[h] in ("y", "z", "e") and not marks[a] in ("y", "z", "e"):
                ids = po.division_order(league)[league.team(h).conference][league.team(h).division]
                gap = lambda t: (rec[ids[0]]["w"] - rec[t]["w"] + rec[t]["l"] - rec[ids[0]]["l"]) / 2
                if {h, a} == set(ids[:2]) and gap(ids[1]) <= 1:
                    say(90, f"First place in the {league.team(h).division} is at stake.")
            odds = playoff_odds(league)
            if odds:
                t = max((h, a), key=lambda x: (odds[x]["if_win"] or 0) - (odds[x]["if_loss"] or 0))
                o = odds[t]
                if o["if_win"] is not None and o["if_win"] - o["if_loss"] >= 0.20:
                    say(80, f"{_s(city(t))} playoff chances: {pct_text(o['if_win'])} with a win, "
                            f"{pct_text(o['if_loss'])} with a loss.")
    # Who's hurt: the starters it misses most.
    if now:
        for t in (h, a):
            whole = line_up(league, t, ())
            gone = [(SPOT_POINTS[s], s, p) for s, p, q in zip(SPOTS, whole, r.line_ups[t])
                    if p is not None and p not in r.line_ups[t]]
            lost = r.full[t] - r.today[t]
            qb = next((p for _w, s, p in gone if s == "QB"), None)
            if qb is not None:
                q2 = r.line_ups[t][0]
                who = f", so {league.player(q2).name} starts" if q2 is not None else ""
                say(88, f"{city(t)} is without quarterback {league.player(qb).name}{who}.")
            elif lost >= 1.0 and len(gone) >= 2:
                say(60, f"{city(t)} is missing {len(gone)} starters, worth about {lost:.0f} "
                        f"{'point' if round(lost) == 1 else 'points'}.")
    # The biggest mismatch between an offense and the defense it meets.
    ranks = _unit_ranks(league, r)
    best = None
    for off, dfn in ((h, a), (a, h)):
        for ou, du, good, bad in _MATCHUPS:
            ra, rb = ranks[ou][off], ranks[du][dfn]
            gap = abs(ra - rb)
            if gap >= PREVIEW_GAP and (best is None or gap > best[0]):
                best = (gap, (good if ra < rb else bad).format(
                    a=city(off), b=city(dfn), a_s=_s(city(off)), b_s=_s(city(dfn)), ra=_ordinal(ra), rb=_ordinal(rb)))
    if best:
        say(40 + best[0], best[1] + ".")
    # Form, and the first meeting.
    for t in (h, a):
        st = rec[t]["streak"]
        if st != "-" and int(st[1:]) >= 3 and st[0] in "WL":
            say(45 + 2 * int(st[1:]), f"{city(t)} has {'won' if st[0] == 'W' else 'lost'} {st[1:]} straight.")
    met = [x for x in league.schedule if x["played"] and {x["home"], x["away"]} == {h, a}]
    if met:
        x = met[-1]
        hi, lo = max(x["home_score"], x["away_score"]), min(x["home_score"], x["away_score"])
        if hi == lo:
            say(50, f"They tied {hi}-{lo} in Week {x['week']}.")
        else:
            say(50, f"{city(po.winner(x))} won the first meeting {hi}-{lo} in Week {x['week']}.")
    said.sort(key=lambda s: (-s[0], -s[1]))
    return [s[2] for s in said[:most]]
