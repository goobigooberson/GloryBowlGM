# Free agency as an event (job: fa-news, Dec 16)

**Built.**
1. Wave results window (`screens/fa_results.py`). Opens by itself after each free agency wave; the "Wave results"
   button on the Contracts page opens any wave again. It shows your offers (won or lost, with who he chose, the
   contract and why), your old players who signed elsewhere, and every signing, biggest yearly pay first.
2. Reasons come from the decision itself. `free_agency._bidding_round` already scored every offer on money, winning,
   loyalty, a starting job and a bit of feel; it now writes down what made the difference (`league.fa["choices"]`
   and `["your_offers"]`, saved). Other results: no cap room left when he went to sign, or your offer was too low.
3. Contract news for all 32 teams (`engine/news_contracts.py`, words in `engine/news_contract_words.py`): signings,
   re-signings, extensions, franchise tags, fifth-year options, long deals after a tag, and a tracker after each
   wave. Bitter has bits from insiders, teams, players and fans. New "Contracts and free agency" story type.
4. Offseason news has real dates now ("Free agency, first week"). Free agency moves used to be dated after the draft.

**Small hooks.** `engine/news.py`, `engine/bitter.py` (What's happening uses only the newest season's weeks),
`screens/main_page.py`, `screens/contracts_page.py`. `tools/news_check.py` and `bitter_check.py`: `--cache`
crashed on a speed-up cache that can't be saved to a file; they now drop it first.

**PROVISIONAL, for Blake.**
- The window opens by itself after every wave.
- When you lose a player you learn the team, the contract and up to two or three reasons, with "It was close" but
  no number for how close.
- `POSTS_PER_WAVE` (deals talked about on Bitter: 16 before the market, 14 on day one, then 3 to 6),
  `TRACKER_ROWS` 15, `BIG_SHARE` 10% of the cap (TV hosts weigh in), `LESS_MONEY` 3% ("turned down more money").

**Tests.**
- Same seed, same signings, with and without this change (overnight-dec16 vs this branch; fast games, 2 seasons
  and offseasons each): seed 101 with a user team making offers every wave, 30 checkpoints, and seed 202 without one,
  28 checkpoints. All 61 parts of the league identical at each (left out: the news archive and the new notes).
- `news_check` (real games, 1 season plus its offseason and 6 weeks): all automatic checks passed, 345 contract stories.
- `bitter_check` (same league): 77 bits a week in For you in season; no word-for-word repeats. 14 shapes were
  used more than 3 times in a season; the wording comes from news_trades.py, not from this job. No run without this change
  to compare with (that one crashed on `--cache`).
- For you in the offseason (one fast league, before the last merge): about 77 to 80 a "week", was 18 to 64.
- Played in the app (wave 1 with six offers out, then wave 2): the window opened by itself both times, switching
  waves and reopening from the button worked, no page errors. 2 signed, 4 lost (money 3, playing time 1).
- "No cap room left" came up in a real wave; "Offer too low" was only checked as wording.
- Save and reload: the notes and the rebuilt news are identical. Saves without the new notes load and play on.
- `screens_check` on mid-season, wave 2 and after the draft: 276 steps, 0 problems. It doesn't open the results
  window itself. Not run: the scoreboard (no game sim change) and the other realism tools.
- After the last merge (postgame, owner-goals): repeated the app play-through, save and reload, and the saves without
  the new notes, all fine. The same-seed, news, Bitter and screens checks above ran before that merge.

**Found, not changed (outside this job).**
- Your offers never get the small "starting job" credit (`ROLE_K`, 4%) that AI teams' offers get, even when he'd
  start for you. So "Playing time" can cost you a player unfairly. Worth fixing; it changes who signs where.
- A former player of yours may say yes to an offer up to 3% under his price, but the wave then drops it for being
  under his price. The window shows it as "Offer too low".
- In one test league all 44 fifth-year options were picked up and none declined; 44 is also more than one
  round's worth of players. Not checked against real NFL numbers here.

**Known gaps.**
- Saves from before this change: waves already played show the signings, but no reasons for your lost offers.
- Reasons are written down only for deals of 1% of the cap a year or more, and for every offer of yours.
