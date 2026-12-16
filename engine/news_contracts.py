# news_contracts.py
# News and Bitter bits about contracts (Dec 16): free agent signings with years, money
# and guarantees, re-signings, extensions, franchise tags, fifth-year options, for all 32
# teams. news.py calls contract_news() for each season while it builds the news.
#
# Everything comes from what the league already records:
#   - league.contract_log: every contract signed (who, where, years, money, which wave)
#   - league.fa["choices"]: how each market-level free agent chose (free_agency._note_choice:
#     how many offers he weighed, the team he liked next, why), so "he took less money to
#     play for a winner" is only written when that is what happened
#   - league.fa["options"]: fifth-year options picked up and declined
#   - last season's stats, awards and team records
# Nothing is saved here and nothing is invented: no made-up quotes about decisions.
#
# How much: every market-level deal (1% of the cap a year or more) gets a short story on its
# team's and player's pages; the bigger ones reach the league view; each wave gets one
# "tracker" list; the biggest few of each wave (POSTS_PER_WAVE) get talked about on Bitter.
# Bitter's weekly size doesn't change (bitter.FOR_YOU_PER_WEEK picks the most important).
#
# why_lines() also puts the engine's reasons into plain words for the results window
# (screens/fa_results.py). The words live in news_contract_words.py.

from .cap_market import MARKET_LINE
from .contracts import fmt_money

# ---- Knobs (PROVISIONAL, for Blake's review) ---------------------------------
POSTS_PER_WAVE = {0: 16, 1: 14, 2: 6, 3: 4, 4: 3, 5: 4, 6: 5, 7: 3}   # deals talked about on Bitter
                            # (0: re-signings, extensions and tags before the market opens; your
                            # own team's market-level deals always are, on top of these)
TRACKER_ROWS = 15           # deals listed in a wave's tracker story
BIG_SHARE = 0.10            # a deal worth this share of the cap a year is a blockbuster (TV hosts weigh in)
LESS_MONEY = 0.03           # "he turned down more money" if another offer paid at least this much more

# Where each step of the offseason sits on the news calendar (news.py: negative = the
# offseason, -2 = the draft), and what its stories are dated.
WAVE_CAL = {0: -4, 1: -3.8, 2: -3.6, 3: -3.4, 4: -3.2, 5: -1.8, 6: -1.6, 7: -1.2}
WAVE_WHEN = {1: "Free agency opens", 2: "Free agency, first week", 3: "Free agency, second week",
             4: "Free agency, before the draft", 5: "After the draft", 6: "Summer", 7: "Before training camp"}
WAVE_STEP = {1: "day one", 2: "the first week", 3: "the second week", 4: "the last days before the draft",
             5: "after the draft", 6: "the summer market", 7: "the last days before camp"}
_CAL_WHEN = {c: WAVE_WHEN[w] for w, c in WAVE_CAL.items() if w}
_CAL_WHEN[-4] = "Start of league year"


def when_words(cal):
    """The date line for an offseason calendar spot, or None (news.py has its own)."""
    return _CAL_WHEN.get(cal)


def offseason_cal(label):
    """Calendar spot of an offseason label from the transaction log, or None if it isn't one."""
    from .free_agency import WAVES
    label = label or ""
    if label in ("Start of league year", "Start of the league year", "Free agency"):
        return WAVE_CAL[0]                      # ("Free agency": your re-signings, before the market opens)
    if label.startswith("Free agency, wave "):
        digits = label[len("Free agency, wave "):].split(":")[0].strip()
        return WAVE_CAL.get(int(digits)) if digits.isdigit() else None
    if label == "The draft is next":
        return WAVE_CAL[4]
    if label == "Free agency is over":
        return WAVE_CAL[7]
    wave = next((w for w, name in WAVES.items() if name == label), None)
    return WAVE_CAL[wave] if wave and label != "Training camp" else None


def has_signings(league, season):
    """True if the contract log covers that season's free agency (news._moves then leaves the
    signings to the trackers here)."""
    return any(d["season"] == season and d["phase"].startswith("FA wave ")
               for d in reversed(getattr(league, "contract_log", None) or ()))


