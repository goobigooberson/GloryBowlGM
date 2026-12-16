# postgame.py
# What a finished game comes down to, read from its box score and its play-by-play:
# the stars, the plays that decided it, how it went, who got hurt, what it did to the
# standings. Screens draw it (screens/postgame.py); nothing here changes the league or
# rolls dice, so a game plays out the same whether anyone looks at this or not.
#
# The play-by-play is kept for your own team's games (simmed or watched), and for any
# other game you watched, inside the game's box score as squeezed text ("log"): about
# 7 KB a game. It goes wherever the box score goes (the save, then the save's history
# file). Every other game keeps only its box score, and its deciding plays are read
# from the scoring summary instead.
#
# Chance to win (win_prob): fitted to real NFL play-by-play, 2023-25 (nflverse, 123,505
# snaps). Off nflverse's own number by 4.6 points of percentage on average, and it calls
# the real winners almost as well (log loss .483 to .480). It counts the score, the clock
# and the ball, never how good the teams are.

import base64
import json
import math
import zlib
from types import SimpleNamespace

from .sim import text as T

# ---------------------------------------------------------------------------
# Keeping the play-by-play
# ---------------------------------------------------------------------------

FIELDS = ("kind", "text", "qtr", "clock", "poss", "down", "togo", "yl", "home", "away", "scoring", "big", "drive",
          "detail", "call")


def keeps_log(league, g, game):
    """Your own team's games, and games you watched (the screen sets game.watched)."""
    return bool(getattr(game, "log", None)) and (
        getattr(game, "watched", False)
        or (league.user_team_id is not None and league.user_team_id in (g["home"], g["away"])))


