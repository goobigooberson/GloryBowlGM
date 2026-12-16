# race_view.py
# The pieces of the playoff race the pages share, as HTML: the clinched and
# eliminated marks, point spreads and previews, the playoff picture, the power
# rankings and the bracket. The numbers come from engine/race.py (what's
# settled, the seeds today, why a tie falls the way it does) and
# engine/odds.py (spreads, playoff odds, strength); this file only draws them.

from html import escape

from nicegui import ui

from engine import odds
from engine import playoffs as po
from engine import race
from engine import season as S
from .popups import team_link

MARK_WORDS = {"z": "clinched the #1 seed and the bye", "y": "clinched the division", "x": "clinched a playoff spot",
              "e": "eliminated"}
MARK_LABEL = {"z": "BYE", "y": "DIV", "x": "IN", "e": "OUT"}

CSS = """
<style>
  .rc-mark { display: inline-block; font: 700 11.5px/1.35 'Barlow Condensed', sans-serif; letter-spacing: .03em;
             padding: 0 5px; border-radius: 3px; margin-left: 6px; vertical-align: 1px; color: white; }
  .rc-mark.z { background: #8A6508; } .rc-mark.y { background: #2E7D32; } .rc-mark.x { background: #2F6FA8; }
  .rc-mark.e { background: #6F776F; }
  .rc-ties { font-size: 13px; color: var(--ink-soft); margin: -8px 0 14px; line-height: 1.45; }
  body .standings td.l, body .standings th.l { text-align: left; }
  body .standings tr.rc-cut td { border-top: 2px solid var(--turf); }
  body .standings tbody tr.mine.mine td { background: #FFF4BF; }      /* your team, on the striped rows too */
  .rc-up { color: #2E7D32; font-weight: 700; } .rc-down { color: #A3321F; font-weight: 700; }
  .wk-line { font-weight: 600; color: var(--ink); }
  .wk-prev { padding: 4px 12px 0; font-size: 12.5px; line-height: 1.4; color: var(--ink-soft); }
  .home-line { padding: 8px 12px; border-bottom: 1px solid #E2E8F0; font-size: 13.5px; line-height: 1.5; }
  /* The bracket: one conference from each side, the title game in the middle */
  .bk { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)) minmax(0, 1.15fr) repeat(3, minmax(0, 1fr));
        gap: 6px 12px; width: 100%; align-items: stretch; }
  .bk-head { font: 700 14px 'Barlow Condensed', sans-serif; color: var(--ink-soft); text-transform: uppercase;
             letter-spacing: .03em; }
  .bk-col { display: flex; flex-direction: column; justify-content: space-around; gap: 10px; min-height: 340px; }
  .bk-game { background: var(--paper); border: 1px solid var(--line); border-left: 3px solid #3B4650;
             border-radius: 3px; font-size: 13.5px; }
  .bk-game.mine { border-left-color: var(--flag); background: #FFFCEC; }
  .bk-team { display: grid; grid-template-columns: 20px minmax(0, 1fr) auto; gap: 4px; padding: 4px 8px;
             align-items: baseline; }
  .bk-team + .bk-team { border-top: 1px solid #EEF1EC; }
  .bk-team .nm { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .bk-team .sd { color: var(--ink-soft); font-size: 12px; }
  .bk-team .pt { font: 700 17px 'Barlow Condensed', sans-serif; }
  .bk-team.win { font-weight: 700; } .bk-team.lose { color: #7B837B; }
  .bk-foot { padding: 2px 8px 4px; font-size: 12px; color: var(--ink-soft); border-top: 1px solid #EEF1EC; }
  .bk-game.bk-tbd { border-style: dashed; color: var(--ink-soft); padding: 12px 8px; text-align: center;
                    font-size: 13px; }
</style>
"""


def install():
    ui.add_head_html(CSS)


# ---------------------------------------------------------------------------
# Marks, lines and previews
# ---------------------------------------------------------------------------

