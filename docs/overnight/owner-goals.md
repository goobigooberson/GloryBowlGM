# Owner goals and season report cards (Dec 16, 2026)

## Built
- `engine/owner_goals.py` (new), saved as `league.owner_goals`. Own dice, seeded per team and season.
  - Owners: name, age, year he took over, patience (own dice) and how he is with money (read from the
    staff budget he already sets). Owners can sell or hand the team to family over the years.
  - Goals: two or three each training camp. The main one follows expected wins (roster as your staff
    sees it, plus a little of last season). Others: division games, fix a bad offense or defense,
    young QB, first-round rookie's snaps, next year's payroll, fill the stadium, profit.
  - Report card after the Glory Bowl: goals, the owner's words and mood, grades (season, draft or
    startup draft, signings, contracts, trades, the last three draft classes again), recap, moments.
    Moves are graded against what the other teams got for the same pick or price, from snaps, honors
    and your staff's ratings. Hidden ratings aren't used.
- `screens/report_card.py` (new): the pop-up and the owner panels. Home (middle column), Staff and
  Finances show the owner; "Report cards" reopens any season, with a career table.
- Hooks: `season.py` (camp opens, season over, older saves), `gm.py` (firing odds), `database.py`,
  `league.py`, `home_page.py`, `main_page.py`, `staff_page.py`, `finances_page.py`.
- `tools/owner_goals_check.py` (in `tools/README.md`).

## PROVISIONAL (Blake's to change; knobs at the top of owner_goals.py)
- Goals and cards exist with "Owner can fire you" off. With it on, they move your firing odds between
  0.75x and 1.30x (`FIRE_GOAL_K`, `FIRE_PATIENCE_K`, `FIRE_RANGE`). AI GMs' odds are untouched.
- The card opens by itself once, when you press Start the offseason.
- A third goal 70% of the time (`THIRD_GOAL`); a win-now owner asks for more (`WIN_NOW_PUSH`).
- The overall grade: season 40%, draft 20%, signings 15%, trades 15%, contracts 10% (`GRADE_WEIGHTS`).
- A title-game goal only for the very best rosters (7 of 576 team-seasons).

## Tests
- Expectations and odds fitted on 576 real-game team-seasons (6 leagues x 3), then checked on 192 new
  ones (3 x 2): expected wins off by +0.06 on average, spread 2.43; every team had 2 or 3 goals; goal score
  -0.004; firing factor 1.012. Met against odds: wins 59/60%, playoffs 59/65%, division games 58/61%.
- That check had profit goals met 38% (odds 50%), so `PROFIT_STRETCH` went from 1.06 to 1.03 afterwards.
  No real-game run since.
- Same seed with this on and off, two seasons and offseasons (fast games): only `owner_goals` differs.
  The first try differed all over: grading a player stamped when your staff first saw him, which changed
  later staff views. Goals and cards now put those notes back (`_no_trace`).
- Older test saves load, get an owner and goals, and write a card. Save and reload gives the same data.
- After merging cut-down day: the on/off comparison again (same result), and the new screens opened on
  four saves, including the card and Start the offseason (27 steps, no errors; screenshots looked at
  before that merge).
- `screens_check.py` after the merge: 4 saves, 370 steps, 2 "missing link" notes on the season-complete
  save (Standings, Game summary). That save alone passed on a rerun (93 steps, 0 problems). Probably a
  slow redraw while other jobs ran; not proven.
- Not run: the full scoreboard, and real games after the last merge.

## Known gaps
- Other goals are less exact than wins: young QB met 74% at odds of 57%, rookie 79/68%, payroll 59/45%,
  top-20 defense 67/46% (11 to 44 cases each, so partly luck).
- Season grades average slightly above the middle (+0.2 spreads).
- A save loaded after midseason gets no goals until next camp, only a card.
- Goals set before today keep their old wording.
