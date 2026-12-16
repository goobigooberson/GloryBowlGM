# medical_research.py
# How much do real NFL teams differ in injuries, beyond luck? (Dec 16, for the
# head trainer and strength coach effects: engine/staff.py, medical_care.)
#
# From nflverse weekly injury reports joined to snap counts, regular seasons
# 2013-2025. An injury "episode": a player who played in the 3 weeks before is
# newly listed with a body part and misses at least the next game.
#   1. muscle episodes (hamstring, groin, quad, calf...) and others, per team-season
#   2. games missed per episode vs the league's average for that body part
#   3. comebacks that go wrong: listed again with the same body part and out
#      again within 4 games of coming back
# "Lasting gap": the spread of teams that carries over from one season to the
# next (covariance of a team's neighboring seasons), so one-year luck drops
# out. It still holds everything that stays with a team (staff, field, age of
# the roster, how it fills in the report), so it's a ceiling on what one
# trainer or strength coach could do.
#
# Run from the project folder:  python docs/research/medical_research.py

import math
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
from aging_curves import rows, num  # noqa: E402
from injury_data import part_of     # noqa: E402

MUSCLE = {"hamstring", "groin", "quad", "calf", "core", "chest"}
SAME = {"LA": "LAR", "STL": "LAR", "SD": "LAC", "OAK": "LV"}


def episodes():
    """[(season, team, part, games missed (None = never came back that season), came back wrong)]"""
    ids = {}
    for y in range(2012, 2026):
        for r in rows(f"roster_{y}.csv.gz"):
            if r.get("gsis_id") and r.get("pfr_id"):
                ids[r["gsis_id"]] = r["pfr_id"]
    out = []
    for y in range(2013, 2026):
        played, weeks = defaultdict(set), defaultdict(set)
        for r in rows(f"snap_counts_{y}.csv.gz"):
            if r["game_type"] == "REG":
                weeks[SAME.get(r["team"], r["team"])].add(int(r["week"]))
                if max(num(r["offense_pct"]), num(r["defense_pct"]), num(r["st_pct"])) > 0:
                    played[r["pfr_player_id"]].add(int(r["week"]))
        rep = defaultdict(dict)
        for r in rows(f"injuries_{y}.csv.gz"):
            if r["game_type"] == "REG" and r["report_status"] and r["gsis_id"] in ids:
                part = part_of(r["report_primary_injury"])
                if part:
                    rep[ids[r["gsis_id"]]][int(r["week"])] = (part, SAME.get(r["team"], r["team"]))
        for pid, lst in rep.items():
            mine = played.get(pid, set())
            done = -1
            for wk in sorted(lst):
                part, team = lst[wk]
                if wk <= done or wk in mine or not any(w in mine for w in (wk - 1, wk - 2, wk - 3)):
                    continue
                games = sorted(w for w in weeks[team] if w >= wk)
                back = next((w for w in games if w in mine), None)
                missed = len([w for w in games if back is None or w < back])
                wrong = None
                if back is not None:
                    after = [w for w in games if w > back][:4]
                    wrong = any(w not in mine and lst.get(w, ("",))[0] == part for w in after) if after else None
                out.append((y, team, part, missed if back is not None else None, wrong))
                done = back if back is not None else 99
    return out


def gaps(table, what, every=None):
    """table {(season, team): value relative to the league that season (1.0 = average)}."""
    v = list(table.values())
    m = sum(v) / len(v)
    sd = math.sqrt(sum((x - m) ** 2 for x in v) / (len(v) - 1))
    for lag in (1, 2, 3):
        pairs = [(x - m, table[(y + lag, t)] - m) for (y, t), x in table.items() if (y + lag, t) in table]
        cov = sum(a * b for a, b in pairs) / len(pairs)
        last = math.copysign(math.sqrt(abs(cov)), cov)
        print(f"  {what:34} {lag} season(s) apart: one-season spread {sd:5.1%}, correlation {cov / sd ** 2:+.2f}, "
              f"lasting gap {last:+.1%}")


def main():
    eps = episodes()
    seasons = sorted({e[0] for e in eps})
    teams = sorted({e[1] for e in eps})
    print(f"{len(eps)} game-costing episodes, {len(seasons)} seasons, {len(teams)} teams")

    def counts(keep):
        n = defaultdict(int)
        for e in eps:
            if keep(e):
                n[(e[0], e[1])] += 1
        out = {}
        for y in seasons:
            avg = sum(n[(y, t)] for t in teams) / len(teams)
            out.update({(y, t): n[(y, t)] / avg for t in teams})
        tot = sum(n.values()) / len(seasons) / len(teams)
        print(f"  ({tot:.1f} a team-season; pure luck alone would spread teams {1 / math.sqrt(tot):.0%})")
        return out
    muscle = counts(lambda e: e[2] in MUSCLE)
    gaps(muscle, "muscle injuries")
    other = counts(lambda e: e[2] not in MUSCLE)
    gaps(other, "other injuries")
    # Muscle share of a team's own injuries: takes out how freely it fills in the report.
    share = {}
    for y in seasons:
        for t in teams:
            a = sum(1 for e in eps if e[0] == y and e[1] == t and e[2] in MUSCLE)
            b = sum(1 for e in eps if e[0] == y and e[1] == t)
            share[(y, t)] = a / b if b else 0.3
    m = sum(share.values()) / len(share)
    print(f"  (muscle injuries are {m:.0%} of them)")
    gaps({k: v / m for k, v in share.items()}, "muscle share of a team's injuries")
    # Games missed vs the league average for the body part (came back that season).
    by = defaultdict(list)
    for y, t, part, missed, _w in eps:
        if missed is not None:
            by[part].append(missed)
    avg = {p: sum(v) / len(v) for p, v in by.items()}
    got, exp = defaultdict(float), defaultdict(float)
    for y, t, part, missed, _w in eps:
        if missed is not None:
            got[(y, t)] += missed
            exp[(y, t)] += avg[part]
    gaps({k: got[k] / exp[k] for k in got}, "games missed per injury")
    bad = [e for e in eps if e[4] is not None]
    base = sum(e[4] for e in bad) / len(bad)
    print(f"  (comebacks that went wrong within 4 games: {base:.1%} of {len(bad)})")
    got, n = defaultdict(int), defaultdict(int)
    for e in bad:
        got[(e[0], e[1])] += e[4]
        n[(e[0], e[1])] += 1
    gaps({k: got[k] / n[k] / base for k in n}, "comebacks gone wrong")


if __name__ == "__main__":
    main()
