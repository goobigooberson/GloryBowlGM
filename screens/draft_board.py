# draft_board.py
# "My board": your own ranked list of draft prospects (Dec 16), in a window opened from the
# Draft page. The rules are in engine/draft_day.py (my_board, board_add, board_move...):
# whenever your staff picks for you it takes the first player on this list who's still
# there, and only then goes by its own board. Also used by the startup draft and by the
# undrafted signings after the draft.

from html import escape

from nicegui import ui

from engine import draft_day as DD

from . import popups
from . import theme
from .state import mark_changed, state


def _pos_tag(position):
    return f'<span class="pos-tag" style="{theme.position_style(position)}">{position}</span>'


def open_board(marks, changed, show):
    """The window. marks(): ids you've starred; changed(): redraw the page behind;
    show(pid): open his report (or player card)."""
    league = state.league

    def act(fn, *args):
        if fn(league, *args):
            mark_changed()
        listing.refresh()
        changed()

    def add_marked():
        order = DD.my_board(league)
        there = DD.still_there(league)
        new = [pid for pid in marks() if pid not in order and there(pid)]
        for pid in new:
            DD.board_add(league, pid)
        if new:
            mark_changed()
        ui.notify(f"{len(new)} marked player{'s' if len(new) != 1 else ''} added at the bottom." if new
                  else "Every player you've marked is already on your board (or gone).", position="top")
        listing.refresh()
        changed()

    def add_staff():
        n = DD.board_fill(league, 10)
        mark_changed()
        ui.notify(f"Your staff's best {n} who weren't on your board are added at the bottom.", position="top")
        listing.refresh()
        changed()

    def clear():
        for pid in DD.my_board(league):
            DD.board_remove(league, pid)
        mark_changed()
        listing.refresh()
        changed()

    @ui.refreshable
    def listing():
        mine = DD.my_board(league)
        staff = DD.staff_places(league)
        media = DD.media_ranks(league) if DD.has_class(league) else {}
        with ui.row().classes("w-full items-center gap-2 mb-2"):
            for label, fn, tip in (
                    ("Add my marked players", add_marked, "Everyone you've starred who isn't on your board yet"),
                    ("Add my staff's next 10", add_staff, "The best 10 on your staff's board who aren't on yours: a "
                                                          "start you can rearrange")):
                ui.button(label, on_click=fn).props("no-caps dense outline color=green-10").classes("sb") \
                    .tooltip(tip)
            b = ui.button("Clear my board", on_click=clear).props("no-caps dense flat color=red-10").classes("sb")
            if not mine:
                b.props("disable")
        if not mine:
            ui.html('<div class="legend" style="padding:10px 0">Nobody on your board yet. Select a player on the '
                    'Draft page and press <b>Add to my board</b>, or use the buttons above.</div>', sanitize=False)
            return
        grid = "display:grid;grid-template-columns:34px 46px 1fr 70px 70px 262px;gap:8px;align-items:center;"
        ui.html(f'<div style="{grid}" class="legend"><span>#</span><span>Pos</span><span>Player</span>'
                f'<span title="His place on your staff\'s board among the players left">Staff</span>'
                f'<span title="The media\'s big board">Media</span><span>Change</span></div>',
                sanitize=False).classes("w-full")
        for i, pid in enumerate(mine):
            p = league.player(pid)
            with ui.element("div").classes("edit-row w-full").style(grid + "padding:3px 0"):
                ui.label(str(i + 1)).style("font-weight:700;font-variant-numeric:tabular-nums")
                ui.html(_pos_tag(p.position), sanitize=False)
                with ui.element("div").style("min-width:0"):
                    ui.label(p.name).classes("pname").style("cursor:pointer;font-weight:600") \
                        .on("click", lambda pid=pid: show(pid)).tooltip("Open his report")
                    ui.html(f'<span class="legend">{escape(p.college or "")}</span>', sanitize=False)
                ui.label(f"#{staff[pid]}" if pid in staff else "-")
                ui.label(f"#{media[pid]}" if pid in media else "-")
                with ui.row().classes("gap-1 no-wrap"):
                    for label, place, off in (("Top", 1, i == 0), ("Up", i, i == 0),
                                              ("Down", i + 2, i == len(mine) - 1)):
                        ui.button(label, on_click=lambda pid=pid, place=place: act(DD.board_move, pid, place)) \
                            .props("no-caps dense outline color=green-10" + (" disable" if off else "")).classes("sb")
                    ui.button("Remove", on_click=lambda pid=pid: act(DD.board_remove, pid)) \
                        .props("no-caps dense flat color=red-10").classes("sb")

    def draw():
        with ui.element("div").classes("report px-6 py-4 m-4"):
            ui.html('<div class="legend" style="margin-bottom:8px">The players you want, first choice first. When your '
                    'staff picks for you ("Let my staff pick", or when it finishes the draft), it takes the top '
                    'player here who\'s still available. When nobody here is left it uses its own board.</div>',
                    sanitize=False)
            listing()
    return popups.open_window("My board", 860, draw)


def confirm(title, text, yes, go, no="Go back"):
    """An "are you sure?" box: go() runs if you press the `yes` button. (Not deleted when it
    closes: go() may still be drawing from its button.)"""
    with ui.dialog() as dlg, ui.card().classes("p-6").style("min-width:440px;max-width:560px"):
        ui.html(f'<div class="condensed text-2xl">{escape(title)}</div>'
                f'<div style="margin-top:6px;line-height:1.45">{text}</div>', sanitize=False)
        with ui.row().classes("justify-end w-full mt-3 gap-2"):
            ui.button(no, on_click=dlg.close).props("flat no-caps")

            async def ok():
                dlg.close()
                res = go()
                if hasattr(res, "__await__"):
                    await res
            ui.button(yes, on_click=ok).props("no-caps color=green-10")
    dlg.open()
    return dlg


def scouting_ends_text(league):
    """What you'd leave on the table by starting the draft now."""
    from engine import scouting as S
    b = S.budget(league)
    left = [f"{b[k][0]} {word}" for k, word in (("hours", "scouting hours"), ("interviews", "interviews"),
                                                ("visits", "top-30 visits")) if b[k][0] > 0]
    unused = (f"You still have <b>{', '.join(left)}</b> unused. " if left else "")
    n = len(DD.my_board(league))
    return (unused + "Scouting ends for good when the draft starts. "
            + (f"You have {n} player{'s' if n != 1 else ''} on your own board." if n else
               "Your own board is empty: when your staff picks for you, it will go by its own."))


def staff_finishes_text(league):
    """What "staff finishes the draft" means right now."""
    slots = DD.your_slots(league)
    n = len(DD.my_board(league))
    if not slots:
        return "You have no picks left. The rest of the draft is made at once."
    nos = ", ".join(f"#{s['pick']}" for s in slots[:8]) + ("..." if len(slots) > 8 else "")
    return (f"Your staff makes your <b>{len(slots)}</b> remaining pick{'s' if len(slots) != 1 else ''} ({nos}) and "
            "takes no trade offers. "
            + (f"It follows your board first ({n} player{'s' if n != 1 else ''} left on it), then its own."
               if n else "Your own board is empty, so it goes by its own."))
