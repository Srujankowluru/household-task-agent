# Failure analysis

The baseline is `results/baseline/architectures.json`, sha256 `c2ed43f0226764bc1fde6329fe5507e75b0e2f138f373d04463c008532724507`, copied byte-for-byte from the file committed in `28f86ebf4a29b3b49f24b23b60eb0a842f4e38f3`. That run used `qwen2.5:7b-instruct` at temperature 0. It has no per-step traces. The categories below are counted from the saved failure string.

That code incremented `replans` on the failure that ended the episode, and it stopped when `replans > 2`. A run that used up its recoveries therefore stored 3. The current code stores the number of recovery plans actually started, which is at most 2. The number of plans the model was allowed to start is the same: the first plan plus two recoveries. Do not compare the replan column in the baseline with the replan column in a new file as if the counter meant the same thing.

## Baseline

| architecture | success | mean steps | mean replans |
| --- | ---: | ---: | ---: |
| tool | 15/42 | 7.55 | 2.4 |
| planner | 9/42 | 6.19 | 2.48 |
| react | 2/42 | 15.93 | 1.45 |

Episodes that stored `replans` of 3, which is the old exhausted-budget marker: planner 33, tool 27, react 20.

## Categories

A row is one architecture on one task. The label is the last failure string, not a human review of a trace.

| mode | category | episodes |
| --- | --- | ---: |
| tool | success | 15 |
| tool | object or container not in this room | 15 |
| tool | holding conflict | 6 |
| tool | stale plan: container already open or closed | 4 |
| tool | closed container | 1 |
| tool | plan exhausted before the goal | 1 |
| planner | stale plan: container already open or closed | 15 |
| planner | success | 9 |
| planner | object or container not in this room | 9 |
| planner | illegal move | 4 |
| planner | holding conflict | 2 |
| planner | plan was not usable | 2 |
| planner | plan exhausted before the goal | 1 |
| react | step limit | 20 |
| react | holding conflict | 12 |
| react | illegal move | 6 |
| react | success | 2 |
| react | object or container not in this room | 2 |

Planner failures are mostly a stale plan. The largest group is opening a container that is already open, which happens after an earlier open in the same plan succeeded. The rest of that plan was thrown away. Illegal moves between the kitchen and the bedroom are the next planning mistake.

Tool-level plans fail more often because the object is not in the room, or because the agent is already holding something. Those are wrong action sequences written up front. This mode still solved the most tasks in the baseline, 15 of 42.

ReAct's main failure is the step limit. It does see each observation, and it rarely stores a replan, because finishing its one-action plan is not counted as a replan. It then spends the 24 steps without reaching the goal. Two of 42 tasks succeeded.

## Baseline successes

- planner `box-apple-box` in 7 steps
- planner `box-book-box` in 3 steps
- planner `box-milk-drawer` in 6 steps
- planner `box-milk-fridge` in 4 steps
- planner `room-apple-hall` in 6 steps
- planner `room-apple-kitchen` in 4 steps
- planner `room-key-kitchen` in 7 steps
- planner `room-milk-hall` in 5 steps
- planner `room-tea-bedroom` in 4 steps
- react `box-apple-drawer` in 8 steps
- react `box-milk-fridge` in 6 steps
- tool `box-apple-box` in 10 steps
- tool `box-apple-drawer` in 8 steps
- tool `box-book-box` in 10 steps
- tool `box-book-cabinet` in 7 steps
- tool `box-book-drawer` in 9 steps
- tool `box-coin-drawer` in 10 steps
- tool `box-milk-box` in 10 steps
- tool `box-milk-fridge` in 7 steps
- tool `room-apple-hall` in 5 steps
- tool `room-apple-kitchen` in 4 steps
- tool `room-book-bedroom` in 7 steps
- tool `room-book-kitchen` in 7 steps
- tool `room-coin-hall` in 6 steps
- tool `room-key-kitchen` in 8 steps
- tool `room-tea-bedroom` in 4 steps

## Scripted traces

The model traces from the baseline were not saved. The traces in `analysis/traces.json` are scripted so they can be checked without Ollama.

Successful tool run on `box-book-box`: success=True, steps=3. The oracle plan is executed and the goal check reads the world, not the model's claim.

Recovery on the same task with ReAct: the first tool is `take missing`, `ok` is false, replans=1, then the solver finishes the task. success=True.

