# Cut-down day (job: cutdown, Dec 16)

**Built.** After the last preseason game the calendar stops for your team. A "Cut-down day" page
(Team section, there only while it's needed) walks through three steps:
1. Your cuts: keep, cut, cut and want on the practice squad, or injured reserve for each player, with the cap
   saved and dead money; "Mark my staff's cuts" does it for you.
2. Waiver claims: everyone the league let go, your last man at the position, cap hit, your place in line;
   ranked claims with who you'd let go; veterans can sign at once; staff suggestions.
3. Practice squad: how the claims went, then your ranked list of 16.
Then week 1, with a results page until week 1 is played. "Let my staff finish" is there at every step. Sim
ahead stops here; a Roster switch (in camp) lets staff always handle it, with no stop. Leagues without a user
team and the tools run straight through. In-season waiver claims use the same system (who to let go, ranking).

**Where.** `engine/cutdown.py` (the steps; state in `league.cutdown`, `league.claims`, both saved),
`screens/cutdown_page.py`; `transactions.final_cuts` is now `make_final_cuts`, `final_cut_claims`,
`settle_week1_rosters`.

**Real rules and numbers used.** Under 4 seasons: waivers; 4 or more: free agent at once. Order: that year's
draft order through week 3. Claims due the next day, practice squads after. Players claimed: 44 (2017, 18
teams, most 5), 24 (2023), 27 (2025, 14 teams, most 4).

**Changes to AI teams.**
- `CUTDOWN_CLAIMS`: 0 to 5 claims a team, as in 2017 and 2025. Before, every team claimed exactly one.
- Best players are offered first. Before, they went in the order teams cut, so the first teams' cuts (yours
  first of all) were claimed far too often: 10 of 38 in one test, 1 after the fix.
- Fixed an old bug: a claimed player's contract now moves to his new team. Before, the old team was charged
  his guarantees and the new one wrote a new deal.
- A first season's waiver order is drawn by lot.

**Tests (fast games).**
- No-user leagues, 2 seeds x 3 seasons, before / after: cuts 1,149-1,212 / 1,180-1,213; claims 32 every year /
  21-40 by 12-21 teams, most 3-5; dead money by season 2.0-2.2, 7.7-8.3, 10.6-12.7% / 2.0-2.4, 6.9-7.6, 11.8-12.6%.
- User team, staff path and full user path, saved and reloaded at each step: 53 + 16, nobody over the cap, no
  player on two lists, every contract matches. AI teams 51-53 (as before).
- All three steps, the results page, the staff switch and an in-season claim clicked through in the real
  screens: no errors. A preseason save from the old code loads, stops and reaches week 1.
- `make_test_saves.py --games fast`: a user team runs straight through a season and offseason (19 saves).
- After merging `overnight-dec16`: the user paths and click-through again, same results; `screens_check.py` on
  7 saves (4 at cut-down day), 676 steps, 0 problems.

**PROVISIONAL (Blake's calls).** Claims show your place in line, not odds. Staff finishing adds no claims of its
own. Staff suggests at most 3 (`STAFF_CLAIMS`). Your own cuts come back to your practice squad first; other
teams sign in a random order. Staff fills practice squad spots you leave open. The calendar stops by default.

**Known gaps.**
- Players your staff barely knows look better than they are when you shop the top of the list: in one test the
  best 40 available averaged 57 from outside and 46.5 once on the team. That's `evaluation.py` (not changed
  here); the page warns about it. A claimed player's rating also settles at once in week 1, because the
  evaluation clock jumps 6 steps from preseason to week 1 (`_clock`, `KNOW_TICKS`). Worth a look.
- Dead money in later seasons (about 11-13% of the cap in year 3) was there before and is unchanged.
- Not run: the full scoreboard, and any check with real (not fast) games.
