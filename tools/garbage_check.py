# tools/garbage_check.py
# Garbage time: who leaves the game once it's decided, compared with the real
# NFL (Dec 16, 2026; engine/sim/gameteam.py coach_rest, tuning.REST_*).
#   - how often the starting quarterback is out, by lead and time left
#   - how many of the other regulars' usual snaps they still play, by position
#     group, lead and time left (100 = as many as in a close game at that time)
#   - how many players a team uses on defense in a season
# Both sides are measured by the same code, from who was on the field.
#
#     python tools/garbage_check.py real        rebuild the real numbers (nflverse
#                                               play-by-play + participation, 2021-25)
#     python tools/garbage_check.py             the game vs real (8 seasons, ~3 min)
#     python tools/garbage_check.py --leagues saved,101 --seasons 2
# Writes nothing but tools/data/real_garbage.json ("real").

import argparse
import csv
import gzip
import json
import sys
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
NFL = HERE / "data" / "nflverse"
REAL = HERE / "data" / "real_garbage.json"
YEARS = range(2021, 2026)

FAM = {"QB": "QB", "RB": "RB", "FB": "RB", "WR": "WR", "TE": "TE", "T": "OL", "G": "OL", "C": "OL", "OL": "OL",
       "DE": "DL", "DT": "DL", "NT": "DL", "DL": "DL", "LB": "LB", "OLB": "LB", "ILB": "LB", "MLB": "LB",
       "CB": "DB", "S": "DB", "SS": "DB", "FS": "DB", "DB": "DB"}
REGULARS = {"QB": 1, "OL": 5, "WR": 3, "TE": 1, "RB": 1, "DL": 4, "LB": 3, "DB": 5}
MIN_SHARE = {"DL": .35, "RB": .35}
LEADS = ["+28", "+24", "+21", "+17", "+9", "close", "-9", "-17", "-21", "-24", "-28"]
TIMES = [240, 480, 900, 1350, 1800]


def lead_band(d):
    sign = "+" if d > 0 else "-"
    for lo in (28, 24, 21, 17, 9):
        if abs(d) >= lo:
            return sign + str(lo)
    return "close"


def time_band(t):
    return next((hi for hi in TIMES if t <= hi), None)


class Tables:
    """rows: plays = [(quarter, seconds left in regulation, this unit's lead, drive, ids on the field)]"""

    def __init__(self):
        self.qb = defaultdict(lambda: [0, 0])          # lead|time -> [drives the starter is out, drives]
        self.keep = defaultdict(lambda: [0.0, 0.0])    # family|lead|time -> [snaps played, usual snaps]
        self.pulled = defaultdict(lambda: [0.0, 0.0])  # family|lead or trail|QB out? -> the same
        self.players = defaultdict(lambda: defaultdict(set))
        self.n = Counter()

    def add(self, key, side, plays, fam, starter=None):
        """key: (season or league, team). fam: id -> position family."""
        for x in plays:
            for i in x[4]:
                f = fam(i)
                if f and (f in ("DL", "LB", "DB")) == (side == "D"):
                    self.players[f][key].add(i)
        self.n[side + " games"] += 1
        for f, k in Counter(fam(i) for i in {i for x in plays for i in x[4]}).items():
            if f in ("DL", "LB", "DB") and side == "D":
                self.n[f + " a game"] += k
        base = [x for x in plays if x[0] <= 2]
        if len(base) < 12:
            return
        count = Counter(i for x in base for i in x[4])
        regulars = defaultdict(list)
        for i, n in count.most_common():
            f = fam(i)
            if f in REGULARS and f != "QB" and len(regulars[f]) < REGULARS[f] \
                    and n / len(base) >= MIN_SHARE.get(f, .45):
                regulars[f].append((i, n / len(base)))
        drives = defaultdict(list)
        for x in plays:
            drives[x[3]].append(x)
        hurt = False        # the starting quarterback left while the game was still a game: an injury
        was_pulled = False
        for xs in drives.values():
            q, t, lead = xs[0][0], xs[0][1], xs[0][2]
            out = False
            if side == "O":
                out = sum(starter in x[4] for x in xs) * 2 < len(xs)
                if out and not was_pulled and (abs(lead) < 14 or q < 3):
                    hurt = True
            tb = time_band(t) if q in (3, 4) else None
            if tb is None or hurt:
                continue
            b = lead_band(lead)
            if side == "O":
                if out and not was_pulled:
                    was_pulled = True
                    self.n["QB pulled"] += 1
                self.qb[f"{b}|{tb}"][1] += 1
                self.qb[f"{b}|{tb}"][0] += out
            for f, lst in regulars.items():
                for i, s in lst:
                    on = sum(i in x[4] for x in xs)
                    cell = self.keep[f"{f}|{b}|{tb}"]
                    cell[0] += on
                    cell[1] += s * len(xs)
                    if side == "O" and abs(lead) >= 17:
                        cell = self.pulled[f"{f}|{'lead' if lead > 0 else 'trail'}|{'out' if out else 'in'}"]
                        cell[0] += on
                        cell[1] += s * len(xs)

    def done(self):
        return {"qb": dict(self.qb), "keep": dict(self.keep), "pulled": dict(self.pulled), "n": dict(self.n),
                "players": {f: [len(v) for v in d.values()] for f, d in self.players.items()}}


