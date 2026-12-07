# Household V2.3 — visible goal priority

The container-guidance run is unchanged: planner 18/42, tool 16/42, ReAct 11/42, in `results/runs/v2/state-container-guidance.json`. This file is the next run only.

## Root cause

After `open drawer`, the tool result is `drawer is open: key.` `world.describe()` then contains `drawer (open): key.` `_focus` would say `key is in the open drawer.` `assess(world, "take", {"item": "key"})` returns `run`.

The planner did not get that observation as a new decision. `decide` keeps executing the current plan while steps remain and the last action succeeded. In `room-key-kitchen` that next step was `close drawer`. The world returned to the closed drawer, and the no-repeat rule then refused `open drawer`.

The key was in the observation. The stale plan closed the container before anything took the key. The same close-after-seeing-the-item pattern was in planner `box-apple-box`, `box-apple-cabinet`, and `room-apple-hall`.

## Change

Visibility is read from `world.describe()`, which omits closed contents. If that text names the goal item, the item is not being held, `satisfied` is false, and `assess` says `take` can run, the next `close` or `go` to another room is not executed. The rest of that plan is dropped and replaced with one `take`. The take then goes through validation, the no-repeat check, and `assess`. A goal item that is already held, already at its target, or still absent from the observation is left alone. Holding a different object blocks the take, so the planned close still runs. The search sentence and the 24-step limit are unchanged.

## Scores

`results/runs/v2/state-visible-goal-priority.json`. Model `qwen2.5:7b-instruct`, temperature 0, the same 42 tasks. Date `2026-12-05T23:02:34.927846+00:00`.

| architecture | container guidance | visible-goal priority | mean steps | step-limit endings | replans at 2 | already-tried actions | closes while the goal was visible and uncollected |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| planner | 18/42 | 21/42 | 8.88 → 8.29 | 0 → 0 | 26 → 25 | 43 → 36 | 4 → 0 |
| tool | 16/42 | 17/42 | 11.24 → 10.88 | 3 → 3 | 24 → 23 | 103 → 98 | 0 → 0 |
| ReAct | 11/42 | 19/42 | 12.79 → 10.62 | 9 → 6 | 22 → 17 | 231 → 162 | 0 → 0 |

Episode successes went from 45 to 57 out of 126. Every gained task is listed below. Nothing that succeeded in the container-guidance file failed in this one.

| architecture | gained |
| --- | --- |
| planner | `box-apple-box`, `room-coin-bedroom`, `room-key-kitchen` |
| tool | `room-milk-bedroom` |
| ReAct | `box-book-cabinet`, `box-book-drawer`, `box-book-fridge`, `box-coin-fridge`, `box-key-box`, `box-milk-box`, `room-book-bedroom`, `room-book-kitchen` |

The book starts on the hall floor, so it is already in the first observation. ReAct previously left that room without taking it. Those eight ReAct gains include five book tasks where `take` now happens before `go`. The book was not "discovered" inside a container; it was visible and had not been collected.

Where an item did become visible during the episode, the planner collected it in 20 of 20 episodes, up from 16 of 20. ReAct collected it in 17 of 17, up from 10 of 22.

## room-key-kitchen

Planner, success, 7 steps, 1 replan. Go to the kitchen, `open box` blocked, open the fridge, close the fridge (the apple is not the goal), open the drawer, take the key, put it on the kitchen floor. The drawer is not closed while the key is visible.

Tool and ReAct also succeed, as they did in the container-guidance run. Tool opens the fridge, tries to take the key while the drawer is still closed, then opens the drawer and takes the key.

## Remaining misses

69 unsuccessful episodes. The labels sum to 69.

| label | container guidance | visible-goal priority |
| --- | ---: | ---: |
| closed container, then travel refused | 13 | 13 |
| never reached the room that holds the item | 22 | 22 |
| recovery exhaustion on some other rejected action | 30 | 21 |
| took a different object | 5 | 5 |
| illegal door, both recoveries spent | 5 | 5 |
| step limit, other | 4 | 1 |
| reached the closed container and never selected open | 1 | 1 |
| unparsed plan | 1 | 1 |

The closed-container and navigation counts are unchanged. Recovery exhaustion fell by 9. The four planner episodes that closed a container on a visible goal item are gone, and three of them now succeed. `room-apple-hall` still fails, without that close.