def mark_html(mark):
    """'BYE', 'DIV', 'IN' or 'OUT' as a small tag, with the full words on hover."""
    if not mark:
        return ""
    return f'<span class="rc-mark {mark}" title="{MARK_WORDS[mark].capitalize()}">{MARK_LABEL[mark]}</span>'


def mark_key(marks):
    """What the tags on the page mean, or '' when there are none."""
    here = [m for m in "zyxe" if m in marks.values()]
    return " ".join(f"{mark_html(m)} {MARK_WORDS[m]}" for m in here)


def line_words(league, g):
    """'PIT by 3.5 · 61% to win' for a game still to be played, the line it closed at for a
    played one ('PIT was favored by 3.5'), or ''."""
    ln = odds.line(league, g)
    if ln:
        if ln["fav"] is None:
            return "Pick 'em"
        return f"{odds.line_text(league, ln)} · {odds.pct_text(ln['p'][ln['fav']])} to win"
    home = (league.boxes.get(g["id"]) or {}).get("line") if g["played"] else None
    if home is None:
        return ""
    if not home:
        return "Was a pick 'em"
    return f"{league.team(g['home'] if home < 0 else g['away']).abbrev} was favored by {abs(home):g}"


def preview_html(league, g, most=2):
    said = odds.preview(league, g, most) if not g["played"] else []
    return f'<div class="wk-prev">{escape(" ".join(said))}</div>' if said else ""


def favorites_text(league):
    """How this season's favorites have done, or ''."""
    f = odds.favorites_record(league)
    if not f or f["games"] < 10:
        return ""
    won = f["w"] / max(1, f["w"] + f["l"])
    return (f"Favorites are {f['w']}-{f['l']}" + (f"-{f['t']}" if f["t"] else "") + f" this season ({won:.0%}); "
            f"the spread has missed by {f['miss']:.0f} points a game on average.")


def home_line(league, g, tid):
    """Under your game on the Home page: the spread, your playoff chances, a short preview."""
    if g["played"] or not odds.available(league):
        return ""
    bits = [f"<b>Spread:</b> {escape(line_words(league, g))}"]
    o = odds.playoff_odds(league)
    if o and S.in_regular_season(league):
        x = o[tid]
        text = odds.pct_text(x["in"])
        if x["if_win"] is not None and 0 < x["in"] < 1:
            text += f" ({odds.pct_text(x['if_win'])} with a win, {odds.pct_text(x['if_loss'])} with a loss)"
        bits.append(f"<b>Playoff chances:</b> {escape(text)}")
    said = [s for s in odds.preview(league, g, 4) if "playoff chances" not in s][:3]
    return (f'<div class="home-line">{"&ensp;·&ensp;".join(bits)}'
            + (f'<div class="legend">{escape(" ".join(said))}</div>' if said else "") + "</div>")


# ---------------------------------------------------------------------------
# The playoff picture (during the season)
# ---------------------------------------------------------------------------

