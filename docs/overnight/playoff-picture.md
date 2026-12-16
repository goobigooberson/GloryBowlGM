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
RESULTS

## Known gaps
- Each weekly preview is built from the same handful of sentence shapes; they will read alike over a season.
- Spreads don't know about coaching, weather or players listed Questionable.
- The last week's marks and the weekly odds each take 0.2-0.5 s the first time a page needs them.
- The news's own clinch stories (`news._clinches`) use a simpler rule and can come later than the tags.
