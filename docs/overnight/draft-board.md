# draft-board (Dec 16): your own board, Draft history, compensatory picks

## Built
- **My board.** Your own ranked list of prospects (`draft_day.my_board`, `board_add/remove/move/fill`; saved in
  `league.draft["queue"]`; window in `screens/draft_board.py`). "Add to my board" on the selected player's card, a
  Mine column, a "My board (n)" button. Every pick your staff makes for you (Let my staff pick, staff finishes the
  draft, Next) takes the first player on it who's still there, then goes by the staff's own board. Works in the
  startup draft too (a player at a position that's already full is passed over). AI teams don't see it.
- **Are you sure?** before scouting ends (shows unused hours, interviews, visits) and before your staff finishes a
  draft in which you still have picks (the top bar's Next and the draft room's buttons; startup draft too).
- **Draft history** (League section, all year): `engine/draft_history.py`, `screens/draft_history_page.py`. Every
  class: who picked him, games, seasons started, honors, where he is now, and a verdict (Steal, Good pick, As
  expected, Disappointing, Bust, Too early). Side panel: steals, busts, undrafted finds, best classes, that draft's
  trades. The startup draft is listed too, without verdicts. Verdicts use results only, never ratings.
  Draft-day trades, original owners and media ranks are now kept for every draft (`league.trades["drafts"]`;
  drafts held before today don't have them).
- **Compensatory picks** (`engine/comp_picks.py`, rules at the top of the file, from Over the Cap's explanation of
  CBA Appendix V): 32 a draft at the ends of rounds 3-7, 4 a team at most. Awarded as the offseason starts, for the
  spring before. Key "2028-3-12c5" in `trades.py`; tradable like any pick on the Trades page and in the draft room.
  Shown in the draft order, the offseason report (with the reason) and Draft history; one news story a year
  (`news_comp.py`). `trades.draft_slots` is now the one place that lists a draft's picks and owners.

## Decisions
- A league's first draft has none (nobody has moved in free agency yet): 224 picks, then 256 a year.
- Left out: the special 3rd-round picks for losing minority coaches and executives (real: 1-5 a draft).
- Older saves: the first draft after today has none unless the save hasn't reached its draft phase this year.
- The class size is unchanged, so 32 fewer prospects go undrafted each year.

## PROVISIONAL (Blake)
- Verdict limits (`draft_history.py` knobs): no verdict before 2 seasons, no "Bust" before 3, a top-10 pick is never
  a "Steal", a Pro Bowl counts as 1.5 seasons started, first-team All-Pro 2 more.
- Your staff follows your board strictly, even past a need or a red flag.

## Tests
RESULTS

## Not done
- The undrafted free agent step (moved to a later round by the coordinator).
- My board has Top/Up/Down buttons, no dragging.
