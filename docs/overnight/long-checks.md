# Long checks: how the league holds up over a long career (Dec 16, 2026)

**Short answer:** it holds up. 4 startup-draft leagues with real games (one 30 seasons, three 10) and 3 fast-game leagues of 30 seasons ran without a
crash. Scoring, leaders, money, ages and crowds are as steady in season 30 as in season 5. The one big miss is that teams don't stay good or bad long
enough. Long saves got slow in the news; fixed.

Measured on the code as of `729b2b4` (before tonight's merges), so benching, medical, rookie-contract etc. changes are NOT in these numbers (awards_check ran later, with
medical, stat pages and cut-down day in). "Real" =
nflverse 2006-2025 unless noted. "Carry over" = correlation (0 = none, 1 = total).

## What drifts from the real NFL, most important first
1. **Teams' fortunes don't last (balance, not changed).** Next-year carry-over of wins is better than October's 0.16 but still low, and after that the
   real NFL keeps a memory the game doesn't have. 60 seasons with real games:

   | | game | real |
   |---|---|---|
   | point difference a game, 1 sd, all seasons (range by season) | 5.2 (4.0-6.9) | 6.25 (4.8-7.3) |
   | wins, 1 sd | 2.9 | 3.3 |
   | wins carry over 1 / 2 / 3 / 5 years | 0.25 / 0.08 / 0.03 / -0.02 | 0.35 / 0.28 / 0.16 / 0.12 |
   | point difference carries over 1 year | 0.29 | 0.42 |
   | playoff teams back next year | 54% | 54% |
   | regulars (top 22 by snaps) who played for the team last year | 65% | 72% |
   | same main quarterback as last year | 55% | 62% |
   | teams missing 10 playoffs in a row | 0 in all 7 leagues | 1.7 |
   | different champions in 10 years | 7-9 (4 leagues) | 7.5 |

   The teams' true strength (ratings, no luck) carries over 0.48 after one year, 0.18 after two, nothing after three. Likely causes: too many players
   change teams (the known 31% / 20.5% gap), and nothing lasting makes one club better run than another: hiring, spending and drafting even out within
   three years. The spread target (about 6) isn't reached and doesn't grow with time (table below). Suggestion: fix the player turnover first and
   re-measure (tonight's free agency job touches it). If that isn't enough, give clubs a slow-moving quality of their own. That second part is Blake's
   call.
2. **Rare dead-money collapse leaves an AI team over the cap all season (bug-like, not changed).** Fast league 401, 2042: Houston had 56% of the cap
   in dead money, its drafted rookies pushed it $15M over, and it stayed over until the next league year (6% over in week 1). 1 team-season in 4,800.
   The year before, its dead money was already 31%, and the cap rose only 2.6%. Over 35% dead money: 7 of 480 team-seasons in the kept saves (highest
   49%). Likely cause: the last-resort moves (restructures, cuts) keep pushing money into next year and only void years have a brake. Suggestion: a brake on
   all pushed money once a team's next-year dead money passes about 30%.
3. **AI teams go slightly over the cap when camp opens, about once a year.** Filling the roster to 90 happens after the last cap check, so a team sits
   $0.04M-$12M over until the first preseason week's check. No visible harm (always fixed within a week, except the case in 2). The trade check's 24
   "over the cap" steps look like the same thing.
4. **Defensive leaders.** Season sack leader averages 16.8 (real 20.1) and reached 20 in 5 of 60 seasons; the 30-season record is 20 and the career
   record 149 (real 22.5+ and 200). The tackle leader is right on average (187 / 183) but passes 200 in 14 of 60 seasons (wanted: very rare); the
   career tackle record reached 2,225. Most interceptions thrown: 20.5 / 17.2 (benching bad passers should help). All three were there before and
   don't grow with time.
5. **The top end thins out in the first 10-15 years.** Players shown 70+: 168 in seasons 2-4, 134 by 8-10, 101-115 after 15. 80+: 24 to 16. Starters'
   average stays 60-61, so the league isn't getting worse, only flatter. New leagues start with a few more stars than the draft can keep up. Judgment
   call: start with fewer, or draft a few more.
6. **Head coaches get much better after the start.** True ability averages 54-57 in a new league, 72-76 from season 10 on (2 leagues looked at).
   Offensive coordinators rise too (55 to 66), pro personnel directors fall (57 to 47), the other jobs move under 10. A new league starts with
   ordinary head coaches and needs about 10 years to sort the good ones out. Suggestion: create them sorted, as players are.
7. **Fame takes 10 years to fill up.** Players with fame 80+: 0 in season 1, 11 by 8-10, 24 by 26-30; fame of the 50 best players 38, then 47, then
   56-60 from season 5 on. It levels off and doesn't leak away later.
8. **Veterans:** 9+ seasons 10-12% of week-1 rosters from season 8 on (real 8%; accepted in October).
9. **Short rosters:** 3-7 AI teams start week 1 at 51-52 players because they're at the cap (real: none). Steady.
10. **A starting-quality QB sometimes goes unsigned**: rated 75-76, aged 25 and 30, in 2 of 15 midseason saves, while teams started QBs rated 27-44
    with no cap room. Other unsigned players rated 50+ are nearly all K, P and LS, which is right.

## Season by season (4 leagues, real games; after season 10 it's one league)
| season | 1 | 2-4 | 5-7 | 8-10 | 11-15 | 16-20 | 21-25 | 26-30 | real |
|---|---|---|---|---|---|---|---|---|---|
| points a team a game | 22.9 | 22.9 | 23.0 | 23.3 | 23.3 | 22.8 | 23.3 | 22.8 | 22.6 |
| passing leader | 4,792 | 4,723 | 4,826 | 5,080 | 5,033 | 4,640 | 4,947 | 4,780 | 4,963 |
| rushing leader | 1,850 | 1,622 | 1,719 | 1,656 | 1,676 | 1,653 | 1,744 | 1,753 | 1,710 |
| receiving leader | 1,676 | 1,712 | 1,620 | 1,746 | 1,649 | 1,655 | 1,737 | 1,718 | 1,811 |
| sack leader | 15.9 | 16.3 | 17.6 | 17.8 | 16.6 | 16.2 | 15.9 | 15.9 | 20.1 |
| point difference, 1 sd | 5.1 | 5.2 | 5.5 | 5.4 | 5.2 | 4.9 | 5.0 | 5.0 | 6.25 |
| wins carry over 1 year | - | 0.22 | 0.28 | 0.21 | 0.28 | 0.23 | 0.25 | 0.30 | 0.35 |
| players 70+ / 80+ | 154 / 25 | 168 / 24 | 156 / 21 | 134 / 17 | 115 / 15 | 106 / 19 | 111 / 16 | 101 / 16 | - |
| average age | 25.5 | 25.9 | 26.4 | 26.6 | 26.4 | 26.4 | 26.5 | 26.6 | - |
| cap, $M | 301 | 341 | 430 | 520 | 752 | 921 | 1,294 | 1,937 | about +7% a year |
| dead money, week 1 | 3% | 11% | 15% | 15% | 14% | 15% | 14% | 14% | - |
| cap room, middle team, week 1 | 3.4% | 1.3% | 0.8% | 0.8% | 0.7% | 0.5% | 0.7% | 0.9% | not checked |
| unsigned players | 270 | 273 | 274 | 276 | 276 | 281 | 281 | 275 | - |
| fame 80+ | 0 | 1 | 2 | 11 | 12 | 19 | 23 | 24 | - |

Team finances don't drift in 30 years: revenue 2.70-2.72x the cap, profit 0.5x, crowd 68,000-69,000.

## Speed and save size (30-season league, real games)
| seconds | season 1 | 10 | 20 | 30 | season 30 after the fixes |
|---|---|---|---|---|---|
| sim a week | 1.3 | 1.2 | 1.3 | 1.2 | same |
| Home's news, first look after loading | 1.7 | 1.6 | 2.8 | 3.7 | 3.3 |
| Home's news, each week after that | - | - | - | 2.3 | 1.9 |
| Bitter, first look after loading | 0.06 | 1.0 | 2.2 | 4.2 | 2.7 |
| Bitter, each week after that | - | - | - | 3.8 | 0.13 |
| Bitter, back from last season to this one | - | 2.2 | 4.1 | 7.3 | 2.0 |
| load / save | 0.1 / 0.3 | 0.7 / 1.2 | 1.6 / 1.2 | 2.5 / 1.7 | 2.1 / 1.7 |
| save file, MB | 7 | 40 | 77 | 114 | 89 |

Every other page's data takes under 0.7 s in season 30 (record book 0.6, all else under 0.2). The history file with old box scores is 132 MB by then.
Next biggest in the save: the news archive (22 MB) and players, mostly retired (20 MB).

## Fixed (each its own commit)
- **Bitter and Home's news** redid all finished seasons every week. Now worked out once; what they show is identical (compared word for word on saves
  from seasons 1, 10 and 30).
