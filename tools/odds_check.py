# tools/odds_check.py
# Are the oddsmakers honest? (engine/odds.py, engine/race.py)
#
#   python tools/odds_check.py                 # ~5 min: 12 leagues x 3 seasons of real-sim games
#       The spreads against the results and the real NFL's (2015-25 closing lines): how often
#       favorites win, by size of spread, how far margins scatter, how big spreads get.
#       The playoff odds against what happened (a team at 70% should get in 7 times in 10).
#       The clinched and eliminated marks against how the season ended (must never be wrong).
#   python tools/odds_check.py --fit           # also refits SPOT_POINTS and HOME_POINTS on those games
#   python tools/odds_check.py --marks 40      # made-up seasons only (~2 min): each mark is put to the
#       test with many ways of finishing the season, the team's worst (or best) case included
#
# Uses several cores. Nothing is saved but tools/odds_report.txt.

import argparse
import csv
import gzip
import math
import random
import sys
import time
from collections import defaultdict
from multiprocessing import Pool
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
for p in (ROOT, ROOT / "tools"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from engine import odds, playoffs as po, race, schedule as sched, season as S     # noqa: E402

REPORT = ROOT / "tools" / "odds_report.txt"
RANK = {"e": -1, "": 0, "x": 1, "y": 2, "z": 3}


# ---- Playing leagues -----------------------------------------------------------

def play_league(job):
    """One league, some seasons: every game's line and result, the weekly playoff odds and marks
    with how each season ended. Odd seeds start with a startup draft (New game's default)."""
    seed, seasons = job
    from lab import Lab
    if seed % 2:
        from engine import draft_day as DD
        from engine.league import create_league
        lg = create_league(season=2026, seed=seed, camp=False)
        lg.settings.update({"season_games": 17, "roster_method": "startup_draft", "owner_can_fire": False})
        DD.startup_order(lg, random.Random(f"startup-order-{seed}"))
        lg.user_team_id = None
        DD.startup_begin(lg)
        DD.startup_finish(lg)
        lab = Lab(seed, "real", league=lg)
    else:
        lab = Lab(seed, "real")
    lg = lab.league
    games, calls, wrong, spent = [], [], 0, []
    week = {}

    def before_games():
        if not odds.available(lg):
            return
        r = odds.ratings(lg)
        week["lines"] = [(g, odds.margin(lg, g, r), odds.line(lg, g, r), r.now[g["home"]], r.now[g["away"]])
                         for g in S.current_games(lg) if not g["played"]]
        week["marks"] = race.marks(lg)
        t = time.perf_counter()
        o = odds.playoff_odds(lg)
        spent.append(time.perf_counter() - t)
        if o and S.in_regular_season(lg):
            season_calls.append((lg.week, o, {g[0]["id"]: g[0] for g in week["lines"]}))
        season_marks.append(week["marks"])

    def after(lab_, label=None):
        for g, m, ln, rh, ra in week.pop("lines", []):
            games.append((m, ln["home"], g["home_score"] - g["away_score"], g["week"], S.is_playoff_game(g),
                          bool(g.get("neutral")), rh, ra))
        before_games()
    lab.on("week_end", after)
    for k in range(seasons):
        season_calls, season_marks = [], []
        lab.play_season()
        end = race.marks(lg)
        champ = po.champion(lg)
        for m in season_marks:
            for t, x in m.items():
                if (x == "e") != (end[t] == "e") and x or (x in ("x", "y", "z") and RANK[end[t]] < RANK[x]):
                    wrong += 1
        for w, o, by_id in season_calls:
            won = {}
            for g in by_id.values():
                d = g["home_score"] - g["away_score"]
                won[g["home"]], won[g["away"]] = d > 0, d < 0
            for t, x in o.items():
                calls.append((w, x["in"], end[t] != "e", x["div"], RANK[end[t]] >= 2, x["title"], t == champ,
                              (x["if_win"] if won[t] else x["if_loss"]) if t in won else None))
        if k < seasons - 1:
            lab.play_offseason()
    return seed, games, calls, wrong, spent


def real_lines():
    """(home team's expected margin, real margin) of real regular-season games, 2015-25."""
    path = ROOT / "tools" / "data" / "nflverse" / "schedules" / "games.csv.gz"
    if not path.exists():
        return []
    with gzip.open(path, "rt", encoding="utf-8") as f:
        return [(float(r["spread_line"]), float(r["home_score"]) - float(r["away_score"]))
                for r in csv.DictReader(f) if 2015 <= int(r["season"]) <= 2025 and r["game_type"] == "REG"
                and r["spread_line"] not in ("", "NA") and r["home_score"] not in ("", "NA")]


def lines_table(pairs):
    """{name: value} for (expected home margin, home margin) pairs."""
    n = len(pairs)
    sd = lambda v: math.sqrt(sum((x - sum(v) / len(v)) ** 2 for x in v) / len(v))
    fav = [(abs(l), m if l > 0 else -m) for l, m in pairs if l]
    out = {"games": n, "favorites win (ties left out)": sum(m > 0 for _l, m in fav) / sum(m != 0 for _l, m in fav),
           "favorites beat the spread (pushes left out)": sum(m > l for l, m in fav) / sum(m != l for l, m in fav),
           "margins scatter around the spread (points)": sd([m - l for l, m in pairs]),
           "average miss (points)": sum(abs(m - l) for l, m in pairs) / n,
           "average spread": sum(abs(l) for l, _m in pairs) / n, "home edge in the spread": sum(l for l, _m in pairs) / n}
    for lo, hi in ((0.5, 2.5), (3, 6), (6.5, 9.5), (10, 99)):
        x = [m for l, m in fav if lo <= l <= hi]
        out[f"spread {lo:g}-{hi:g}: share of games" if hi < 99 else "spread 10 or more: share of games"] = len(x) / n
        out[f"spread {lo:g}-{hi:g}: favorite wins" if hi < 99 else "spread 10 or more: favorite wins"] = \
            sum(m > 0 for m in x) / max(1, len(x))
    return out


def calibration(say, title, pairs):
    say(f"\n{title}   (average squared miss {sum((p - y) ** 2 for p, y in pairs) / len(pairs):.3f})")
    say("   chance given       times   given   happened")
    for lo, hi in ((0, 0.02), (0.02, 0.1), (0.1, 0.25), (0.25, 0.4), (0.4, 0.6), (0.6, 0.75), (0.75, 0.9),
                   (0.9, 0.98), (0.98, 1.01)):
        x = [(p, y) for p, y in pairs if lo <= p < hi]
        if x:
            say(f"   {100 * lo:3.0f}-{min(100, 100 * hi):3.0f}%        {len(x):6}   {100 * sum(p for p, _ in x) / len(x):4.1f}%   "
                f"{100 * sum(y for _, y in x) / len(x):4.1f}%")


# ---- Refitting the knobs ---------------------------------------------------------

GROUPS = {"QB": ["QB"], "RB": ["RB"], "WR": ["WR1", "WR2", "WR3"], "TE": ["TE1"], "tackles": ["LT", "RT"],
          "guards, center": ["LG", "C", "RG"], "ends": ["LE", "RE"], "defensive tackles": ["LDT", "RDT"],
          "linebackers": ["WLB", "MLB", "SLB"], "cornerbacks": ["CB1", "CB2", "NB"], "safeties": ["FS", "SS"],
          "kicker": ["K"], "punter": ["P"]}


def fit(say, games):
    ks = [[odds.SPOTS.index(s) for s in v] for v in GROUPS.values()]
    rows = []
    for _m, _l, y, _w, _po, neutral, rh, ra in games:
        side = lambda r, k: sum(r[i] if r[i] is not None else 45.0 for i in k)
        rows.append(([0.0 if neutral else 1.0] + [side(rh, k) - side(ra, k) for k in ks], y))
    n = len(ks) + 1
    a = [[sum(x[i] * x[j] for x, _y in rows) for j in range(n)] for i in range(n)]
    inv = odds._inverse(a)
    b = [sum(x[i] * y for x, y in rows) for i in range(n)]
    w = [sum(p * q for p, q in zip(inv[i], b)) for i in range(n)]
    sd = math.sqrt(sum((y - sum(p * q for p, q in zip(w, x))) ** 2 for x, y in rows) / (len(rows) - n))
    say("\nRefit (points per rating point at one spot, +- 1 standard error; in use now):")
    now = [odds.HOME_POINTS] + [odds.SPOT_POINTS[v[0]] for v in GROUPS.values()]
    for name, v, i, x in zip(["home field"] + list(GROUPS), w, range(n), now):
        say(f"   {name:18} {v:6.3f} +- {sd * math.sqrt(inv[i][i]):.3f}    {x:.3f}")


# ---- Marks on made-up seasons ------------------------------------------------------

def marks_job(job):
    """Made-up seasons: from week 10 on, every mark is tried against many ways to finish."""
    seed, seasons, tries = job
    from engine.league import create_league
    rng = random.Random(f"marks-{seed}")
    lg = create_league(seed=3)
    S.start_season(lg)
    lg.stage = S.REGULAR_SEASON

    def result(g, p, tie=0.0):
        lo = rng.randint(6, 24)
        hi = lo if rng.random() < tie else lo + rng.choice((1, 3, 7, 10, 14))
        home = rng.random() < p
        g.update(played=True, home_score=hi if home else lo, away_score=lo if home else hi)
    logit = lambda d: 1 / (1 + math.exp(-max(-40, min(40, d))))
    wrong, given, maybe = defaultdict(int), defaultdict(int), defaultdict(int)
    for n in range(seasons):
        lg.schedule = sched.build_schedule(lg, 2026 + n % 12, sched.random_division_ranks(lg, rng), 17, rng)
        lg.settings["salt"] = f"{seed}-{n}"
        s = {t.id: rng.gauss(0, rng.choice((0.3, 0.9, 1.6))) for t in lg.teams}
        for w in range(1, 18):
            for g in S.week_games(lg, w):
                result(g, logit(s[g["home"]] - s[g["away"]]), 0.02)
            if w < 10:
                continue
            lg.week = w + 1
            lg.__dict__.pop("_race_memo", None)
            st = {t: dict(x) for t, x in race.status(lg).items()}
            rest = [g for g in lg.schedule if not g["played"]]
            seen = {t: [0, 0, 0] for t in st}
            for k in range(tries):
                t, up = 1 + k % 32, (k // 32) % 2 == 0      # this team wins (or loses) every game left
                f = {x: rng.gauss(0, rng.choice((0.5, 3, 8))) for x in st}
                for g in rest:
                    if t in (g["home"], g["away"]) and k % 5:
                        result(g, 1.0 if (g["home"] == t) == up else 0.0)
                    else:
                        result(g, logit(f[g["home"]] - f[g["away"]]), 0.06)
                for ids in po.seeds(lg).values():
                    for i, x in enumerate(ids):
                        seen[x][0] += 1
                        seen[x][1] += i < 4
                        seen[x][2] += i == 0
            for g in rest:
                g.update(played=False, home_score=None, away_score=None)
            for t, x in st.items():
                for k, (yes, can) in enumerate((("berth", "can"), ("div", "can_div"), ("bye", "can_bye"))):
                    for name, marked, against in ((yes, x[yes], tries - seen[t][k]), ("no " + yes, not x[can], seen[t][k])):
                        given[w, name] += marked
                        wrong[w, name] += marked and against > 0
                        maybe[w, name] += not marked and against == 0
    return dict(given), dict(wrong), dict(maybe)


def check_marks(say, seasons, tries, procs):
    jobs = [(k, max(1, seasons // procs), tries) for k in range(procs)]
    tot = [defaultdict(int) for _ in range(3)]
    with Pool(procs) as pool:
        for parts in pool.imap_unordered(marks_job, jobs):
            for d, p in zip(tot, parts):
                for k, v in p.items():
                    d[k] += v
    say(f"\nMarks on {jobs[0][1] * procs} made-up seasons, {tries} ways to finish tried from each week "
        "(wrong must be 0; 'maybe later' = not marked though none of the tries broke it)")
    say("   after week            given   wrong   maybe later")
    for k in sorted(tot[0]):
        say(f"   {k[0]:2} {k[1]:16} {tot[0][k]:6}  {tot[1][k]:6}  {tot[2][k]:6}")
    say(f"   Wrong in all: {sum(tot[1].values())}")


def main():
    ap = argparse.ArgumentParser(description="Check the spreads, playoff odds and clinched marks.")
    ap.add_argument("--leagues", type=int, default=12)
    ap.add_argument("--seasons", type=int, default=3)
    ap.add_argument("--seed", type=int, default=700)
    ap.add_argument("--procs", type=int, default=6)
    ap.add_argument("--fit", action="store_true")
    ap.add_argument("--marks", type=int, default=0, help="only check the marks, on this many made-up seasons")
    ap.add_argument("--tries", type=int, default=640)
    a = ap.parse_args()
    out = []

    def say(text):
        print(text, flush=True)
        out.append(text)
    if a.marks:
        check_marks(say, a.marks, a.tries, a.procs)
        return
    games, calls, wrong, spent = [], [], 0, []
    with Pool(a.procs) as pool:
        for seed, g, c, w, t in pool.imap_unordered(play_league, [(a.seed + k, a.seasons) for k in range(a.leagues)]):
            print(f"  league {seed} done", flush=True)
            games += g
            calls += c
            wrong += w
            spent += t
    say(f"Odds check: {a.leagues} leagues x {a.seasons} seasons, {len(games)} games (game sim)")
    mine = lines_table([(-l, y) for _m, l, y, _w, p, *_ in games if not p])
    real = real_lines()
    real = lines_table(real) if real else {}
    say(f"\n{'Spreads, regular season':48}{'game':>9}{'real NFL':>10}")
    for k, v in mine.items():
        f = (lambda x: f"{x}") if k == "games" else (lambda x: f"{100 * x:.1f}%") if "points" not in k \
            and k not in ("average spread", "home edge in the spread") else (lambda x: f"{x:.2f}")
        say(f"{k:48}{f(v):>9}{f(real[k]) if real else '':>10}")
    for name, pick in (("weeks 1-4", lambda w: w <= 4), ("weeks 5-18", lambda w: w > 4)):
        x = lines_table([(-l, y) for _m, l, y, w, p, *_ in games if not p and pick(w)])
        say(f"{name}: favorites win {100 * x['favorites win (ties left out)']:.1f}%, margins scatter "
            f"{x['margins scatter around the spread (points)']:.2f}")
    calibration(say, "Win chances, every game (the home team's)",
                [(odds._phi(m / odds.GAME_SD), float(y > 0)) for m, _l, y, *_ in games if y])
    calibration(say, "Playoff odds, every team, weeks 8-18", [(c[1], float(c[2])) for c in calls])
    calibration(say, "Playoff odds, weeks 8-11", [(c[1], float(c[2])) for c in calls if c[0] <= 11])
    calibration(say, "Division odds, weeks 8-18", [(c[3], float(c[4])) for c in calls])
    calibration(say, "Title odds, weeks 8-18", [(c[5], float(c[6])) for c in calls])
    calibration(say, "Playoff chances 'with a win / with a loss', once the game was played",
                [(c[7], float(c[2])) for c in calls if c[7] is not None])
    spent = sorted(x for x in spent if x > 0.001)
    say(f"\nClinched or eliminated marks that turned out wrong: {wrong} (must be 0)")
    say(f"Working out the playoff odds took {spent[len(spent) // 2]:.2f} s (middle), {spent[-1]:.2f} s (longest), "
        f"with {a.procs} leagues running at once")
    if a.fit:
        fit(say, games)
    REPORT.write_text("\n".join(out) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