def merge(parts):
    out = {"qb": {}, "keep": {}, "pulled": {}, "n": Counter(), "players": defaultdict(list)}
    for p in parts:
        for k in ("qb", "keep", "pulled"):
            for c, (a, b) in p[k].items():
                x = out[k].setdefault(c, [0, 0])
                x[0] += a
                x[1] += b
        out["n"].update(p["n"])
        for f, lst in p["players"].items():
            out["players"][f] += lst
    return out


# ---------------------------------------------------------------------------

def real_year(y):
    csv.field_size_limit(10 ** 9)

    def rows(path):
        with gzip.open(NFL / path, "rt", encoding="utf-8") as f:
            yield from csv.DictReader(f)
    fam = {r["gsis_id"]: FAM.get(r["position"]) or FAM.get(r["depth_chart_position"])
           for r in rows(f"rosters/roster_{y}.csv.gz")}
    starter = {}
    for r in rows("schedules/games.csv.gz"):
        if r["season"] == str(y):
            starter[r["game_id"], r["home_team"]] = r["home_qb_id"]
            starter[r["game_id"], r["away_team"]] = r["away_qb_id"]
    field = {(r["nflverse_game_id"], r["play_id"]): (r["offense_players"].split(";"), r["defense_players"].split(";"))
             for r in rows(f"pbp_participation/pbp_participation_{y}.csv.gz")}
    units = defaultdict(list)
    for r in rows(f"pbp/play_by_play_{y}.csv.gz"):
        if r["season_type"] != "REG" or r["play_type"] not in ("run", "pass", "qb_kneel", "qb_spike"):
            continue
        o, d = field.get((r["game_id"], r["play_id"]), ((), ()))
        if len(o) != 11 or len(d) != 11 or r["score_differential"] in ("", "NA"):
            continue
        lead, t = float(r["score_differential"]), float(r["game_seconds_remaining"])
        units[r["game_id"], r["posteam"], "O"].append((int(r["qtr"]), t, lead, r["fixed_drive"], o))
        units[r["game_id"], r["defteam"], "D"].append((int(r["qtr"]), t, -lead, r["fixed_drive"], d))
    tab = Tables()
    for (g, tm, side), plays in units.items():
        tab.add((y, tm), side, plays, fam.get, starter.get((g, tm)))
    return tab.done()