def money(k):
    """'$30M', '$4.5M' (fmt_money without a pointless '.0')."""
    return fmt_money(k).replace(".0M", "M")


# ---------------------------------------------------------------------------
# The results window's facts (screens/fa_results.py)
# ---------------------------------------------------------------------------

def wave_deals(league, wave, season=None):
    """One wave's signings from the contract log, biggest yearly money first: the log's
    entries, each with "former" (the team he left this year, or None) added."""
    season = league.season if season is None else season
    fa = getattr(league, "fa", None) or {}
    former = fa.get("former", {}) if fa.get("season") == season else {}
    rows = [dict(d, former=former.get(d["pid"])) for d in getattr(league, "contract_log", None) or ()
            if d["season"] == season and d["phase"] == f"FA wave {wave}"]
    rows.sort(key=lambda d: (-d["apy"], -d["value"], d["pid"]))
    return rows


def waves_played(league):
    """The waves of this league year's free agency with something to show: signings, or an offer of yours."""
    waves = {int(d["phase"][8:]) for d in getattr(league, "contract_log", None) or ()
             if d["season"] == league.season and d["phase"].startswith("FA wave ")}
    fa = getattr(league, "fa", None) or {}
    if fa.get("season") == league.season:
        waves |= {r["wave"] for r in fa.get("your_offers", ())}
    return sorted(waves)


def your_offers(league, wave):
    """Your offers of that wave and what became of them (league.fa["your_offers"]), biggest first."""
    fa = getattr(league, "fa", None) or {}
    return sorted((r for r in fa.get("your_offers", ()) if r["wave"] == wave), key=lambda r: (-r["apy"], r["pid"]))


WHY_LABELS = {              # his reasons (free_agency._why), as the results window's short labels
    "money": "More money", "guarantee": "More guaranteed money", "years": "Contract length",
    "winning": "A winner", "losing": "A team to build up", "home": "Loyalty", "fresh": "A fresh start",
    "role": "Playing time", "feel": "A close call",
}


def why_keys(league, row):
    """The engine's reasons for a lost offer, told apart where one word would mislead:
    'winning' can also mean he isn't drawn to a contender, and 'home' that he'd
    rather not go back to you."""
    p = league.player(row["pid"])
    former = (league.fa or {}).get("former", {}).get(row["pid"])
    out = []
    for k in row.get("why", ()):
        if k == "winning" and p.wants_winner < 50:
            k = "losing"
        elif k == "home" and former != row["to"]:
            k = "fresh"
        out.append(k)
    return out


def why_lines(league, row):
    """What became of one of your offers (an entry of league.fa["your_offers"]) in plain
    words: (short label, full sentence)."""
    from .news import plural
    L = league.player(row["pid"]).last_name
    to = league.team(row["to"]) if row.get("to") else None
    if row["result"] == "signed":
        return "Signed with you", f"{L} took your offer."
    went = f" He signed with the {to.nickname} instead." if to else " He's still a free agent."
    if row["result"] == "cap":
        return "No cap room left", (f"{L} picked you, but your offer no longer fit under your cap when he went "
                                    f"to sign.{went}")
    if row["result"] == "short":
        return "Offer too low", f"Your offer was less than {L} would take by the time he decided.{went}"
    if to is None:
        return "Not signed", f"{L} didn't sign with anyone this wave. He's still a free agent."
    keys = why_keys(league, row)
    parts = []
    for k in keys:
        if k == "money":
            theirs, yours = money(row["deal"]["apy"]), money(row["apy"])
            parts.append(f"the {to.nickname} paid more ({theirs} a year to your {yours})" if theirs != yours
                         else f"the {to.nickname} paid a little more")
        elif k == "guarantee":
            parts.append(f"your offer had less guaranteed than he wanted ({money(row['guaranteed'])})"
                         if row["guaranteed"] else "your offer had nothing guaranteed")
        elif k == "years":
            parts.append(f"{plural(row['years'], 'year')} wasn't the length he wanted")
        elif k == "winning":
            # (What he goes by is each team's record last season: free_agency.team_quality.)
            rec = next((h for h in league.team_history if h["team"] == to.id and h["season"] == league.season - 1), None)
            parts.append(f"he wants to win, and the {to.nickname} " + (
                f"had the better record last season ({_wl(rec)})" if rec else "look closer to it"))
        elif k == "losing":
            parts.append("he'd rather help build a team up than join one that's already winning")
        elif k == "home":
            parts.append(f"he's loyal to the {to.nickname}, his old team")
        elif k == "fresh":
            parts.append("he wanted a fresh start somewhere else")
        elif k == "role":
            parts.append(f"the {to.nickname} had a starting job for him")
    if not parts:
        return WHY_LABELS["feel"], f"It was close. {L} just felt better about the {to.nickname}."
    label = WHY_LABELS[next(k for k in keys if k != "feel")]
    text = ". Also, ".join(parts)
    return label, text[:1].upper() + text[1:] + (". It was close." if "feel" in keys else ".")


