# medical.py
# The medical side of a team (Dec 16): what the head trainer and the strength
# coach do to injuries, and the Medical page's picture of who is hurt
# (screens/medical_page.py only draws what's here).
#
# WHAT THE STAFF DOES
#   Head trainer (Rehab): how long an injury keeps a player out, and how often
#     it goes wrong (aggravated by playing through it, or flaring up in his
#     first games back).
#   Strength coach (Conditioning): how often players pull or tear muscles
#     (injuries.MUSCLE), in games and in training camp.
#   Every multiplier is measured against the league's 32 people in that job and
#   scaled so the 32 average exactly 1: the league's injury totals and lengths
#   stay the real ones. A one-game injury stays one game, a season-ender stays
#   a season-ender, and no injury disappears because of the trainer.
#
# HOW BIG (docs/research/medical_research.py: real teams 2013-2025, injury
# reports + snap counts). What carries over from one season to the next, so
# one-year luck drops out:
#   muscle injuries        teams differ 12-23% (as a share of their injuries 6-16%)
#   games missed an injury 0-5%
#   comebacks gone wrong   0-28%, a very noisy number (under 1 a team a season)
# That is everything that stays with a team (staff, turf, roster age, how it
# fills in the report), so one person gets about half to two-thirds of the
# middle of it. Over 2008-2020 single NFL teams had 0.6% to 5.7% of the league's 2,101 hamstring
# injuries (an even share is 3.1%; Orthop J Sports Med 2024), far wider than luck, so lasting
# differences are real. Soccer studies (Ekstrand, 14-36 elite clubs) also tie medical
# staff stability and communication to fewer days lost, with no clean figure for
# one trainer.

import math

from . import injuries as I

# ---- Knobs (PROVISIONAL: how big the edge should feel is Blake's call) ----------
# Per spread (standard deviation) of the league's people in the job. Best and worst of
# 32 are about 2 spreads either side of average. 0 switches an effect off.
TRAINER_LENGTH_K = 0.05       # time missed: best about 10% shorter, worst about 10% longer
TRAINER_SETBACK_K = 0.15      # aggravated and re-injured: best about 25% fewer, worst about 35% more
STRENGTH_MUSCLE_K = 0.10      # pulled and torn muscles: best about 18% fewer, worst about 22% more
Z_LIMIT = 2.5
NO_STAFF_Z = -1.0             # the job is empty: like a weak hire (as elsewhere in staff.py)
# ---------------------------------------------------------------------------------


class Care:
    """{team id: multiplier}, each averaging 1.0 over the league."""

    def __init__(self, length, setback, muscle):
        self._length, self._setback, self._muscle = length, setback, muscle

    def length(self, tid):
        return self._length.get(tid, 1.0)

    def setback(self, tid):
        return self._setback.get(tid, 1.0)

    def muscle(self, tid):
        return self._muscle.get(tid, 1.0)


NO_CARE = Care({}, {}, {})


def care(league):
    """Every team's medical multipliers (remembered until a job or a true rating
    changes: staff._changed)."""
    st = getattr(league, "staff", None)
    if not st or not st.get("jobs"):
        return NO_CARE
    v = league.__dict__.get("_staff_v", 0)
    knobs = (TRAINER_LENGTH_K, TRAINER_SETBACK_K, STRENGTH_MUSCLE_K)
    memo = league.__dict__.get("_medical_care")
    if memo is None or memo[0] is not st or memo[1] != v or memo[2] != knobs:
        trainer, strength = _z(league, "AT", "rehab"), _z(league, "SC", "cond")
        memo = league.__dict__["_medical_care"] = (st, v, knobs, Care(
            _centered(trainer, TRAINER_LENGTH_K), _centered(trainer, TRAINER_SETBACK_K),
            _centered(strength, STRENGTH_MUSCLE_K)))
    return memo[3]


