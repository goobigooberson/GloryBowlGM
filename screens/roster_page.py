# roster_page.py
# The Roster tab: every player on the chosen team (or the free agent pool)
# in a sortable table. Click a player to read his full report on the right.
#
# Every rating here is your staff's evaluation (Oct 24; engine/evaluation.py
# through scale.seen): your own players are read closely, everyone else's
# less so. True ratings stay inside the engine.

from datetime import date
from html import escape

from nicegui import ui

from engine import formatting as fmt
from engine import injuries
from engine import positions as pos
from engine import season
from engine import transactions
from engine.scale import shown, seen
from engine import evaluation
from engine import cutdown
from engine.teams import ROSTER_TEMPLATE
from . import popups, theme
from .state import state, FREE_AGENTS, team_starter_ids, injury_text, injury_code, mark_changed
from .stats_page import player_stats_html

POSITION_ORDER = list(ROSTER_TEMPLATE)


# ---------------------------------------------------------------------------
# Data for the table
# ---------------------------------------------------------------------------

GROUPS = ["Roster", "Practice squad", "Reserve lists", "Moves"]


def current_players():
    league = state.league
    group = getattr(state, "roster_group", GROUPS[0])
    if state.team_id == FREE_AGENTS:
        players = league.free_agents()
    elif group == "Practice squad":
        players = transactions.practice_players(league, state.team_id)
    elif group == "Reserve lists":
        players = transactions.reserve_players(league, state.team_id)
    else:
        players = league.team_players(state.team_id)
    if state.unit != "All":
        players = [p for p in players if p.position in theme.UNITS[state.unit]]
    if state.position != "All positions":
        players = [p for p in players if p.position == state.position]
    return players


def rating_cell(value):
    word = fmt.skill_word(value)
    return word, theme.RATING_COLORS[word]


def player_row(p, today, starters, captains=(), cuts=(), keeps=()):
    ovr, pot = seen(state.league, p), seen(state.league, p, "potential")
    ovr_word, ovr_color = rating_cell(ovr)
    pot_word, pot_color = rating_cell(pot)
    return {
        "id": p.id,
        # Training camp, your team: your staff's cut list and your keep marks.
        "cut": p.id in cuts, "keep": p.id in keeps,
        "pos": p.position,
        # Sorting by position keeps roster order (QB, RB, ... P), best first.
        "pos_sort": POSITION_ORDER.index(p.position) * 1000 + (999 - ovr),
        "pos_style": theme.position_style(p.position),
        "starter": p.id in starters,
        "captain": p.id in captains,
        "name": p.name,
        "inj": injury_text(p.id) or "", "inj_code": injury_code(p.id),
        "inj_class": "inj-tag inj-" + injury_code(p.id).lower(),
        "age": p.age(today),
        "exp": p.experience,
        "height": p.height,
        "weight": p.weight,
        "ovr": ovr, "ovr_word": ovr_word, "ovr_color": ovr_color,
        "pot": pot, "pot_word": pot_word, "pot_color": pot_color,
        "draft_sort": p.draft_year * 10 + (p.draft_round or 8),
        "draft_text": "Undrafted" if p.draft_round == 0 else f"Round {p.draft_round}, {p.draft_year}",
        "college": p.college,
    }


COLUMNS = [
    {"name": "pos", "label": "Pos", "field": "pos_sort", "sortable": True, "align": "left"},
    {"name": "name", "label": "Name", "field": "name", "sortable": True, "align": "left"},
    {"name": "age", "label": "Age", "field": "age", "sortable": True, "align": "right"},
    {"name": "exp", "label": "Exp", "field": "exp", "sortable": True, "align": "right",
     ":format": 'v => v === 0 ? "R" : v'},
    {"name": "height", "label": "Height", "field": "height", "sortable": True, "align": "right",
     ":format": 'v => Math.floor(v / 12) + "-" + (v % 12)'},
    {"name": "weight", "label": "Weight", "field": "weight", "sortable": True, "align": "right"},
    {"name": "ovr", "label": "Overall", "field": "ovr", "sortable": True, "align": "left"},
    {"name": "pot", "label": "Potential", "field": "pot", "sortable": True, "align": "left"},
    {"name": "draft", "label": "Drafted", "field": "draft_sort", "sortable": True, "align": "left"},
    {"name": "college", "label": "College", "field": "college", "sortable": True, "align": "left"},
]


