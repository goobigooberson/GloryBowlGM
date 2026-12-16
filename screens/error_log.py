# screens/error_log.py
# When something in the game breaks, this writes the details to a text file
# next to the saves (saves/error-log.txt) and puts a short note on the screen,
# so a broken button never just does nothing. The game starts without a
# terminal window, so before this the details were lost.

import traceback
from datetime import datetime

from nicegui import Client, app

from engine import saves

MAX_BYTES = 500_000       # start the file over once it's this big (the old one is kept as error-log-old.txt)
_seen = {}                # {id of an error: the error} already logged, so one error isn't written twice


def path():
    return saves.SAVES_DIR / "error-log.txt"


def write(error, doing=""):
    """Add an error's details to the file. Never raises."""
    if _seen.get(id(error)) is error:
        return
    _seen.clear()
    _seen[id(error)] = error
    try:
        from .state import state
        league = state.league
        where = f"season {league.season}, {league.stage}, week {league.week}" if league is not None else "no league open"
        f = path()
        f.parent.mkdir(parents=True, exist_ok=True)
        if f.exists() and f.stat().st_size > MAX_BYTES:
            f.replace(f.with_name("error-log-old.txt"))
        with open(f, "a", encoding="utf-8") as out:
            out.write(f"===== {datetime.now():%Y-%m-%d %H:%M:%S} ({where}){' ' + doing if doing else ''}\n")
            out.write("".join(traceback.format_exception(type(error), error, error.__traceback__)) + "\n")
    except Exception:
        traceback.print_exc()


def on_error(error):
    """Every error NiceGUI catches in a button, a timer or a page comes here."""
    write(error)
    for client in list(Client.instances.values()):
        if not client.has_socket_connection:
            continue
        try:
            with client:
                from nicegui import ui
                ui.notify(f"Something went wrong ({type(error).__name__}). The details are in {path()}: "
                          f"send that file to Claude.", type="negative", position="top", multi_line=True,
                          timeout=12000, close_button="OK")
        except Exception:
            traceback.print_exc()


def install():
    app.on_exception(on_error)
