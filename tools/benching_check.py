# tools/benching_check.py
# How often coaches bench healthy players who play badly (engine/benching.py),
# on league seasons played with the real game sim, against the real NFL:
#   quarterbacks: 7.0 a season (1 to 13), on 5.5 teams; 37% of them start again
#   that season (nflverse starters, weekly rosters, injury reports, 2013-2025:
#   a healthy starter loses his job to a teammate, the last week left out, and
#   returns from injury, trades and cuts left out by hand).
#   others: about 10 a season (snap counts 2016-2025, an estimate).
# Saves nothing.
#
#     python tools/benching_check.py                     6 leagues, 1 season each (~5 min)
#     python tools/benching_check.py --seeds 101 --list  with every change printed

import argparse
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
for p in (str(HERE.parent), str(HERE)):
    if p not in sys.path:
        sys.path.insert(0, p)


def league_season(seed):
    import lab
    from engine import benching as B
    from engine import evaluation, season
    league_lab = lab.Lab(seed, games="real")
    weeks, rows = Counter(), []

    def week_end(lb, label):
        lg = lb.league
        if not season.in_regular_season(lg) or lg.week < 2:
            return
        avg = B._averages(lg)
        rec = season.records(lg)
        for t in lg.teams:
            pid = (lg.depth_charts[t.id].get("QB") or [None])[0]
            games = B.ensure(lg)["form"].get(str(pid), ())
            if games:
                f = B.recent_form(games, avg["QB"], B.QB_STEADY)
                weeks["under -2" if f < -2 else "-2 to -1" if f < -1 else "-1 to 0" if f < 0 else "0 and up"] += 1
        for c in B.ensure(lg)["log"]:
            if c["week"] != lg.week - 1:
                continue
            man, back = lg.player(c["out"]), lg.player(c["in"])
            games = B.ensure(lg)["form"].get(str(man.id), ())
            grp = B.GROUP[man.position]
            f = B.recent_form(games, avg[grp], B.QB_STEADY) if grp == "QB" else 0.0
            view = [evaluation.overall(lg, c["team"], p) for p in (man, back)]
            r = rec[c["team"]]
            rows.append(dict(c, grp=grp, form=f, seed=seed, text=(
                f"{seed} wk {c['week']:2} {lg.team(c['team']).abbrev} {r['w']}-{r['l']} {c['slot']:3} "
                f"{man.name} ({view[0]:.0f}, yr {man.experience}, R{man.draft_round}) -> {back.name} ({view[1]:.0f}, yr "
                f"{back.experience}, R{back.draft_round}) form {f:+.1f}{' WON IT BACK' if c['back'] else ''} "
                f"{B.passing_text(c['line']) if c.get('line') else ''}")))
    league_lab.on("week_end", week_end)
    league_lab.play_season()
    lg = league_lab.league
    for r in rows:      # did he start again?
        r["again"] = any(g["week"] > r["week"] + 1 and r["team"] in (g["home"], g["away"]) and g["played"]
                         and lg.boxes[g["id"]]["players"].get(str(r["out"]), {}).get("gs") for g in lg.schedule)
    return dict(weeks), rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", default="101,102,103,104,105,106")
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--list", action="store_true")
    a = ap.parse_args()
    seeds = [int(s) for s in a.seeds.split(",")]
    weeks, rows, per = Counter(), [], []
    with ProcessPoolExecutor(min(a.workers, len(seeds))) as pool:
        for w, r in pool.map(league_season, seeds):
            weeks.update(w)
            rows += r
            per.append(sum(1 for x in r if x["grp"] == "QB"))
    n = len(seeds)
    qb = [r for r in rows if r["grp"] == "QB"]
    if a.list:
        print("\n".join(r["text"] for r in rows))
    print(f"Quarterbacks benched a season: {len(qb) / n:.1f} {per} / 7.0 (1 to 13)")
    print(f"  teams: {len({(r['seed'], r['team']) for r in qb}) / n:.1f} / 5.5; "
          f"started again that season: {100 * sum(r['again'] for r in qb) / max(1, len(qb)):.0f}% / 37%")
    print(f"  won his job back: {sum(r['back'] for r in qb) / n:.1f} a season")
    tot = sum(weeks.values())
    for k, real in (("under -2", "2.1% of weeks, 16% benched"), ("-2 to -1", "11.5%, 5.4%"), ("-1 to 0", "31%, 2.0%"),
                    ("0 and up", "55%, 0.2%")):
        hit = sum(1 for r in qb if (r["form"] < -2) == (k == "under -2") and (-2 <= r["form"] < -1) == (k == "-2 to -1")
                  and (-1 <= r["form"] < 0) == (k == "-1 to 0"))
        print(f"  form {k}: {100 * weeks[k] / tot:.1f}% of weeks, {100 * hit / max(1, weeks[k]):.1f}% benched / {real}")
    print("Others a season: " + ", ".join(f"{g} {sum(r['grp'] == g for r in rows) / n:.1f}" for g in ("OL", "DB", "RB"))
          + f"; all {(len(rows) - len(qb)) / n:.1f} / ~10")


if __name__ == "__main__":
    main()
