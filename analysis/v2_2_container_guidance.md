# Household V2.2 — closed-container search guidance

One change on top of the no-repeat loop. When the goal item is not visible in the current room and at least one container there is closed, the prompt gains one sentence. It names those containers from the current world and says their contents are unknown. It does not say which container holds the item.

The sentence is attached once per world state: after a blocked action, or when the next action would leave the room. The leave reminder does not execute the move, does not mark that move as already tried, and does not spend a step or a recovery. A later proposal of the same move from the same state is a normal attempt. Opening a container changes the world, so a different container can still be opened, and travel is allowed again.

Measured file: `results/runs/v2/state-container-guidance.json`. Model `qwen2.5:7b-instruct`, temperature 0, the same 42 tasks and the same system prompts. Date `2026-12-05T22:30:26.185272+00:00`. Compared with `results/runs/v2/state-no-repeat.json`. Earlier result files were not overwritten.

## Scores

| architecture | no-repeat | search guidance | mean steps | step-limit endings | replans at 2 | blocked actions | already-tried actions | container opens | opens while the item was still hidden |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| planner | 17/42 | 18/42 | 9.31 → 8.88 | 1 → 0 | 26 → 26 | 177 → 131 | 78 → 43 | 51 → 80 | 39 → 67 |
| tool | 14/42 | 16/42 | 11.64 → 11.24 | 5 → 3 | 26 → 24 | 250 → 222 | 134 → 103 | 46 → 52 | 34 → 39 |
| ReAct | 6/42 | 11/42 | 10.90 → 12.79 | 8 → 9 | 28 → 22 | 243 → 231 | 243 → 231 | 40 → 84 | 32 → 76 |

An open counted in the last column happened while the goal item was not in the room description and was not being held. Opening the fridge before the drawer is in that column. Shortest-path distance was not used to call those opens failures.

Episode successes went from 37 to 45 out of 126. Failures went from 89 to 81.

| architecture | gained | lost |
| --- | --- | --- |
| planner | `box-coin-fridge`, `room-tea-bedroom` | `box-apple-box` |
| tool | `room-apple-kitchen`, `room-key-kitchen` | none |
| ReAct | `box-apple-box`, `box-coin-drawer`, `room-apple-kitchen`, `room-key-kitchen`, `room-tea-bedroom` | none |

## room-key-kitchen

The key starts in the closed kitchen drawer. The cue does not say that.

Tool completed the task in 8 steps and 1 replan. In the kitchen it tried `open box` and was blocked. The cue then named the fridge and the drawer. It opened the fridge, saw the apple, tried to take the key while the drawer was still closed, then opened the drawer, took the key, and put it on the kitchen floor.

ReAct completed it in 9 steps and 0 replans. It opened the fridge first, then the drawer, tried to put the key before taking it, then took the key and put it on the floor.

The planner opened the drawer at step 5 and the tool result was `drawer is open: key.` It then closed the drawer without taking the key. The world was back to the state it had already tried, so `open drawer` was refused. It left for the hall and stopped on `already tried go`. Success is false. Steps 12, replans 2.

## Closed-container category

The same one-label replay used for `state-no-repeat.json` was applied to both files. The label "stood in the room with the goal container still closed, never selected open, then a repeated trip was refused" fell from 30 episodes to 13.

Of those original 30 episodes, 9 now succeed and 17 now contain a successful open of the goal container. Twelve still have the same label. Seven moved to recovery exhaustion. One moved to the step limit. One, tool `room-key-hall`, reached the closed container and still never selected open.

The 13 that still have the label:

| mode | tasks |
| --- | --- |
| planner | `box-key-box` |
| tool | `box-coin-cabinet`, `box-coin-drawer`, `box-coin-fridge`, `box-key-box`, `box-key-cabinet`, `room-coin-bedroom`, `room-coin-kitchen`, `room-tea-bedroom` |
| ReAct | `room-apple-hall`, `room-coin-bedroom`, `room-coin-kitchen`, `room-key-hall` |

## Other categories

81 misses. The labels below sum to 81.

| label | no-repeat | search guidance |
| --- | ---: | ---: |
| closed container, then travel refused | 30 | 13 |
| never reached the room that holds the item | 22 | 22 |
| recovery exhaustion on some other rejected action | 17 | 30 |
| took a different object | 7 | 5 |
| illegal door, both recoveries spent | 6 | 5 |
| step limit, other | 4 | 4 |
| reached the closed container and never selected open | 2 | 1 |
| unparsed plan | 1 | 1 |

The navigation miss is unchanged at 22. Recovery exhaustion rose by 13. Part of that rise is the old closed-container episodes that now search, spend both recoveries, and still miss. Four planner episodes opened the goal container and closed it again before taking the item: `box-apple-box`, `box-apple-cabinet`, `room-apple-hall`, and `room-key-kitchen`. `box-apple-box` is the one task the planner had solved in the no-repeat run and missed here. No cue sentence in the saved observations names apple, key, tea, or coin.

ReAct step-limit endings went from 8 to 9. The new ones are `room-book-kitchen` and `room-tea-kitchen`. `box-key-box` left that list. Planner step-limit endings went from 1 to 0. Tool went from 5 to 3. Already-tried actions fell for all three architectures.