def add_table_slots(table):
    """How the roster table draws its cells (also the team window's roster,
    popups.py): position tag with starter dot and captain star, the name as a
    link to his card (click elsewhere in the row for the side panel), rating
    words with their color, draft round."""
    table.add_slot("body-cell-pos", r"""
        <q-td :props="props">
          <span class="pos-tag" :style="props.row.pos_style">{{ props.row.pos }}</span>
          <span v-if="props.row.starter" class="starter-dot" title="Starter"> ●</span>
          <span v-if="props.row.captain" class="captain-star" title="Captain"> ★</span>
        </q-td>""")
    for key in ("ovr", "pot"):
        table.add_slot(f"body-cell-{key}", f"""
            <q-td :props="props">
              <span class="rating num">
                <span class="swatch" :style="{{background: props.row.{key}_color}}"></span>
                {{{{ props.row.{key}_word }}}} ({{{{ props.row.{key} }}}})
              </span>
            </q-td>""")
    table.add_slot("body-cell-name", r"""
        <q-td :props="props"><a class="plink pname" :href="'/player/' + props.row.id">{{ props.row.name }}</a><span
          v-if="props.row.inj" :class="props.row.inj_class"
          :title="props.row.inj">{{ props.row.inj_code }}</span><span v-if="props.row.cut" class="cut-tag"
          title="Your staff would cut him at final cuts (unless you cut someone else or mark him Keep)">CUT</span><span
          v-if="props.row.keep" class="cut-tag keep" title="You marked him: your staff won't cut him">KEEP</span></q-td>""")
    table.add_slot("body-cell-draft", r"""
        <q-td :props="props">{{ props.row.draft_text }}</q-td>""")


# ---------------------------------------------------------------------------
# Player report (right-hand panel)
# ---------------------------------------------------------------------------

def injury_history_html(league, p):
    """Health now, and 'Past injuries: View record': hover it for every injury
    he's had (like FOF8's), closing when the mouse leaves."""
    status = injury_text(p.id)
    rows = season.injury_history(league, p.id)
    last = p.name.split()[-1]
    now = f"{escape(last)} is currently healthy." if not status else f"{escape(last)}: {escape(status)}."
    if not rows:
        record = '<span class="legend">None</span>'
    else:
        lines = []
        for r in rows:
            name = injuries.name(r["kind"])
            if r["how"] in ("aggravated", "re-injured"):
                name += f" ({r['how']})"
            w = r["weeks"]
            missed = ("Played through" if w <= 0 else "Rest of season" if w >= injuries.SEASON_ENDING_WEEKS
                      else f"{w} game{'s' if w != 1 else ''}")
            team = league.team(r["team"]).abbrev if r["team"] else "-"
            lines.append(f'<tr><td class="l">{r["season"]}</td><td class="l">{escape(r["game"])}</td>'
                         f'<td class="l">{team}</td><td class="l">{escape(name)}</td><td>{missed}</td></tr>')
        record = (f'<span class="inj-hist"><span class="inj-hist-link">View record ({len(rows)})</span>'
                  f'<span class="inj-hist-box"><table class="box-table"><thead><tr><th class="l">Year</th>'
                  f'<th class="l">Game</th><th class="l">Team</th><th class="l">Injury</th><th>Missed</th>'
                  f'</tr></thead><tbody>{"".join(lines)}</tbody></table>'
                  f'<span class="inj-hist-now">{now}</span></span></span>')
    health = escape(status) if status else "Healthy"
    return (f'<div class="facts inj-hist-row"><span class="k">Health</span><span class="num">{health}</span>'
            f'<span class="k">Past injuries</span><span class="num">{record}</span></div>')


