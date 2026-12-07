# Household task agent

![Tests](https://github.com/Srujankowluru/household-task-agent/actions/workflows/tests.yml/badge.svg)

<p align="center">
  <strong>Planning, tool use, observation and recovery in a small text household world</strong><br/>
  <em>Three agent architectures · 42 reachable tasks · Qwen2.5 7B Instruct</em>
</p>

![Latest household-agent run](docs/figures/architectures.png)

## Interview snapshot

The latest measured run completed **63/126 architecture-episodes**: planner **21/42**, tool-level **17/42**, and ReAct **25/42**. These are three repeated evaluations over the same 42-task set, not 126 unique tasks. The frozen first run is retained separately.

| Architecture | Frozen baseline | Latest V2.4 | Change |
| --- | ---: | ---: | ---: |
| Tool-level | 15/42 (35.7%) | 17/42 (40.5%) | +2 |
| Planner | 9/42 (21.4%) | 21/42 (50.0%) | +12 |
| ReAct | 2/42 (4.8%) | 25/42 (59.5%) | +23 |
| **Combined episodes** | **26/126** | **63/126** | **+37** |

*The baseline and latest V2.4 are separate runs. The V2.4 result uses the same model family and task set, with later state feedback and exploration-recovery logic. See [the complete run analysis](analysis/v2_4_exploration_recovery.md) before interpreting the comparison.*

## System flow

```mermaid
flowchart TD
  A[Household task] --> B[Retrieve skill notes]
  B --> C[Choose architecture]
  C --> D[Model proposes plan or action]
  D --> E[Validate tool and arguments]
  E --> F{World-state check}
  F -->|Already true| G[Skip redundant action]
  F -->|Would fail| H[Return observation and recover]
  F -->|Legal action| I[Apply action to world]
  I --> J{Goal satisfied?}
  J -->|Yes| K[Success]
  J -->|No| L{Recovery budget left?}
  L -->|Yes| D
  L -->|No| M[Stop]
  G --> D
  H --> L
```

## Results and navigation

- [Results, ablations and run-by-run comparisons](docs/results.md)
- [Latest V2.4 exploration-recovery analysis](analysis/v2_4_exploration_recovery.md)
- [Failure analysis](analysis/failure_analysis.md)
- [Source code and tests](src/)

# Household task agent

**Cite these numbers.** Best measured run, 6 December 2026, Qwen2.5 7B Instruct, temperature 0: planner 21/42, tool 17/42, ReAct 25/42, which is 63 of 126 episodes. File: `results/runs/v2/state-exploration-recovery.json`. The frozen first run stays tool 15/42, planner 9/42, ReAct 2/42. These are repeated trials of 42 tasks, not 63 unique tasks. This is a text household. It does not control a robot.

![First saved run beside the best later run](docs/figures/architectures.png)

Charts, the table of every later run, and the run that dropped the tool agent to 7/42 are in [docs/results.md](docs/results.md).

A tool-using agent for a small household. The map has three rooms and four closed containers. The agent can look, move, open, close, take, and put. It holds one object. Success is checked against the world after a tool runs. The model does not get to declare the task finished.

This is a text environment. It is not ALFWorld and it does not control a robot.

## Architecture

```mermaid
flowchart TD
  start[Task] --> notes[Retrieve three skill notes]
  notes --> decide[Model writes a plan or one action]
  decide --> next{Next action}
  next -->|open-loop| act[Validate arguments and run the tool]
  next -->|observe, already true| skip[Skip from the current world]
  next -->|observe, would fail| stop[Do not apply it]
  act -->|ok, plan remains| next
  act -->|ok, goal holds| done[Done]
  act -->|tool failed| recover{Recoveries left}
  skip --> next
  stop --> recover
  recover -->|yes| decide
  recover -->|no| giveup[Stop]
```

Three model interfaces share that loop. The prompts are separate and were not rewritten for the new run.

| mode | what the model returns | when it is called again |
| --- | --- | --- |
| tool | the whole tool list | after the list is abandoned |
| planner | subgoal lines, parsed into tools | after the list is abandoned |
| react | one tool | after every action |

`feedback=open` runs the list until a tool returns failure. `feedback=observe` checks the world before each planner or tool step. An action that is already true is skipped, with no model call. An action that would fail is not applied, and the model is shown the current observation. ReAct already receives the observation on its next call, so the gate is not applied to it.

Arguments are checked with Pydantic models before `World.apply`. A bad argument does not change the room, the containers, or the held object. The six models are `LookArgs`, `GoArgs`, `OpenArgs`, `CloseArgs`, `TakeArgs`, and `PutArgs`. Unknown tools, missing fields, and wrong types are rejected. Unused fields are dropped, which is what the world already did with keys it does not read.

Skill notes live in Chroma and are retrieved once per episode. The embedding is a hashed bag of words, not a neural embedding model. The notes describe procedures and where the containers are. They do not list which object starts inside which container.

The BFS solver is used to build the 42 reachable tasks and to drive the scripted tests. The live model does not call it.

## Replan counter

`replans` is the number of recovery plans that were started. It does not include the first plan, and it does not include a failure that is not followed by another plan. The episode stops when `replans` reaches `max_replans`. The default is 2, so the model may write the original plan plus two recoveries.

The frozen baseline used an older counter that also incremented on the unrecovered failure and stopped when the value was greater than 2. Exhausted rows in that file therefore show 3. The number of plans the model was allowed to start is the same. Do not compare the two replan columns as if they were the same measurement.

## Baseline

Frozen file: `results/baseline/architectures.json`. It is byte-identical to `results/architectures.json` from commit `28f86ebf4a29b3b49f24b23b60eb0a842f4e38f3`. sha256 `c2ed43f0226764bc1fde6329fe5507e75b0e2f138f373d04463c008532724507`. The eval commands refuse to write either path.

Model `qwen2.5:7b-instruct`, temperature 0, RTX PRO 2000 (8 GB), 42 tasks:

| architecture | success | mean steps | mean replans |
| --- | ---: | ---: | ---: |
| tool | 15/42 | 7.55 | 2.40 |
| planner | 9/42 | 6.19 | 2.48 |
| react | 2/42 | 15.93 | 1.45 |

Those replans use the old counter. The category breakdown, the scripted traces, and the later run are in `analysis/failure_analysis.md`.

## Later run

Same 42 tasks, same three prompts, same model, temperature 0, 5 December 2026. This does not replace the table above. `replans` here counts recovery plans started, so the averages are lower than the baseline even when the agent had the same budget. Full rows are in `results/runs/ablation.jsonl`.

| condition | success | mean steps | mean replans |
| --- | ---: | ---: | ---: |
| planner, open-loop, 2 recoveries | 9/42 | 6.29 | 1.74 |
| planner, observation gating, 2 recoveries | 15/42 | 6.40 | 1.64 |
| planner, open-loop, no recovery | 5/42 | 2.71 | 0 |
| tool, open-loop, 2 recoveries | 16/42 | 7.55 | 1.76 |
| tool, observation gating, 2 recoveries | 18/42 | 7.48 | 1.64 |
| tool, open-loop, no recovery | 3/42 | 3.26 | 0 |
| react, one action at a time, 2 recoveries | 3/42 | 16.60 | 0.93 |

In this run, observation gating raised the planner from 9 to 15 and the tool-level agent from 16 to 18. It also lost 2 planner tasks and 4 tool tasks that open-loop had solved. Turning recovery off dropped the planner to 5 and the tool-level agent to 3. ReAct solved 3. The baseline ReAct score remains 2/42.

`results/runs/ablation.json` labels that run with commit `28f86eb`. That was HEAD when the process started. The observation-gating code was still an uncommitted edit and was only committed later as `a05eddc`. The comparable observation effect is inside this run (planner 9 to 15, tool 16 to 18). The frozen tool score of 15/42 is a different execution.

## Stack

Python 3.12, LangGraph, Pydantic 2, Chroma, httpx, Ollama. Tests use a scripted model and do not need the GPU.

## Run

```bash
python3 -m venv .venv
.venv/bin/pip install -e . pytest
PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 .venv/bin/pytest
.venv/bin/python -m hta eval --feedback open --out results/runs/open.json
.venv/bin/python -m hta eval --feedback observe --out results/runs/observe.json
.venv/bin/python -m hta ablation
.venv/bin/python -m hta demo --mode tool --feedback observe --task box-book-box
```

`eval` and `ablation` expect Ollama with `qwen2.5:7b-instruct` on `http://127.0.0.1:11434`. Settings live in `hta.config`: model, URL, temperature 0, 24 steps, 2 recoveries. `ablation` compares open-loop, observation gating, and no recovery on the same 42 tasks and the same prompts. It resumes from `results/runs/ablation.jsonl`.

Set `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1` so a system ROS plugin does not collect the tests.

## Limits

The baseline scores stay the record of the original run. A new open-loop run can differ even with temperature 0. Observation gating skips work that the world already shows is done. It does not give the planner a new model call after every successful step. Hidden object locations are not in the skill notes. ReAct still has a 24-step cap, and in the baseline it usually hit that cap.

## V2

`feedback=state` is a separate loop. It shows the real room, says whether the goal item is visible there, keeps a plan whose next step still fits, and asks again without spending a recovery the first time an action is blocked. Open-loop and observation gating are unchanged. `python -m hta ablation` will not rewrite `results/runs/ablation.json`.

`results/runs/v2/state-keep.json` is the keep-plan run: planner 17/42, tool 15/42, ReAct 6/42. An earlier loop that discarded the rest of the plan after every change scored tool 7/42 and is `results/runs/v2/state.json`. After the failure report, repeated state-action pairs are refused. That run is `results/runs/v2/state-no-repeat.json`: planner 17/42, tool 14/42, ReAct 6/42, with mean steps 9.31, 11.64, and 10.90. Episodes that previously rode a cycle to 24 steps now stop earlier, and the success counts do not go up. The trace classification is in `analysis/v2_failure_analysis.md`.

The working loop now adds one search sentence when the goal item is not visible and a container in the current room is still closed. It names those containers and says their contents are unknown. It does not say which container holds the item. The sentence is shown once per world state, after a blocked action or when the next action would leave the room. `results/runs/v2/state-container-guidance.json` is that run, same model and temperature, same 42 tasks: planner 18/42, tool 16/42, ReAct 11/42. Mean steps are 8.88, 11.24, and 12.79. The comparison and the room-key-kitchen traces are in `analysis/v2_2_container_guidance.md`.

If that room description shows the goal item, the item is not already held, the goal is not already met, and taking it is legal, a following close or a move to another room is dropped and `take` runs instead. `results/runs/v2/state-visible-goal-priority.json` is that run: planner 21/42, tool 17/42, ReAct 19/42. Mean steps are 8.29, 10.88, and 10.62. No task that succeeded under container guidance failed here. The comparison is in `analysis/v2_3_visible_goal.md`.

When the goal item is still unseen, the current room has no closed container left, and the next move would return to a room whose containers are already open, that move is sent toward a room the agent has not entered, through the hall when the rooms do not connect. `results/runs/v2/state-exploration-recovery.json` is that run: planner 21/42, tool 17/42, ReAct 25/42, 63/126 episodes. Navigation misses fell from 22 to 17. No previously successful task was lost. The comparison is in `analysis/v2_4_exploration_recovery.md`. None of these files replaces the tables above.