- **Saves:** finished seasons' signings (4,000 a year) are packed. Old saves load; loading gives back the same league. A save made from now on can't
  be opened by an older version of the game.
- **Tools that had stopped working:** `gm_check` (void years) and `awards_check` (couldn't keep its leagues).
- **New:** `tools/career_check.py` (run / report / time / real), `tools/real_career.json`, README section.

## The out-of-date checks, rerun (what moved from current-state.md)
- **awards_check** (12 seasons): MVP QB 75%, RB 25%. Over the 144 seasons of all long leagues: **QB 71%, RB 29%** (real 85 / 15), so "RB MVPs rare"
  (94% QB) is out of date and now reversed (34% RB in this check's own leagues, 26% in hof_check's). Offensive Player of the Year RB 53 / WR 31 / QB 17 (real 50 / 15 / 35). Pro Bowl replacements 26 (was 28;
  real 40+).
- **trade_check** (6 leagues x 3): 58.2 trades a league year (was 52.1; real 59.8). Star trades (10%+ of the cap) 1.0 (was 0.5; real 1.8). 1 illegal
  of 1,048 (was 0 of 937). Two later firsts for a team's next one: accepted 52 of 732 (want none).
- **gm_check** (6 x 16): GM changes 4.46 a year (4.52; real 4.54), head coaches 7.01 (6.78; real 6.6-6.9). Dead money 15.4% (real 13.2%; its last
  report said 11.0%, before void years). Own-player spending still swings opposite from year to year.
- **draft_check** (6 x 22): picks 1-5 start 94% (93), round 1 84% (78), draft-day trades 22 (21.1), WRs 26.2 (25.7; real 28.6), K/P 2.2 (1.6; real
  3.9). Nothing got worse.
- **hof_check** (4 x 22): 4.3 inductees a year (was 3.9; real 4.5-5), first ballot 32% (32%), DBs 13% (11; real 19), RBs 18% (20; real 13).
- **finance_check** (3 x 5): revenue 2.64x (2.63), profit **0.40x (was 0.48;** real 0.45-0.50), ticket $162, crowd 68,364, teams losing money **10%
  (was 4.8%)**, mostly the first two seasons; about 0.5x after that. Top team 1.45x (real 1.86).
- **team_sport_test** (league 101, 160 games): below-average QB with stacked / average / weak cast 11.6 / 8.0 / 4.6 wins, best QB 12.9 / 8.2 / 5.1,
  great QB on a bad roster 5.6, Generational 8.0. The two QBs look too close, but that's one pair of players and +/-0.7 wins of luck: over 1,662 QB
  seasons, QBs shown 80+ run +7.9 in passer rating and +3.6 points a game, those under 55 -7.3 and -3.5, and passer rating repeats year to year
  0.30-0.35 (real 0.35). Quarterbacks matter as they should.
- **consistency_test**: matches as before; QB yards per attempt 0.47 / 0.63 and passer rating 6.4 / 8.1 still a bit too steady, WR yards 13% / 19%.

## How it was tested, and limits
After the last merge of `overnight-dec16` (a7aee0b), on the merged code:
- `same_results.py --ref overnight-dec16`, 2 leagues x 2 seasons: identical at every checkpoint. An earlier run said "different", because
  `overnight-dec16` had gained new jobs that weren't in this branch yet; this run compares only these changes.
- Home and Bitter, old code against new: word for word the same in seasons 1, 10 and 30, three weeks each.
- Old-format saves from seasons 1, 10 and 30 load; saved and loaded again (twice) the signings and contracts are the same.
- `screens_check.py` on midseason, season complete and a season-30 save: 309 steps, 0 problems. Home and Bitter looked at in season 30.
- **Not run:** full scoreboard, realism_check, integration_check, news_check, bitter_check. The long-career numbers were not repeated on tonight's
  combined code. Worth doing once the jobs are in: `python tools/career_check.py run --real 302,303,304`.
- After season 10 the real-game column is one league, so single numbers there are noisy. No team was run by a human.
