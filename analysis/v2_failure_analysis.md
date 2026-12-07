# V2 failure analysis

Source: `results/runs/v2/state-keep.json`, the keep-plan run. Model `qwen2.5:7b-instruct`, temperature 0, 42 tasks, 24-step cap, 2 recoveries. Distance to the goal is the length of a shortest action sequence from the replayed world. The solver is used here only to score traces. It is not called by the agent. `results/baseline/architectures.json` and `results/runs/ablation.json` were not modified.

## What the four questions show

Repeated actions: yes. Of 88 unsuccessful episodes, 86 returned to a world state and repeated an action already tried there. Extra repeats were 237 for the planner, 431 for the tool agent, and 610 for ReAct. The longest streak of one identical action was 4. The usual pattern is a cycle of two different actions, so the consecutive-repeat check did not fire and `replans` stayed 0.

State progress: on failures, steps that moved closer to the goal were matched by steps that moved away. Planner failures: 106 closer, 102 farther, 24 unchanged. Tool failures: 156 closer, 144 farther, 9 unchanged. ReAct failures: 304 closer, 294 farther, 126 unchanged. Successful episodes barely do this. Planner successes had 73 closer steps and 2 farther steps.

Plan quality: blocked actions are steps whose preconditions already fail, such as opening the box while standing in the kitchen. The keep-plan run blocked 204 planner actions and 298 tool actions. ReAct does not use that check. Its failed applies were 48. Plans are not only too long. They keep proposing a step the current room cannot satisfy, then leave, then propose it again.

Architecture: observation gating is better for the tool agent because a blocked step ends that plan and spends a recovery. The tool agent then gets a short new plan. In the keep-plan run the same tasks cycle until the step cap. Observation gating solved these in a handful of steps, and keep-plan used 24:

| task | observe steps | keep-plan steps |
| --- | ---: | ---: |
| room-apple-hall | 5 | 24 |
| room-apple-kitchen | 4 | 24 |
| room-key-kitchen | 7 | 24 |
| room-milk-bedroom | 7 | 24 |
| room-tea-bedroom | 4 | 24 |

The planner lost the same two long cycles, `room-key-kitchen` and `room-tea-bedroom`, and gained four other tasks. Net planner 17 against observe 15. Net tool 15 against observe 18.

## Terminal causes

| mode | success | misses | ended at 24 steps | other stop |
| --- | ---: | ---: | ---: | --- |
| planner | 17/42 | 25 | 13 | 3 `plate is not here`, 3 `goal not reached`, 4 illegal door, 1 `drawer is closed`, 1 `tea is not here` |
| tool | 15/42 | 27 | 23 | 2 `plate is not here`, 1 `box is closed`, 1 `key is not here` |
| ReAct | 6/42 | 36 | 29 | 3 illegal door, 3 `box is not here`, 1 `plate is not here` |

Across all three, 65 of 88 misses end at the step limit. Raising the limit would give the cycles more room. The repeated state-action pair is the category underneath the step limit.

## room-key-kitchen

The saved trace is enough. No separate debug session. The key starts in the closed kitchen drawer. All three modes fail at 24 steps with the goal still 4 actions away, and the agent is back in the hall holding nothing.

Planner, repeating until the cap: go to the kitchen, try to open the box, go back to the hall, try to open the fridge. The box is not in the kitchen and the fridge is not in the hall. Replans stayed 0 because the blocked action kept changing.

Tool: the same trip, except the hall step is `take key` instead of `open fridge`. The key is not on the hall floor.

ReAct: go to the kitchen, go back to the hall, twelve times each. No container is opened.

## Every unsuccessful task

Columns: task, terminal cause, steps, replans, extra repeated state-action attempts, successful steps that got closer, stayed the same distance, or got farther.

### Planner

