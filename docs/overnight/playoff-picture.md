# Playoff picture, odds, spreads, power rankings (Dec 16)

## What was built
- `engine/race.py` (results only, no dice): clinched and eliminated marks, the seeds if the season ended today,
  the tiebreaker between teams on the same record in plain words, what a win this week settles. Seeding and
  tiebreakers are `playoffs.py`'s own steps.
- `engine/odds.py`: team strength, point spreads and win chances, playoff odds from week 8, power rankings,
  short previews. Strength = healthy starters' ratings as the league as a whole sees them
  (`evaluation.public_overall`, never the true or hidden ratings) plus how much better or worse than that lineup
  the team has played, opponents counted.
- `screens/race_view.py` draws the shared pieces. Screens: Standings (tags, Playoffs column, tie reasons, a Power
  rankings view), Playoffs (picture during the season, then a drawn bracket and title chances), Schedule (spread on
  every game, previews this week, the line a played game closed at), Home (spread, playoff chances with a win / a
  loss and a short preview under your game; tags in the division card).
- `season.record_game` keeps each game's spread in its box score (`"line"`), only in leagues with a team of yours.
- `tools/odds_check.py` (README updated). Its report file isn't committed.

## Decisions
- Clinching is proved, not guessed: worst case against every rival's best case, rivals who still play each other,
  ties included; in the last week every possible set of results. A tiebreak that could still go either way (net
  points, coin toss) counts against the team, so a mark can rarely come a week late, never early.
- The spreads use the league's shared view of ratings, not your staff's: one public line, and your own players
  (seen more exactly) don't skew your games.
- Playoff odds: 100 guesses at how good everyone really is x 20 seasons each, own dice, worked out once a week.
  0% and 100% are shown only when it's settled.
- Evaluation remembers each position's typical player the first time anybody asks in a season, and AI decisions use
  that. Odds therefore keep their own copy: without it, looking at a spread changed later roster moves (found and
  fixed here). Other screens that show ratings may still have this effect: not checked.

## PROVISIONAL (Blake's to change)
- Odds start in week 8 (`ODDS_FROM_WEEK`). Tags read BYE / DIV / IN / OUT instead of the papers' z / y / x / e.
- Power rankings are a view on the Standings page, not a page of their own. They can differ from Bitter's weekly
  rankings, which go by record and form (the page says so).
- What counts as a mismatch in a preview: 14 places between two units (`PREVIEW_GAP`).

## Test results
- Spreads, 12 leagues the knobs were not set on (seeds 700-711) x 3 seasons, real game sim, 9,792 games (real NFL
  2015-25 in brackets): favorites win 65.0% (66.3%), margins scatter 12.6 points (12.7), average miss 10.0 (9.8),
  average spread 4.8 (5.2), favorites beat the spread 50.5% (48.6%). Run before the last `odds.py` fix and the merge.
- Rerun on the merged code, 10 leagues x 2 seasons: 64.5%, scatter 12.4, miss 9.9. Not an independent test: its seeds
  (900-909) are among those the knobs were set on, though which teams were drafted differs.
- Spreads are a little smaller than real ones, with more near-even games (32% under 3 points, real 23%).
- Playoff odds (700-711): 40-60% chances came true 51% of the time, 75-90% chances 85%, 2-10% chances 5%; the weakest
  spot was 60-75% chances, 71%. Division and title odds fit too. 0.17 s a week typically, 0.37 s at worst, with six
  leagues running at once.
- Marks: 0 wrong in those seasons; 0 wrong in 48 made-up seasons, each finished 640 ways from every week 10-17.
- The picture's seeds and the settled odds matched the real playoff field in 18 of 18 finished seasons.
- Looking at every page's numbers each week, or never: same league after the rest of a season and 8 offseason steps
  (all 64 parts of the fingerprint; fast stand-in games). Save and reload gives the same odds, marks and previews.
- `screens_check`: 7 saves (preseason, weeks 8, 12, 16, 18, playoffs, season over), 790 steps, 0 problems; after the
  merge 3 of them again (preseason, week 18, playoffs), 339 steps, 0 problems.
- NOT run: the scoreboard and `realism_check` (no game sim or roster rule was changed), and Blake's own saves.

## Known gaps
- Each weekly preview is built from the same handful of sentence shapes; they will read alike over a season.
- Spreads don't know about coaching, weather or players listed Questionable.
- The last week's marks and the weekly odds each take 0.2-0.5 s the first time a page needs them.
- The news's own clinch stories (`news._clinches`) use a simpler rule and can come later than the tags.