# ---------------------------------------------------------------------------
# The facts of one deal
# ---------------------------------------------------------------------------

def _kind(d):
    """'tag', 'ext', 'long' (a tagged player's long-term deal), 'keep' (re-signed before the
    market opened), 'fa' (a free agent's deal) or None (not news here)."""
    ph = d["phase"]
    if d["kind"] == "tag":
        return "tag"
    if ph == "extension":
        return "ext"
    if ph == "long-term after tag":
        return "long"
    if ph in ("re-sign", "your offer") and d["kind"] != "tender":
        return "keep"
    if ph.startswith("FA wave "):
        return "fa"
    return None


def _wave(d):
    if d["phase"].startswith("FA wave "):
        return int(d["phase"][8:])
    return 7 if d["phase"] == "long-term after tag" else 0


def _cal(ctx, d):
    if d.get("when"):                           # your own extensions can come any week
        c = ctx.label_cal(d["when"])
        return c + 0.35 if c >= 0 else offseason_cal(d["when"]) or WAVE_CAL[0]
    return WAVE_CAL[_wave(d)]


_OFFENSE_AND_KICKERS = ("QB", "RB", "FB", "WR", "TE", "T", "G", "C", "K", "P", "LS")


def _last_season(ctx, season):
    """({pid: last season's line in words, if he did much}, {pid: an honor he won last season})."""
    from . import awards as A
    from .news import _season_line
    totals = {}
    for r in ctx.league.career:
        if r["season"] == season - 1 and r["phase"] == "regular":
            t = totals.setdefault(r["pid"], {})
            for k, v in r["stats"].items():
                if not k.endswith("_long"):
                    t[k] = t.get(k, 0) + v
    lines = {}
    for pid, t in totals.items():
        p = ctx.player(pid)
        if p is None:
            continue
        pos, g = p.position, lambda k: t.get(k, 0)
        worth = ((pos == "QB" and g("pass_yds") >= 1500) or (pos in ("RB", "FB") and g("rush_yds") >= 400)
                 or (pos in ("WR", "TE") and g("rec_yds") >= 350)
                 or (pos not in _OFFENSE_AND_KICKERS
                     and (g("sacks") >= 3 or g("def_int") >= 2 or g("tkl") + g("ast") >= 60)))
        if worth:
            lines[pid] = _season_line(t, pos)
    honors = {}
    aw = getattr(ctx.league, "awards", None) or {}
    for r in aw.get("pro_bowl", ()):
        if r["season"] == season - 1 and A.played_pro_bowl(r):
            honors[r["pid"]] = "a Pro Bowler last season"
    for r in aw.get("all_pro", ()):
        if r["season"] == season - 1 and r["team_no"] == 1:
            honors[r["pid"]] = "a first-team All-Pro last season"
    order = {k: (i, name) for i, (k, name, _s) in enumerate(A.SEASON_AWARDS)}
    won = [r for r in aw.get("season", ()) if r["season"] == season - 1 and r["award"] in order]
    for r in sorted(won, key=lambda r: -order[r["award"]][0]):      # (the MVP last, so it wins out)
        honors[r["pid"]] = f"last season's {order[r['award']][1]}"
    return lines, honors