| task | cause | steps | replans | repeats | closer | same | farther |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| box-apple-cabinet | no door from kitchen to bedroom | 9 | 2 | 2 | 3 | 1 | 0 |
| box-coin-fridge | step limit | 24 | 1 | 11 | 7 | 0 | 7 |
| box-key-box | step limit | 24 | 1 | 18 | 7 | 0 | 5 |
| box-key-cabinet | step limit | 24 | 0 | 20 | 6 | 0 | 6 |
| box-milk-cabinet | no door from kitchen to bedroom | 7 | 2 | 3 | 2 | 0 | 0 |
| box-plate-box | plate is not here | 9 | 2 | 3 | 2 | 0 | 2 |
| box-plate-cabinet | no door from bedroom to kitchen | 11 | 2 | 2 | 3 | 0 | 3 |
| box-plate-drawer | plate is not here | 15 | 2 | 5 | 2 | 2 | 3 |
| box-plate-fridge | step limit | 24 | 2 | 1 | 5 | 3 | 6 |
| box-tea-box | step limit | 24 | 1 | 12 | 5 | 1 | 5 |
| box-tea-drawer | step limit | 24 | 1 | 15 | 4 | 2 | 5 |
| box-tea-fridge | step limit | 24 | 0 | 16 | 7 | 0 | 6 |
| room-apple-bedroom | step limit | 24 | 0 | 20 | 6 | 0 | 6 |
| room-apple-hall | goal not reached | 13 | 2 | 2 | 5 | 1 | 3 |
| room-coin-bedroom | step limit | 24 | 0 | 20 | 6 | 0 | 6 |
| room-coin-kitchen | goal not reached | 14 | 2 | 2 | 3 | 4 | 4 |
| room-key-bedroom | step limit | 24 | 0 | 19 | 6 | 0 | 6 |
| room-key-hall | drawer is closed | 13 | 2 | 0 | 3 | 1 | 2 |
| room-key-kitchen | step limit | 24 | 0 | 20 | 6 | 0 | 6 |
| room-milk-bedroom | no door from bedroom to kitchen | 6 | 2 | 3 | 0 | 0 | 1 |
| room-plate-hall | plate is not here | 9 | 2 | 0 | 2 | 2 | 2 |
| room-plate-kitchen | goal not reached | 14 | 2 | 2 | 3 | 4 | 4 |
| room-tea-bedroom | step limit | 24 | 0 | 20 | 6 | 0 | 6 |
| room-tea-hall | tea is not here | 9 | 2 | 1 | 1 | 3 | 2 |
| room-tea-kitchen | step limit | 24 | 0 | 20 | 6 | 0 | 6 |

### Tool

| task | cause | steps | replans | repeats | closer | same | farther |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| box-coin-cabinet | step limit | 24 | 1 | 17 | 6 | 1 | 6 |
| box-coin-drawer | step limit | 24 | 0 | 17 | 7 | 0 | 6 |
| box-coin-fridge | box is closed | 10 | 2 | 3 | 3 | 0 | 2 |
| box-key-box | key is not here | 11 | 2 | 1 | 3 | 1 | 2 |
| box-key-cabinet | step limit | 24 | 0 | 15 | 7 | 0 | 6 |
| box-milk-box | step limit | 24 | 0 | 16 | 8 | 1 | 5 |
| box-plate-box | plate is not here | 11 | 2 | 1 | 3 | 1 | 2 |
| box-plate-cabinet | step limit | 24 | 1 | 17 | 6 | 1 | 6 |
| box-plate-drawer | plate is not here | 12 | 2 | 3 | 3 | 1 | 2 |
| box-plate-fridge | step limit | 24 | 1 | 17 | 7 | 0 | 6 |
| box-tea-box | step limit | 24 | 0 | 17 | 6 | 1 | 6 |
| box-tea-drawer | step limit | 24 | 0 | 17 | 6 | 1 | 6 |
| box-tea-fridge | step limit | 24 | 1 | 16 | 7 | 0 | 6 |
| room-apple-bedroom | step limit | 24 | 0 | 20 | 6 | 0 | 6 |
| room-apple-hall | step limit | 24 | 0 | 20 | 6 | 0 | 6 |
| room-apple-kitchen | step limit | 24 | 0 | 20 | 6 | 0 | 6 |
| room-coin-bedroom | step limit | 24 | 0 | 20 | 6 | 0 | 6 |
| room-coin-kitchen | step limit | 24 | 0 | 20 | 6 | 0 | 6 |
| room-key-bedroom | step limit | 24 | 0 | 20 | 6 | 0 | 6 |
| room-key-hall | step limit | 24 | 1 | 17 | 6 | 1 | 5 |
| room-key-kitchen | step limit | 24 | 0 | 20 | 6 | 0 | 6 |
| room-milk-bedroom | step limit | 24 | 0 | 17 | 6 | 0 | 6 |
| room-plate-hall | step limit | 24 | 0 | 20 | 6 | 0 | 6 |
| room-plate-kitchen | step limit | 24 | 0 | 20 | 6 | 0 | 6 |
| room-tea-bedroom | step limit | 24 | 0 | 20 | 6 | 0 | 6 |
| room-tea-hall | step limit | 24 | 0 | 20 | 6 | 0 | 6 |
| room-tea-kitchen | step limit | 24 | 0 | 20 | 6 | 0 | 6 |

### ReAct

