# tools/medical_check.py
# Do the head trainer and the strength coach (engine/medical.py) matter a
# little, without moving the league's injury totals?
#
# The same leagues play the same seasons twice, with the staff effects on and
# with them off, through the game's own season code (tools/lab.py). It prints:
#   1. league totals on vs off: game-costing injuries a regular season (real
#      ~820), how long they last, games missed, muscle injuries, setbacks
#   2. teams sorted by the (hidden) quality of their trainer and strength coach:
#      what the best and worst eighth of the league got
#
#   python tools/medical_check.py --games real --leagues 12 --seasons 2    (~6 min on 8 cores)
#   python tools/medical_check.py --games fast --leagues 24 --seasons 4

import argparse
import math
import sys
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lab import Lab                                   # noqa: E402
from engine import injuries as I, medical as M        # noqa: E402

LENGTHS = ((1, 1, "1 game"), (2, 3, "2-3"), (4, 7, "4-7"), (8, 19, "8-19"), (20, 99, "season"))


def run(job):
    seed, games, seasons, on = job
    if not on:
        M.TRAINER_LENGTH_K = M.TRAINER_SETBACK_K = M.STRENGTH_MUSCLE_K = 0.0
    rows = []

    def season_end(lab):
        lg = lab.league
        z = {"trainer": M._z(lg, "AT", "rehab"), "strength": M._z(lg, "SC", "cond")}
        by = {t.id: defaultdict(float) for t in lg.teams}
        for r in lg.injury_history:
            if r["season"] != lg.season or r["weeks"] <= 0 or r["team"] not in by:
                continue
            b = by[r["team"]]
            if not r["game"].startswith("Week "):
                b["camp"] += r["game"] == "Training camp" or "Preseason" in r["game"] or "Hall" in r["game"]
                continue
            if r["how"] in ("aggravated", "re-injured"):
                b["setbacks"] += 1
                continue
            b["injuries"] += 1
            b["muscle"] += r["kind"] in I.MUSCLE
            b["weeks"] += min(r["weeks"], 20)
            if 1 < r["weeks"] < 20:
                b["mid"] += 1
                b["mid_weeks"] += r["weeks"]
            for lo, hi, name in LENGTHS:
                b[name] += lo <= r["weeks"] <= hi
        for tid, b in by.items():
            b["missed"] = sum(M.games_missed(lg).get(tid, {}).values())
            rows.append({**b, "trainer_z": z["trainer"][tid], "strength_z": z["strength"][tid],
                         "key": (seed, lg.season)})
    lab = Lab(seed, games)
    lab.on("season_end", season_end)
    lab.run(seasons=seasons, offseason_last=False)
    return on, rows


def totals(rows, key):
    by = defaultdict(float)
    for r in rows:
        by[r["key"]] += r.get(key, 0)
    v = list(by.values())
    m = sum(v) / len(v)
    return m, math.sqrt(sum((x - m) ** 2 for x in v) / max(1, len(v) - 1) / len(v))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--games", default="fast", choices=("fast", "real"))
    ap.add_argument("--leagues", type=int, default=12)
    ap.add_argument("--seasons", type=int, default=2)
    ap.add_argument("--workers", type=int, default=8)
    a = ap.parse_args()
    jobs = [(700 + k, a.games, a.seasons, on) for k in range(a.leagues) for on in (True, False)]
    got = {True: [], False: []}
    with ProcessPoolExecutor(a.workers) as ex:
        for on, rows in ex.map(run, jobs):
            got[on] += rows
    n = len(got[True]) // 32
    print(f"{n} {a.games}-game seasons each way. League totals a regular season (+/- = luck in the average)")
    print(f"  {'':34}{'staff on':>16}{'staff off':>16}")
    for key, label in (("injuries", "injuries that cost games"), ("muscle", "  muscle injuries"),
                       ("setbacks", "setbacks"), ("camp", "hurt in camp and preseason"),
                       ("missed", "player-games missed")) + tuple((x[2], f"  lasting {x[2]}") for x in LENGTHS):
        (m1, s1), (m0, s0) = totals(got[True], key), totals(got[False], key)
        print(f"  {label:34}{m1:9.1f} +/-{s1:4.1f}{m0:9.1f} +/-{s0:4.1f}")
    for on in (True, False):
        s = defaultdict(float)
        for r in got[on]:
            for k in ("injuries", "weeks", "mid", "mid_weeks"):
                s[k] += r.get(k, 0)
        print(f"  average length, staff {'on ' if on else 'off'}: {s['weeks'] / s['injuries']:.2f} weeks "
              f"(season-enders as 20); {s['mid_weeks'] / s['mid']:.2f} for those of 2-19 weeks")
    for who, keys in (("trainer", ("missed", "setbacks", "mid_weeks", "injuries")),
                      ("strength", ("muscle", "injuries", "missed"))):
        for on in (True, False):
            rows = sorted(got[on], key=lambda r: -r[f"{who}_z"])
            k = len(rows) // 8
            parts = []
            for key in keys:
                if key == "mid_weeks":
                    b, w = (sum(r.get("mid_weeks", 0) for r in x) / max(1, sum(r.get("mid", 0) for r in x))
                            for x in (rows[:k], rows[-k:]))
                    parts.append(f"weeks per 2-19 week injury {b:.2f} / {w:.2f}")
                else:
                    b, w = (sum(r.get(key, 0) for r in x) / k for x in (rows[:k], rows[-k:]))
                    parts.append(f"{key} {b:.2f} / {w:.2f}")
            print(f"  best / worst eighth by {who}, staff {'on ' if on else 'off'}: " + "; ".join(parts))


if __name__ == "__main__":
    main()
