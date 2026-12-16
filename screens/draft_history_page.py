# draft_history_page.py
# Draft history (League section, all year; Dec 16): every past class, where each player is
# now, and its steals and busts. Everything comes from engine/draft_history.py: verdicts go
# by what happened on the field, never by ratings. Uses the Draft page's table look (its
# styles are loaded with the Draft page, which every game window builds).

from html import escape

from nicegui import ui

from engine import draft_history as DH
from engine.teams import ROSTER_TEMPLATE
from . import popups, theme
from .state import state

CHIP = {DH.STEAL: ("#1E7A3C", "white"), DH.GOOD: ("#CFE8D3", "#14532D"), DH.FAIR: ("#E7EBE6", "#4F5A63"),
        DH.DOWN: ("#F6D9B8", "#7A4A10"), DH.BUST: ("#A3321F", "white"), DH.WAIT: ("transparent", "#6B747B")}
POSITION_ORDER = list(ROSTER_TEMPLATE)
VERDICT_ORDER = [DH.STEAL, DH.GOOD, DH.FAIR, DH.DOWN, DH.BUST, DH.WAIT, ""]
STARTUP = "startup"


def _col(name, label, field, tip, align="left", **extra):
    return dict({"name": name, "label": label, "field": field, "sortable": True, "align": align, "tip": tip}, **extra)


def plural(n, word):
    return f"{n} {word}{'' if n == 1 else 's'}"


def did(c):
    """'3 seasons as a starter, 2 Pro Bowls' (what he's done so far, in words)."""
    if not c["games"]:
        return "hasn't played a game"
    bits = [f"{plural(c['starts'], 'season')} as a starter"] if c["starts"] else [plural(c["games"], "game")
                                                                                 + ", never a regular starter"]
    if c["pb"]:
        bits.append(plural(c["pb"], "Pro Bowl"))
    if c["ap1"]:
        bits.append(f"{c['ap1']}x All-Pro")
    if c["titles"]:
        bits.append(plural(c["titles"], "title"))
    return ", ".join(bits)


def _tag(p):
    return f'<span class="pos-tag" style="{theme.position_style(p.position)}">{p.position}</span>'