def _wl(r):
    return f"{r['w']}-{r['l']}" + (f"-{r['t']}" if r["t"] else "")


def _facts(ctx, d, kind, extra):
    """Everything the word lists may use about one deal."""
    from . import bitter
    from .news import POS_WORD, article, num, plural, pos_abbr, possessive
    p = ctx.player(d["pid"])
    tid = d["team"]
    former = extra["former"].get(d["pid"]) if kind == "fa" else None
    prev = former if former in ctx.teams and former != tid else None
    yrs, gtd, total = d["years"], d["guaranteed"], d["value"]
    ch = extra["choices"].get((d["pid"], _wave(d))) if kind == "fa" else None
    ch = ch if ch and ch["team"] == tid else {}
    why = ch.get("why", ())
    rec = extra["records"].get(tid)
    over = ch.get("over") if ch.get("over") in ctx.teams else None
    n = ch.get("n", 0)
    L = ctx.short(p, tid)
    return {
        "name": p.name, "name_poss": possessive(p.name), "last": p.last_name,
        "last_poss": possessive(p.last_name), "LAST": p.last_name.upper(),
        "L": L, "L_poss": possessive(L), "pos": pos_abbr(p), "pos_word": POS_WORD[p.position], "age": d["age"],
        "art": article(POS_WORD[p.position]),
        "T": ctx.full(tid), "city": ctx.city(tid), "Nick": ctx.nick(tid), "NICK": ctx.nick(tid).upper(),
        "tag": bitter.tag(ctx, tid),
        "prev": prev is not None, "prev_id": prev, "prev_T": ctx.full(prev) if prev else "",
        "prev_city": ctx.city(prev) if prev else "", "prev_Nick": ctx.nick(prev) if prev else "",
        "back": former == tid,
        "multi": yrs > 1, "one": yrs == 1, "yrs": yrs, "yrs_t": plural(yrs, "year"), "years_t": f"{num(yrs)}-year",
        "yrs_more": f"{num(yrs)} more year{'s' if yrs > 1 else ''}", "is_tag": kind == "tag",
        "total": money(total), "apy": money(d["apy"]), "gtd": money(gtd),
        "gtd_ok": 0.1 * total <= gtd < 0.97 * total, "full_gtd": gtd >= 0.97 * total,
        "season": extra["season"], "through": extra["season"] + yrs - (0 if kind == "ext" else 1),
        "early": kind == "ext" and not d.get("when"),       # (AI teams extend a year before the deal ends)
        "big": d["apy_share"] >= BIG_SHARE, "old": d["age"] >= 31, "qb": p.position == "QB",
        "line_ok": d["pid"] in extra["lines"], "line": extra["lines"].get(d["pid"], ""),
        "honor_ok": d["pid"] in extra["honors"], "honor": extra["honors"].get(d["pid"], ""),
        "n_ok": n >= 3, "n_t": num(n), "less": ch.get("less", 0) >= LESS_MONEY,
        "over_ok": over is not None, "over": ctx.nick(over) if over else "",
        "for_win": "winning" in why and p.wants_winner > 50 and bool(rec) and rec["w"] >= rec["l"] + 3,
        "wl": _wl(rec) if rec else "", "for_role": "role" in why,
        "top_pos": extra["top_pos"].get(id(d), False), "top_all": extra["top_all"].get(id(d), False),
    }


def _importance(d, kind):
    """How big the news is: the yearly money as a share of the cap; a new team counts for more."""
    return min(82, 12 + 300 * d["apy_share"] + (8 if kind == "fa" and d.get("new_team") else 0)
               + (4 if kind == "tag" else 0))


# ---------------------------------------------------------------------------
# The stories
# ---------------------------------------------------------------------------