def contract_text(league, pid):
    """'$12.5M a year through 2029 (3 seasons left; $20.0M guaranteed); this season's cap hit $10.1M'
    or 'None'."""
    c = (getattr(league, "contracts", None) or {}).get(pid)
    if not c:
        return "None"
    from engine import contracts as C
    last = C.last_season(c)
    left = C.years_left(c, league.season)
    kind = {"practice": "practice squad deal", "futures": "reserve/future deal", "tag": "franchise tag",
            "tender": "tender", "rookie": "rookie deal", "minimum": "minimum deal"}.get(c["kind"], "")
    n = len(c["years"])
    gtd = f", {C.fmt_money(c['guaranteed'])} guaranteed" if c.get("guaranteed") else ""
    return (f"{C.fmt_money(c['apy'])} a year through {last} ({left} season{'s' if left != 1 else ''} left of a "
            f"{n}-year deal signed in {c.get('signed', '?')}{gtd})"
            + (f", {kind}" if kind else "") + f"; cap hit this season {C.fmt_money(C.cap_hit(league, c))}")


def report_html(p, with_stats=True, part="all"):
    """The player report. with_stats=False leaves out this season's stats
    (the full player card shows the whole career instead)."""
    league = state.league
    today = date(league.season, 9, 1)
    team_id, where = transactions.team_of(league, p.id)
    team_txt = league.team(team_id).name if team_id else "Free agent"
    if where == "practice":
        team_txt += " (practice squad)"
    elif where == "reserve":
        team_txt += " (" + {"IR": "injured reserve", "PUP": "PUP list",
                            "PSIR": "practice squad injured list"}[league.reserve[p.id]["list"]] + ")"
    elif team_id is None and any(w["pid"] == p.id for w in league.waivers):
        team_txt = "On waivers"
    pos_name = pos.POSITIONS[p.position][0]
    pos_style = theme.position_style(p.position)
    exp = "Rookie" if p.experience == 0 else f"{p.experience} season{'s' if p.experience != 1 else ''}"
    ovr, pot = seen(league, p), seen(league, p, "potential")
    view = evaluation.user_view(league, p)       # his skills as your staff sees them

    facts = [
        ("Team", team_txt),
        ("Contract", contract_text(league, p.id)),
        ("Size", fmt.size(p.height, p.weight) + (f"  ({p.build_note})" if p.build_note else "")),
        ("Age", f"{p.age(today)} (born {p.birth_date:%b %d, %Y})"),
        ("Experience", exp),
        ("College", p.college),
        ("Drafted", "Undrafted" if p.draft_round == 0 else f"Round {p.draft_round}, {p.draft_year}"),
        ("Hometown", p.hometown),
    ]
    from engine import awards
    honors = awards.honors_summary(league, p.id)
    if honors:
        facts.append(("Honors", honors))          # awards.py: MVP, All-Pro, Pro Bowl, Player of the Week...
    combine =[(fmt.DRILL_LABELS[d][0], fmt.drill(d, p.combine[d])) for d in pos.COMBINE_DRILLS]
    combine += [("Intelligence test", f"{p.intel_test} out of 50"),
                ("Position drill", str(p.position_drill))]
    traits = [("Loyalty", p.loyalty), ("Wants a winner", p.wants_winner),
              ("Leadership", p.leadership), ("Volatility", p.volatility),
              ("Popularity", p.popularity)]

    def fact_grid(rows):
        return '<div class="facts">' + "".join(
            f'<span class="k">{escape(k)}</span><span class="num">{escape(v)}</span>' for k, v in rows
        ) + "</div>"

    def skill_row(label, cur, potential):
        cur, potential = shown(cur, p.position), shown(potential, p.position)
        word, color = rating_cell(cur)
        return (f'<div class="skill-row"><span>{escape(label)}</span>'
                f'<div class="skill-bar" title="Now {cur}, potential {potential}">'
                f'<div class="pot" style="width:{potential}%"></div>'
                f'<div class="cur" style="width:{cur}%;background:{color}"></div></div>'
                f'<span class="num">{word} ({cur}) / {potential}</span></div>')

    skills = "".join(
        skill_row(pos.SKILLS[s][0], *view.skills[s])
        for s, _w in pos.POSITIONS[p.position][1]
        if s not in pos.HIDDEN_SKILLS)          # hidden ratings never appear on screen

    ovr_word, ovr_color = rating_cell(ovr)
    head = f"""
    <div style="display:flex;align-items:baseline;gap:12px;flex-wrap:wrap">
      <span class="pos-tag" style="{pos_style}">{p.position}</span>
      <span class="legend">{escape(pos_name)}</span>
    </div>
    <h2 style="margin-top:6px">{escape(p.name)}</h2>
    <div class="rating" style="margin-top:8px;font-size:17px">
      <span class="swatch" style="background:{ovr_color};width:14px;height:14px"></span>
      <span>Overall {ovr_word} ({ovr})</span>
      <span class="legend">potential {pot}</span>
    </div>
    <h3>Bio</h3>{fact_grid(facts)}
    {injury_history_html(league, p)}"""
    ratings = f"""
    <h3>Ratings</h3>
    {skills}
    <div class="legend" style="margin-top:6px">Dark bar: ability now. Light bar: room to grow.</div>"""
    stats = f"<h3>Season stats</h3>{player_stats_html(league, p.id)}" if with_stats else ""
    extra = f"""
    <h3>Combine</h3>{fact_grid(combine)}
    <h3>Personality</h3>{fact_grid([(k, fmt.trait(v)) for k, v in traits])}
    """
    # part: "bio" or "ratings" (ratings, combine, personality) for the player card's columns
    # (Oct 23: the card opens in its own window, three columns so it fits without scrolling).
    if part == "bio":
        return head
    if part == "ratings":
        return ratings + extra
    return head + ratings + stats + extra


