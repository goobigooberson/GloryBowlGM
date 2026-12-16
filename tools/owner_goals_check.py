# tools/owner_goals_check.py
# Are the owner's goals sensible and the report cards fair? (engine/owner_goals.py)
#
# Plays new startup-draft leagues with the real game sim and gives EVERY team goals and a
# report card each season, as if it were yours (nothing is kept, so the league plays out
# exactly as it would). It prints:
#   - expected wins against real results: the best-fitting EXPECT_LAST / EXPECT_ROSTER and
#     how far seasons land from them (EXPECT_SD);
#   - each kind of goal: how often it's set, the odds written on it, how often it's met
#     (the two should be close: that is what keeps goals from moving the firing odds);
#   - any team asked for more than it should be (a weak roster asked for the playoffs or more);
#   - the spread of grades (an average team should get about a B-/C+) and of moods;
#   - "Owner can fire you": the average goals factor on the odds (should be about 1.00).
#
#   python tools/owner_goals_check.py                      (6 leagues x 3 seasons, ~4 minutes on 6 cores)
#   python tools/owner_goals_check.py --leagues 2 --seasons 2 --workers 2

import argparse
import collections
import math
import random
import statistics as st
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))


def one_league(job):
    seed, seasons, games = job
    from engine import draft_day as DD
    from engine import owner_goals as OG
    from engine.league import create_league
    import lab as LAB
    random.seed(f"owner-goals-{seed}")
    lg = create_league(season=2026, seed=seed, camp=False)
    lg.settings.update({"season_games": 17, "roster_method": "startup_draft"})
    DD.startup_order(lg, random.Random(f"startup-order-{lg.settings['salt']}"))
    DD.startup_begin(lg)
    DD.startup_finish(lg)
    rows = []
    now = {}

    def start(lab):
        lg_ = lab.league
        now.clear()
        for t in lg_.teams:
            s = OG.roster_strength(lg_, t.id)
            now[t.id] = OG.make_goals(lg_, t.id, s)
            last = OG._last(lg_, t.id)
            now[t.id]["x"] = (OG._wins17(last) - 8.5 if last else None, s[t.id])

    def end(lab):
        lg_ = lab.league
        for t in lg_.teams:
            c = OG.build_card(lg_, t.id, now[t.id], since=0)
            rows.append({"seed": seed, "season": lg_.season, "team": t.id, "x": now[t.id]["x"], "exp": c["expected"],
                         "w17": OG._wins17({"w": c["record"][0], "l": c["record"][1], "t": c["record"][2]}),
                         "traits": OG.traits(lg_, t.id), "goals": [(g["kind"], g["p"], g["status"], g["text"], g["words"],
                                                                    g["main"]) for g in c["goals"]],
                         "gs": c["goal_score"], "mood": c["mood"], "reaction": c["reaction"], "result": c["result"],
                         "grades": {g["key"]: (g["grade"], g["z"]) for g in c["grades"]["list"]},
                         "overall": (c["grades"]["overall"], c["grades"]["z"]),
                         "items": [i["note"] for g in c["grades"]["list"] for i in g["items"]],
                         "moments": [OG.plain(f"{m['tag']}: {m['text']}") for m in c["moments"]]})
    lab = LAB.Lab(seed, games, league=lg)
    lab.on("season_start", start).on("season_end", end)
    lab.run(seasons, offseason_last=False)
    return rows


