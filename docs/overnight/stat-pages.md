# stat-pages (Dec 16, 2026)

**Built**
- Stats page (League > Stats): one Season picker for all four views (any finished season, or the one in progress; opens on last season until the new one has games).
  - Team summary works for past seasons too (game results come from the save's history file); adds red zone touchdown %.
  - League leaders: each list opens to the top 25; two new lists, yards allowed per target and passer rating allowed (lowest first).
  - Player stats: position filter, name search, Qualified only, Per game, Rookies only. The first click on a heading puts the most on top. New categories: Blocking, Coverage, Starts and snaps. New columns: 50+ yard field goals, net punting, interception yards, rushing first downs, fumbles.
  - Team rankings (was Team stats): Overview, Offense, Defense, Downs and red zone, Turnovers and penalties; every number has its league rank, best and worst five shaded.
- Player card: Career and Game log tabs. The log has a row per game (result, start, snaps, share of his unit's plays, his stats), missed games, the bye, season totals, home/away and wins/losses. Past seasons come from the history file. The card stays on the tab you were on when a sim redraws its window.
- Roster side panel: shows last season's line until the new season has games.
- The Stats page is drawn only while you look at it (a `lazy` hook in `main_page.py`), so it no longer slows each sim.
- `engine/stats.py`: any season's totals, totals remembered until a game is played (keyed on the games' scores, so replays in tools are safe), `QUALIFY`, `deep_stats`. New: `engine/stat_book.py` (rankings, game logs, history file reads), `screens/game_log.py`.
- `engine/sim/stats.py`, 18 added lines of recording, no dice: `gs` (on the field for his unit's first counted play), `cov_tgt/cmp/yds/td` (the man covering the target), `sk_alw`.

**Decisions**
- Sacks allowed: charged only when the man he was blocking got the sack. Charging the first man beaten on every sack gave tackles about 14 a season each; the NFL's most in 2024 was 12 (PFF, playoffs included).
- Pressures are not shown: the sim's would give a tackle about 60 a season, about what the NFL's worst allow.
- Older seasons show "-" for starts and sacks allowed and a message for coverage, never a false 0.

**PROVISIONAL (Blake)**
- Blocking and coverage numbers are exact, like public NFL stats, so they can hint at where your staff's ratings are wrong.
- Qualified minimums where the NFL has none (`stats.QUALIFY`): 25 snaps a team game for defenders, blockers and snaps; 2.5 passes thrown at him a game for coverage.
- Team summary and team windows open on last season during the offseason.

**Tests**
- Same seed, same game: one real-game season plus the whole offseason (seed 101), old code vs the new recording lines: all 15 checkpoints identical once the new fields are set aside.
- Coverage vs real (PFR 2023-25), one 2026 season: 541 targets a team (real 545-550), catch rate 68.5% (66-67%), 7.57 yards a target (7.3-7.4), cornerbacks' share 39.5% (42-45%), most targets 123 (116-119); cornerbacks with 50+ targets: 65 (72-82), middle one 7.9 yards a target (7.1-7.25).
- Starts: exactly 22 a team game. Sacks allowed, 700+ snaps: tackles 0-13, middle 6; guards mostly 0-3; 47% of sacks are charged to a blocker.
- Speed, full season: every view and category opened in 0.5 s or less in the browser, including a 0.25 s wait. With 20 seasons of made-up archive (50,400 lines): a season's table 15 ms, all leaders 66 ms.
- Old saves: the new fields stripped from a finished season and from weeks 1-4 of a season in progress; no errors, "-" and notes as intended.
- Final code: a full season plus offseason built with fast games (`make_test_saves.py`, 19 saves), no errors; `screens_check.py` on 4 real-game saves (midseason, season complete, free agency, training camp): 364 steps, 0 problems. A finished season read back from a saved file gives the same log totals and team rankings as before the save.
- After merging the medical job: real-game test saves rebuilt, `screens_check.py` on 2 saves (185 steps, 0 problems); starts 22 a team game, 532 coverage targets a team.

**Known gaps**
- The sim sends most beaten blocks to the tackles, so guards and centers are charged little. That is the sim's blocking model, not the recording.
- The history file's old games can't be opened from a log yet (look-back job); this season's can.
- Season pass attempts leave out spikes while box scores count them (as before).
- Team rankings need a season finished since the Dec 15 version.
- Not run: the full scoreboard, the realism check, and `same_results.py` itself (it would flag the new fields).