# ---------------------------------------------------------------------------
# Roster moves: counts and warnings, and the list of moves
# ---------------------------------------------------------------------------

def _pill(value, label, tip="", kind=""):
    t = f' title="{escape(tip)}"' if tip else ""
    return f'<span class="stat-pill{" " + kind if kind else ""}"{t}><b>{value}</b> {escape(label)}</span>'


def roster_counts_html():
    """The team's roster counts as stat pills, for the toolbar (Gemini's Step 2, Oct 25)."""
    league = state.league
    tid = state.team_id
    if tid == FREE_AGENTS:
        waived = len(league.waivers)
        pills = _pill(len(league.free_agents()), "Free agents",
                      "Free agents with a red tag are hurt: nobody signs them until they heal.")
        if waived:
            pills += _pill(waived, "On waivers", "Waived this week: they become free agents if nobody claims them.")
        return f'<div class="stat-pill-row">{pills}</div>'
    n53 = len(league.team_players(tid))
    nps = len(transactions.practice_players(league, tid))
    nres = len(transactions.reserve_players(league, tid))
    if transactions.in_camp(league):
        limit = transactions.roster_rules.CAMP_LIMIT
        pills = (_pill(f"{n53}/{limit}", "Camp roster",
                       f"Final cuts come after the last preseason game: {transactions.ROSTER_SIZE} make the team, "
                       f"then practice squads ({transactions.PRACTICE_SQUAD_SIZE}) are signed.")
                 + _pill(nres, "Injured reserve"))
    else:
        size = transactions.ROSTER_SIZE
        pills = (_pill(f"{n53}/{size}", "Active roster", "The 53-man roster",
                       "is-good" if n53 == size else "is-warn")
                 + _pill(f"{nps}/{transactions.PRACTICE_SQUAD_SIZE}", "Practice squad")
                 + _pill(nres, "Reserve lists", "Injured reserve and PUP")
                 + _pill(f"{league.ir_returns.get(tid, 0)}/{transactions.IR_RETURNS}", "IR returns used",
                         "Players brought back from injured reserve this season (the NFL allows 8)"))
    return f'<div class="stat-pill-row">{pills}</div>'


