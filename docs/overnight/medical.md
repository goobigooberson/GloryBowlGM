# Medical: trainer and strength coach effects, Medical page (Dec 16, 2026)

## Built
- `engine/medical.py` (new): what the head trainer and strength coach do, games missed this season,
  and everything the Medical page shows. Each effect is measured against the league's 32 people in
  the job and scaled so the 32 teams average exactly 1.
  - Trainer (Rehab): time missed, and setbacks (aggravated, re-injured). One-game injuries stay one
    game, season-enders stay season-enders.
  - Strength coach (Conditioning): pulled and torn muscles (`injuries.MUSCLE`), in games and camp.
- Hooks: `injury_report.py`, `injuries.spared`, `season.py`, `sim/game.py` (4 lines), `sim/gameteam.py`
  (2 lines), `tools/lab.py`, `tools/simlab.py`.
- `league.games_missed` (new, saved): games each player missed per team. Older saves: worked out from
  the injury history (test save at season's end: 4,018 worked out, 4,003 counted).
- `screens/medical_page.py`: Team > Medical. Injured players (status, expected return, reserve-list
  rules, re-injury risk, games missed), players just back, totals against the league, the two staff
  members by reputation. Other teams are view only.
- `tools/medical_check.py` (effects on vs off), `docs/research/medical_research.py` (real teams).

## How big is real? (nflverse 2013-2025, what carries over to a team's next season)
Muscle injuries 23% (6-16% as a share of the team's injuries), games missed per injury 0-5%, comebacks
gone wrong too noisy to say. This includes turf, roster age and reporting habits, so it's a ceiling for
one person. Published: single teams had 0.6-5.7% of the NFL's 2008-2020 hamstring injuries (abstract only).
No study found that isolates one trainer or strength coach.

## PROVISIONAL (knobs at the top of medical.py; 0 switches one off)
- Per spread of staff quality: time missed 5%, setbacks 15%, muscle injuries 10%.
- Re-injury words: cutoffs `RISK_PLAYING`, `RISK_BACK`. They use real rates by body part and leave out
  your own trainer's effect (it would give away his true rating).
- Questionable, Doubtful and concussion players show no timetable, as elsewhere in the game.

## Results: 24 real-game seasons each way, same 12 leagues (+/- = luck in the average)
| A regular season | Staff on | Staff off |
|---|---|---|
| Game-costing injuries (setbacks separate) | 759.2 +/- 5.5 | 756.6 +/- 5.1 |
| Muscle injuries | 239.2 +/- 3.6 | 239.4 +/- 2.8 |
| Setbacks | 92.6 +/- 2.3 | 91.1 +/- 2.5 |
| Player-games missed | 4,268 +/- 40 | 4,316 +/- 45 |
| Average length, weeks (season-enders as 20) | 6.10 | 6.15 |
- Lengths: one-game injuries 242 vs 233, 2-3 games 212 vs 220. Part of that is real, not luck: a good
  trainer turns some two-game injuries into one, and a bad one never stretches a one-gamer.
- Best vs worst eighth of trainers: 126 vs 140 player-games missed, 2.3 vs 3.8 setbacks (effects off:
  137 vs 136, 2.7 vs 3.0). Strength coaches: 6.4 vs 8.5 muscle injuries (off: 7.2 vs 7.6).
- The larger run (96 made-up-game seasons each way) agrees on the totals: 799.0 vs 798.7 injuries, 5.70
  vs 5.70 weeks. It puts the staff gaps lower, and is the better guide to them: trainers 133 vs 138 games
  missed and 2.9 vs 3.4 setbacks; strength coaches 7.4 vs 8.6 muscle injuries.
- Screens check on 4 saves: 353 steps, 0 problems. The page's last touch-up (ranks, offseason tags) was
  checked after it on 2 saves, Medical page only. Same seed gave the same league twice (fast games, one
  season and offseason). Save and reload keeps injuries and games missed.
- NOT run: the full scoreboard, realism_check, integration_check.

## Known gaps
- The trainer doesn't change who is ready for week 1 after a season-ending injury.
- No offseason outlook for free agents or trades (direction review idea, not in this job).
- Roster moves are still made on the Roster page (the Medical page has a button to it).
