# Postgame view, and the Watch a game page (Dec 16, 2026)

## Built
- `engine/postgame.py` (new): stars, the plays that decided it, how the lead moved, injuries, the
  effect on the standings, the week's other scores, and the kept play-by-play.
- `screens/postgame.py` (new): the postgame view. It stays on Schedule > Watch a game until the week is
  simmed, and it is what every Game summary window shows (Home's "Game summary", any game link).
- Play-by-play of your own games, and of any other game you watch, is kept in the box score
  (`box["log"]`, compressed) and moves to the history file with it. Games without one (older saves,
  other teams' games) show everything else, with no Play-by-play tab.
- Schedule > Team season > "Past seasons' games": the same view for finished seasons.
- Watch a game: "Skip to" menu, keys, the other side's coordinator habits and injuries in the call panel,
  "Last game" button, "Watch another game this week". It also uses fresh league averages now (it kept
  an old copy between games).
- Hooks: `season.record_game` (3 lines), `schedule_page.py`, `popups.py`, `windows.py` (window size).
  `engine/sim/` is unchanged.

## Numbers
- Size: 23 of your games in a season, 175 KB, about 7.6 KB a game, 4% on top of the box scores.
- Chance to win: fitted to 123,505 real snaps (nflverse 2023-25). Log loss .483, nflverse's own .480.
- Stars over 285 games: first star QB 105, RB 63, edge 42, LB 27, WR 19; 84% of stars on the winning team.

## PROVISIONAL (knobs at the top of engine/postgame.py)
- Showing chance-to-win percentages. Five deciding plays. Three stars, and their weights.
- Play-by-play also kept for other teams' games you watch. Playoff-seed talk starts in week 8.
- Keys: Space pause/resume, N next play, numbers pick a call, Enter the coach's call.
- Skip to: next score, my next drive, halftime, 4th quarter, last 5 minutes (staff calls the plays).

## Open
- **A watched game doesn't always match the simmed one.** From the trade deadline on, 9 of 11 of your
  games matched; weeks 10 and 11 didn't. Cause: `transactions.elevations_for_game` seeds its dice with
  `len(league.transactions)`, which grows as the week's games are recorded, so playing order changes who
  gets called up. It was like this before. With the seed tied to the week (tried in a test only) all 14
  of 14 matched. Not changed: it isn't this job's file and it changes results.
- Simming also runs your staff's minimum roster fix first; watching doesn't.
- Saving and reloading: your next game came out the same from memory and from the reloaded save in 7 of
  7 weeks. One earlier week 14 try, before merging the night's work, did differ; it didn't come back in
  two reruns on the merged code, and the cause wasn't found.
- **The same save no longer sims the same way twice** since commit `c180ecd` (trainer and strength coach),
  even with `PYTHONHASHSEED=0`. Simming 3 weeks from the trade-deadline test save: identical every time on
  this branch before the merge and on `329d504` and `aabee1b`; different on `c180ecd` and
  `overnight-dec16`. The line responsible wasn't found. Not this job's code, so not changed.
- Not built: the opponent's personnel before you call a defense, and a fix for the star next to Prevent.
  Both need edits in `engine/sim/game.py` and `playcalling.py`; the permission check blocked them.
