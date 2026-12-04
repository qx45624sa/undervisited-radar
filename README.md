# Undervisited Radar — Rank the Next Roblox Breakout

[![make.fun · u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)
[![rank](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/qx45624sa/undervisited-radar/rank.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/leaderboard)
[![reward](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/qx45624sa/undervisited-radar/reward.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)

Entry for the make.fun bounty
[“Undervisited Radar: Rank the Next Roblox Breakout”](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4).

## What it does

`main.py` (Python 3.13, standard library only) reads one snapshot JSON and
writes the ranked shortlist of eligible games (under 25,000 visits) most
likely to pass 100,000 visits in the 30 days after the snapshot.

How it scores each game:

- **Robust level.** A spike-clipped log-linear fit of daily visits over the
  game's active days (days since release, so launch zeros don't count).
  Clipping at 3× the median stops one-day spikes from inflating the level;
  the level used is `min(fitted last-day value, last day)`.
- **Growth.** The fitted log-slope, shrunk toward zero when few active days
  exist (a 2-day launch's slope is mostly noise) and capped for games
  5 days old or younger. The score extrapolates
  `level * exp(slope * 18)` and divides by the daily run-rate the game
  still needs to reach 100,000 visits.
- **Quality.** Favorites share and session length multiply the score as a
  staying-power signal, capped at 2.5× so extremes can't dominate.
- **Week kind.** The platform drift of established games (≥ 25,000 visits)
  separates no-breakout weeks (drift ≈ 0.85–0.88) from quiet weeks
  (≈ 0.98+); below 0.93 the answer is empty, since any pick on such a
  week scores 0.
- **List length.** Every eligible game scoring ≥ 1.5 is picked, best first,
  at most 10. The threshold keeps the list short on quiet weeks (where
  extra picks dilute the score) and full on viral weeks.

## Run it

```sh
python3 main.py                 # reads /input/<id>.in, writes /output/<id>.out
python3 main.py in.json out.json   # or explicit paths
```

## Determinism

Fully offline and deterministic: no randomness, no clock, no network.
Two runs on the same input produce byte-identical output (verified).

## Dev results (kit checker, bar 0.4; ex1 bar 1.0)

| case | score | case | score |
| ---- | ----- | ---- | ----- |
| ex1  | 1.000 | p07  | 0.575 |
| p01  | 0.613 | p08  | 0.870 |
| p02  | 0.469 | p09  | 0.778 |
| p03  | 0.765 | p10  | 1.000 |
| p04  | 0.616 | p11  | 1.000 |
| p05  | 0.637 | p12  | 1.000 |
| p06  | 0.630 |      |       |

13/13 dev examples pass. Runtime ≈ 0.05 s per case (limit 2 s).

## License

MIT — see `LICENSE`.
