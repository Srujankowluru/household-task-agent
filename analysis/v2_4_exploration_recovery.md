# Household V2.4 — unvisited-room exploration

The visible-goal run stays in `results/runs/v2/state-visible-goal-priority.json`: planner 21/42, tool 17/42, ReAct 19/42, 57/126. This file is the next run only. The diagnosis is `analysis/v2_4_navigation_recovery.md`.

## Change

When the goal item is not visible, it is not held, and the current room has no closed container left, a `go` back to a room whose containers are already open is replaced by a move toward a room the agent has not entered. If that room does not share a door, the move is `go hall`. A move that is already the legal next hop is left alone. A closed container, a visible goal item, and an object already in hand do not trigger it. The replacement still goes through validation, the no-repeat check, and `assess`. Open-loop execution is unchanged.

## Scores

`results/runs/v2/state-exploration-recovery.json`. Model `qwen2.5:7b-instruct`, temperature 0, 7.6B Q4_K_M. Date `2026-12-06T00:10:25.348648+00:00`. 985 model calls.

| architecture | visible-goal | exploration | mean steps | step-limit endings | replans at 2 | already-tried actions | model calls |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| planner | 21/42 | 21/42 | 8.29 → 8.26 | 0 → 0 | 26 → 25 | 36 → 32 | 179 |
| tool | 17/42 | 17/42 | 10.88 → 10.88 | 3 → 3 | 24 → 23 | 98 → 98 | 279 |
| ReAct | 19/42 | 25/42 | 10.62 → 10.93 | 9 → 6 | 22 → 11 | 162 → 135 | 527 |

Combined episodes: 57/126 to 63/126. No task that succeeded in the visible-goal file failed here.

ReAct gained `box-plate-box`, `box-plate-cabinet`, `box-plate-drawer`, `box-plate-fridge`, `box-tea-box`, and `box-tea-drawer`. Planner and tool gained none and lost none.

| latency | p50 | p95 |
| --- | ---: | ---: |
| model call | 0.397s | 1.738s |
| episode | 3.359s | 14.669s |

Sum of model time 654.6s. The first calls include model load; the file does not separate that from later calls.

## The previous 22 navigation misses

17 are still in that category. Two ReAct tea tasks now succeed (`box-tea-box`, `box-tea-drawer`). Planner and ReAct `box-key-cabinet` moved to recovery exhaustion. ReAct `box-tea-fridge` moved to the closed-container label. The other failure labels are otherwise within one episode of the previous run: closed containers 13 → 14, recovery 21 → 20, wrong object 5 → 4, illegal door 5 → 5.

The policy reached the acceptance check: combined success is higher, navigation misses are fewer, and no architecture lost a task it already solved. It did not clear the 15 tea episodes that stay on the kitchen wing in the planner and the tool agent. Those plans still never propose the bedroom, and the redirect only replaces a return to a room that has already been searched.