def contract_news(ctx, season):
    """Stories and bits about the contracts signed in league year `season`."""
    league = ctx.league
    fa = getattr(league, "fa", None) or {}
    fa = fa if fa.get("season") == season else {}
    deals = []
    for d in getattr(league, "contract_log", None) or ():
        if d["season"] == season and d["team"] in ctx.teams:
            kind = _kind(d)
            if kind and ctx.player(d["pid"]) is not None:
                deals.append((d, kind))
    if not deals and not fa.get("options"):
        return
    lines, honors = _last_season(ctx, season)
    extra = {"season": season, "lines": lines, "honors": honors, "former": fa.get("former", {}),
             "choices": {(c["pid"], c["wave"]): c for c in fa.get("choices", ())},
             "records": {h["team"]: h for h in league.team_history if h["season"] == season - 1},
             "top_pos": {}, "top_all": {}}
    # The biggest so far at his position (and of all): judged as of each step of the
    # offseason, so an older story doesn't change when a bigger deal comes along.
    best_pos, best = {}, 0
    for wave in WAVE_CAL:
        rows = sorted((d for d, k in deals if k in ("fa", "keep", "ext") and _wave(d) == wave and not d.get("when")),
                      key=lambda d: (-d["apy"], d["pid"]))
        for d in rows:
            if d["apy_share"] >= 0.03:
                extra["top_pos"][id(d)] = d["apy"] > best_pos.get(d["pos"], 0)
                best_pos[d["pos"]] = max(best_pos.get(d["pos"], 0), d["apy"])
                if wave:
                    extra["top_all"][id(d)] = d["apy"] > best
                    best = max(best, d["apy"])
    _trackers(ctx, season, deals, extra)
    _options(ctx, season, fa.get("options", ()))
    # One story a deal, and the biggest few of each wave on Bitter.
    count = {}
    for d, kind in sorted(deals, key=lambda x: (_cal(ctx, x[0]), -x[0]["apy"], x[0]["pid"])):
        if d["apy_share"] < MARKET_LINE:
            continue
        f = _facts(ctx, d, kind, extra)
        rng = ctx.rng(season, "deal", d["pid"], d["phase"])
        _story(ctx, season, d, kind, f, rng)
        wave = _wave(d)
        count[wave] = count.get(wave, 0) + 1
        if count[wave] <= POSTS_PER_WAVE.get(wave, 0) or d["team"] == league.user_team_id:
            _bits(ctx, season, d, kind, f, rng, count[wave])


def _story(ctx, season, d, kind, f, rng):
    say = lambda name: ctx.writer.say(name, rng, f)
    words = "back" if kind == "fa" and f["back"] else kind
    body = [say(f"con_lead_{words}")]
    if kind == "fa":
        body.append(say("con_how_fa"))
    elif f["top_pos"] and kind != "long":
        body.append(say("con_top"))
    if f["honor_ok"] or f["line_ok"]:
        body.append(say("con_resume"))
    ctx.add(season, _cal(ctx, d), "contracts", say(f"con_head_{words}"), " ".join(x for x in body if x),
            teams=[d["team"], f["prev_id"]], players=[d["pid"]], importance=_importance(d, kind),
            key=f"deal-{season}-{d['pid']}-{d['phase']}" + (f"-{d['when']}" if d.get("when") else ""))


def _row(ctx, d, former=None):
    """One line of a tracker list."""
    from .news import plural, pos_abbr
    p = ctx.player(d["pid"])
    frm = (" (stays)" if former == d["team"] else f" (from {ctx.teams[former].abbrev})" if former in ctx.teams else "")
    gtd = f", {money(d['guaranteed'])} guaranteed" if d["guaranteed"] >= 0.05 * d["value"] else ""
    return (f"{ctx.teams[d['team']].abbrev}: {pos_abbr(p)} {p.name}{frm}, {plural(d['years'], 'year')}, "
            f"{money(d['value'])}{gtd}")


