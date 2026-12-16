# cutdown_page.py
# The Cut-down day page (Dec 16, 2026): the stop between the last preseason game
# and week 1. Three steps, one table at a time: your cuts to 53, waiver claims on
# everyone the league let go, your practice squad. Then, until week 1 is played,
# how it all went. The rules and the state are engine/cutdown.py. Also the small
# "claim off waivers" window the Roster page uses during the season.

from datetime import date
from html import escape

from nicegui import ui

from engine import cutdown
from engine import formatting as fmt
from engine import transactions as T
from engine.contracts import fmt_money
from engine.scale import seen
from engine.teams import ROSTER_TEMPLATE
from . import popups, theme
from .state import state, injury_code, injury_text, mark_changed

PAGE = "Cut-down day"
ORDER = list(ROSTER_TEMPLATE)
STEP_NAMES = {"cuts": "Your cuts", "claims": "Waiver claims", "squad": "Practice squad"}
STEP_TEXT = {
    "cuts": "Decide who makes your team: 53 players. Every other team makes its cuts when you make yours final.",
    "claims": ("Here's everyone the other teams let go. Players with fewer than 4 seasons are on waivers: put in a "
               "claim, and the team first in line that wants him gets him, contract included. Veterans are free "
               "agents and can sign now. Other teams can claim your cuts too. Your staff has seen much less of these "
               "players than of yours, so the ones who look best here are often not as good as they look."),
    "squad": ("Waivers are settled. List up to 16 players for your practice squad, the ones you want most first. "
              "Your own cuts come back to you first; a team that signs before you may beat you to the others. "
              "Your staff fills any spots you leave."),
}


def showing(league):
    """Is the page on the menu now? Cut-down day, and until week 1 is played."""
    return league.user_team_id is not None and bool(cutdown.step(league) or cutdown.results_showing(league))


def step_line(league):
    """One line for the top bar and Home: the step you're on and what's left of it."""
    s = cutdown.step(league)
    n = cutdown.STEPS.index(s) + 1
    if s == "cuts":
        left = cutdown.cuts_summary(league)["to_go"]
        more = f"{left} more to cut" if left else "ready to make final"
    elif s == "claims":
        k = len(cutdown.ensure_claims(league)["list"])
        more = f"{k} claim{'s' if k != 1 else ''} in"
    else:
        more = f"{len(league.cutdown['squad'])} of {T.PRACTICE_SQUAD_SIZE} listed"
    return f"Step {n} of 3, {STEP_NAMES[s].lower()}: {more}"


def _money(k):
    return "" if k is None else fmt_money(k)


def _base_row(p, today):
    """The columns every table here shares (ratings are your staff's view)."""
    league = state.league
    row = {"id": p.id, "pos": p.position, "pos_sort": ORDER.index(p.position) if p.position in ORDER else 99,
           "pos_style": theme.position_style(p.position), "name": p.name, "age": p.age(today), "exp": p.experience,
           "inj": injury_text(p.id) or "", "inj_code": injury_code(p.id),
           "inj_class": "inj-tag inj-" + injury_code(p.id).lower()}
    for key, which in (("ovr", "current"), ("pot", "potential")):
        v = seen(league, p) if which == "current" else seen(league, p, "potential")
        word = fmt.skill_word(v)
        row.update({key: v, f"{key}_word": word, f"{key}_color": theme.RATING_COLORS[word]})
    return row


def _col(name, label, field=None, align="left", **more):
    return {"name": name, "label": label, "field": field or name, "sortable": True, "align": align, **more}


BASE = [_col("pos", "Pos", "pos_sort"), _col("name", "Name"), _col("age", "Age", align="right"),
        _col("exp", "Exp", align="right", **{":format": 'v => v === 0 ? "R" : v'}),
        _col("ovr", "Overall"), _col("pot", "Potential")]