def roster_notice_html():
    """Under the toolbar, for your team: anything that needs a move and any
    moves your staff made when you simmed ahead."""
    league = state.league
    tid = state.team_id
    if tid == FREE_AGENTS or tid != league.user_team_id:
        return ""
    parts = []
    staff = getattr(league, "staff_moves", None) or []
    if staff:
        items = "".join(f"<li>{escape(_move_text(t))}</li>" for t in staff)
        parts.append(f'<div class="notice" style="margin-bottom:6px"><b>Your staff made these moves</b> so your '
                     f'team could take the field (you simmed ahead):<ul style="margin:4px 0 0 18px">{items}</ul></div>')
    if not cutdown.step(league) and not cutdown.results_showing(league):     # (cut-down day's are on its own page)
        items = "".join(f"<li>{escape(league.player(r['pid']).position)} {escape(league.player(r['pid']).name)}: "
                        f"{'he is yours' if r['won'] else escape(r['why'])}</li>" for r in cutdown.recent_results(league))
        waiting = [league.player(c["pid"]) for c in (league.claims or {}).get("list", ())]
        if items:
            parts.append(f'<div class="notice" style="margin-bottom:6px"><b>Your waiver claims:</b>'
                         f'<ul style="margin:4px 0 0 18px">{items}</ul></div>')
        if waiting:
            parts.append(f'<div class="notice" style="margin-bottom:6px"><b>Claims in, settled when the week is played:'
                         f'</b> {escape(", ".join(f"{p.position} {p.name}" for p in waiting))}</div>')
    warnings = transactions.roster_warnings(league, league.injuries, tid) if season.user_moves_open(league) else []
    if warnings:
        # Folded to one line so the table gets the screen; the Home page lists the
        # same items with buttons (layout research, Oct 21).
        items = "".join(f"<li>{escape(w)}</li>" for w in warnings)
        parts.append(f'<details class="notice" style="margin-bottom:6px"><summary style="cursor:pointer"><b>Roster to-do ({len(warnings)})'
                     f'</b>: click to show (also on the Home page, with buttons). Click a player for his moves.'
                     f'</summary><ul style="margin:4px 0 0 18px">{items}</ul></details>')
    return "".join(parts)


def _move_text(t):
    league = state.league
    p = league.player(t["pid"])
    team = league.team(t["team"]).abbrev if t["team"] else ""
    note = f" ({t['note']})" if t.get("note") else ""
    return f"{t['when']}: {team} {t['move'].lower()} {p.position} {p.first_name} {p.last_name}{note}"


def moves_html():
    """Every roster move this season, newest first (your team's, or every
    team's from the Free agents view)."""
    league = state.league
    tid = state.team_id
    rows = [t for t in reversed(league.transactions) if t["season"] == league.season
            and (tid == FREE_AGENTS or t["team"] == tid)]
    if not rows:
        return '<div class="legend">No roster moves yet this season.</div>'
    lines = []
    for t in rows[:600]:
        p = league.player(t["pid"])
        team = league.team(t["team"]).abbrev if t["team"] else ""
        lines.append(f'<tr><td>{escape(t["when"])}</td><td>{team}</td><td>{escape(t["move"])}</td>'
                     f'<td><span class="pos-tag" style="{theme.position_style(p.position)}">{p.position}</span> '
                     f'<a class="plink" href="/player/{p.id}">{escape(p.name)}</a></td>'
                     f'<td class="legend wrap">{escape(t.get("note") or "")}</td></tr>')
    title = "Every team's roster moves" if tid == FREE_AGENTS else f"{league.team(tid).name}: roster moves"
    return (f'<h3 style="margin-top:0">{escape(title)}, {league.season}</h3>'
            f'<table class="ledger-table"><thead><tr><th>When</th><th>Team</th>'
            f'<th>Move</th><th>Player</th><th>Note</th></tr></thead>'
            f'<tbody>{"".join(lines)}</tbody></table>')


# ---------------------------------------------------------------------------
# The tab
# ---------------------------------------------------------------------------