def fit(rows):
    """Least squares of wins above .500 on last season's and roster strength (two numbers)."""
    d = [(r["x"][0], r["x"][1], r["w17"] - 8.5) for r in rows if r["x"][0] is not None]
    if len(d) < 30:
        return None
    a11, a22, a12 = sum(a * a for a, _b, _y in d), sum(b * b for _a, b, _y in d), sum(a * b for a, b, _y in d)
    c1, c2 = sum(a * y for a, _b, y in d), sum(b * y for _a, b, y in d)
    det = a11 * a22 - a12 * a12
    k1, k2 = (c1 * a22 - c2 * a12) / det, (a11 * c2 - a12 * c1) / det
    return k1, k2, math.sqrt(sum((y - k1 * a - k2 * b) ** 2 for a, b, y in d) / len(d)), len(d)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--leagues", type=int, default=6)
    ap.add_argument("--first-seed", type=int, default=701)
    ap.add_argument("--seasons", type=int, default=3)
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--games", default="real", choices=("real", "fast"))
    ap.add_argument("--show", type=int, default=6, help="sample goals and reactions to print")
    ap.add_argument("--dump", help="also write every row to this JSON file")
    a = ap.parse_args()
    from engine import owner_goals as OG
    jobs = [(a.first_seed + i, a.seasons, a.games) for i in range(a.leagues)]
    with ProcessPoolExecutor(a.workers) as ex:
        rows = [r for part in ex.map(one_league, jobs) for r in part]
    if a.dump:
        import json
        Path(a.dump).write_text(json.dumps(rows), encoding="utf-8")
    print(f"{len(rows)} team-seasons ({a.leagues} leagues x {a.seasons}, {a.games} games)")
    f = fit(rows)
    if f:
        print(f"\nWins: best fit {f[0]:.2f} x last season + {f[1]:.2f} x roster, scatter {f[2]:.2f} ({f[3]} seasons); "
              f"in use {OG.EXPECT_LAST}, {OG.EXPECT_ROSTER}, {OG.EXPECT_SD}")
    err = [r["w17"] - r["exp"] for r in rows]
    print(f"Actual minus expected wins: average {st.mean(err):+.2f}, spread {st.pstdev(err):.2f}; "
          f"expected wins spread {st.pstdev([r['exp'] for r in rows]):.2f}, highest {max(r['exp'] for r in rows)}")
    first = [r for r in rows if r["x"][0] is None]
    if first:
        b = sum(r["x"][1] * (r["w17"] - 8.5) for r in first) / sum(r["x"][1] ** 2 for r in first)
        print(f"First seasons: {b:.2f} wins per spread of roster")
    print(f"\nGoals a team: {collections.Counter(len(r['goals']) for r in rows)}")
    print(f"{'kind':<16}{'set':>6}{'odds':>7}{'met':>7}{'aside':>7}")
    by = collections.defaultdict(list)
    for r in rows:
        for g in r["goals"]:
            by[(not g[5], g[0])].append(g)
    for (_m, k), gs in sorted(by.items()):
        done = [g for g in gs if g[2] in ("met", "missed")]
        print(f"{k:<16}{len(gs) / len(rows):>6.0%}{st.mean(g[1] for g in gs):>7.2f}"
              f"{(sum(g[2] == 'met' for g in done) / len(done)) if done else 0:>7.2f}{len(gs) - len(done):>7}")
    silly = [r for r in rows for g in r["goals"]
             if (g[0] in ("playoffs", "division") and r["exp"] < 8.2) or (g[0] == "playoff_win" and r["exp"] < 9.6)
             or (g[0] == "glory_bowl" and r["exp"] < 10.4)]
    print(f"Asked too much for the roster: {len(silly)}")
    print("\nGrades (z average / spread, then letters)")
    keys = ["season", "startup", "draft", "signings", "contracts", "trades"]
    order = [x for _c, x in OG.LETTERS]
    for k in keys + ["overall"]:
        v = [r["grades"][k] if k != "overall" else r["overall"] for r in rows if k == "overall" or k in r["grades"]]
        if not v:
            continue
        c = collections.Counter(x[0] for x in v)
        print(f"{k:<10}{len(v):>5} {st.mean(x[1] for x in v):>+6.2f} {st.pstdev([x[1] for x in v]):>5.2f}  "
              + " ".join(f"{g}:{100 * c[g] / len(v):.0f}" for g in order))
    c = collections.Counter(n for r in rows for n in r["items"])
    print("Verdicts:", {k: round(100 * v / sum(c.values())) for k, v in c.most_common(12)})
    c = collections.Counter(r["mood"]["word"] for r in rows)
    print("\nMood:", {w: f"{100 * c[w] / len(rows):.0f}%" for _x, w in OG.MOOD_WORDS})
    gs = [r["gs"] for r in rows]
    fac = [max(OG.FIRE_RANGE[0], min(OG.FIRE_RANGE[1], math.exp(-OG.FIRE_GOAL_K * r["gs"] - OG.FIRE_PATIENCE_K
                                                               * r["traits"][0]))) for r in rows]
    print(f"Goal score: average {st.mean(gs):+.3f}, spread {st.pstdev(gs):.2f}. Firing odds factor: average "
          f"{st.mean(fac):.3f}, {min(fac):.2f} to {max(fac):.2f}")
    print(f"Moments a card: {st.mean(len(r['moments']) for r in rows):.1f}")
    rng = random.Random(1)
    for r in rng.sample(rows, min(a.show, len(rows))):
        print(f"\n--- {r['seed']} {r['season']} team {r['team']}: expected {r['exp']}, won {r['w17']:.1f}, {r['result']}, "
              f"{r['overall'][0]}, {r['mood']['word']}")
        for g in r["goals"]:
            print(f"   [{g[2]}, odds {g[1]}] {OG.plain(g[3])} -> {g[4]}")
        print("   " + r["reaction"])
        for m in r["moments"]:
            print("   * " + m)


if __name__ == "__main__":
    main()