def _slots(table):
    table.add_slot("body-cell-pos", r"""<q-td :props="props"><span class="pos-tag"
        :style="props.row.pos_style">{{ props.row.pos }}</span></q-td>""")
    table.add_slot("body-cell-name", r"""<q-td :props="props"><a class="plink pname"
        :href="'/player/' + props.row.id">{{ props.row.name }}</a><span v-if="props.row.inj"
        :class="props.row.inj_class" :title="props.row.inj">{{ props.row.inj_code }}</span><span
        v-if="props.row.tag" class="cut-tag" :title="props.row.tag_tip">{{ props.row.tag }}</span></q-td>""")
    for key in ("ovr", "pot"):
        table.add_slot(f"body-cell-{key}", f"""<q-td :props="props"><span class="rating num"><span class="swatch"
            :style="{{background: props.row.{key}_color}}"></span>{{{{ props.row.{key}_word }}}}
            ({{{{ props.row.{key} }}}})</span></q-td>""")


def _table(columns, sort, height="calc(100vh - 300px)", descending=False):
    t = ui.table(rows=[], columns=columns, row_key="id",
                 pagination={"rowsPerPage": 0, "sortBy": sort, "descending": descending}) \
        .props("flat dense virtual-scroll hide-bottom").classes("roster-table") \
        .style(f"flex:1 1 0; min-width:0; height:{height}")
    _slots(t)
    return t


def _pill(value, label, kind="", tip=""):
    return (f'<span class="stat-pill {kind}" title="{escape(tip)}"><b>{value}</b> {escape(label)}</span>')


def _ptext(p):
    return (f'<span class="pos-tag" style="{theme.position_style(p.position)}">{p.position}</span> '
            f'<a class="plink" href="/player/{p.id}">{escape(p.name)}</a>')


def _main(text, fn, icon=None):
    return ui.button(text, icon=icon, on_click=fn).props("no-caps unelevated color=green-10")


def _side(text, fn):
    return ui.button(text, on_click=fn).props("no-caps outline color=green-10").style("background:#fff")


def _say(done, msg):
    ui.notify(msg, type="positive" if done else "warning", position="top")


def _drop_options(league):
    """Who you could let go, for a claim's "let go" choice: {pid: label}, least valued first."""
    out = {p.id: f"{p.position} {p.name} ({seen(league, p)})" for p in cutdown.drop_choices(league)}
    return {0: "Nobody (open roster spot)", **out}


def _default_drop(league, p):
    """Who a new claim would replace: nobody if you have a spot, else your last man at his position."""
    if T._roster_count(league, league.user_team_id) + len(
            [c for c in cutdown.ensure_claims(league)["list"] if not c.get("drop")]) < cutdown.T.roster_limit(league):
        return None
    last = cutdown.last_men(league).get(p.position)
    if last is None or T.important_reason(league, league.user_team_id, last):
        last = next(iter(cutdown.drop_choices(league)), None)
    return last.id if last else None


def claim_window(pid, done):
    """Claim a player off waivers during the season: choose who you'd let go, then put it in."""
    league = state.league
    p = league.player(pid)
    n, of = cutdown.place_in_line(league)
    cost = cutdown.price(league, pid)
    with ui.dialog() as dlg, ui.card().classes("p-6").style("min-width:460px"):
        ui.label(f"Claim {p.position} {p.name} off waivers").classes("condensed text-2xl")
        ui.label(f"Claims are settled when the week is played. You're number {n} of {of} in line: he's yours if no "
                 f"team ahead of you claims him." + (f" Cap hit this season: {fmt_money(cost)}." if cost else "")) \
            .classes("legend").style("max-width:460px")
        pick = ui.select(_drop_options(league), value=_default_drop(league, p) or 0, label="Player you'd let go",
                         with_input=True).props("outlined dense options-dense").classes("w-full mt-2")

        def go():
            ok, msg = cutdown.put_in_claim(league, pid, pick.value or None)
            _say(ok, msg)
            if ok:
                dlg.close()
                mark_changed()
                done()
        with ui.row().classes("justify-end w-full mt-3 gap-2"):
            ui.button("Cancel", on_click=dlg.close).props("flat no-caps")
            _main("Put in the claim", go)
    dlg.open()