def picture_html(league, conf, rec):
    """One conference: the seeds if the season ended today, the ties, the teams in the hunt."""
    pic = race.picture(league)[conf]
    marks = race.marks(league)
    o = odds.playoff_odds(league)

    def row(tid, first, how, cls=""):
        team = league.team(tid)
        classes = " ".join(c for c in (cls, "mine" if tid == league.user_team_id else "") if c)
        cells = (f'<td>{first}</td><td class="l">{team_link(team)}{mark_html(marks[tid])}</td>'
                 f'<td>{S.record_text(rec[tid])}</td><td class="l">{escape(how)}</td>')
        if o:
            cells += "".join(f"<td>{escape(odds.pct_text(o[tid][k]))}</td>" for k in ("in", "div", "bye", "title"))
        return f'<tr class="{classes}">{cells}</tr>'
    extra = ('<th title="Chance to make the playoffs">Playoffs</th><th title="Chance to win the division">Division</th>'
             '<th title="Chance at the #1 seed and the first-round bye">Bye</th>'
             f'<th title="Chance to win the {po.CHAMPIONSHIP}">Title</th>') if o else ""
    seeds = "".join(row(t, i, f"{league.team(t).division} leader" if i <= 4 else "Wild card", "rc-cut" if i == 5 else "")
                    for i, (t, _how, _why) in enumerate(pic["seeds"], start=1))
    hunt = [(t, gb) for t, gb, _why in pic["rest"] if marks[t] != "e"]
    out = [t for t, _gb, _why in pic["rest"] if marks[t] == "e"]
    html = (f'<table class="standings"><caption>If the season ended today</caption><thead><tr><th>Seed</th>'
            f'<th class="l">Team</th><th>Record</th><th class="l">How</th>{extra}</tr></thead><tbody>{seeds}</tbody></table>')
    names = [league.team(t).city for t, _h, _w in pic["seeds"]]
    html += ('<div class="rc-ties">First round: ' + ", ".join(f"{names[b - 1]} at {names[a - 1]}"
                                                              for a, b in ((2, 7), (3, 6), (4, 5)))
             + f". {names[0]} has the bye.</div>")
    ties = [why for _t, _h, why in pic["seeds"] if why] + [why for _t, _gb, why in pic["rest"][:2] if why]
    if ties:
        html += ('<div class="rc-ties"><b>Same record, and why one is ahead:</b><br>'
                 + "<br>".join(escape(t) for t in ties) + "</div>")
    if hunt:
        html += ('<table class="standings"><caption>In the hunt</caption><thead><tr>'
                 '<th title="Games behind the last wild card">Games back</th><th class="l">Team</th><th>Record</th>'
                 f'<th class="l">Division</th>{extra}</tr></thead><tbody>'
                 + "".join(row(t, f"{gb:g}" if gb else "0", league.team(t).division) for t, gb in hunt)
                 + "</tbody></table>")
    if out:
        html += '<div class="rc-ties">Eliminated: ' + ", ".join(team_link(league.team(t)) for t in out) + "</div>"
    return html


# ---------------------------------------------------------------------------
# Power rankings
# ---------------------------------------------------------------------------

def rankings_html(league, rec):
    rows = []
    o = odds.playoff_odds(league)
    for x in odds.power_rankings(league):
        t = league.team(x["team"])
        d = (x["was"] or x["rank"]) - x["rank"]
        move = f'<span class="{"rc-up" if d > 0 else "rc-down"}">{"&#9650;" if d > 0 else "&#9660;"} {abs(d)}</span>' \
            if d else "-"
        left = "-" if x["left"] is None else f'{x["left"]:+.1f} ({x["left_rank"]})'
        mine = ' class="mine"' if t.id == league.user_team_id else ""
        rows.append(f'<tr{mine}><td>{x["rank"]}</td><td>{move}</td><td class="l">{team_link(t)}</td>'
                    f'<td>{S.record_text(rec[t.id])}</td><td><b>{x["points"]:+.1f}</b></td><td>{x["lineup"]:+.1f}</td>'
                    f'<td>{x["form"]:+.1f}</td><td>{left}</td>'
                    + (f'<td>{escape(odds.pct_text(o[t.id]["in"]))}</td><td>{escape(odds.pct_text(o[t.id]["title"]))}</td>'
                       if o else "") + "</tr>")
    return ('<table class="standings" style="max-width:1100px"><thead><tr><th>Rank</th>'
            '<th title="Places up or down on last week\'s results">Change</th><th class="l">Team</th><th>Record</th>'
            '<th title="Points better or worse than an average team, on a neutral field">Strength</th>'
            '<th title="The part that comes from its healthy starters\' ratings, as the league sees them">Lineup</th>'
            '<th title="How much better or worse than its lineup it has played, given its opponents">Results</th>'
            '<th title="Average strength of the opponents it still plays (1 = hardest schedule left)">Schedule left</th>'
            + ('<th>Playoffs</th><th>Title</th>' if o else "") + f'</tr></thead><tbody>{"".join(rows)}</tbody></table>')


# ---------------------------------------------------------------------------
# The bracket (during the playoffs)
# ---------------------------------------------------------------------------