Observation gating on a plan that opens the fridge twice, with recovery turned off: observe success=True, open-loop success=False. Open-loop applies the second open, gets `already open`, and stops because `max_replans` is 0. Observe skips that step from the world state and continues the rest of the plan. No extra model call is made for the skip.

## New run

Model `qwen2.5:7b-instruct`, temperature 0, date `2026-12-05T12:44:50.891602+00:00`.
`results/runs/ablation.json` records `commit` and `baseline_commit` as `28f86ebf4a29b3b49f24b23b60eb0a842f4e38f3`. That is the HEAD at process start, not the tree that was executing. Observation gating and the typed tool checks were uncommitted edits on top of that commit. Those edits were committed afterwards as `a05eddc`. Checking out `28f86eb` and re-running does not include them. The commit that contains both the gating code and this results file is `a05eddc`. That still does not make the scores reproducible on demand: temperature 0 with Ollama is not deterministic. Do not cite `28f86eb` as the code that produced the observation-aware rows.

The tool open-loop row here is 16/42. The frozen baseline tool score is 15/42. Inside this file, observation gating is planner 9 to 15 and tool 16 to 18. The gap from the frozen 15 to the later 18 is not all observation gating.

Prompts were the original three system prompts. This table is not a replacement for the baseline.

| condition | success | mean steps | mean replans | rows |
| --- | ---: | ---: | ---: | ---: |
| planner|open|replans=2 | 9/42 | 6.29 | 1.74 | 42 |
| planner|observe|replans=2 | 15/42 | 6.4 | 1.64 | 42 |
| planner|open|replans=0 | 5/42 | 2.71 | 0.0 | 42 |
| tool|open|replans=2 | 16/42 | 7.55 | 1.76 | 42 |
| tool|observe|replans=2 | 18/42 | 7.48 | 1.64 | 42 |
| tool|open|replans=0 | 3/42 | 3.26 | 0.0 | 42 |
| react|open|replans=2 | 3/42 | 16.6 | 0.93 | 42 |

Open versus observe uses the same recovery budget and the same prompts. The `replans=0` rows are the first plan only, with no recovery. ReAct is included once because it already conditions each action on the latest observation. Mean replans here use the new counter, so they are not comparable to the 2.40, 2.48, and 1.45 in the baseline.

Tasks solved by observation gating and missed by open-loop in this same run:

- planner gained 8: box-apple-drawer, box-book-cabinet, box-book-drawer, box-book-fridge, box-key-fridge, box-milk-box, room-book-bedroom, room-coin-hall.
- planner lost 2: box-apple-box, room-apple-hall.
- tool gained 6: box-apple-cabinet, box-book-fridge, box-key-fridge, box-milk-cabinet, room-milk-bedroom, room-milk-hall.
- tool lost 4: box-book-box, box-coin-cabinet, box-coin-drawer, box-milk-box.

One live planner trace from this run, `box-key-fridge`, observation gating. This is a single episode, not a summary.

- ok `go` {"room": "kitchen"} — You are in the kitchen. Floor: milk. fridge (closed). drawer (closed). Doors to: hall. Holding: nothing.
- ok `open` {"name": "fridge"} — fridge is open: apple.
- block `take` {"item": "key"} — drawer is closed. You are in the kitchen. Floor: milk. fridge (open): apple. drawer (closed). Doors to: hall. Holding: nothing.
- ok `open` {"name": "drawer"} — drawer is open: key.
- ok `take` {"item": "apple"} — took apple from fridge
- ok `put` {"item": "apple", "target": "drawer", "room": null} — put apple in drawer
- skip `go` {"room": "kitchen"} — skipped: already in the kitchen. You are in the kitchen. Floor: milk. fridge (open): empty. drawer (open): key, apple. Doors to: hall. Holdi
- skip `open` {"name": "fridge"} — skipped: fridge is already open. You are in the kitchen. Floor: milk. fridge (open): empty. drawer (open): key, apple. Doors to: hall. Holdi
- ok `take` {"item": "key"} — took key from drawer
- ok `put` {"item": "key", "target": "fridge", "room": null} — put key in fridge

The typed check rejected one open-loop tool call before the world changed: `put` with no item and no target, on `box-apple-cabinet`. Every other open-loop action in this run passed that check.

## Limits

The household is a text world with 42 generated goals, not a robot and not ALFWorld. Skill notes are retrieved once and do not name the hidden objects. The BFS solver is used by tests only. Temperature 0 does not make Ollama deterministic, so a later open-loop run can differ from 15, 9, and 2 even when the prompts are unchanged.