def build_cutdown_tab(run_step, on_change):
    """Builds the page. run_step(text, fn): run a longer step of the day with the progress
    window, then redraw everything; on_change(): redraw the other pages after a small move.
    Returns a function that refreshes it."""
    league = state.league
    today = date(league.season, 9, 1)
    view = {"filter": "Everyone", "position": "All positions"}

    def position_select():
        ui.select(["All positions"] + ORDER, value=view["position"],
                  on_change=lambda e: (view.update(position=e.value), fill())) \
            .props("dense outlined options-dense").classes("w-40")

    def filter_toggle(options):
        if view["filter"] not in options:
            view["filter"] = options[0]
        ui.toggle(options, value=view["filter"], on_change=lambda e: (view.update(filter=e.value), fill())) \
            .props("no-caps unelevated toggle-color=green-10 color=white text-color=grey-9")

    def in_view(p):
        return view["position"] in ("All positions", p.position)

    box = {"table": None, "fill": None}

    def fill():
        if box["fill"]:
            box["fill"]()

    def changed(redraw=True):
        mark_changed()
        if redraw:
            fill()
            side.refresh()
        on_change()

    # ---- The top: which step, what to do, the buttons -------------------------
    @ui.refreshable
    def head():
        s = cutdown.step(league)
        with ui.element("div").classes("page-toolbar"):
            with ui.element("div").style("flex:1 1 560px; min-width:0"):
                names = list(STEP_NAMES.items())
                now = cutdown.STEPS.index(s) if s else 3
                bits = []
                for i, (_k, name) in enumerate(names + [("week1", "Week 1")]):
                    kind = "cd-step now" if i == now else "cd-step done" if i < now else "cd-step"
                    bits.append(f'<span class="{kind}">{i + 1 if i < 3 else "★"} {name}</span>')
                ui.html(f'<div class="cd-steps">{"".join(bits)}</div>'
                        f'<div class="legend" style="margin-top:4px">'
                        f'{STEP_TEXT[s] if s else "Cut-down day is over: rosters are set for week 1."}</div>', sanitize=False)
            if s:
                with ui.element("div").classes("toolbar-group"):
                    _side("Let my staff finish cut-down day", lambda: confirm.open()) \
                        .tooltip("They make the cuts you haven't made, settle the claims you've put in, and fill your "
                                 "practice squad around your list")
                    if s == "cuts":
                        _main("Make these cuts final", final_cuts, "check")
                    elif s == "claims":
                        _main("Settle the claims", settle, "gavel")
                    else:
                        _main("Sign practice squads, go to week 1", sign_squads, "groups")

    with ui.dialog() as confirm, ui.card().classes("p-6").style("max-width:480px"):
        ui.label("Let your staff finish?").classes("condensed text-2xl")
        ui.label("Your staff keeps every decision you've made here, does the rest, and moves on to week 1. "
                 "It puts in no waiver claims of its own.").classes("legend")
        with ui.row().classes("justify-end w-full mt-3 gap-2"):
            ui.button("Go back", on_click=confirm.close).props("flat no-caps")

            async def staff_does_it():
                confirm.close()
                await run_step("Your staff is finishing cut-down day...", cutdown.staff_finishes)
            _main("Staff finishes it", staff_does_it)

    async def final_cuts():
        s = cutdown.cuts_summary(league)
        if s["to_go"]:
            _say(False, f"{s['to_go']} more player{'s' if s['to_go'] != 1 else ''} must go: {T.ROSTER_SIZE} make the team.")
            return
        await run_step("Every team is making its cuts...", cutdown.submit_cuts)

    async def settle():
        await run_step("Settling waiver claims...", cutdown.run_claims)

    async def sign_squads():
        await run_step("Signing practice squads...", cutdown.finish)

    # ---- Step 1: your cuts ----------------------------------------------------
    def build_cuts():
        with ui.element("div").classes("page-toolbar"):
            side()
            with ui.element("div").classes("toolbar-group"):
                filter_toggle(["Everyone", "Staying", "Leaving", "Staff would cut"])
                position_select()
                _side("Mark my staff's cuts", lambda: (cutdown.use_staff_cuts(league), changed())) \
                    .tooltip("Adds your staff's picks to the players you've already marked; your marks stay")
                _side("Clear my marks", lambda: (cutdown.clear_plan(league), changed()))
        cols = BASE + [_col("choice", "Your decision"), _col("staff", "Your staff"),
                       _col("saves", "Cap saved if cut", "saves_k", align="right"),
                       _col("dead", "Dead money", "dead_k", align="right")]
        t = box["table"] = _table(cols, "pos")
        t.add_slot("body-cell-choice", r"""<q-td :props="props" @click.stop><span class="cd-pick"><button
            v-for="o in props.row.options" type="button" :title="o.tip" :aria-pressed="o.key === props.row.choice"
            :class="['cd-opt', o.key, o.key === props.row.choice ? 'on' : '']"
            @click="() => $parent.$emit('choose', props.row.id, o.key)">{{ o.label }}</button></span></q-td>""")
        for key in ("saves", "dead"):
            t.add_slot(f"body-cell-{key}", f'<q-td :props="props">{{{{ props.row.{key} }}}}</q-td>')
        t.on("choose", lambda e: (cutdown.set_choice(league, *e.args), changed()))

        def rows():
            from engine import contracts as C
            staff = {p.id for p in cutdown.staff_cuts(league)}
            tips = {"keep": "On your 53", "cut": "Let him go", "ps": "Cut him, but first on your practice squad list "
                    "if no team claims him", "ir": "Off the 53; he can come back after 4 games"}
            labels = {"keep": "Keep", "cut": "Cut", "ps": "Practice squad", "ir": "Injured reserve"}
            out = []
            for p in league.team_players(league.user_team_id):
                what = cutdown.choice(league, p)
                f = view["filter"]
                if not in_view(p) or (f == "Staying" and what != "keep") or (f == "Leaving" and what == "keep") \
                        or (f == "Staff would cut" and p.id not in staff):
                    continue
                r = _base_row(p, today)
                cut = C.release_preview(league, p.id) if getattr(league, "contracts", None) else None
                dead = sum(cut["dead"].values()) if cut else 0
                r.update(choice=what, staff="Would cut" if p.id in staff else "",
                         options=[{"key": k, "label": labels[k], "tip": tips[k]} for k in cutdown.choices(league, p)],
                         saves_k=cut["savings"] if cut else 0, saves=_money(cut["savings"]) if cut else "",
                         dead_k=dead, dead=_money(dead) if dead else "")
                out.append(r)
            t.rows = out
        box["fill"] = rows

    def cuts_side():
        s = cutdown.cuts_summary(league)
        pills = _pill(f"{s['keep']}/{T.ROSTER_SIZE}", "Making the team", "is-good" if not s["to_go"] else "is-warn")
        pills += _pill(s["to_go"], "More to cut", "is-warn") if s["to_go"] else ""
        pills += _pill(s["open"], "Open spots", "", "Room for waiver claims without letting anyone go") if s["open"] else ""
        pills += _pill(s["cut"] + s["ps"], "Cut") + _pill(s["ps"], "Wanted on practice squad") + _pill(s["ir"], "Injured reserve")
        if s["room"] is not None and not s["to_go"]:
            pills += _pill(fmt_money(s["room"]), "Cap room", "is-good" if s["room"] >= 0 else "is-warn",
                           "After these cuts, with every contract counted, as in week 1")
        counts = " · ".join(f"{pos} <b>{n}</b>" for pos, n in s["counts"].items())
        short = (f'<div class="cd-short">Not enough healthy players for game day: {", ".join(s["short"])}</div>'
                 if s["short"] else "")
        ui.html(f'<div class="stat-pill-row">{pills}</div><div class="legend" style="margin-top:5px">Staying: {counts}</div>'
                f'{short}', sanitize=False)

    # ---- Step 2: everyone let go, and your claims ------------------------------
    def build_claims():
        with ui.element("div").classes("page-toolbar"):
            count = ui.label("").classes("legend")
            with ui.element("div").classes("toolbar-group"):
                filter_toggle(["Everyone", "Better than my last man", "On waivers", "Free agents"])
                position_select()
        with ui.row().classes("w-full no-wrap items-start gap-4"):
            cols = BASE + [_col("last", "Your last man there", "last_sort"), _col("team", "Let go by"),
                           _col("cost", "Cap hit", "cost_k"), _col("act", "Claim or sign")]
            t = box["table"] = _table(cols, "ovr", descending=True)
            for key in ("last", "cost"):
                t.add_slot(f"body-cell-{key}", f'<q-td :props="props">{{{{ props.row.{key} }}}}</q-td>')
            t.add_slot("body-cell-act", r"""<q-td :props="props" @click.stop><button type="button"
                :class="['cd-opt', 'solo', props.row.claimed ? 'on keep' : '']"
                @click="() => $parent.$emit('act', props.row.id)">{{ props.row.act }}</button></q-td>""")
            t.on("act", lambda e: act(e.args if isinstance(e.args, int) else e.args[0]))
            with ui.element("div").classes("report inspector px-6 py-5").style(
                    "flex:0 0 370px; height:calc(100vh - 300px); overflow-y:auto"):
                ui.label("Your waiver claims").classes("inspector-header")
                side()

        def rows():
            last = cutdown.last_men(league)
            out, all_rows = [], cutdown.let_go(league)
            for r in all_rows:
                p = r["p"]
                if not in_view(p):
                    continue
                row = _base_row(p, today)
                mine = last.get(p.position)
                v = seen(league, mine) if mine else 0
                f = view["filter"]
                if (f == "Better than my last man" and row["ovr"] <= v) or (f == "On waivers" and not r["waivers"]) \
                        or (f == "Free agents" and r["waivers"]):
                    continue
                claimed = cutdown.claimed_by_you(league, p.id) is not None
                row.update(last=f"{mine.name[0]}. {mine.name.split(' ', 1)[-1]} ({v})" if mine else "None", last_sort=v, team=league.team(r["team"]).abbrev,
                           cost_k=r["price"] or 0, claimed=claimed,
                           cost=_money(r["price"]) + (f" (thru {r['through']})" if (r["through"] or 0) > league.season else ""),
                           act=("Claimed" if claimed else "Claim") if r["waivers"] else "Sign")
                out.append(row)
            t.rows = out
            w = sum(r["waivers"] for r in all_rows)
            count.text = (f"{len(all_rows):,} players let go and still available: {w:,} on waivers, {len(all_rows) - w:,} "
                          f"free agents. {len(out):,} shown.")
        box["fill"] = rows

    def act(pid):
        from engine import season
        p = league.player(pid)
        if not cutdown.can_claim(league, pid):
            done, msg = season.user_move(league, "sign", pid)
        elif cutdown.claimed_by_you(league, pid):
            cutdown.withdraw_claim(league, pid)
            done, msg = True, f"Claim on {p.name} withdrawn."
        else:
            done, msg = cutdown.put_in_claim(league, pid, _default_drop(league, p))
        _say(done, msg)
        if done:
            changed()

    def claims_side():
        n, of = cutdown.place_in_line(league)
        me = league.user_team_id
        size = T._roster_count(league, me)
        room = T._cap_left(league, me)
        ui.html(f'<div class="stat-pill-row">{_pill(f"{n} of {of}", "Your place in line", "", "The order of this year’s draft (before trades); it stays the same when you win a claim. Drawn by lot in a league’s first season.")}'
                f'{_pill(f"{size}/{T.ROSTER_SIZE}", "Active roster")}'
                f'{_pill(fmt_money(room), "Cap room", "" if room >= 0 else "is-warn") if room is not None else ""}</div>',
                sanitize=False)
        lst = cutdown.ensure_claims(league)["list"]
        if not lst:
            ui.label("No claims yet. Press Claim next to a player. Rank your claims: if two need the same roster "
                     "spot or cap room, the higher one wins.").classes("legend mt-2")
        options = _drop_options(league) if lst else {}
        for i, c in enumerate(lst):
            p = league.player(c["pid"])
            with ui.element("div").classes("cd-claim"):
                with ui.row().classes("items-center no-wrap w-full").style("gap:4px"):
                    ui.html(f'<b>{i + 1}.</b> {_ptext(p)} <span class="legend">{_money(cutdown.price(league, p.id))}</span>',
                            sanitize=False).style("flex:1; min-width:0")
                    _rank_buttons(p, lambda pid, by: (cutdown.move_claim(league, pid, by), changed()),
                                  lambda pid: (cutdown.withdraw_claim(league, pid), changed()), "Withdraw this claim")
                ui.select(options, value=c["drop"] if c["drop"] in options else 0,
                          label="Let go", with_input=True, on_change=lambda e, pid=p.id: set_drop(pid, e.value)) \
                    .props("dense outlined options-dense").classes("w-full")
        _side("Add my staff's suggestions", suggest).classes("mt-3")

    def set_drop(pid, drop):
        done, msg = cutdown.put_in_claim(league, pid, drop or None)
        if not done:
            _say(done, msg)
        changed()

    def suggest():
        picks = [(p, d) for p, d in cutdown.staff_claims(league) if not cutdown.claimed_by_you(league, p.id)]
        for p, d in picks:
            cutdown.put_in_claim(league, p.id, d.id)
        _say(bool(picks), f"Your staff added {len(picks)} claim{'s' if len(picks) != 1 else ''}." if picks
             else "Your staff sees nobody else on waivers who would clearly help.")
        if picks:
            changed()

    def _rank_buttons(p, move, remove, tip):
        for icon, label, fn in (("arrow_upward", "Move up", lambda: move(p.id, -1)),
                                ("arrow_downward", "Move down", lambda: move(p.id, 1)), ("close", tip, lambda: remove(p.id))):
            ui.button(icon=icon, on_click=fn).props(f'flat dense size=sm color=grey-8 aria-label="{label}"').tooltip(label)

    # ---- Step 3: your practice squad -------------------------------------------
    def build_squad():
        with ui.element("div").classes("page-toolbar"):
            ui.html(claims_news(), sanitize=False).style("flex:1 1 400px; min-width:0")
            with ui.element("div").classes("toolbar-group"):
                filter_toggle(["Everyone", "My cuts"])
                position_select()
        with ui.row().classes("w-full no-wrap items-start gap-4"):
            cols = BASE + [_col("team", "Let go by"), _col("act", "Your list")]
            t = box["table"] = _table(cols, "pot", descending=True)
            t.add_slot("body-cell-act", r"""<q-td :props="props" @click.stop><button type="button"
                :class="['cd-opt', 'solo', props.row.claimed ? 'on keep' : '']"
                @click="() => $parent.$emit('act', props.row.id)">{{ props.row.act }}</button></q-td>""")
            t.on("act", lambda e: list_him(e.args if isinstance(e.args, int) else e.args[0]))
            with ui.element("div").classes("report inspector px-6 py-5").style(
                    "flex:0 0 370px; height:calc(100vh - 300px); overflow-y:auto"):
                ui.label("Your practice squad list").classes("inspector-header")
                side()

        def rows():
            mine, listed = cutdown.own_cuts(league), set(league.cutdown["squad"])
            cut_by = {m["pid"]: m["team"] for m in cutdown.day_moves(league, "Waived", "Released")}
            out = []
            for p in cutdown.squad_pool(league):
                if not in_view(p) or (view["filter"] == "My cuts" and p.id not in mine):
                    continue
                r = _base_row(p, today)
                r.update(team=league.team(cut_by[p.id]).abbrev if p.id in cut_by else "", claimed=p.id in listed,
                         act="Listed" if p.id in listed else "Add", tag="YOUR CUT" if p.id in mine else "",
                         tag_tip="You cut him: he signs back with you before other teams get a turn")
                out.append(r)
            t.rows = out
        box["fill"] = rows

    def list_him(pid):
        if pid in league.cutdown["squad"]:
            cutdown.squad_remove(league, pid)
        else:
            done, msg = cutdown.squad_add(league, pid)
            if not done:
                _say(done, msg)
                return
        changed()

    def squad_side():
        lst = cutdown.wanted_squad(league)
        vets = sum(p.experience > T.PRACTICE_SQUAD_MAX_EXPERIENCE for p in lst)
        mine = cutdown.own_cuts(league)
        tip = (f"A practice squad may have up to {T.PRACTICE_SQUAD_VETERANS} players with more than "
               f"{T.PRACTICE_SQUAD_MAX_EXPERIENCE} seasons")
        ui.html(f'<div class="stat-pill-row">{_pill(f"{len(lst)}/{T.PRACTICE_SQUAD_SIZE}", "Listed")}'
                f'{_pill(f"{vets}/{T.PRACTICE_SQUAD_VETERANS}", "Veterans", "", tip)}</div>', sanitize=False)
        for i, p in enumerate(lst):
            with ui.element("div").classes("cd-claim"), ui.row().classes("items-center no-wrap w-full").style("gap:4px"):
                own = ' <span class="legend">your cut</span>' if p.id in mine else ""
                ui.html(f'<b>{i + 1}.</b> {_ptext(p)}{own}', sanitize=False).style("flex:1; min-width:0")
                _rank_buttons(p, lambda pid, by: (cutdown.squad_move(league, pid, by), changed()),
                              lambda pid: (cutdown.squad_remove(league, pid), changed()), "Take him off the list")
        _side("Staff fills the open spots", lambda: (_say(True, f"Your staff added {cutdown.use_staff_squad(league)}."),
                                                     changed())).classes("mt-3")

    # ---- How it went -----------------------------------------------------------
    def claims_news():
        """Your claims' results and which of your cuts other teams claimed, in a few lines."""
        me = league.user_team_id
        won, lost = [], []
        for r in cutdown.recent_results(league):
            why = f'{league.team(r["by"]).abbrev} claimed him first' if r["by"] else r["why"]
            (won if r["won"] else lost).append(_ptext(league.player(r["pid"])) + ("" if r["won"] else f" ({escape(why)})"))
        every = cutdown.all_claims(league)
        taken = [f"{_ptext(p)} ({league.team(tid).abbrev})" for p, tid, old in every if old == league.team(me).abbrev]
        lines = [(label, names) for label, names in (("You claimed", won), ("You missed", lost),
                                                     ("Claimed from you", taken)) if names]
        return (f'<b>Waivers are settled.</b> {len(every)} players were claimed around the league.'
                + ("" if taken else " Nobody claimed one of your cuts.")
                + "".join(f'<div class="cd-news"><b>{label}:</b> {", ".join(names)}</div>' for label, names in lines))

    def build_results():
        box["table"] = None
        me = league.user_team_id
        missed = "".join(f"<li>{_ptext(league.player(pid))}" + (f": signed by the {escape(league.team(tid).name)}" if tid else
                         ": still a free agent") + "</li>" for pid, tid in league.cutdown.get("missed", []))
        squad = " · ".join(_ptext(p) for p in T.practice_players(league, me))
        lines = "".join(f'<tr><td>{league.team(tid).abbrev}</td><td>{_ptext(p)}</td><td>{escape(old)}</td>'
                        f'<td>{p.experience or "R"}</td><td>{seen(league, p)}</td></tr>'
                        for p, tid, old in sorted(cutdown.all_claims(league), key=lambda c: -seen(league, c[0])))
        with ui.row().classes("w-full no-wrap items-start gap-4"):
            with ui.element("div").classes("report px-6 py-5").style("flex:1 1 0; min-width:0"):
                ui.html(f'<h3 style="margin-top:0">Waiver claims</h3>{claims_news()}<h3>Your practice squad</h3>'
                        f'<div style="line-height:2">{squad}</div>'
                        + (f'<h3>Wanted but not signed</h3><ul style="margin:4px 0 0 18px">{missed}</ul>' if missed else ""),
                        sanitize=False)
            with ui.element("div").classes("report px-6 py-5").style(
                    "flex:1 1 0; min-width:0; max-height:calc(100vh - 240px); overflow-y:auto"):
                ui.html(f'<h3 style="margin-top:0">Every claim in the league</h3><table class="ledger-table"><thead><tr>'
                        f'<th>Claimed by</th><th>Player</th><th>Let go by</th><th>Exp</th><th>Overall</th></tr></thead>'
                        f'<tbody>{lines}</tbody></table>', sanitize=False)

    # ---- Putting it together ---------------------------------------------------
    @ui.refreshable
    def side():
        {"cuts": cuts_side, "claims": claims_side, "squad": squad_side}.get(cutdown.step(league), lambda: None)()

    @ui.refreshable
    def body():
        box.update(table=None, fill=None)
        view["position"] = "All positions"
        build = {"cuts": build_cuts, "claims": build_claims, "squad": build_squad}.get(cutdown.step(league))
        if build:
            build()
            fill()
        elif cutdown.results_showing(league):
            build_results()

    ui.html(CSS, sanitize=False)
    with ui.element("div").classes("w-full px-8 pt-3 pb-3"):
        head()
        body()
    drawn = {"step": cutdown.step(league)}

    def refresh():
        s = cutdown.step(league)
        if s is None or s != drawn["step"]:
            drawn["step"] = s
            head.refresh()
            body.refresh()
        else:
            fill()                  # (the same step: keep the table's place, sort and filters)
            side.refresh()
    return refresh


