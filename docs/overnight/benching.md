# Benching and garbage time (overnight, Dec 16, 2026)

## Garbage time (engine/sim/gameteam.py `coach_rest`, knobs `tuning.REST_*`)
- Measured from nflverse play-by-play + participation, 2021-25 (2,718 team games): real teams pull a healthy
  starting QB in 13.4% of team games. Up 24+ under 8 minutes he is out on 55-93% of drives, down 24+ about 40%,
  under 14 points almost never. Other regulars follow: on a winning team with the QB out, linemen play 56% of their
  usual snaps, receivers 27%, tight ends 29%; defenders 18-60% depending on lead and time.
- Built: at the start of every drive with a lead of 14+ either way, the staff decides who is done for the day. One
  "caution" number per team per game plus one per regular, from their own dice, so a man who sits stays down and
  comes back only if the game gets close. A regular with no healthy backup plays on. Running backs ahead keep the Oct 20 rule.
- Game / real after (8 seasons, `tools/garbage_check.py`): QBs pulled 13.4% / 13.4%; up 24+ under 4:00 78% / 76%;
  winning linemen 56 / 56, receivers 33 / 27. QBs far behind (24+) are still pulled less than real (38% / 60% under 4:00).
- Defenders used a season: 27.3 (Oct 25 measurement) -> 29.3, real 33.1. The rest of the gap is DB rotation
  (6.7 DBs a game / 7.2) and roster churn: NOT built.

## Benching (engine/benching.py, saved as `league.benching`)
- Real (2013-25, starters, weekly rosters, injury reports): healthy QBs lose the job 7.0 times a season (1-13), on 5.5
  teams; 37% start again that season. By form (passing value per dropback vs league): worst band 16% a week,
  next 5.4%, then 2.0%, above average 0.2%.
- After each regular-season week every head coach compares results with the league: QBs (passing value), RBs (yards a
  carry), linemen (times beaten), DBs (yards caught on them). A QB needs 3 starts (2 for a fill-in), two poor games of
  his last three, and a recent passer rating under 87. Then the odds weigh form, record, pedigree, pay, the gap
  to the backup as the staff sees them, a high pick waiting, and the coach's boldness. No hidden ratings.
- AI teams change their charts and the change survives roster moves; the benched man can win the job back.
  Starts over each season. No changes before the last week.
- Your team: nothing changes by itself. Your head coach's suggestion, with the reason, shows on the Depth chart
  (Make the change / Keep him in), Home and Roster (Approve / Decline); dropped when the week is played, and the same man
  isn't raised again for 3 weeks.
- News: a story and an insider's bit for every QB change, with his last games' line.
- Game / real, 6 leagues, real games (`tools/benching_check.py`): 8.3 / 7.0 QBs a season [10, 14, 3, 5, 11, 7], 5.7 / 5.5 teams,
  50% / 37% start again (38% in the run before the last tweak), worst form 14.8% / 16%. Others 7.2 / ~10 (a rough estimate).

## Sim checks, before -> after
- `scoreboard.py --suites sim` (the realism check's measures, 16 seasons), same leagues, garbage time only: points 22.86 -> 22.68
  (real 22.6), pass yards 234.0 -> 233.6 (231.6), rush yards 113.2 -> 113.3, completion 65.2 -> 65.1%. Outside the real range
  22 -> 21. Five leaderboard measures moved past 3x noise: QB hits (3, toward real), RBs with 60+ catches 5.6 -> 3.9 (real 4.6),
  #50 receptions 62.2 -> 59.7 (61.2). 100+ tackle players 51.8 -> 49.1 (54.4), inside the noise.
- After merging the night's branch: 19 outside, points 22.68, but tackle leaderboards flagged low (100+ tackles 45.2, real 54.4).
  The merge changed how test leagues 101-104 are generated (different players and coaches), so this isn't a like-for-like
  comparison; worth a look in the combined scoreboard, since resting defenders does push tackles down a little.
- Team-sport test, same league before and after garbage time: unchanged (below-average QB 11.6 / 8.0 / 4.6 wins with a stacked /
  average / weak cast -> 11.5 / 7.9 / 4.6; best QB on a bad roster 5.6 -> 5.6; Generational 8.0 -> 7.9).
- Consistency (fixed "saved" league): inside the usual spread; QB passer rating swing 6.6 -> 8.1 (real 8.1), WR yards 18 -> 13% (real 19).
- `realism_check.py` itself was not run; the scoreboard's sim suite runs the same seasons and measures side by side.

## Other tests
- Your-team path on a real-games save: suggestion, decline, approve, save and reload identical, news with no wording errors.
- Two fast lab seasons with offseasons finished clean; all 19 fast test saves were made.
- `screens_check.py` on 2 saves (one with a live suggestion), 215 steps. It first caught a crash of mine that broke the game screen
  for any save with your own team; fixed, and the suggestion box shows correctly. One problem left: a click on
  Hall of Fame "Career" timed out on one save (no server error; the same step passed on the other). Cause not found; not a page I touched.

## PROVISIONAL (for Blake)
- Garbage-time rest also applies to your team, automatically.
- Your coach only suggests; he never changes your chart.
- Rope for big contracts (8%+ of the cap), young first-rounders and a rookie waiting; coach boldness as patience (`QB_*`, `COACH_PATIENCE`).
- Non-QB benching sizes (`OTHER_*`): the real rate is an estimate.

## Known gaps
- No DB rotation; no resting starters in week 18 with the seed locked; receivers, tight ends, linebackers and
  defensive linemen are never benched; a benching doesn't carry into next season.