def pack_log(game):
    """The game's play-by-play as one short piece of text."""
    calls = getattr(game, "your_calls", None) or {}        # {line number: the play you called}
    rows = [[ev.kind, ev.text, ev.qtr, int(round(ev.clock)), ev.poss, ev.down, int(round(ev.togo)), int(round(ev.yl)),
             ev.score[0], ev.score[1], int(ev.scoring), int(ev.big), ev.drive, ev.detail, calls.get(i, "")]
            for i, ev in enumerate(game.log)]
    raw = json.dumps(rows, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return base64.b85encode(zlib.compress(raw, 9)).decode("ascii")


def unpack_log(packed):
    """The kept play-by-play, one object a line with the live game's names (sim.game.Event)
    plus .call (the play you called, "" if your staff did). Empty if none was kept."""
    if not packed:
        return []
    out = []
    for row in json.loads(zlib.decompress(base64.b85decode(packed))):
        ev = SimpleNamespace(**dict(zip(FIELDS, row)))
        ev.score = (ev.home, ev.away)
        ev.scoring, ev.big = bool(ev.scoring), bool(ev.big)
        out.append(ev)
    return out


# ---------------------------------------------------------------------------
# Chance to win
# ---------------------------------------------------------------------------

# Expected points of a 1st down by yards to the goal line (0, 5, 10 ... 95), and how much
# less a later down is worth by yards to go (up to 2, 5, 8, 12, more). NFL 2023-25.
EP_FIRST = (6.24, 5.52, 5.09, 4.86, 4.57, 4.22, 3.84, 3.56, 3.20, 2.91,
            2.63, 2.27, 1.98, 1.64, 1.40, 1.05, 0.68, 0.33, 0.01, -0.29)
EP_DOWN = {2: (0.09, -0.20, -0.47, -0.58, -0.93), 3: (-0.50, -0.98, -1.24, -1.40, -1.77),
           4: (-2.10, -2.55, -2.63, -2.71, -2.76)}
EP_KICKOFF = 1.09          # for the team about to receive
EP_TRY = 0.94              # the try after a touchdown
WP_SD, WP_POWER, WP_FLOOR, WP_BALL = 14.5, 0.45, 2.0, 0.8      # the fit


def expected_points(down, togo, yl):
    ep = EP_FIRST[min(19, max(0, int(yl // 5)))]
    if down in EP_DOWN:
        ep += EP_DOWN[down][0 if togo <= 2 else 1 if togo <= 5 else 2 if togo <= 8 else 3 if togo <= 12 else 4]
    return ep


def _seconds_left(qtr, clock):
    return clock if qtr >= 5 else (4 - qtr) * 900 + clock


def win_prob(lead, ball, qtr, clock):
    """Chance to win for a team ahead by `lead`, where `ball` is what possession is worth to it."""
    sd = math.sqrt((WP_SD * (max(0.0, _seconds_left(qtr, clock)) / 3600) ** WP_POWER) ** 2 + WP_FLOOR ** 2)
    return 0.5 * (1 + math.erf((lead + WP_BALL * ball) / sd / math.sqrt(2)))


def _home_wp(ev, score):
    """The home team's chance just before this line of the play-by-play."""
    if ev.kind == "kickoff":
        ball = -EP_KICKOFF
    elif ev.kind in ("xp", "two_point"):
        ball = EP_TRY - EP_KICKOFF
    else:
        ball = expected_points(ev.down, ev.togo, ev.yl)
    lead = score[0] - score[1]
    return win_prob(lead, ball if ev.poss == 0 else -ball, ev.qtr, ev.clock)


# ---------------------------------------------------------------------------
# The plays that decided it
# ---------------------------------------------------------------------------

KEY_PLAYS = 5              # how many are shown
KEY_MIN_SWING = 0.05       # a play has to move the chance to win this much
PLAYS = ("play", "kickoff", "punt", "fg", "xp", "two_point", "penalty")


def _play_label(ev, good):
    """What kind of play it was, in a word or two. good: it helped the team with the ball."""
    t = ev.text
    if ev.kind == "xp":
        return "Extra point" if ev.scoring else "Missed extra point"
    if ev.kind == "two_point":
        return "Two-point try good" if ev.scoring else "Two-point try failed"
    if "SAFETY" in t:
        return "Safety"
    if "INTERCEPTED" in t:
        return "Interception returned for a touchdown" if ev.scoring else "Interception"
    if "RECOVERED by" in t and ("FUMBLES" in t or "MUFFS" in t):
        return "Fumble returned for a touchdown" if ev.scoring else "Fumble lost"
    if "BLOCKED" in t:
        return "Blocked kick"
    if ev.kind == "fg":
        return "Field goal" if ev.scoring else "Missed field goal"
    if "onside" in t:
        return "Onside kick recovered" if t.endswith("!") else "Onside kick"
    if ev.scoring:
        return {"kickoff": "Kickoff return touchdown", "punt": "Punt return touchdown"}.get(ev.kind, "Touchdown")
    if "Turnover on downs" in t:
        return "Fourth-down stop"
    if ev.kind == "penalty" or (ev.kind == "play" and "PENALTY" in t and "declined" not in t):
        return "Penalty"
    if ev.kind in ("kickoff", "punt"):
        return ev.kind.capitalize() if good else "Long return"
    if " sacked " in t:
        return "Sack"
    if ev.down == 4:
        return "Fourth-down conversion"
    if ev.down == 3:
        return "Big third-down play" if good else "Third-down stop"
    return "Big play" if good else "Defensive stop"


def key_plays_from_log(log, final, n=KEY_PLAYS):
    """The n plays that moved the chance to win most, in the order they happened.
    final: (home, away) score."""
    plays = [(i, ev) for i, ev in enumerate(log) if ev.kind in PLAYS]
    while plays and " kneels to " in plays[-1][1].text:
        plays.pop()             # the winner running out the clock: the play before it settled the game
    end = 1.0 if final[0] > final[1] else 0.0 if final[0] < final[1] else 0.5
    wp, score = [], (0, 0)
    for _i, ev in plays:
        wp.append(_home_wp(ev, score))
        score = ev.score
    out = []
    for k, (i, ev) in enumerate(plays):
        last = k + 1 == len(plays)
        before, after = wp[k], end if last else wp[k + 1]
        label = _play_label(ev, (after > before) == (ev.poss == 0))
        if last and label in ("Big play", "Defensive stop", "Big third-down play", "Third-down stop"):
            label = "The play that settled it"
        out.append({"line": i, "before": before, "after": after, "qtr": ev.qtr, "clock": ev.clock,
                    "label": label, "text": ev.text, "score": (ev.home, ev.away), "poss": ev.poss,
                    "down": ev.down, "togo": ev.togo, "yl": ev.yl, "scoring": ev.scoring, "call": ev.call})
    return _biggest(out, n)


def key_plays_from_scoring(box, g, final, n=KEY_PLAYS):
    """For games without a kept play-by-play: the scores that moved the chance to win most."""
    out, home, away = [], 0, 0
    rows = box.get("scoring") or []
    for k, sc in enumerate(rows):
        a2, h2 = sc["score"]                    # the scoring list keeps (away, home)
        t = (sc["qtr"], sc["clock"])
        before = win_prob(home - away, 0, *t)
        after = win_prob(h2 - a2, 0, *t)
        if k == len(rows) - 1 and (sc["qtr"] >= 5 or sc["clock"] <= 5 and sc["qtr"] == 4):
            after = 1.0 if final[0] > final[1] else 0.0 if final[0] < final[1] else 0.5
        out.append({"line": None, "before": before, "after": after, "qtr": sc["qtr"], "clock": sc["clock"],
                    "label": _score_label(sc["text"]), "text": sc["text"], "score": (h2, a2),
                    "poss": 0 if sc["team"] == g["home"] else 1, "down": 0, "togo": 0, "yl": 0, "scoring": True,
                    "call": ""})
        home, away = h2, a2
    return _biggest(out, n)


def _score_label(text):
    low = text.lower()
    return "Field goal" if "field goal" in low and "return" not in low else "Safety" if "safety" in low else "Touchdown"


def _biggest(plays, n):
    big = sorted((p for p in plays if abs(p["after"] - p["before"]) >= KEY_MIN_SWING),
                 key=lambda p: -abs(p["after"] - p["before"]))[:n]
    return sorted(big, key=lambda p: plays.index(p))


def key_plays(g, box):
    final = (g["home_score"], g["away_score"])
    log = unpack_log(box.get("log"))
    if log:
        return key_plays_from_log(log, final)
    return key_plays_from_scoring(box, g, final)


# ---------------------------------------------------------------------------
# How it went, in a sentence or two
# ---------------------------------------------------------------------------

def flow(g, box):
    """{"lead_changes", "deficit" (the most the winner trailed by), "trailed" (he ever did),
    "ahead_for_good": the score that put the winner ahead for good, "biggest": (team id, points)}."""
    hs, as_ = g["home_score"], g["away_score"]
    win_home = hs > as_
    tie = hs == as_
    deficit = changes = 0
    leader = None
    ahead = None
    biggest = (None, 0)
    for sc in box.get("scoring") or []:
        a, h = sc["score"]
        lead = h - a
        now = "h" if lead > 0 else "a" if lead < 0 else None
        if now and leader and now != leader:
            changes += 1
        if now:
            leader = now
        if abs(lead) > biggest[1]:
            biggest = (g["home"] if lead > 0 else g["away"], abs(lead))
        mine = lead if win_home else -lead
        deficit = max(deficit, -mine)
        if mine <= 0:
            ahead = None
        elif ahead is None:
            ahead = sc
    return {"tie": tie, "winner": None if tie else g["home"] if win_home else g["away"], "lead_changes": changes,
            "deficit": 0 if tie else deficit, "ahead_for_good": None if tie else ahead, "biggest": biggest}


def flow_text(g, box, name):
    """The flow in plain words. name(team id) gives what to call a team ("the Ironmen")."""
    f = flow(g, box)
    out = []
    if f["tie"]:
        tid, pts = f["biggest"]
        out.append(f"Nobody could finish it: a tie. The biggest lead was {name(tid)} by {pts}." if tid is not None
                   else "Nobody scored.")
    else:
        w = name(f["winner"])
        when = f["ahead_for_good"]
        first = f"{w} never trailed" if f["deficit"] == 0 else f"{w} trailed by as many as {f['deficit']}"
        if when is not None and (f["deficit"] or when["qtr"] > 2):
            first += f" and went ahead for good {clock_words(when['qtr'], when['clock'])}"
        out.append(first + ".")
    if f["lead_changes"] >= 2:
        out.append(f"The lead changed hands {f['lead_changes']} times.")
    return " ".join(s[0].upper() + s[1:] for s in out)


def clock_words(qtr, clock):
    if qtr >= 5:
        return "in overtime"
    q = ("1st", "2nd", "3rd", "4th")[qtr - 1]
    if clock <= 1:
        return f"on the last play of the {'half' if qtr == 2 else 'game' if qtr == 4 else q + ' quarter'}"
    return f"with {T.clock_text(clock)} left in the {q} quarter"


# ---------------------------------------------------------------------------
# Stars of the game
# ---------------------------------------------------------------------------

STARS = 3
WINNER_BONUS = 1.25        # most of a game's stars come from the team that won
DEFENSE_WEIGHT = 0.95      # one point of a defender's game (awards.def_value) against ten yards of offense
KICK_WEIGHT = 0.6          # the same for kickers, punters and return men (awards.st_game_value)
DECIDING_SCORE = 3.0       # scored the points that put his team ahead for good, 4th quarter or later


def star_score(line, position, won, decided=False):
    """How much one player's game stood out, by the same yardsticks Players of the Week are
    picked with (awards.py), so the two don't argue with each other."""
    from . import awards as A
    s = A.off_value(line) * A.GAME_OFF_WEIGHT.get(A.group_of(position), 1.0) / 10
    s += DEFENSE_WEIGHT * A.def_value(line)
    s += KICK_WEIGHT * A.st_game_value(line)
    s += DECIDING_SCORE if decided else 0
    return s * (WINNER_BONUS if won and s > 0 else 1.0)


def stars(league, g, box, n=STARS):
    """The n best games: [{"pid", "team", "line"}], best first."""
    f = flow(g, box)
    late = f["ahead_for_good"] if f["ahead_for_good"] and f["ahead_for_good"]["qtr"] >= 4 else None
    by_id = {p.id: p for p in league.players}
    out = []
    for pid_s, line in box["players"].items():
        p = by_id.get(int(pid_s))
        if p is None:
            continue
        decided = bool(late) and late["team"] == line["team"] and late["text"].startswith(T.short_name(p) + " ")
        s = star_score(line, p.position, line["team"] == f["winner"], decided)
        if s > 0:
            out.append((s, -p.id, {"pid": p.id, "team": line["team"], "line": line}))
    out.sort(key=lambda x: x[:2], reverse=True)
    return [x[2] for x in out[:n]]


def star_line(line):
    """His numbers: '24/33, 312 yds, 3 TD, 1 INT'."""
    from .news import stat_line
    txt = stat_line(line)
    extra = []
    for key, word in (("tfl", "TFL"), ("pd", "PD")):
        if line.get(key) and (line.get("sacks") or line.get("def_int") or (line.get("tkl") or 0) >= 4):
            extra.append(f"{line[key]:g} {word}")
    return ", ".join([txt] + extra if txt else extra)


# ---------------------------------------------------------------------------
# Injuries
# ---------------------------------------------------------------------------

def injuries(league, g):
    """The game's injuries from the league's injury history, longest first:
    [{"pid", "team", "what", "weeks", "how"}] (weeks 0: he played through it)."""
    from . import injuries as I
    from . import season as S
    label = S.game_label(league, g)
    rows = [r for r in league.injury_history
            if r["season"] == league.season and r["game"] == label and r["team"] in (g["home"], g["away"])]
    return [{"pid": r["pid"], "team": r["team"], "what": I.name(r["kind"]), "weeks": r["weeks"], "how": r["how"]}
            for r in sorted(rows, key=lambda r: -r["weeks"])]


def weeks_text(r):
    from . import injuries as I
    if r["weeks"] <= 0:
        return "played on"
    if r["weeks"] >= I.SEASON_ENDING_WEEKS:
        return "out for the season"
    return f"out about {r['weeks']} week{'' if r['weeks'] == 1 else 's'}"


# ---------------------------------------------------------------------------
# What it did to the standings
# ---------------------------------------------------------------------------

SEED_TALK_FROM = 8         # from this week on, say where a team would be seeded


def standings(league, g):
    """A regular-season game's effect on its two teams' places: {"week", "done" (the whole
    week has been played), "teams": {team id: {"before", "after" (records), "place_before",
    "place_after", "seed_before", "seed_after"}}, "tables": {(conference, division): [(team id,
    record)]}}. None for preseason and playoff games."""
    from . import playoffs as po
    from . import season as S
    if S.is_preseason_game(g) or S.is_playoff_game(g):
        return None
    week = g["week"]

    def upto(keep):
        return SimpleNamespace(teams=league.teams, settings=league.settings, season=league.season,
                               schedule=[x for x in league.schedule if x["played"] and keep(x)])
    then, now = upto(lambda x: x["week"] < week), upto(lambda x: x["week"] <= week)
    rec0, rec1 = S.records(then), S.records(now)
    ord0, ord1 = po.division_order(then), po.division_order(now)
    seeds0 = po.seeds(then) if week >= SEED_TALK_FROM else {}
    seeds1 = po.seeds(now) if week >= SEED_TALK_FROM else {}
    out = {"week": week, "done": all(x["played"] for x in league.schedule if x["week"] == week), "teams": {},
           "tables": {}}

    def seed(seeds, conf, tid):
        ids = seeds.get(conf) or []
        return ids.index(tid) + 1 if tid in ids else None
    for tid in (g["away"], g["home"]):
        t = league.team(tid)
        place0, place1 = ord0[t.conference][t.division], ord1[t.conference][t.division]
        out["teams"][tid] = {"before": rec0[tid], "after": rec1[tid], "place_before": place0.index(tid) + 1,
                             "place_after": place1.index(tid) + 1, "seed_before": seed(seeds0, t.conference, tid),
                             "seed_after": seed(seeds1, t.conference, tid)}
        out["tables"][(t.conference, t.division)] = [(x, rec1[x]) for x in place1]
    return out


def next_game(league, g, tid):
    """The team's next game after this one that's on the schedule, or None."""
    from . import season as S
    cal = S.game_calendar(league, g)
    later = [x for x in S.all_games(league) if tid in (x["home"], x["away"]) and S.game_calendar(league, x) > cal]
    return min(later, key=lambda x: S.game_calendar(league, x), default=None)


def same_week(league, g):
    """The other games of the same week."""
    from . import season as S
    group = (league.preseason if S.is_preseason_game(g) else league.playoffs if S.is_playoff_game(g)
             else league.schedule)
    return [x for x in group if x["week"] == g["week"] and x["id"] != g["id"]]


# ---------------------------------------------------------------------------
# Games of past seasons
# ---------------------------------------------------------------------------

class PastSeason:
    """A finished season's games, out of the save's history file (database.read_history rows),
    with what the functions above and the screens read from a League."""

    def __init__(self, league, season, rows):
        self.season = season
        self.teams, self.team, self.settings = league.teams, league.team, league.settings
        self.players, self.injury_history = league.players, league.injury_history
        self.user_team_id = league.user_team_id
        self.finances = getattr(league, "finances", None)
        self.playoff_seeds = None
        games = {"preseason": [], "regular": [], "playoffs": []}
        self.boxes = {}
        for r in rows:
            if r["season"] == season:
                games[r["phase"]].append(r["game"])
                if r["box"]:
                    self.boxes[r["game"]["id"]] = r["box"]
        self.preseason, self.schedule, self.playoffs = games["preseason"], games["regular"], games["playoffs"]