def _z(league, job, key):
    from . import staff as S
    m, sd = S._job_z(league, job, key)
    out = {}
    for t in league.teams:
        c = S.staff_of(league, t.id)[job]
        z = (c["true"][key] - m) / sd if c and key in c["true"] else NO_STAFF_Z
        out[t.id] = max(-Z_LIMIT, min(Z_LIMIT, z))
    return out


def _centered(z, k):
    raw = {tid: math.exp(-k * v) for tid, v in z.items()}
    mean = sum(raw.values()) / max(1, len(raw))
    return {tid: v / mean for tid, v in raw.items()}


# ---------------------------------------------------------------------------
# Games missed this season (league.games_missed, saved)
# ---------------------------------------------------------------------------

def note_game(league, team_ids, cal):
    """Before a regular-season or playoff game's injuries are added: one more game
    missed for each of these teams' players who couldn't play (hurt, or on a
    reserve list). Practice squad players don't count (they aren't on the 53)."""
    tally = games_missed(league)
    for pid in set(league.injuries) | set(league.reserve):
        r = league.reserve.get(pid)
        if r:
            tid = r["team"] if r["list"] != "PSIR" else None
        else:
            inj = league.injuries[pid]
            tid = league.rosters.get(pid) if inj["weeks"] > 0 and inj["week"] < cal else None
        if tid in team_ids:
            mine = tally.setdefault(tid, {})
            mine[pid] = mine.get(pid, 0) + 1


def games_missed(league):
    """{team id: {player id: games missed for that team this season}}, regular season and
    playoffs. A save from before this was counted gets it worked out from the injury history."""
    got = getattr(league, "games_missed", None)
    if got is None:
        got = league.games_missed = _from_history(league)
    return got


def _from_history(league):
    from . import season as SE
    out = {}
    if not league.schedule or league.stage in (SE.STARTUP_DRAFT, SE.PRESEASON):
        return out
    cals = {}
    for g in league.schedule + league.playoffs:
        if g["played"]:
            for tid in (g["home"], g["away"]):
                cals.setdefault(tid, set()).add(SE.game_calendar(league, g))
    label_cal = _label_weeks(league)
    missed = {}
    for r in league.injury_history:
        if r["season"] == league.season and r["weeks"] > 0 and r["team"]:
            c = label_cal.get(r["game"], 1)
            missed.setdefault((r["team"], r["pid"]), set()).update(
                x for x in cals.get(r["team"], ()) if c < x <= c + r["weeks"])
    for (tid, pid), games in missed.items():
        if games and league.practice.get(pid) != tid:
            out.setdefault(tid, {})[pid] = len(games)
    return out


def _label_weeks(league):
    """{the injury history's game label: calendar week} this season."""
    from . import season as SE
    out = {SE.game_label(league, g): SE.game_calendar(league, g) for g in SE.all_games(league)}
    out["Training camp"] = 1
    return out


# ---------------------------------------------------------------------------
# The Medical page
# ---------------------------------------------------------------------------
# A player listed Questionable or Doubtful, or in the concussion protocol, is shown without a
# timetable (as everywhere in the game: state.injury_text): some Questionable players are
# already known to the engine to be sitting out, and that's the coach's secret until game day.

def injury_season(league):
    """The season the page's totals are for: once the offseason has begun the league's
    year is already the next one."""
    from . import season as SE
    return league.season - 1 if SE.in_offseason(league) else league.season


def _listed(league, pid):
    """'Questionable', 'Doubtful' or 'Concussion protocol' if that's all anyone outside knows
    about his return, else None."""
    from . import season as SE
    if pid in league.reserve or _offseason(league):
        return None
    s = SE.injury_status(league, pid)
    if s == "Concussion protocol" and league.injuries[pid].get("kind") != "concussion":
        return None                          # a lingering one has a timetable
    return s if s in ("Questionable", "Doubtful", "Concussion protocol") else None

def _offseason(league):
    from . import season as SE
    return SE.in_offseason(league) or SE.season_over(league)