def _bracket_game(league, g):
    def side(tid, pts, other):
        t = league.team(tid)
        cls = "" if not g["played"] else "win" if pts > other else "lose"
        return (f'<div class="bk-team {cls}"><span class="sd">{po.seed_of(league, tid)}</span>'
                f'<span class="nm">{team_link(t, t.city)}</span><span class="pt">{pts if g["played"] else ""}</span></div>')
    foot = (f'<a class="tlink" href="/game/{g["id"]}">Final{" (OT)" if g["overtime"] else ""} · Game summary</a>'
            if g["played"] else escape(line_words(league, g) or "Not played yet"))
    mine = " mine" if league.user_team_id in (g["home"], g["away"]) else ""
    return (f'<div class="bk-game{mine}">{side(g["away"], g["away_score"], g["home_score"])}'
            f'{side(g["home"], g["home_score"], g["away_score"])}<div class="bk-foot">{foot}</div></div>')


def bracket_html(league):
    """The whole bracket, one conference from each side, the Glory Bowl in the middle."""
    confs = sorted(league.playoff_seeds)

    def tbd(text):
        return f'<div class="bk-game bk-tbd">{text}</div>'

    def col(conf, rnd):
        seeds = league.playoff_seeds[conf]
        games = [g for g in league.playoffs if g["week"] == rnd and league.team(g["home"]).conference == conf]
        games.sort(key=lambda g: seeds.index(g["home"]))
        cells = [_bracket_game(league, g) for g in games]
        if rnd == 1:
            t = league.team(seeds[0])
            cells.insert(0, f'<div class="bk-game{" mine" if t.id == league.user_team_id else ""}"><div class="bk-team">'
                            f'<span class="sd">1</span><span class="nm">{team_link(t, t.city)}</span></div>'
                            '<div class="bk-foot">First-round bye</div></div>')
        cells += [tbd("To be decided")] * ({1: 4, 2: 2, 3: 1}[rnd] - len(cells))
        return f'<div class="bk-col">{"".join(cells)}</div>'
    final = [g for g in league.playoffs if g["week"] == 5]
    middle = "".join(_bracket_game(league, g) for g in final) or tbd("The two conference champions")
    site = escape(S.site_text(league, {"kind": "glory_bowl"}))
    names = {1: "Wild Card", 2: "Divisional", 3: "Championship"}
    heads = ([f"{confs[0]}: {names[1]}", names[2], names[3], escape(po.championship_name(league)), names[3], names[2],
              f"{confs[1]}: {names[1]}"])
    return ('<div class="bk">' + "".join(f'<div class="bk-head">{h}</div>' for h in heads)
            + "".join(col(confs[0], r) for r in (1, 2, 3))
            + f'<div class="bk-col"><div>{middle}<div class="legend" style="text-align:center">{site}</div></div></div>'
            + "".join(col(confs[1], r) for r in (3, 2, 1)) + "</div>")


def title_odds_html(league):
    """The teams still alive and their chances, best first."""
    o = odds.playoff_odds(league)
    if not o or po.champion(league):
        return ""
    alive = sorted((t for t in o if o[t]["title"] > 0), key=lambda t: -o[t]["title"])
    place = {x["team"]: x["rank"] for x in odds.power_rankings(league)}
    rows = "".join(
        f'<tr class="{"mine" if t == league.user_team_id else ""}"><td class="l">{team_link(league.team(t))}</td>'
        f'<td>{po.seed_of(league, t)}</td><td>{place[t]}</td><td>{escape(odds.pct_text(o[t]["conf"]))}</td>'
        f'<td>{escape(odds.pct_text(o[t]["title"]))}</td></tr>' for t in alive)
    return ('<table class="standings" style="max-width:640px"><caption>Who wins it?</caption><thead><tr>'
            '<th class="l">Team still in</th><th>Seed</th><th title="Place in the power rankings">Power rank</th>'
            f'<th>Win conference</th><th>Win {escape(po.championship_name(league))}</th></tr></thead><tbody>{rows}</tbody></table>')