def _trackers(ctx, season, deals, extra):
    """One list story for each wave, one for the deals made before the market opened, one for the tags."""
    from .news import num, plural, pos_abbr
    for wave in WAVE_CAL:
        rows = [(d, k) for d, k in deals if _wave(d) == wave and not d.get("when")
                and k in (("fa",) if wave else ("keep", "ext"))]
        if not rows:
            continue
        rows.sort(key=lambda x: (-x[0]["apy"], x[0]["pid"]))
        shown = [x[0] for x in rows if x[0]["apy_share"] >= MARKET_LINE / 2][:TRACKER_ROWS] or [rows[0][0]]
        spent = {}
        for d, _k in rows:
            s = spent.setdefault(d["team"], [0, 0])
            s[0] += d["value"]
            s[1] += 1
        top = min(spent, key=lambda t: (-spent[t][0], t))
        n_ext = sum(1 for _d, k in rows if k == "ext")
        rng = ctx.rng(season, "tracker", wave)
        f = {"players_t": plural(len(rows), "player"), "season": season, "when": WAVE_WHEN.get(wave, ""),
             "step": WAVE_STEP.get(wave, ""), "T": ctx.full(top), "spent": money(spent[top][0]),
             "spent_n": plural(spent[top][1], "player"), "several": spent[top][1] > 1,
             "name": ctx.player(shown[0]["pid"]).name, "apy": money(shown[0]["apy"]),
             "topN": ctx.nick(shown[0]["team"]), "ext_t": plural(n_ext, "extension"),
             "resign_t": plural(len(rows) - n_ext, "player"), "many": len(rows) > 3}
        key = "keep" if not wave else "one" if wave == 1 else "more"
        more = len(rows) - len(shown)
        ctx.add(season, WAVE_CAL[wave], "contracts", ctx.writer.say(f"con_trackhead_{key}", rng, f),
                ctx.writer.say(f"con_track_{key}", rng, f) + "\n" + "\n".join(
                    f"{i}. " + _row(ctx, d, extra["former"].get(d["pid"]) if wave else None)
                    for i, d in enumerate(shown, 1))
                + (f"\n...and {num(more)} more, most of them smaller deals." if more else ""),
                teams=sorted({d["team"] for d in shown}), players=[d["pid"] for d in shown],
                importance={0: 56, 1: 66, 2: 48, 3: 38, 4: 34, 5: 36, 6: 36, 7: 30}[wave],
                key=f"tracker-{season}-{wave}")
    tags = sorted((d for d, k in deals if k == "tag"), key=lambda d: (-d["apy"], d["pid"]))
    if len(tags) >= 2:
        rng = ctx.rng(season, "tags")
        f = {"tags_t": plural(len(tags), "player"), "season": season, "name": ctx.player(tags[0]["pid"]).name,
             "apy": money(tags[0]["apy"]), "Nick": ctx.nick(tags[0]["team"])}
        ctx.add(season, WAVE_CAL[0], "contracts", ctx.writer.say("con_tags_head", rng, f),
                ctx.writer.say("con_tags", rng, f) + "\n" + "\n".join(
                    f"{i}. {ctx.teams[d['team']].abbrev}: {pos_abbr(ctx.player(d['pid']))} "
                    f"{ctx.player(d['pid']).name}, {money(d['apy'])}" for i, d in enumerate(tags, 1)),
                teams=sorted({d["team"] for d in tags}), players=[d["pid"] for d in tags], importance=50,
                key=f"tags-{season}")


