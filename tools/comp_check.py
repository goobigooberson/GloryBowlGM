# tools/comp_check.py
# Compensatory picks (engine/comp_picks.py): the real rules on made-up cases, then a league
# played with fast games, its picks by round next to the real NFL's, and the same draft
# saved and reloaded halfway, with a compensatory pick traded.
#
#   python tools/comp_check.py                      (~2 minutes)
#   python tools/comp_check.py --seed 102 --seasons 4
# Nothing is kept: the test save goes in a temporary folder.

import argparse
import csv
import gzip
import sys
import tempfile
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]

from engine import comp_picks as CP, contracts as C, draft_day as DD, season as SEASON, trades as T  # noqa: E402
from engine.database import load_league, save_league        # noqa: E402
from lab import Lab                                          # noqa: E402

bad = []


def check(ok, what):
    print(("  ok   " if ok else "  FAIL ") + what)
    if not ok:
        bad.append(what)


def rules():
    print("Rules (round, value, player):")
    ids = lambda xs: [x[2] for x in xs]
    check(ids(CP.net([(3, 900, 1), (5, 700, 2)], [(3, 850, 9)])) == [2], "a player signed cancels one lost of his round")
    check(ids(CP.net([(3, 900, 1), (5, 700, 2)], [(4, 800, 9)])) == [1], "...else the best of a later round")
    check(ids(CP.net([(3, 900, 1), (4, 800, 2)], [(7, 500, 9)])) == [1], "...else one of an earlier round (the least)")
    check(CP.net([(6, 600, 1)], [(7, 500, 8), (7, 490, 9)]) == [], "more signed than lost: nothing")
    check(len(CP.net([(6, 600 - i, i) for i in range(6)], [])) == 4, "four a team at most")


def real():
    c = Counter()
    years = range(2017, 2027)
    f = ROOT / "tools" / "data" / "nflverse" / "draft_picks" / "draft_picks.csv.gz"
    with gzip.open(f, "rt", encoding="utf8") as fh:
        for r in csv.DictReader(fh):
            if int(r["season"]) in years:
                c[int(r["round"])] += 1
    return {r: c[r] / len(years) - 32 for r in range(3, 8)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=101)
    ap.add_argument("--seasons", type=int, default=2)
    a = ap.parse_args()
    rules()
    by, n = Counter(), 0
    print(f"League {a.seed}, {a.seasons} seasons, then a draft with a team of yours:")
    lab = Lab(a.seed)
    lg = lab.league

    def started(lab, **_k):
        nonlocal n
        recs = [r for _key, r in CP.picks(lab.league, lab.league.season)]
        if recs:
            n += 1
            by.update(r["round"] for r in recs)
            t = Counter(r["team"] for r in recs if r["kind"] != "extra")
            print(f"  {lab.league.season}: {len(recs)} picks, {lab.league.trades['comp_earned']} earned by {len(t)} teams "
                  f"(real 2025-26: 15-16), most {max(t.values(), default=0)}")
    lab.on("offseason_start", started)
    lab.run(seasons=a.seasons)
    lab.play_season()
    saved = lab._patch()
    SEASON.begin_offseason(lg)
    lab._unpatch(saved)
    started(lab)
    r = real()
    print("  a draft, by round (sim | real 2017-26, its 1-5 special 3rds included): "
          + "  ".join(f"R{k} {by[k] / n:.1f}|{r[k]:.1f}" for k in range(3, 8)))
    # Your team holds the first compensatory pick: through the offseason to the draft.
    key, rec = CP.picks(lg, lg.season)[0]
    uid = lg.user_team_id = rec["team"]
    while SEASON.offseason_phase(lg)[0] != "fa":
        SEASON.advance_offseason(lg)
    check(key in T.team_picks(lg, uid) or T.owner(lg, key) != uid, f"it's among your picks: {T.pick_label(lg, key)}")
    other = next(t.id for t in lg.teams if t.id != uid)
    nums = {T.pick_number(lg, k) for t in lg.teams for k in T.team_picks(lg, t.id) if T.parse_key(k)[0] == lg.season}
    check(nums == set(range(1, 257)), "every pick from 1 to 256 belongs to one team")
    ok, why, *_ = T.check_deal(lg, uid, other, {"a": {"players": [], "picks": [key]}, "b": {"players": [], "picks": [
        T.pick_key(lg.season + 1, 4, other)]}}) if T.owner(lg, key) == uid else (True, "already traded")
    check(ok, f"it can be traded ({why or 'legal'})")
    T.ensure(lg)["picks"][key] = other
    while SEASON.offseason_phase(lg)[0] != "drafting":
        SEASON.advance_offseason(lg)
    slot = next(s for s in DD.all_slots(lg) if s.get("comp") == key)
    check(slot["team"] == T.owner(lg, key), f"its new owner makes it: pick {slot['pick']}, round {slot['round']}")
    DD.sim_until(lg, most=20)
    with tempfile.TemporaryDirectory() as d:
        path = str(Path(d) / "t.db")
        save_league(lg, path)
        lg2 = load_league(path)
        check(CP.picks(lg2, lg2.season) == CP.picks(lg, lg.season) and DD.all_slots(lg2) == DD.all_slots(lg),
              "the same picks after a save and reload mid-draft")
        while SEASON.in_offseason(lg2):
            SEASON.advance_offseason(lg2)
        made = [d for d in lg2.draft_history if d["season"] == lg2.season]
        check(len(made) == 256 and len({d["pid"] for d in made}) == 256, f"{len(made)} players drafted")
        check(not C.audit(lg2), "every team under the cap rules")
        save_league(lg2, path)
        lg3 = load_league(path)
        check(lg3.trades == lg2.trades, "the record survives another save")
        from engine import news_comp
        said = []
        import random

        class Ctx:
            league, rng = lg3, staticmethod(lambda *k: random.Random(str(k)))
            full = staticmethod(lambda t: lg3.team(t).name)
            pick = staticmethod(lambda _k, r, xs: r.choice(xs))
            player = staticmethod(lg3.player)

            @staticmethod
            def add(_s, _c, _k, head, body, **_kw):
                said.append(f"{head}: {body}")
        news_comp.comp_news(Ctx, lg3.season)
        print("  news: " + (said or ["(none)"])[0])
    print("FAILED: " + "; ".join(bad) if bad else "All good.")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