def build_draft_history_tab():
    """Builds the page; returns the function that redraws it."""
    league = state.league
    view = {"season": None, "team": "all", "round": "all", "verdict": "all"}
    ready = {"yes": False}                 # drawn the first time the page is shown (main_page: lazy pages)
    teams = {t.id: t for t in league.teams}

    def abbr(tid):
        return teams[tid].abbrev if tid in teams else ""

    def set_view(**kw):
        view.update(kw)
        body.refresh()

    def table(rows, startup):
        out = []
        for r in rows:
            p = league.player(r["pid"])
            c = r["career"]
            bg, ink = CHIP.get(r["verdict"], CHIP[DH.WAIT])
            honors = ", ".join(x for x in ((f"{c['ap1']}x All-Pro" if c["ap1"] else ""),
                                           (plural(c["pb"], "Pro Bowl") if c["pb"] else "")) if x)
            out.append({
                "id": r["pid"], "pick": r["pick"], "round": r["round"],
                "team": abbr(r["team"]) + (f" (from {abbr(r['from'])})" if r["from"] != r["team"] else "")
                + (", comp." if r.get("comp") else ""),
                "pos": p.position, "pos_style": theme.position_style(p.position),
                "pos_sort": POSITION_ORDER.index(p.position) * 10000 + r["pick"], "name": p.name,
                "college": p.college or "", "media": r["media"] or 999, "games": c["games"], "starts": c["starts"],
                "honors": honors, "honors_sort": 10 * c["ap1"] + c["pb"],
                "now": r["now"] + (f", {abbr(r['now_team'])}" if r["now_team"] is not None else ""),
                "verdict": r["verdict"], "v_sort": VERDICT_ORDER.index(r["verdict"]) * 100 - (r["over"] or 0),
                "v_bg": bg, "v_ink": ink, "mine": r["team"] == league.user_team_id,
                "v_tip": "" if r["expected"] is None or r["verdict"] == DH.WAIT else
                f"So far: {did(c)}. Real players picked around #{r['pick']} had about {r['expected']:.1f} seasons "
                f"as a starter by now (a Pro Bowl counts as {DH.PRO_BOWL:g})."})
        cols = [_col("pick", "Pick", "pick", "Overall pick", align="right"),
                _col("round", "Round", "round", "Round", align="right"),
                _col("team", "Drafted by", "team", "The team that made the pick, and whose pick it was if it was traded. "
                                              "comp. = a compensatory pick, for free agents lost the year before"),
                _col("name", "Name", "name", "Click a row for his player card"),
                _col("pos", "Pos", "pos_sort", "Position")]
        if not startup:
            cols += [_col("college", "College", "college", "College"),
                     _col("media", "Media", "media", "Where the media's big board had him before the draft",
                          align="right", **{":format": 'v => v === 999 ? "-" : v'})]
        cols += [_col("games", "Games", "games", "Regular-season games played, every team", align="right"),
                 _col("starts", "Seasons started", "starts", "Seasons as a starter (half his team's snaps or more; "
                                                             "kickers, punters and snappers: half the games)",
                      align="right"),
                 _col("honors", "Honors", "honors_sort", "Pro Bowls and first-team All-Pros",
                      **{":format": "(v, row) => row.honors"}),
                 _col("now", "Where he is now", "now", "Today: starter, backup, practice squad, free agent or out "
                                                       "of the league")]
        if not startup:
            cols.append(_col("verdict", "So far", "v_sort", "What he's done on the field against what real players "
                                                            "picked there had done by now. Hover a verdict to see why."))
        t = ui.table(rows=out, columns=cols, row_key="id", pagination={"rowsPerPage": 0, "sortBy": "pick"}) \
            .props("flat dense virtual-scroll hide-bottom").classes("dboard-table w-full") \
            .style("height:calc(100vh - 240px)")
        t.add_slot("header-cell", r"""
            <q-th :props="props" :title="props.col.tip">{{ props.col.label }}</q-th>""")
        t.add_slot("body-cell-pos", r"""
            <q-td :props="props"><span class="pos-tag" :style="props.row.pos_style">{{ props.row.pos }}</span></q-td>""")
        t.add_slot("body-cell-name", r"""
            <q-td :props="props"><span class="pname">{{ props.row.name }}</span></q-td>""")
        t.add_slot("body-cell-verdict", r"""
            <q-td :props="props"><span v-if="props.row.verdict" :title="props.row.v_tip" :style="{background:
              props.row.v_bg, color: props.row.v_ink, padding: '1px 8px', borderRadius: '9px', fontWeight: 600,
              fontSize: '12.5px'}">{{ props.row.verdict }}</span></q-td>""")
        t.props(r''':table-row-class-fn="row => row.mine ? 'is-mine' : ''"''')
        t.on("rowClick", lambda e: popups.show_player(e.args[1]["id"]))

    def side(rows, n):
        """Steals, busts, the undrafted finds, the best classes and the draft-day trades."""
        def line(pid, left, c, extra=""):
            p = league.player(pid)
            return (f'<div style="padding:3px 0;border-top:1px solid var(--line)">{_tag(p)} {popups.player_link(p)} '
                    f'<span class="legend">{left}</span><div class="legend">{escape(did(c))}{extra}</div></div>')

        def part(title, html, none):
            return (f'<div class="rc-name" style="color:var(--turf);margin-top:10px">{title}</div>'
                    + (html or f'<div class="legend">{none}</div>'))
        bits = []
        if n < DH.EARLY:
            bits.append(f'<div class="legend">Verdicts start once a class has played {DH.EARLY} seasons '
                        f'({plural(n, "season")} so far).</div>')
        else:
            steals, busts = DH.highlights(rows)
            at = lambda r: f"#{r['pick']}, {escape(abbr(r['team']))}"
            bits.append(part("Steals", "".join(line(r["pid"], at(r), r["career"]) for r in steals), "Nobody yet."))
            bits.append(part("Busts" if any(r["verdict"] == DH.BUST for r in busts) else "Disappointing so far",
                             "".join(line(r["pid"], at(r), r["career"]) for r in busts), "Nobody yet."))
        und = DH.undrafted(league, view["season"])
        if n:
            bits.append(part("Undrafted finds", "".join(line(r["pid"], "undrafted", r["career"]) for r in und),
                             "Nobody who went undrafted has made it as a starter yet."))
        if n >= DH.EARLY:
            best = DH.team_classes(rows)
            uid = league.user_team_id
            shown = [(i + 1, t) for i, t in enumerate(best) if i < 5 or t["team"] == uid]
            bits.append(part("Best classes", "".join(
                f'<div style="padding:3px 0;border-top:1px solid var(--line)'
                f'{";background:#FFF6CF;font-weight:600" if t["team"] == uid else ""}">{i}. '
                f'{popups.team_link(teams[t["team"]], teams[t["team"]].name)} <span class="legend">'
                f'{plural(t["picks"], "pick")}, {plural(t["starts"], "season")} started'
                + (f', {plural(t["pb"], "Pro Bowl")}' if t["pb"] else "") + '</span></div>' for i, t in shown), ""))
        trades = DH.extras(league, view["season"]).get("trades") or []
        if trades:
            from .draft_page import _trade_line
            bits.append(part("Draft-day trades", "".join(_trade_line(league, t) for t in trades), ""))
        ui.html('<div class="rail-card" style="overflow-y:auto;height:calc(100vh - 196px)">' + "".join(bits) + '</div>',
                sanitize=False).style("flex:0 0 340px")

    @ui.refreshable
    def body():
        if not ready["yes"]:
            return
        years = DH.seasons(league)
        options = {s: f"{s} draft" for s in years}
        if league.settings.get("startup_picks"):
            options[STARTUP] = "Startup draft"
        if not options:
            ui.html('<div class="report px-6 py-5"><div class="condensed text-2xl">No drafts yet</div>'
                    '<div class="legend">This league\'s first draft comes after its first season.</div></div>',
                    sanitize=False)
            return
        if view["season"] not in options:
            view["season"] = next(iter(options))
        s = view["season"]
        startup = s == STARTUP
        rows = DH.startup_picks(league) if startup else DH.draft_class(league, s)
        n = 0 if startup else DH.seasons_done(league, s)
        rounds = sorted({r["round"] for r in rows})
        if view["round"] not in rounds:
            view["round"] = "all"
        shown = [r for r in rows if (view["team"] == "all" or r["team"] == view["team"])
                 and (view["round"] == "all" or r["round"] == view["round"])
                 and (startup or view["verdict"] == "all" or r["verdict"] == view["verdict"])]
        with ui.element("div").classes("dtools"):
            sel = "dense outlined options-dense"
            ui.select(options, value=s, label="Draft", on_change=lambda e: set_view(season=e.value)) \
                .props(sel).classes("w-40")
            ui.select({"all": "All teams", **{t.id: t.name for t in sorted(league.teams, key=lambda t: t.name)}},
                      value=view["team"], label="Drafted by", on_change=lambda e: set_view(team=e.value)) \
                .props(sel).classes("w-56")
            ui.select({"all": "All rounds", **{r: f"Round {r}" for r in rounds}}, value=view["round"], label="Round",
                      on_change=lambda e: set_view(round=e.value)).props(sel).classes("w-36")
            if not startup:
                ui.select({"all": "Everyone", **{v: v for v in VERDICT_ORDER if v}}, value=view["verdict"],
                          label="So far", on_change=lambda e: set_view(verdict=e.value)).props(sel).classes("w-40")
            ui.label(("The draft that started this league: veterans and rookies in one pool."
                      if startup else f"{plural(len(rows), 'pick')}, {plural(n, 'season')} played since. Verdicts go by "
                                      "seasons started, Pro Bowls and All-Pros, not ratings.")
                     + " Your picks are highlighted.").classes("hint")
        with ui.row().classes("w-full no-wrap items-start").style("gap:12px"):
            with ui.column().classes("gap-1").style("flex:1 1 0;min-width:0"):
                table(shown, startup)
            if not startup:
                side(rows, n)

    with ui.column().classes("w-full px-8 py-4 gap-3"):
        body()

    def refresh():
        ready["yes"] = True
        body.refresh()
    return refresh