def _options(ctx, season, options):
    """Fifth-year options: a short story for each, and one league list."""
    from .news import POS_WORD, num, plural, pos_abbr, possessive
    rows = [(o, ctx.player(o["pid"])) for o in options if o["team"] in ctx.teams and ctx.player(o["pid"]) is not None]
    cal = WAVE_CAL[0]
    for o, p in rows:
        rng = ctx.rng(season, "option", o["pid"])
        L = ctx.short(p, o["team"])
        f = {"city": ctx.city(o["team"]), "Nick": ctx.nick(o["team"]), "T": ctx.full(o["team"]), "name": p.name,
             "L": L, "L_poss": possessive(L), "pos": pos_abbr(p), "pos_word": POS_WORD[p.position],
             "amount": money(o["salary"] or 0), "year": o["season"], "season": season,
             "draft": p.draft_year, "drafted": bool(p.draft_year)}
        which = "used" if o["used"] else "declined"
        ctx.add(season, cal, "contracts", ctx.writer.say(f"con_opthead_{which}", rng, f),
                ctx.writer.say(f"con_opt_{which}", rng, f), teams=[o["team"]], players=[p.id],
                importance=22 if o["used"] else 24, key=f"option-{season}-{p.id}")
    if len(rows) < 4:
        return
    used = sorted((x for x in rows if x[0]["used"]), key=lambda x: (-(x[0]["salary"] or 0), x[0]["pid"]))
    out = sorted((x for x in rows if not x[0]["used"]), key=lambda x: x[0]["pid"])
    line = lambda o, p: f"{ctx.teams[o['team']].abbrev}: {pos_abbr(p)} {p.name}"
    parts = []
    if used:
        parts += ["Picked up:"] + [f"{line(o, p)}, {money(o['salary'] or 0)} in {o['season']}" for o, p in used]
    if out:
        parts += ["Declined:"] + [line(o, p) for o, p in out]
    rng = ctx.rng(season, "options")
    f = {"used_t": num(len(used)), "out_t": num(len(out)) if out else "none", "year": rows[0][0]["season"]}
    ctx.add(season, cal, "contracts", ctx.writer.say("con_opts_head", rng, f),
            f"Teams picked up the fifth-year options of {plural(len(used), 'first-round pick')} and "
            f"{'turned down ' + num(len(out)) if out else 'turned none down'}.\n" + "\n".join(parts), teams=sorted({o["team"] for o, _p in rows}),
            players=[p.id for _o, p in rows], importance=40, key=f"options-{season}")


# ---------------------------------------------------------------------------
# Bitter
# ---------------------------------------------------------------------------

def _bits(ctx, season, d, kind, f, rng, rank):
    """The insider's scoop, the team, the fans, the player and (for a blockbuster) the TV crowd."""
    from . import bitter
    from .news_words import Say
    cal, tid, pid, prev = _cal(ctx, d), d["team"], d["pid"], f["prev_id"]
    p = ctx.player(pid)
    imp = _importance(d, kind)
    new = kind == "fa" and not f["back"]

    def post(who, name, importance, reply_to=None, teams=(tid,)):
        return ctx.post(season, cal, who, Say(name, f), teams=teams, players=[pid], importance=importance,
                        reply_to=reply_to, kind="contracts")
    scoop = post(ctx.insider(rng), "con_scoop_" + ("back" if kind == "fa" and f["back"] else kind), imp - 1,
                 teams=(tid, prev))
    if rank <= 10 or rng.random() < 0.5 or tid == ctx.league.user_team_id:
        post(bitter.team_account(ctx, tid), "con_team_new" if new else "con_team_stay", imp - 7)
    mood = rng.choice([bitter.HOMER, bitter.HOMER, bitter.WORRIER])
    post(ctx.fan(tid, rng, mood), "con_fan_worry" if mood == bitter.WORRIER else
         "con_fan_new" if new else "con_fan_stay", 14, reply_to=scoop)
    if prev and rng.random() < 0.75:
        post(ctx.fan(prev, rng), "con_fan_lost", 14, reply_to=scoop, teams=(prev,))
    if rng.random() < (0.55 if f["big"] else 0.35):
        who = ctx.player_voice(p)
        post((who[0], who[1], who[2], tid), "con_player_tag" if kind == "tag" else
             "con_player_new" if new else "con_player_stay", imp - 6)
    if f["big"] or rank == 1:
        voices = [("RexTakes", "con_rex"), ("WaltBrennan", "con_walt"), ("GridironMemes", "con_meme"),
                  ("StatDesk", "con_stat")]
        if p.position in ("T", "G", "C", "DE", "DT"):
            voices.append(("BigTHolloway", "con_bigt"))
        for key, name in rng.sample(voices, 2 if rank <= 3 else 1):
            post(bitter.persona(key), name, imp - 8)
        c = bitter.celebrity(ctx, tid)
        if c and new and rng.random() < 0.6:
            post(c[0], "con_celeb", imp - 10)