def build_roster_tab():
    """Builds the Roster tab. Returns a function that refreshes it."""
    league = state.league
    today = date(league.season, 9, 1)

    if not hasattr(state, "roster_group"):
        state.roster_group = GROUPS[0]

    # ---- Toolbar: the counts as stat pills, then the filters (Gemini's Step 2,
    # Oct 25: one white strip instead of loose rows on the background) ---------
    group_tip = ("Roster: the 53 who can play (up to 90 in training camp, until final cuts after the "
                 "preseason). Practice squad: 16 who practice and can be promoted or elevated for a game. "
                 "Reserve lists: injured reserve and PUP. Moves: every signing, release and injured "
                 "reserve move this season.")
    with ui.element("div").classes("w-full px-8 pt-3"):
        with ui.element("div").classes("page-toolbar"):
            @ui.refreshable
            def counts():
                ui.html(roster_counts_html(), sanitize=False)
            counts()
            with ui.element("div").classes("toolbar-group"):
                with ui.toggle(GROUPS, value=state.roster_group, on_change=lambda e: set_filter(group=e.value)) \
                        .props("no-caps unelevated toggle-color=green-10 color=white text-color=grey-9"):
                    # (A short wait before the tip shows, so it doesn't sit over the table after a click.)
                    ui.tooltip(group_tip).props("delay=700")
                ui.toggle(["All", "Offense", "Defense", "Special teams"], value=state.unit,
                          on_change=lambda e: set_filter(unit=e.value)) \
                    .props("no-caps unelevated toggle-color=green-10 color=white text-color=grey-9")
                position_select = ui.select(["All positions"] + POSITION_ORDER, value=state.position,
                                            on_change=lambda e: set_filter(position=e.value)) \
                    .props("dense outlined options-dense").classes("w-44")
                ui.html('<span class="key"><span class="starter-dot">●</span> Starter on the depth chart '
                        '<span class="captain-star">★</span> Captain</span>', sanitize=False)
                if state.team_id == league.user_team_id:
                    with ui.toggle({False: "I run my practice squad", True: "Staff runs it"},
                                   value=transactions.staff_runs_practice_squad(league),
                                   on_change=lambda e: set_ps_staff(e.value)) \
                            .props("no-caps unelevated dense toggle-color=green-10 color=white text-color=grey-9"):
                        ui.tooltip(
                            "You: your moves are never overridden, but whatever you leave undone your staff "
                            "finishes when the week is simmed (fills empty spots, moves injured players to the "
                            "practice squad injured list, calls players up when you're short on game day). "
                            "Staff: your staff also swaps in better young players now and then, elevates "
                            "players for depth, fills open spots on your 53, and when injuries leave a position "
                            "thin signs or promotes a player for now and lets a spare player at another position "
                            "go, like an AI team. Injured reserve, activations and other cuts stay yours.") \
                            .props("delay=700")

                if state.team_id == league.user_team_id and transactions.in_camp(league) and not cutdown.step(league):
                    with ui.toggle({False: "I handle cut-down day", True: "Staff handles it"},
                                   value=not cutdown.stops_for_you(league),
                                   on_change=lambda e: set_cutdown_staff(e.value)) \
                            .props("no-caps unelevated dense toggle-color=green-10 color=white text-color=grey-9"):
                        ui.tooltip("You: the calendar stops after the last preseason game for your cuts to 53, waiver "
                                   "claims and practice squad. Staff: your staff does all of it and the season goes "
                                   "straight on to week 1 (it puts in no waiver claims).").props("delay=700")

        # ---- Your roster: staff requests, the to-do, moves your staff made ----
        @ui.refreshable
        def notices():
            requests = season.staff_requests(league) if state.team_id == league.user_team_id else []
            if requests:
                # Your staff checks in before a bigger-than-normal move (Blake: no surprise cuts).
                with ui.element("div").classes("notice").style("margin-bottom:6px"):
                    ui.html("<b>Your staff wants to check with you first</b> (nothing happens until you "
                            "answer; unanswered requests are dropped when the week is played):", sanitize=False)
                    for i, r in enumerate(requests):
                        with ui.row().classes("items-center gap-2 mt-1"):
                            ui.label(r["why"])
                            ui.button("Approve", on_click=lambda i=i: answer(i, True)) \
                                .props("no-caps unelevated dense color=green-10")
                            ui.button("Decline", on_click=lambda i=i: answer(i, False)) \
                                .props("no-caps outline dense color=green-10")
            html = roster_notice_html()
            if html:
                ui.html(html, sanitize=False)
        notices()

    # ---- Table and report ----------------------------------------------
    with ui.row().classes("w-full px-8 pb-3 gap-5 no-wrap items-start"):
        table = ui.table(rows=[], columns=COLUMNS, row_key="id",
                         pagination={"rowsPerPage": 0, "sortBy": "pos"}) \
            .props("flat dense virtual-scroll hide-bottom") \
            .classes("roster-table").style("flex: 1 1 0; min-width: 0; height: calc(100vh - 230px)")
        add_table_slots(table)
        table.on("rowClick", lambda e: select_player(e.args[1]["id"]))
        moves_box = ui.element("div").classes("report px-6 py-5") \
            .style("flex: 1 1 0; min-width: 0; height: calc(100vh - 230px); overflow-y: auto")
        with moves_box:
            @ui.refreshable
            def moves_view():
                ui.html(moves_html(), sanitize=False)
            moves_view()

        # The docked player report (Gemini's Step 2: a header band, and a framed prompt when empty).
        # Hidden on the Moves view, which then takes the full width.
        report_box = ui.element("div").classes("report inspector px-6 py-5") \
            .style("flex: 0 0 470px; height: calc(100vh - 230px); overflow-y: auto")
        with report_box:
            @ui.refreshable
            def report():
                p = next((x for x in league.players if x.id == state.selected_id), None)
                ui.label("Player report").classes("inspector-header")
                if p is None:
                    with ui.element("div").classes("inspector-empty"):
                        ui.label("No player selected").classes("inspector-empty-title")
                        ui.label("Click a player's row for his report and your moves here (release, injured "
                                 "reserve, practice squad...). Click his name for his full player card.")
                else:
                    ui.button("Open player card", icon="badge",
                              on_click=lambda pid=p.id: popups.show_player(pid)) \
                        .props("no-caps outline color=green-10 dense").classes("mb-2") \
                        .tooltip("Full card: bio, ratings and every season of his career stats")
                    options = season.user_options(league, p.id)
                    if options:
                        with ui.element("div").classes("move-actions"):
                            for action, label, tip in options:
                                ui.button(label, on_click=lambda a=action, pid=p.id: do_move(a, pid)) \
                                    .props("no-caps unelevated color=green-10 dense").tooltip(tip)
                    ui.html(report_html(p), sanitize=False)
            report()

    # ---- Actions --------------------------------------------------------
    def refresh():
        moves = state.roster_group == "Moves"
        table.set_visibility(not moves)
        moves_box.set_visibility(moves)
        report_box.set_visibility(not moves)        # the Moves list gets the full width
        if moves:
            moves_view.refresh()
        counts.refresh()
        players = current_players()
        starters = team_starter_ids(state.team_id)
        captains = set(league.captains.get(state.team_id, {}).values())
        cuts, keeps = set(), set()
        if state.team_id == league.user_team_id and transactions.in_camp(league) and state.roster_group == GROUPS[0]:
            cuts = {p.id for p in transactions.staff_cut_list(league, league.injuries, state.team_id)}
            keeps = transactions.camp_keeps(league)
        table.rows = [player_row(p, today, starters, captains, cuts, keeps) for p in players]
        mark_selected()
        report.refresh()
        notices.refresh()

    def answer(index, approve):
        done, msg = season.answer_staff_request(league, index, approve)
        ui.notify(msg, type="positive" if done else "warning", position="top")
        mark_changed()
        refresh()

    def set_ps_staff(value):
        league.settings["ps_staff"] = bool(value)
        mark_changed()
        ui.notify("Your staff runs your practice squad and short-term injury signings." if value
                  else "You run your practice squad (your staff only finishes what you leave undone).",
                  position="top")

    def set_cutdown_staff(value):
        league.settings["cutdown_staff"] = bool(value)
        mark_changed()
        ui.notify("Your staff will handle cut-down day: the calendar won't stop for it." if value
                  else "The calendar will stop on cut-down day for you.", position="top")
        refresh()

    def do_move(action, pid):
        if action == "claim":
            from .cutdown_page import claim_window
            claim_window(pid, refresh)
            return
        done, msg = season.user_move(league, action, pid)
        ui.notify(msg, type="positive" if done else "warning", position="top")
        if done:
            mark_changed()
            refresh()

    def mark_selected():
        sid = state.selected_id if state.selected_id is not None else -1
        table.props(f':table-row-class-fn="row => row.id === {sid} ? \'is-selected\' : \'\'"')

    def set_filter(unit=None, position=None, group=None):
        if group is not None:
            state.roster_group = group
        if unit is not None:
            state.unit = unit
            state.position = "All positions"
            options = ["All positions"] + (POSITION_ORDER if unit == "All" else theme.UNITS[unit])
            position_select.set_options(options, value="All positions")
        if position is not None:
            state.position = position
        refresh()

    def select_player(player_id):
        state.selected_id = player_id
        mark_selected()
        report.refresh()

    refresh()
    return refresh
