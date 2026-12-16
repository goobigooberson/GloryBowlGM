# tools/career_check.py
# How does a league hold up over a long career? (Dec 16, 2026)
#
# Plays startup-draft leagues (New game's default) for many seasons through the league lab
# (tools/lab.py: the game's own season and offseason code, every team run by the AI) and
# follows, season by season:
#   - scoring, the league averages and the main leaderboards (real games only)
#   - how far apart the teams are (points a game, 1 standard deviation; wins), how much of a
#     team's season carries over to the next, how many playoff teams come back, champions
#   - stars, the rating, age and experience mix, and how many regulars stay with their team
#   - the salary cap: room, dead money, AI teams over it (must be none)
#   - unsigned players, fame, Hall of Fame classes
#   - how big every list in the save grows, the save file, and time
# and keeps each league as a save file in week 10 of seasons 1, 10, 20, 30, which "time" then
# opens to time loading, saving, simming a week and the slow pages' data.
#
#   python tools/career_check.py run --real 301,302,303 --real-seasons 10 --fast 401,402,403 --fast-seasons 30
#   python tools/career_check.py report        (re-read the last run)
#   python tools/career_check.py time          (the kept saves, one at a time; best with nothing else running)
#   python tools/career_check.py real          (rebuilds tools/real_career.json from nflverse)
# "Fast" leagues use the lab's made-up scores: good for rosters, money, ages and lists, not for
# stats. Their team spread follows lab.STRENGTH_PTS, so judge the spread on real games only.
# Writes tools/data/career/ (git-ignored); your saves are never touched.