def hurt_players(league, tid):
    """Everyone on the team who is hurt or on a reserve list, the longest absences first:
    [{pid, injury, status, back, reserve, risk, risk_tip, missed}], all in words except missed."""
    from . import season as SE
    off = _offseason(league)
    pids = {pid for pid, inj in league.injuries.items() if inj["team"] == tid and _with_team(league, pid, tid)}
    pids |= {pid for pid, r in league.reserve.items() if r["team"] == tid}
    out = []
    for pid in pids:
        inj = league.injuries.get(pid)
        if _back_playing(league, pid) or (off and inj and inj["weeks"] <= 0):
            continue
        out.append({"pid": pid, "injury": inj["part"] if inj else _healed(league, pid),
                    "status": _status(league, pid),
                    "back": expected_return(league, pid), "reserve": reserve_text(league, pid),
                    "risk": risk_word(inj, _listed(league, pid)), "risk_tip": risk_tip(inj, _listed(league, pid)),
                    "missed": games_missed(league).get(tid, {}).get(pid, 0),
                    "_weeks": _games_out(league, pid)})
    out.sort(key=lambda r: (-r["_weeks"], -r["missed"], r["pid"]))
    return out


def _healed(league, pid):
    """On a reserve list but healthy: what put him there."""
    last = next((r for r in reversed(league.injury_history) if r["pid"] == pid and r["weeks"] > 0), None)
    return f"{I.name(last['kind'])} (healed)" if last else "Healthy again"


def _with_team(league, pid, tid):
    from . import transactions as TR
    return TR.team_of(league, pid)[0] == tid


def _back_playing(league, pid):
    """Listed Questionable in his first game back from the same injury: he belongs with the
    players who are back, not the injured."""
    inj, rec = league.injuries.get(pid), league.recovering.get(pid)
    return bool(rec and pid not in league.reserve
                and (inj is None or (inj["weeks"] <= 0 and inj.get("kind") == rec["kind"])))


LIST_NAMES = {"IR": "Injured reserve", "PUP": "Physically unable to perform", "PSIR": "Practice squad injured list"}


def _status(league, pid):
    from . import season as SE
    r = league.reserve.get(pid)
    if r:
        return LIST_NAMES.get(r["list"], r["list"])
    if _offseason(league):
        return "Recovering"
    return SE.injury_status(league, pid) or "Out"


def _season_done(inj):
    return bool(inj and inj.get("initial", 0) >= I.SEASON_ENDING_WEEKS and not inj.get("carryover"))


def _back_cal(league, pid):
    """The first week (season.calendar) he's healthy enough to play."""
    from . import season as SE
    now = SE.calendar(league)
    inj = league.injuries.get(pid)
    if not inj or inj["weeks"] <= 0:
        return now
    return (inj["week"] + 1 if inj["week"] >= now else now) + inj["weeks"]


def _team_games_from(league, tid):
    """The team's games still to play, in order: [(calendar week, game)] (regular season only)."""
    from . import season as SE
    return [(SE.game_calendar(league, g), g) for g in SE.team_schedule(league, tid) if not g["played"]]


def _return_cal(league, pid):
    """The first week he could play, a reserve list's 4 games included."""
    from . import transactions as TR
    cal = _back_cal(league, pid)
    r = league.reserve.get(pid)
    if r and r["list"] in ("IR", "PUP"):
        need = (TR.IR_MIN_GAMES if r["list"] == "IR" else TR.PUP_MIN_GAMES) - r["games"]
        if need > 0:
            games = _team_games_from(league, r["team"])
            last = games[need - 1][0] if len(games) >= need else 99
            cal = max(cal, last + 1)
    return cal


def _games_out(league, pid):
    """For sorting: weeks until he could play (99 = not this season)."""
    from . import season as SE
    r = league.reserve.get(pid)
    if _season_done(league.injuries.get(pid)) or (r and r.get("season")):
        return 99
    listed = _listed(league, pid)
    if listed:
        return {"Questionable": 0.2, "Doubtful": 1.2, "Concussion protocol": 1.1}[listed]
    return _return_cal(league, pid) - SE.calendar(league)