CSS = f"""
<style>
  .cd-steps {{ display: flex; flex-wrap: wrap; gap: 6px; }}
  .cd-step {{ font: 700 16px 'Barlow Condensed', sans-serif; padding: 3px 12px; border-radius: 3px; background: #EEF1EC;
             color: {theme.INK_SOFT}; }}
  .cd-step.now {{ background: var(--turf); color: #fff; }}
  .cd-step.done {{ background: #DDEBDD; color: #1E6B34; }}
  .cd-pick {{ display: inline-flex; gap: 3px; }}
  .cd-opt {{ font: 600 14px 'Barlow Condensed', sans-serif; padding: 1px 8px; border: 1px solid #C6CFD9; border-radius: 3px;
            background: #fff; color: {theme.INK_SOFT}; cursor: pointer; }}
  .cd-opt:hover {{ border-color: #66756B; }}
  .cd-opt.on {{ color: #fff; background: #1E6B34; border-color: #1E6B34; }}
  .cd-opt.on.cut {{ background: #B23A2A; border-color: #B23A2A; }}
  .cd-opt.on.ps {{ background: #9A5B00; border-color: #9A5B00; }}
  .cd-opt.on.ir {{ background: #4A5568; border-color: #4A5568; }}
  .cd-opt.solo {{ min-width: 66px; color: {theme.INK}; }}
  .cd-opt.solo.on {{ color: #fff; }}
  .cd-news {{ line-height: 1.9; }}
  .cd-claim {{ border-top: 1px solid #E1E5E0; padding: 6px 0; }}
  .cd-short {{ color: #B23A2A; font-weight: 600; margin-top: 4px; }}
</style>
"""