import argparse
import csv
import gzip
import json
import os
import random
import sqlite3
import statistics as st
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
for _p in (str(ROOT), str(ROOT / "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

OUT = ROOT / "tools" / "data" / "career"
REAL_FILE = ROOT / "tools" / "real_career.json"
KEEP_SEASONS = (1, 10, 20, 30)         # seasons whose week 10 is kept as a save file
KEEP_WEEK = 10
AVERAGES = ("points", "total_yds", "ypa", "cmp_pct", "ypc", "pass_td", "int_thrown", "sacked", "fg_pct")
GROUPS = {"QB": "QB", "RB": "RB", "FB": "RB", "WR": "WR", "TE": "TE", "T": "OL", "G": "OL", "C": "OL", "DE": "DL",
          "DT": "DL", "OLB": "LB", "ILB": "LB", "CB": "DB", "S": "DB", "K": "ST", "P": "ST", "LS": "ST"}


def corr(a, b):
    if len(a) < 3 or st.pstdev(a) == 0 or st.pstdev(b) == 0:
        return None
    return st.correlation(a, b)


def mean(v):
    v = [x for x in v if x is not None]
    return sum(v) / len(v) if v else None


# ---------------------------------------------------------------------------
# One league
# ---------------------------------------------------------------------------

def startup_league(seed, first_season=2026):
    """A new game's startup-draft league with no team of yours: the AI makes every pick."""
    from engine import draft_day as DD
    from engine.league import create_league
    lg = create_league(season=first_season, seed=seed, camp=False)
    lg.settings.update({"season_games": 17, "roster_method": "startup_draft"})
    DD.startup_order(lg, random.Random(f"startup-order-{lg.settings['salt']}"))
    lg.user_team_id = None
    lg.name = f"Career {seed}"
    DD.startup_begin(lg)
    DD.startup_finish(lg)
    return lg


def rosters_now(lg):
    """Week 1 (after final cuts): who's in the league, the money, the unsigned."""
    import lab as LAB
    from engine import contracts as C
    from engine import depth
    from engine.scale import shown
    row = {}
    on = [lg.player(pid) for pid in lg.rosters]
    sh = {p.id: shown(p.overall(), p.position) for p in on}
    row["stars"] = {str(k): sum(v >= k for v in sh.values()) for k in (70, 80, 90, 95)}
    row["stars80_by_pos"] = dict(Counter(GROUPS[p.position] for p in on if sh[p.id] >= 80))
    row["generational"] = sum(bool(p.generational) for p in on)
    starters = set()
    for t in lg.teams:
        starters |= {pid for pid in depth.starter_ids(lg.depth_charts.get(t.id, {})) if pid in lg.rosters}
    row["starters_shown"] = mean([sh[pid] for pid in starters])
    by = defaultdict(list)
    for pid in starters:
        by[GROUPS[lg.player(pid).position]].append(sh[pid])
    row["starters_by_pos"] = {g: round(mean(v), 1) for g, v in by.items()}
    row["roster_shown"] = mean(sh.values())
    ages = [lg.season - p.birth_date.year for p in on]
    row["age"] = mean(ages)
    row["age30"] = sum(a >= 30 for a in ages) / len(ages)
    row["vets9"] = sum(p.experience >= 9 for p in on) / len(on)
    row["rookies"] = sum(p.experience == 0 for p in on) / len(on)
    row["starter_age"] = mean([lg.season - lg.player(pid).birth_date.year for pid in starters])
    # Each team's true strength (the lab's yardstick: starters against the league's, the QB four times)
    row["strength"] = {t.id: round(LAB._strength(lg, t.id, lg.team_players(t.id)), 4) for t in lg.teams}
    # Money
    cap = C.cap_for(lg, lg.season)
    caps = [C.team_cap(lg, t.id, top51=False) for t in lg.teams]
    row["cap"] = cap
    row["room"] = sorted((c["room"] / cap for c in caps), reverse=True)
    row["dead"] = mean([c["dead"] / cap for c in caps])
    row["over_cap"] = sum(c["room"] < 0 for c in caps)
    row["no_contract"] = len(C.missing_contracts(lg))
    row["short53"] = sum(len(lg.team_players(t.id)) < 53 for t in lg.teams)
    # The unsigned
    free = lg.free_agents()
    fas = [shown(p.overall(), p.position) for p in free]
    row["unsigned"] = len(fas)
    row["unsigned_good"] = {str(k): sum(v >= k for v in fas) for k in (50, 60, 70, 80)}
    row["unsigned_age"] = mean([lg.season - p.birth_date.year for p in free])
    # Fame
    pops = sorted((p.popularity or 0 for p in on), reverse=True)
    best = sorted(on, key=lambda p: -sh[p.id])[:50]
    row["fame"] = {"top32": mean(pops[:32]), "n80": sum(v >= 80 for v in pops), "n60": sum(v >= 60 for v in pops),
                   "mean": mean(pops), "best50": mean([p.popularity or 0 for p in best])}
    return row


def regulars(lg):
    """{team: [its 11 offense and 11 defense players with the most snaps, everyone who played]}."""
    snaps = defaultdict(lambda: defaultdict(lambda: [0, 0]))
    for g in lg.schedule:
        for pid, line in (lg.boxes.get(g["id"]) or {}).get("players", {}).items():
            s = snaps[line["team"]][int(pid)]
            s[0] += line.get("off_snaps", 0)
            s[1] += line.get("def_snaps", 0)
    out = {}
    for tid, d in snaps.items():
        top = [pid for i in (0, 1) for pid in sorted((x for x in d if d[x][i]), key=lambda x: -d[x][i])[:11]]
        out[tid] = [top, [pid for pid in d if sum(d[pid])]]
    return out


def results_now(lg, real):
    """The finished season: records, playoffs; with real games also averages and leaders."""
    from engine import playoffs as po
    from engine import season as S
    rec = S.records(lg)
    row = {"teams": {t: {"w": r["w"] + 0.5 * r["t"], "diff": (r["pf"] - r["pa"]) / max(1, r["w"] + r["l"] + r["t"])}
                     for t, r in rec.items()},
           "playoffs": sorted(tid for ids in (lg.playoff_seeds or {}).values() for tid in ids),
           "champion": po.champion(lg)}
    if real:
        import measures as M
        import simlab
        from engine import stats as ST
        tot, n = defaultdict(float), 0
        for g in lg.schedule:
            box = lg.boxes.get(g["id"])
            if not box:
                continue
            for i, side in enumerate(("home_score", "away_score")):
                n += 1
                tot["points"] += g[side]
                for k, v in box["team"][i].items():
                    tot[k] += v
        row["avg"] = {k: round(v, 3) for k, v in simlab.league_averages(tot, n).items()}
        players = []
        for pid, s in ST.player_totals(lg).items():
            p = lg.player(pid)
            grp = simlab.GROUP.get(p.position)
            if grp:
                players.append({**s, "pid": pid, "pos": p.position, "grp": grp,
                                "tackles": s.get("tkl", 0) + s.get("ast", 0)})
        row["measures"] = {k: round(v, 2) for k, v in M.measure(players).items()}
    return row


def sizes(lg):
    """How long every list that's kept for good is, and the heavy text blocks (KB as saved)."""
    out = {k: len(getattr(lg, k, None) or ()) for k in
           ("players", "career", "transactions", "contract_log", "contracts", "rating_history", "injury_history",
            "draft_history", "team_history")}
    out["retired"] = sum(p.retired is not None for p in lg.players)
    for k in ("news_archive", "awards", "staff", "trades", "history", "finances", "fa", "settings", "cap_charges", "tv"):
        out[f"kb_{k}"] = round(len(json.dumps(getattr(lg, k, None) or {}, separators=(",", ":"), default=str)) / 1024, 1)
    return out


def spin():
    """A fixed piece of Python work, timed: tells a busy PC from a slower game."""
    t = time.process_time()
    d = {}
    for i in range(400_000):
        d[i % 5000] = d.get(i % 5000, 0) + i * 0.5
    return time.process_time() - t


def play(job):
    """One league from its startup draft to its last season; writes <mode>-<seed>.json as it goes."""
    mode, seed, n = job
    import lab as LAB
    from engine import season as S
    from engine.database import save_league, write_history
    OUT.mkdir(parents=True, exist_ok=True)
    name = f"{mode}-{seed}"
    hist = OUT / f"{name}.history.db"
    for old in [*OUT.glob(f"{name}.*"), *OUT.glob(f"{name}-s*.db")]:
        old.unlink()
    t0 = time.time()
    lg = startup_league(seed)
    lab = LAB.Lab(seed, mode, league=lg)
    rows, cur, weeks = [], {}, []
    clock = [time.process_time()]
    real_begin = S.begin_offseason

    def begin(league, rng=None):
        done = real_begin(league, rng)
        if mode == "real":                  # as the game's own Next does (state.start_next_season)
            write_history(hist, done)
        return done
    S.begin_offseason = begin

    def tick():
        now = time.process_time()
        d, clock[0] = now - clock[0], now
        return d

    def week1(_lab):
        cur.update(season=lg.season, **rosters_now(lg))
        tick()

    def week_end(_lab, label):
        d = tick()
        if S.in_regular_season(lg) and lg.week > 1:
            weeks.append(d)
            k = _lab.seasons_played + 1
            if lg.week == KEEP_WEEK and k in KEEP_SEASONS:
                dice = random.getstate()
                path = OUT / f"{name}-s{k:02d}.db"
                save_league(lg, path)
                cur["save_kb"] = round(os.path.getsize(path) / 1024)
                random.setstate(dice)
            tick()

    def season_end(_lab):
        cur.update(results_now(lg, mode == "real"))
        cur["regulars"] = regulars(lg)
        cur["sec_week"] = round(st.median(weeks), 3)
        weeks.clear()
        cur["hof"] = len(((lg.awards or {}).get("hall_of_fame") or {}).get("members") or ())
        cur["spin"] = round(spin(), 4)
        tick()

    def offseason_start(_lab):
        cur["sec_phase"] = {"0 season's end": round(tick(), 2)}
        cur["sizes"] = sizes(lg)
        tick()

    def phase_after(_lab, phase, wave):
        key = f"fa {wave}" if phase == "fa" else phase
        cur["sec_phase"][key] = round(tick(), 2)

    def season_start(_lab):
        if cur.get("teams"):
            cur["hist_kb"] = round(os.path.getsize(hist) / 1024) if hist.exists() else 0
            rows.append(dict(cur))
            cur.clear()
            (OUT / f"{name}.json").write_text(json.dumps({"mode": mode, "seed": seed, "rows": rows}))
            print(f"{name}: season {len(rows)} done ({(time.time() - t0) / 60:.0f} min)", flush=True)
        tick()

    lab.on("regular_season", week1).on("week_end", week_end).on("season_end", season_end)
    lab.on("offseason_start", offseason_start).on("phase_after", phase_after).on("season_start", season_start)
    try:
        lab.run(seasons=n)
    except Exception:
        import traceback
        (OUT / f"{name}.error.txt").write_text(f"season {lg.season}, {lg.stage}, week {lg.week}, offseason "
                                               f"{(lg.offseason or {}).get('phase')}\n{traceback.format_exc()}")
        print(f"{name}: CRASHED in {lg.season} ({lg.stage}); see {name}.error.txt", flush=True)
        return name, False
    finally:
        S.begin_offseason = real_begin
    return name, True


# ---------------------------------------------------------------------------
# The real NFL's side
# ---------------------------------------------------------------------------

def build_real():
    """tools/real_career.json: spread, carry-over, playoff turnover, regulars kept (nflverse games and snaps)."""
    moved = {"OAK": "LV", "SD": "LAC", "STL": "LA"}

    def team(x):
        return moved.get(x, x)
    rec = defaultdict(lambda: [0.0, 0, 0])
    post = defaultdict(set)
    champs = {}
    with gzip.open(ROOT / "tools/data/nflverse/schedules/games.csv.gz", "rt", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if r["home_score"] in ("", "NA") or r["away_score"] in ("", "NA"):
                continue
            s, h, a = int(r["season"]), team(r["home_team"]), team(r["away_team"])
            hs, as_ = float(r["home_score"]), float(r["away_score"])
            if r["game_type"] == "REG":
                for t, d in ((h, hs - as_), (a, as_ - hs)):
                    x = rec[(s, t)]
                    x[0] += 1 if d > 0 else 0.5 if d == 0 else 0
                    x[1] += d
                    x[2] += 1
            else:
                post[s] |= {h, a}
                if r["game_type"] == "SB":
                    champs[s] = h if hs > as_ else a
    pct = {k: x[0] / x[2] for k, x in rec.items()}
    diff = {k: x[1] / x[2] for k, x in rec.items()}
    snaps = defaultdict(lambda: [0, 0])
    for y in range(2013, 2026):
        with gzip.open(ROOT / f"tools/data/snap_counts_{y}.csv.gz", "rt", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                if r.get("game_type") != "REG":
                    continue
                x = snaps[(y, team(r["team"]), r["pfr_player_id"] or r["player"])]
                x[0] += float(r["offense_snaps"] or 0)
                x[1] += float(r["defense_snaps"] or 0)
    by = defaultdict(dict)
    for (y, t, p), v in snaps.items():
        by[(y, t)][p] = v
    reg = {}
    for k, d in by.items():
        top = [p for i in (0, 1) for p in sorted((x for x in d if d[x][i]), key=lambda x: -d[x][i])[:11]]
        reg[k] = (top, {p for p in d if sum(d[p])})
    keep = [sum(p in reg[(y - 1, t)][1] for p in top) / len(top)
            for (y, t), (top, _all) in reg.items() if (y - 1, t) in reg]
    years = [s for s in sorted({s for s, _t in rec}) if 2006 <= s <= 2025]
    out = {"about": "nflverse: games 2006-2025 (spread, carry-over, playoffs), snap counts 2013-2025 (regulars kept)",
           "diff_sd": [], "win_sd": [], "r_win": [], "r_diff": [], "r_win2": [], "playoff_back": []}
    for s in years:
        teams = [t for (y, t) in rec if y == s]
        out["diff_sd"].append(st.pstdev(diff[(s, t)] for t in teams))
        out["win_sd"].append(st.pstdev(17 * pct[(s, t)] for t in teams))
        if s - 1 in years:
            out["r_win"].append(corr([pct[(s - 1, t)] for t in teams], [pct[(s, t)] for t in teams]))
            out["r_diff"].append(corr([diff[(s - 1, t)] for t in teams], [diff[(s, t)] for t in teams]))
            out["playoff_back"].append(len(post[s] & post[s - 1]) / len(post[s]))
        if s - 2 in years:
            out["r_win2"].append(corr([pct[(s - 2, t)] for t in teams], [pct[(s, t)] for t in teams]))
    for k, v in list(out.items()):
        if isinstance(v, list):
            out[k] = {"mean": round(mean(v), 3), "min": round(min(v), 3), "max": round(max(v), 3)}
    out["regulars_kept"] = round(mean(keep), 3)
    titles = [champs[s] for s in years if s in champs]
    out["champions_in_10"] = round(mean([len(set(titles[i:i + 10])) for i in range(len(titles) - 9)]), 1)
    out["champions_in_20"] = len(set(titles[-20:]))
    everyone = {t for y, t in rec if y in years}
    out["miss_10_in_a_row"] = round(mean([sum(not any(t in post[y] for y in range(s - 9, s + 1)) for t in everyone)
                                          for s in years if s - 9 >= years[0]]), 1)
    REAL_FILE.write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(out, indent=1))


# ---------------------------------------------------------------------------
# The report
# ---------------------------------------------------------------------------

def pair_stats(rows):
    """Season to season: carry-over of wins, point difference and true strength; playoff teams back; regulars kept."""
    out = []
    for k, b in enumerate(rows):
        tids = list(b["teams"])
        o = {"r_strength_diff": corr([b["strength"][t] for t in tids], [b["teams"][t]["diff"] for t in tids])}
        out.append(o)
        if k:
            a = rows[k - 1]
            o["r_win"] = corr([a["teams"][t]["w"] for t in tids], [b["teams"][t]["w"] for t in tids])
            o["r_diff"] = corr([a["teams"][t]["diff"] for t in tids], [b["teams"][t]["diff"] for t in tids])
            o["r_strength"] = corr([a["strength"][t] for t in tids], [b["strength"][t] for t in tids])
            o["back"] = len(set(a["playoffs"]) & set(b["playoffs"])) / len(b["playoffs"])
            o["kept"] = mean([sum(p in set(a["regulars"][t][1]) for p in b["regulars"][t][0]) / len(b["regulars"][t][0])
                              for t in tids])
        if k > 1:
            c = rows[k - 2]
            o["r_win2"] = corr([c["teams"][t]["w"] for t in tids], [b["teams"][t]["w"] for t in tids])
    return out


def load_runs():
    runs = []
    for path in sorted(OUT.glob("*.json")):
        d = json.loads(path.read_text())
        if d["rows"]:
            runs.append(d)
    return runs


def report():
    real = json.loads(REAL_FILE.read_text()) if REAL_FILE.exists() else {}
    bench = json.loads((ROOT / "tools" / "real_nfl_benchmarks.json").read_text(encoding="utf-8"))
    text = []

    def say(s=""):
        text.append(s)
        print(s)

    def rv(k):
        v = real.get(k)
        return v["mean"] if isinstance(v, dict) else v

    for mode in ("real", "fast"):
        runs = [r for r in load_runs() if r["mode"] == mode]
        if not runs:
            continue
        longest = max(len(r["rows"]) for r in runs)
        bins = [(a, b) for a, b in ((1, 1), (2, 4), (5, 7), (8, 10), (11, 15), (16, 20), (21, 25), (26, 30), (31, 40))
                if a <= longest]
        cols = [f"{a}" if a == b else f"{a}-{b}" for a, b in bins]
        pairs = [pair_stats(r["rows"]) for r in runs]

        def over(fn):
            """{column: the average over leagues and seasons} of fn(row, pair stats)."""
            return {c: mean([fn(r["rows"][k - 1], p[k - 1]) for r, p in zip(runs, pairs)
                             for k in range(a, min(b, len(r["rows"])) + 1)]) for (a, b), c in zip(bins, cols)}

        def table(title, lines):
            say(f"\n{title}")
            say(f"  {'season of the league:':34}" + "".join(f"{c:>10}" for c in cols) + f"{'real':>10}")
            for label, fn, fmt, r in lines:
                vals = over(fn)
                say(f"  {label:34}" + "".join(f"{(format(vals[c], fmt) if vals[c] is not None else '-'):>10}" for c in cols)
                    + f"{(r if isinstance(r, str) else format(r, fmt)) if r is not None else '':>10}")

        say(f"\n{'=' * 20} {mode.upper()} GAMES: " + ", ".join(f"league {r['seed']} ({len(r['rows'])} seasons)" for r in runs)
            + f" {'=' * 20}")
        table("TEAMS", [
            ("point diff a game, 1 sd", lambda r, p: st.pstdev(t["diff"] for t in r["teams"].values()), ".2f", rv("diff_sd")),
            ("wins, 1 sd", lambda r, p: st.pstdev(t["w"] for t in r["teams"].values()), ".2f", rv("win_sd")),
            ("best team's point diff", lambda r, p: max(t["diff"] for t in r["teams"].values()), ".1f", None),
            ("worst team's point diff", lambda r, p: min(t["diff"] for t in r["teams"].values()), ".1f", None),
            ("wins carry over (r)", lambda r, p: p.get("r_win"), ".2f", rv("r_win")),
            ("point diff carries over (r)", lambda r, p: p.get("r_diff"), ".2f", rv("r_diff")),
            ("wins two years apart (r)", lambda r, p: p.get("r_win2"), ".2f", rv("r_win2")),
            ("true strength carries over (r)", lambda r, p: p.get("r_strength"), ".2f", None),
            ("true strength vs point diff (r)", lambda r, p: p.get("r_strength_diff"), ".2f", None),
            ("true strength, 1 sd", lambda r, p: st.pstdev(r["strength"].values()), ".3f", None),
            ("playoff teams back next year", lambda r, p: p.get("back"), ".0%", rv("playoff_back")),
            ("regulars here last year too", lambda r, p: p.get("kept"), ".0%", rv("regulars_kept")),
        ])
        for r in runs:
            champs = [x["champion"] for x in r["rows"]]
            out10 = sum(not any(int(t) in x["playoffs"] for x in r["rows"][-10:]) for t in r["rows"][0]["teams"]) \
                if len(champs) >= 10 else None
            say(f"  league {r['seed']}: {len(set(champs))} different champions in {len(champs)} seasons, most titles "
                f"{max(Counter(champs).values())}; teams that missed the last 10 playoffs: {out10}")
        say(f"  (real: {real.get('champions_in_10')} champions in 10 years, {real.get('champions_in_20')} in 20; "
            f"{real.get('miss_10_in_a_row')} teams miss 10 playoffs in a row)")
        if mode == "real":
            table("LEAGUE AVERAGES (per team a game)", [
                (k, lambda r, p, k=k: r["avg"].get(k), ".2f", bench["league_per_team_game"].get(k)) for k in AVERAGES])
            rows = []
            for k in ("pass_yds", "pass_td", "pass_int", "rush_yds", "rec_yds", "rec", "tackles", "sacks", "int", "fgm"):
                for rank in (1, 10):
                    b = bench["common"].get(f"{k}#{rank}")
                    if b:
                        rows.append((f"{k} #{rank}", lambda r, p, key=f"{k}#{rank}": r["measures"].get(key), ".1f", b["mean"]))
            for key in ("pass_yds>=4000", "rush_yds>=1000", "rec_yds>=1000", "sacks>=10", "tackles>=120"):
                b = bench["common"].get(key)
                if b:
                    rows.append((f"players with {key}", lambda r, p, key=key: r["measures"].get(key), ".1f", b["mean"]))
            table("LEADERS", rows)
        table("PLAYERS (week 1, shown ratings, true not as a staff sees them)", [
            *[(f"players {k}+", lambda r, p, k=k: r["stars"][k], ".1f", None) for k in ("70", "80", "90", "95")],
            ("Generational", lambda r, p: r["generational"], ".1f", None),
            ("starters' average", lambda r, p: r["starters_shown"], ".1f", None),
            ("everyone's average", lambda r, p: r["roster_shown"], ".1f", None),
            ("average age (season - birth year)", lambda r, p: r["age"], ".2f", None),
            ("starters' age", lambda r, p: r["starter_age"], ".2f", None),
            ("30 and older", lambda r, p: r["age30"], ".1%", None),
            ("9+ seasons", lambda r, p: r["vets9"], ".1%", "~8%"),
            ("rookies", lambda r, p: r["rookies"], ".1%", None),
            *[(f"80+ at {g}", lambda r, p, g=g: r["stars80_by_pos"].get(g, 0), ".1f", None)
              for g in ("QB", "RB", "WR", "TE", "OL", "DL", "LB", "DB", "ST")],
            *[(f"starters' average at {g}", lambda r, p, g=g: r["starters_by_pos"].get(g), ".1f", None)
              for g in ("QB", "RB", "WR", "TE", "OL", "DL", "LB", "DB", "ST")],
        ])
        table("MONEY (week 1)", [
            ("the cap, $M", lambda r, p: r["cap"] / 1000, ".0f", None),
            ("room, middle team", lambda r, p: st.median(r["room"]), ".1%", None),
            ("room, 5th most", lambda r, p: r["room"][4], ".1%", None),
            ("dead money, average team", lambda r, p: r["dead"], ".1%", None),
            ("teams over the cap (must be 0)", lambda r, p: r["over_cap"], ".2f", None),
            ("players without a contract (0)", lambda r, p: r["no_contract"], ".2f", None),
            ("teams short of 53", lambda r, p: r["short53"], ".2f", None),
        ])
        table("UNSIGNED AND FAME (week 1)", [
            ("unsigned players", lambda r, p: r["unsigned"], ".0f", None),
            *[(f"unsigned, rated {k}+", lambda r, p, k=k: r["unsigned_good"][k], ".1f", None) for k in ("50", "60", "70", "80")],
            ("unsigned players' age", lambda r, p: r["unsigned_age"], ".1f", None),
            ("fame, 32 best known", lambda r, p: r["fame"]["top32"], ".1f", None),
            ("fame, 50 best players", lambda r, p: r["fame"]["best50"], ".1f", None),
            ("players with fame 80+", lambda r, p: r["fame"]["n80"], ".1f", None),
            ("players with fame 60+", lambda r, p: r["fame"]["n60"], ".1f", None),
            ("fame, everyone", lambda r, p: r["fame"]["mean"], ".1f", None),
            ("Hall of Famers so far", lambda r, p: r["hof"], ".1f", None),
        ])
        table("WHAT THE SAVE HOLDS at season's end (entries; kb_ = KB of text)", [
            *[(k, lambda r, p, k=k: r["sizes"].get(k), ",.0f", None) for k in runs[0]["rows"][0]["sizes"]],
            ("save file in week 10, KB", lambda r, p: r.get("save_kb"), ",.0f", None),
            ("history file, KB", lambda r, p: r.get("hist_kb"), ",.0f", None),
        ])
        phases = list(dict.fromkeys(k for r in runs for x in r["rows"] for k in x["sec_phase"]))
        table("TIME (CPU seconds; other jobs may have been running: compare the fixed test)", [
            ("a regular-season week", lambda r, p: r["sec_week"], ".2f", None),
            *[(f"offseason: {k}", lambda r, p, k=k: r["sec_phase"].get(k), ".2f", None) for k in phases],
            ("the fixed test (same work)", lambda r, p: r["spin"], ".3f", None),
        ])
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "report.txt").write_text("\n".join(text) + "\n", encoding="utf-8")


# ---------------------------------------------------------------------------
# Timing the kept saves
# ---------------------------------------------------------------------------

def time_saves(pattern):
    """Load, sim a week, the slow pages' data (first time after a sim, as in the game), save."""
    import tempfile
    from engine import awards as A, bitter, evaluation as EV, finances as F
    from engine import hall_of_fame as HOF, history as H, news, season as S, stats as ST
    from engine.database import load_league, read_history, save_league
    rows = {}
    for path in sorted(OUT.glob(pattern)):
        if path.name.endswith(".history.db"):
            continue
        r = {"save file, MB": os.path.getsize(path) / 1e6}

        def t(label, fn):
            a = time.perf_counter()
            x = fn()
            r[label] = time.perf_counter() - a
            return x
        lg = t("load", lambda: load_league(path))
        lg.user_team_id = 7
        hist = OUT / (path.name.rsplit("-s", 1)[0] + ".history.db")
        last = lg.season - 1
        past = last >= lg.settings.get("first_season", 2026) and bool(lg.team_history)
        t("sim a week", lambda: S.play_week(lg))
        t("home: news", lambda: (news.stories(lg, team_id=7), news.stories(lg)))
        t("home: standings", lambda: S.division_standings(lg))
        t("Bitter, this season", lambda: bitter.timeline(lg, None, season=lg.season))
        t("Bitter, all seasons", lambda: bitter.timeline(lg, None, season=None))
        S.play_week(lg)                     # (above: the first time after loading; here: every week after)
        t("next week, home: news", lambda: (news.stories(lg, team_id=7), news.stories(lg)))
        t("next week, Bitter", lambda: bitter.timeline(lg, None, season=lg.season))
        if past and hist.exists():
            games = t("Bitter, last season: read its games", lambda: read_history(hist, last))
            t("Bitter, last season: build", lambda: bitter.timeline(lg, games, season=last))
            t("Bitter, back to this season", lambda: bitter.timeline(lg, None, season=lg.season))
        t("stats: this season", lambda: (ST.player_totals(lg), ST.team_totals(lg)))
        t("records: season", lambda: [H.records(lg, k, "season") for k in ("pass_yds", "rush_yds", "rec_yds", "sacks")])
        t("records: career", lambda: [H.records(lg, k, "career") for k in ("pass_yds", "rush_yds", "rec_yds", "sacks")])
        t("records: one team's careers", lambda: H.records(lg, "pass_yds", "career", team=7))
        if past:
            t("stats: last season", lambda: ST.past_player_totals(lg, last))
            t("history: a season", lambda: H.season_summary(lg, last))
            t("history: a franchise", lambda: H.franchise(lg, 7))
        t("Hall of Fame: next year's names", lambda: HOF.eligible_next(lg))
        vet = max((lg.player(pid) for pid in lg.rosters), key=lambda p: p.experience)
        t("a player card", lambda: (ST.career_lines(lg, vet.id, ST.REGULAR), A.player_honors(lg, vet.id),
                                    [x for x in lg.rating_history if x["pid"] == vet.id]))
        t("free agent pool, as your staff sees it", lambda: [EV.user_view(lg, p) for p in lg.free_agents()])
        t("finances: league table", lambda: F.league_table(lg))
        tmp = Path(tempfile.gettempdir()) / f"career-time-{os.getpid()}.db"
        t("save", lambda: save_league(lg, tmp))
        tmp.unlink()
        r["the fixed test"] = spin()
        rows[path.stem] = r
        print(f"{path.stem} timed", flush=True)
    names = list(rows)
    text = [f"{'seconds':42}" + "".join(f"{n:>14}" for n in names)]
    for k in dict.fromkeys(k for n in reversed(names) for k in rows[n]):
        text.append(f"{k:42}" + "".join(f"{(format(rows[n][k], '.3f') if k in rows[n] else '-'):>14}" for n in names))
    for n in names:                         # what takes the room in the save
        db = sqlite3.connect(OUT / f"{n}.db")
        big = [(v, f"info: {k}") for k, v in db.execute("SELECT key, length(value) FROM league_info")]
        for (tab,) in db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name != 'league_info'").fetchall():
            cells = "+".join(f"coalesce(length({c[1]}),0)" for c in db.execute(f"PRAGMA table_info({tab})").fetchall())
            v, cnt = db.execute(f"SELECT coalesce(sum({cells}),0), count(*) FROM {tab}").fetchone()
            big.append((v, f"{tab} ({cnt:,} rows)"))
        db.close()
        text.append(f"\n{n}: biggest parts (KB of text)")
        text += [f"  {v / 1024:>9,.0f}  {k}" for v, k in sorted(big, reverse=True)[:12]]
    print("\n".join(text))
    (OUT / "time.txt").write_text("\n".join(text) + "\n", encoding="utf-8")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("what", choices=["run", "report", "time", "real"])
    ap.add_argument("--real", default="", help="seeds of leagues that play real games")
    ap.add_argument("--real-seasons", type=int, default=10)
    ap.add_argument("--real-long", default="", help="seeds that play real games for --fast-seasons seasons")
    ap.add_argument("--fast", default="", help="seeds of leagues with made-up scores")
    ap.add_argument("--fast-seasons", type=int, default=30)
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--saves", default="real-*-s*.db", help="time: which kept saves")
    a = ap.parse_args()
    if a.what == "real":
        return build_real()
    if a.what == "report":
        return report()
    if a.what == "time":
        return time_saves(a.saves)

    def seeds(s):
        return [int(x) for x in s.split(",") if x.strip()]
    jobs = ([("real", s, a.fast_seasons) for s in seeds(a.real_long)] + [("real", s, a.real_seasons) for s in seeds(a.real)]
            + [("fast", s, a.fast_seasons) for s in seeds(a.fast)])
    jobs.sort(key=lambda j: -j[2] * (2 if j[0] == "real" else 1))
    from concurrent.futures import ProcessPoolExecutor, as_completed
    with ProcessPoolExecutor(max_workers=min(a.workers, len(jobs)), max_tasks_per_child=1) as ex:
        for f in as_completed([ex.submit(play, j) for j in jobs]):
            name, ok = f.result()
            print(f"{name} {'finished' if ok else 'CRASHED'}", flush=True)
    report()


if __name__ == "__main__":
    main()