def _done_this_season(league, pid):
    """Can't play again this season, playoffs included."""
    from . import season as SE
    return _games_out(league, pid) >= SE.games_left(league)


def expected_return(league, pid):
    """When he's expected to play again, in words."""
    from . import season as SE
    inj = league.injuries.get(pid)
    r = league.reserve.get(pid)
    if _offseason(league):
        if _season_done(inj):
            return f"Long rehab: {_ready_share(league, pid, inj)} are ready for week 1"
        return "Training camp"
    if _done_this_season(league, pid):
        return "Out for the season"
    listed = _listed(league, pid)
    if listed:
        return {"Questionable": "Game-time decision", "Doubtful": "Unlikely for the next game; week to week",
                "Concussion protocol": "When he's cleared (most miss 1 to 3 games)"}[listed]
    tid = r["team"] if r else inj["team"]
    cal = _return_cal(league, pid)
    if cal <= SE.calendar(league):
        return "Ready now"
    last = SE.PRESEASON_WEEKS + SE.n_weeks(league)
    if cal <= SE.PRESEASON_WEEKS:
        return "Before week 1"
    games = [g for c, g in _team_games_from(league, tid) if c >= cal]
    if games:
        g = games[0]
        opp = league.team(g["away"] if g["home"] == tid else g["home"])
        return f"Week {g['week']} ({'vs' if g['home'] == tid else 'at'} {opp.abbrev})"
    if cal <= last + 5:
        rnd = max(1, cal - last)
        rnd = 5 if rnd == 4 else rnd          # week 4 is the Pro Bowl's
        from . import playoffs as PO
        where = PO.championship_name(league) if rnd == 5 else PO.ROUND_NAMES[rnd]
        return f"{where}, if still playing"
    return "Out for the season"


def _ready_share(league, pid, inj):
    """Real share of players with a season-ending injury who are ready for the next week 1."""
    share = I.NOT_READY[0][1]
    share *= I.NOT_READY_ACHILLES if inj.get("kind") == "achilles" \
        else I.NOT_READY_BY_PART.get(I.PART.get(inj.get("kind")), 1.0)
    return "nearly all" if share < 0.1 else "about 3 in 4" if share < 0.3 else "about 2 in 3"


def reserve_text(league, pid):
    """Which reserve-list rules apply to him right now."""
    from . import transactions as TR
    r = league.reserve.get(pid)
    tid = r["team"] if r else (league.injuries.get(pid) or {}).get("team")
    left = TR.IR_RETURNS - league.ir_returns.get(tid, 0)
    if _offseason(league):
        return "Lists reopen at training camp"
    if r:
        if r["list"] == "PSIR":
            return "Practice squad list: returns when healthy"
        if r.get("season"):
            return "Can't return this season (went on the list in camp)"
        if _done_this_season(league, pid):
            return "Stays on the list: no return this season"
        need = (TR.IR_MIN_GAMES if r["list"] == "IR" else TR.PUP_MIN_GAMES) - r["games"]
        if need > 0:
            return f"Must miss {need} more game{'s' if need != 1 else ''}"
        if r["list"] == "IR" and left <= 0:
            return f"All {TR.IR_RETURNS} returns from injured reserve are used"
        if TR.can_return(league, league.injuries, pid):
            return "Can be activated now" + (" (uses an IR return)" if r["list"] == "IR" else "")
        return "Can be activated once he's healthy"
    weeks = TR.injured_weeks(league, league.injuries, pid)
    if weeks <= 0 or _listed(league, pid):
        return "None needed for now"
    if league.practice.get(pid) is not None:
        return "On the practice squad: no 53-man spot to free"
    inj = league.injuries[pid]
    if TR.in_camp(league):
        if _season_done(inj):
            return "Injured reserve now: out for the season"
        if weeks >= TR.IR_AT_WEEKS:
            return ("PUP" if inj.get("carryover") else "Injured reserve") + " at final cuts: misses at least 4 games"
        return "None needed: hold his spot"
    if _season_done(inj) or _done_this_season(league, pid):
        return "Injured reserve frees his spot: he's done for the season"
    if weeks >= TR.IR_AT_WEEKS:
        return (f"Injured reserve fits: he'd miss 4 games anyway ({left} of {TR.IR_RETURNS} returns left)"
                if left > 0 else "Injured reserve frees his spot, but no returns are left")
    return f"Not worth it: injured reserve costs {TR.IR_MIN_GAMES} games, he needs about {weeks}"


