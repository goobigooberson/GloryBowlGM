# news_comp.py
# The compensatory picks story (Dec 16; comp_picks.py): each March the league announces
# which teams get extra picks for the free agents they lost the spring before. news.py calls
# comp_news() for each season while it builds the news. Everything comes from the league's
# own record (league.trades["comp"]); nothing is saved here.

from collections import Counter

from . import comp_picks as CP
from .news import join_and, pos_abbr

CAL = -4          # the start of the league year (March), like the salary cap's story
NUMBER = {1: "one", 2: "two", 3: "three", 4: "four"}
ORD = {3: "third", 4: "fourth", 5: "fifth", 6: "sixth", 7: "seventh"}


def comp_news(ctx, season):
    league = ctx.league
    recs = [r for _k, r in CP.picks(league, season)]
    if not recs:
        return
    rng = ctx.rng(season, "comp-picks")
    earned = [r for r in recs if r["pid"] is not None]
    by = Counter(r["team"] for r in earned)
    if not by:
        return
    most = max(by.values())
    top = sorted((t for t, n in by.items() if n == most), key=lambda t: ctx.full(t))
    total = len(recs)
    if len(top) == 1:
        head = ctx.pick(("comp", season), rng, [
            f"{ctx.full(top[0])} lead the league with {NUMBER[most]} compensatory pick{'s' if most > 1 else ''}",
            f"{total} compensatory picks awarded; {ctx.full(top[0])} get {NUMBER[most]}"])
    else:
        head = ctx.pick(("comp", season), rng, [f"{total} compensatory picks awarded to {len(by)} teams",
                                                f"League hands out {total} compensatory picks for {season} draft"])
    body = (f"The league has awarded {total} compensatory picks at the ends of rounds 3 through 7 of the {season} "
            f"draft, for free agents lost last spring. ")
    if len(top) <= 4:
        body += (f"The {join_and([ctx.full(t) for t in top])} got the most, with {NUMBER[most]}"
                 f"{' each' if len(top) > 1 else ''}. ")
    best = earned[0]
    p = ctx.player(best["pid"])
    if p:
        body += (f"The highest, a {ORD[best['round']]}-rounder, goes to the {ctx.full(best['team'])} for losing "
                 f"{pos_abbr(p)} {p.name} to the {ctx.full(best['to'])}.")
    ctx.add(season, CAL, "draft", head, body, teams=sorted(by), importance=30, key=f"comp-{season}")