| task | cause | steps | replans | repeats | closer | same | farther |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| box-apple-box | step limit | 24 | 0 | 20 | 12 | 1 | 11 |
| box-apple-cabinet | no door from kitchen to bedroom | 11 | 2 | 8 | 4 | 0 | 3 |
| box-book-cabinet | step limit | 24 | 0 | 18 | 11 | 2 | 11 |
| box-book-drawer | step limit | 24 | 0 | 14 | 2 | 20 | 2 |
| box-book-fridge | step limit | 24 | 0 | 18 | 1 | 22 | 1 |
| box-coin-cabinet | no door from kitchen to bedroom | 11 | 2 | 8 | 3 | 0 | 4 |
| box-coin-drawer | step limit | 24 | 0 | 16 | 2 | 20 | 2 |
| box-coin-fridge | step limit | 24 | 0 | 18 | 1 | 22 | 1 |
| box-key-box | step limit | 24 | 0 | 20 | 12 | 1 | 11 |
| box-key-cabinet | step limit | 24 | 0 | 22 | 12 | 0 | 12 |
| box-milk-box | step limit | 24 | 0 | 21 | 13 | 0 | 11 |
| box-milk-cabinet | no door from kitchen to bedroom | 7 | 2 | 3 | 1 | 2 | 0 |
| box-plate-box | step limit | 24 | 0 | 20 | 12 | 1 | 11 |
| box-plate-cabinet | step limit | 24 | 0 | 15 | 11 | 1 | 10 |
| box-plate-drawer | plate is not here | 15 | 2 | 7 | 4 | 3 | 4 |
| box-plate-fridge | step limit | 24 | 0 | 15 | 2 | 19 | 3 |
| box-tea-box | step limit | 24 | 0 | 20 | 12 | 1 | 11 |
| box-tea-drawer | step limit | 24 | 0 | 17 | 11 | 3 | 10 |
| box-tea-fridge | step limit | 24 | 0 | 17 | 11 | 3 | 10 |
| room-apple-bedroom | step limit | 24 | 0 | 22 | 12 | 0 | 12 |
| room-apple-hall | box is not here | 15 | 2 | 9 | 5 | 1 | 5 |
| room-apple-kitchen | step limit | 24 | 0 | 22 | 12 | 0 | 12 |
| room-book-bedroom | step limit | 24 | 0 | 22 | 12 | 0 | 12 |
| room-book-kitchen | step limit | 24 | 0 | 22 | 12 | 0 | 12 |
| room-coin-bedroom | step limit | 24 | 0 | 22 | 12 | 0 | 12 |
| room-coin-kitchen | step limit | 24 | 0 | 22 | 12 | 0 | 12 |
| room-key-bedroom | step limit | 24 | 0 | 22 | 12 | 0 | 12 |
| room-key-hall | step limit | 24 | 0 | 15 | 3 | 1 | 3 |
| room-key-kitchen | step limit | 24 | 0 | 22 | 12 | 0 | 12 |
| room-milk-bedroom | step limit | 24 | 0 | 22 | 12 | 0 | 12 |
| room-milk-hall | step limit | 24 | 0 | 19 | 12 | 1 | 11 |
| room-plate-hall | box is not here | 9 | 2 | 3 | 2 | 1 | 2 |
| room-plate-kitchen | step limit | 24 | 0 | 22 | 12 | 0 | 12 |
| room-tea-bedroom | step limit | 24 | 0 | 22 | 12 | 0 | 12 |
| room-tea-hall | box is not here | 7 | 2 | 3 | 1 | 1 | 1 |
| room-tea-kitchen | step limit | 24 | 0 | 22 | 12 | 0 | 12 |

## Change driven by this file

The step cap stays 24. The loop now refuses an action already tried from the same world state. That run is `results/runs/v2/state-no-repeat.json`. It does not replace `state-keep.json`.

| mode | keep-plan | no repeated state-action | ended at 24 steps before | ended at 24 steps after | mean steps before | mean steps after |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| planner | 17/42 | 17/42 | 13 | 1 | 12.83 | 9.31 |
| tool | 15/42 | 14/42 | 23 | 5 | 17.00 | 11.64 |
| ReAct | 6/42 | 6/42 | 29 | 8 | 19.24 | 10.90 |

The cycles stop. Success does not rise. The new terminal line on most misses is `already tried go from this state`, with 2 recoveries used. `room-key-kitchen` now stops at 8, 8, and 6 steps instead of 24, and it is still unsolved: the agent is back in the hall and is not allowed to take the same trip again, and it does not open the drawer. Against the ablation observe run, the planner remains 17 against 15 and the tool agent is 14 against 18.