# Risk words: the real chances by body part (injuries.RECOVERY), before anything your staff
# adds or takes away (a true rating, so it isn't shown).
RISK_PLAYING = (0.035, 0.065)          # chance per game played through it: low / moderate / high
RISK_BACK = (0.055, 0.095)             # chance over his first 4 games back


def _risk(inj, listed=None):
    """(chance, playing through it?) that it comes back, or (None, None)."""
    if not inj or not inj.get("kind"):
        return None, None
    _hurt, aggravate, flare = I.recovery(inj["kind"])
    if listed == "Questionable":
        return aggravate, True
    return 1 - (1 - flare) ** I.COMEBACK_GAMES, False


def _word(chance, playing):
    lo, hi = RISK_PLAYING if playing else RISK_BACK
    return "Low" if chance < lo else "Moderate" if chance < hi else "High"


def risk_word(inj, listed=None):
    c, playing = _risk(inj, listed)
    return "-" if c is None else _word(c, playing)


def risk_tip(inj, listed=None):
    c, playing = _risk(inj, listed)
    if c is None:
        return ""
    part = I.PART.get(inj["kind"], "this kind of")
    one_in = f"about 1 in {round(1 / c)}" if c > 0.005 else "almost none"
    return (f"Playing through it: {one_in} NFL players with {_an(part)} injury make it worse and miss the next game."
            if playing else
            f"Once he's back: {one_in} NFL players with {_an(part)} injury hurt it again in their first "
            f"{I.COMEBACK_GAMES} games.")


def _an(part):
    if part == "concussion":
        return "a head"
    return part if part.startswith("this") else ("an " if part[0] in "aeiou" else "a ") + part


BACK_SHOWN_WEEKS = 6        # a backup who hasn't played since isn't "just back" forever


def _healed_week(league, pid, labels):
    r = next((r for r in reversed(league.injury_history)
              if r["pid"] == pid and r["season"] == league.season and r["weeks"] > 0), None)
    return labels.get(r["game"], 1) + r["weeks"] if r else 0


def back_players(league, tid):
    """Players back from an injury within their last few games (it can still flare up), newest
    first: [{pid, injury, games_back, games_left, missed, risk, risk_tip, status}]."""
    if _offseason(league):
        return []
    from . import season as SE
    out = []
    labels, now = _label_weeks(league), SE.calendar(league)
    for pid, rec in league.recovering.items():
        if rec["team"] != tid or not _with_team(league, pid, tid) or not _back_playing(league, pid):
            continue
        if _healed_week(league, pid, labels) < now - BACK_SHOWN_WEEKS:
            continue
        back = I.COMEBACK_GAMES - rec["games"]
        _h, _a, flare = I.recovery(rec["kind"])
        c = 1 - (1 - flare) ** rec["games"]
        out.append({"pid": pid, "injury": I.name(rec["kind"]), "games_back": back, "games_left": rec["games"],
                    "missed": games_missed(league).get(tid, {}).get(pid, 0),
                    "risk": _word(c, False),
                    "risk_tip": f"About {max(1, round(100 * c))}% of NFL players hurt this again in the games he "
                                f"has left to watch ({rec['games']}).",
                    "status": SE.injury_status(league, pid) or "Healthy"})
    out.sort(key=lambda r: (r["games_back"], r["pid"]))
    return out


