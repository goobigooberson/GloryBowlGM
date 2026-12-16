# news_benching.py
# News about quarterbacks benched for bad play (Dec 16; benching.py). news.py
# calls benching_news() for each season while it builds the news. Everything
# comes from the benching log (league.benching) and the league's records; no
# invented quotes. Other positions change hands without a story, as they mostly
# do in the real NFL; their team still sees it on the depth chart.

from .benching import passing_text
from .news import possessive


def benching_news(ctx, season):
    b = getattr(ctx.league, "benching", None) or {}
    if b.get("season") != season:
        return
    for c in b.get("log", ()):
        man, back = ctx.player(c["out"]), ctx.player(c["in"])
        if c["slot"] != "QB" or man is None or back is None or c["team"] not in ctx.teams:
            continue
        tid, cal = c["team"], 5 + c["week"] + 0.5
        rng = ctx.rng(season, "benching", c["week"], man.id)
        team, coach = ctx.nick(tid), c.get("coach") or f"The {ctx.nick(tid)}"
        if c["back"]:
            head = ctx.pick(("qb-back", season), rng, [
                f"{team} go back to {back.last_name} at quarterback",
                f"{back.last_name} gets his job back from {man.last_name}",
                f"{team} turn back to {back.last_name}, sit {man.last_name}"])
            body = (f"{coach} is going back to {back.name}. He was benched for {man.name} earlier this season "
                    f"and starts the next game.")
        else:
            heads = [f"{team} bench {man.last_name}, turn to {back.last_name}",
                     f"{back.last_name} replaces {man.last_name} as {team} starter",
                     f"{team} make a change: {back.last_name} in, {man.last_name} out"]
            body = f"{coach} has benched quarterback {man.name}. {back.name} starts the next game."
            if back.draft_round and back.experience == 0:
                heads.append(f"{team} hand the offense to rookie {back.last_name}")
                body = (f"{coach} has benched quarterback {man.name}. Rookie {back.name}, "
                        f"a round {back.draft_round} pick, starts the next game.")
            head = ctx.pick(("qb-benched", season), rng, heads)
        line = c.get("line")
        if line and line["g"]:
            body += f" {man.last_name} had {passing_text(line)}."
        ctx.add(season, cal, "moves", head, body, teams=[tid], players=[back.id, man.id],
                importance=58 + (8 if ctx.notable(man, tid) else 0), key=f"qb-change-{season}-{tid}-{c['week']}")
        ctx.post(season, cal, ctx.insider(rng), ctx.pick(("qb-benched-bit", season), rng, [
            f"The {team} are making a quarterback change: {back.name} starts the next game, {man.name} to the bench.",
            f"{back.name} is the {possessive(team)} new starter at quarterback. {man.name} sits.",
            f"Change at quarterback for the {team}: {man.name} out, {back.name} in."]),
            teams=[tid], players=[back.id, man.id], importance=45)