def sim_season(job):
    """One season of the game, with who was on the field for every play."""
    name, seed = job
    if str(HERE) not in sys.path:
        sys.path.insert(0, str(HERE))
    import simlab
    from engine.sim import game as G
    league = simlab.get_league(name, camp=True)
    tab = Tables()
    units = defaultdict(list)
    count = Counter()
    old_apply, old_run = G.Game._apply_play, G.Game.run

    def apply_play(self, res, pen, off_idx, before, call, shotgun):
        if not self.preseason and before.qtr <= 4 and res.on_field_off:
            lead = before.score[off_idx] - before.score[1 - off_idx]
            t = (4 - before.qtr) * 900 + before.clock
            units[off_idx, "O"].append((before.qtr, t, lead, self.drive_no, res.on_field_off))
            units[1 - off_idx, "D"].append((before.qtr, t, -lead, self.drive_no, res.on_field_def))
        return old_apply(self, res, pen, off_idx, before, call, shotgun)

    def run(self):
        units.clear()
        out = old_run(self)
        if self.preseason:
            return out
        count["games"] += 1
        for (idx, side), plays in units.items():
            team = self.teams[idx]

            def fam(i):
                return FAM.get(team.by_id[i].position)
            starter = next((i for i in plays[0][4] if fam(i) == "QB"), None)
            tab.add((name, seed, team.id), side, plays, fam, starter)
        return out
    G.Game._apply_play, G.Game.run = apply_play, run
    try:
        simlab.play_season(league, seed)
    finally:
        G.Game._apply_play, G.Game.run = old_apply, old_run
    return tab.done()


def show(sim, real):
    def cell(x, pct=True):
        return f"{100 * x[0] / x[1]:4.0f}" if x and x[1] >= 8 else "   -"
    head = "".join(f"{'<' + str(t // 60) + ':' + format(t % 60, '02d'):>13}" for t in TIMES)
    print("Starting quarterback out of the game, % of drives (game / real; injuries left out)\n        " + head)
    for b in LEADS:
        print(f"  {b:6}" + "".join(f"{cell(sim['qb'].get(f'{b}|{t}')):>6} /{cell(real['qb'].get(f'{b}|{t}')):>5}"
                                   for t in TIMES))
    for s, r in ((sim, real),):
        print(f"Starting quarterbacks pulled: {100 * s['n']['QB pulled'] / s['n']['O games']:.1f}% / "
              f"{100 * r['n']['QB pulled'] / r['n']['O games']:.1f}% of team games")

    def kept(tab, f, b, t):
        a, c = tab["keep"].get(f"{f}|{b}|{t}"), tab["keep"].get(f"{f}|close|{t}")
        return f"{100 * (a[0] / a[1]) / (c[0] / c[1]):4.0f}" if a and a[1] >= 60 else "   -"
    for f in ("OL", "WR", "TE", "RB", "DL", "LB", "DB"):
        print(f"\n{f}: share of the regulars' usual snaps they still play (game / real)\n        {head}")
        for b in LEADS:
            print(f"  {b:6}" + "".join(f"{kept(sim, f, b, t):>6} /{kept(real, f, b, t):>5}" for t in TIMES))
    print("\nRegulars' usual snaps played at 17+ points, % (game / real)")
    for k in sorted(real["pulled"]):
        print(f"  {k:16}{cell(sim['pulled'].get(k)):>6} /{cell(real['pulled'][k]):>5}")
    tot = {}
    print("\nDefenders with a snap, per team season (game / real)")
    for f in ("DL", "LB", "DB"):
        tot[f] = [sum(x["players"][f]) / len(x["players"][f]) for x in (sim, real)]
        game = [x["n"][f + " a game"] / x["n"]["D games"] for x in (sim, real)]
        print(f"  {f}: {tot[f][0]:.1f} / {tot[f][1]:.1f}   (in an average game {game[0]:.2f} / {game[1]:.2f})")
    print(f"  all: {sum(v[0] for v in tot.values()):.1f} / {sum(v[1] for v in tot.values()):.1f}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("what", nargs="?", default="sim", choices=("sim", "real"))
    ap.add_argument("--leagues", default="saved,101,102,103")
    ap.add_argument("--seasons", type=int, default=2)
    ap.add_argument("--workers", type=int, default=8)
    a = ap.parse_args()
    with ProcessPoolExecutor(a.workers) as pool:
        if a.what == "real":
            REAL.write_text(json.dumps(merge(pool.map(real_year, YEARS))), encoding="utf-8")
            print(f"wrote {REAL}")
            return
        jobs = [(name, 5000 + 17 * s) for name in a.leagues.split(",") for s in range(a.seasons)]
        show(merge(pool.map(sim_season, jobs)), json.loads(REAL.read_text(encoding="utf-8")))


if __name__ == "__main__":
    main()