TOTALS = (("costly", "Injuries that cost games", "New injuries in games that kept a player out at least one more "
                                                 "game (regular season and playoffs)."),
          ("muscle", "Of those, pulled and torn muscles", "Hamstrings, groins, quads, calves and the like: the "
                                                          "strength coach's department."),
          ("setbacks", "Setbacks", "Injuries made worse by playing, or hurt again in the first games back: the "
                                   "head trainer's department."),
          ("missed", "Games missed by injured players", "Every game each player on your 53 or a reserve list "
                                                        "couldn't play."),
          ("camp", "Hurt in camp and preseason", "Injuries before week 1 that cost at least a week."))


def season_totals(league, tid):
    """This season's injuries against the league: [{key, label, tip, team, league, rank, ties,
    teams}] (rank 1 = fewest)."""
    n = {key: {t.id: 0 for t in league.teams} for key, _l, _t in TOTALS}
    year = injury_season(league)
    for r in league.injury_history:
        if r["season"] != year or r["weeks"] <= 0 or r["team"] not in n["costly"]:
            continue
        if r["game"].startswith(("Training camp", "Preseason", "Hall of Fame")):
            n["camp"][r["team"]] += 1
        elif r["how"] in ("aggravated", "re-injured"):
            n["setbacks"][r["team"]] += 1
        else:
            n["costly"][r["team"]] += 1
            if r["kind"] in I.MUSCLE:
                n["muscle"][r["team"]] += 1
    for t, lst in games_missed(league).items():
        if t in n["missed"]:
            n["missed"][t] = sum(lst.values())
    out = []
    for key, label, tip in TOTALS:
        v = n[key]
        out.append({"key": key, "label": label, "tip": tip, "team": v[tid], "league": sum(v.values()) / len(v),
                    "rank": 1 + sum(1 for x in v.values() if x < v[tid]),
                    "ties": sum(1 for x in v.values() if x == v[tid]) - 1, "teams": len(v)})
    return out


# What each is known for, by reputation against the league's others in the job.
KNOWN = {
    "AT": ("rehab", (
        (1.2, "One of the best in the league at getting players back, and keeping them back"),
        (0.5, "Known for quick, clean recoveries"),
        (-0.5, "Solid and by the book; nobody complains about his training room"),
        (-1.2, "Players tend to take a little longer to come back under him"),
        (-99, "A reputation for slow recoveries and injuries that come back"))),
    "SC": ("cond", (
        (1.2, "His teams are famous for staying loose: few pulled muscles"),
        (0.5, "Known for well-conditioned teams with fewer pulls and strains"),
        (-0.5, "A standard program; nothing that stands out either way"),
        (-1.2, "Some question his program: his teams pull more muscles than most"),
        (-99, "A reputation for soft-tissue trouble: hamstrings and groins every year"))),
}


def staff_people(league, tid):
    """The head trainer and strength coach by reputation (never their true ratings):
    [{job, title, name, coach, rating_name, reputation, known}]."""
    from . import staff as S
    out = []
    for job in ("AT", "SC"):
        key, words = KNOWN[job]
        c = S.staff_of(league, tid)[job] if getattr(league, "staff", None) else None
        row = {"job": job, "title": S.JOB_NAMES[job], "name": c["name"] if c else "(open)", "coach": c,
               "rating_name": S.RATING_NAMES[key], "reputation": S.reputation(c, key) if c else None,
               "known": "Nobody has the job: injuries run a bit worse until you hire someone."}
        if c:
            reps = [S.reputation(x, key) for t in league.teams for x in (S.staff_of(league, t.id)[job],) if x]
            m = sum(reps) / len(reps)
            sd = math.sqrt(sum((r - m) ** 2 for r in reps) / max(1, len(reps) - 1)) or 10.0
            z = (row["reputation"] - m) / sd
            row["known"] = next(w for cut, w in words if z >= cut)
        out.append(row)
    return out
