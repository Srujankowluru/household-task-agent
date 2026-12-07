# Household V2.2 — goal-directed recovery

This file is the investigation written before the search cue. The cue was added afterward and measured in `results/runs/v2/state-container-guidance.json`. That comparison is `analysis/v2_2_container_guidance.md`. The traces and counts below are the `state-no-repeat.json` record and were not edited. V1, `results/baseline/architectures.json`, `results/runs/ablation.json`, `results/runs/v2/state.json`, `state-keep.json`, and `state-no-repeat.json` were not modified.

Source of the new trace: `results/runs/v2/state-no-repeat.json`. Model `qwen2.5:7b-instruct`, temperature 0, 42 tasks. The saved rows contain the action, arguments, tool result, and whether the step was blocked. They do not contain the raw model text or the plan object. Prompts below are reconstructed from the code that builds them (`describe`, `_focus`, the system strings, and `SkillMemory.query`) and from the world after each stored step.

## Root cause of room-key-kitchen

The key is in the kitchen drawer, and that drawer starts closed. Nothing the model is given says so. `open drawer` is a legal action once the agent is in the kitchen. The stored actions never select it. The episode then leaves, and the no-repeat rule stops the trip back.

That is an observation gap followed by a search that never opens the closed container in the room. It is not an action-schema failure.

### Where the key is

`starting_world` places `key` in `drawer`, room `kitchen`, `open` false. The goal for this task is `Put the key on the kitchen floor.` The shortest path is 4 actions: go to the kitchen, open the drawer, take the key, put it on the floor.

### What the model is told

Checked against the strings, not against a guess about the model:

| Source | Mentions the drawer | Says the key is inside it |
| --- | --- | --- |
| System prompt for planner, tool, and ReAct | Yes. "The fridge and the drawer are in the kitchen." | No. The word `key` does not appear. |
| Seven skill notes | One note gives the same locations. | No. `SkillMemory.query("Put the key on the kitchen floor.")` returns the hall connections, the container locations, and how to put an object on the floor. |
| `describe()` while the drawer is closed | Yes, as `drawer (closed)`, and only when the agent is in the kitchen. | No. Closed contents are omitted. After arriving, the kitchen string is `Floor: milk. fridge (closed). drawer (closed).` The word `key` is not in it. |
| `_focus` | In the kitchen: `key is not visible in the kitchen. Still closed here: fridge, drawer.` | No. It names both closed containers and does not assign the key to either. In the hall it says the key is not visible and the only closed container here is the box. |

### Whether open works

In the kitchen, `assess(world, "open", {"name": "drawer"})` returns `run`. The same call for the fridge returns `run`. The same call for the box returns `replan`, `box is not in the kitchen`. From the hall, open drawer returns `replan`, `drawer is not in the hall`. The tool schema accepts `open` with a name. Validation did not reject `open drawer`. The trace never sends that action.

### The stored transitions

Planner and tool are the same through the first three steps. ReAct never tries a container at all.

| step | room before | action | world changed | distance | what the tool result shows |
| --- | --- | --- | ---: | --- | --- |
| planner/tool 1 | hall | `go kitchen` | yes | 4 → 3 | Kitchen. Milk on the floor. Fridge closed. Drawer closed. |
| planner/tool 2 | kitchen | `open box` | no | 3 → 3 | `box is not in the kitchen.` |
| planner/tool 3 | kitchen | `go hall` | yes | 3 → 4 | Back in the hall. Book on the floor. Box closed. |
| planner 4 | hall | `open fridge` | no | 4 | `fridge is not in the hall.` |
| tool 4 | hall | `take key` | no | 4 | `key is not here.` |
| planner/tool 5–8 | hall | `go kitchen` | no | 4 | `already tried go from this state.` Recoveries reach 2. Stop. |
| react 1–2 | hall, then kitchen | `go kitchen`, `go hall` | yes, then yes | 4 → 3 → 4 | No container is named in an action. |
| react 3–6 | hall | `go kitchen` | no | 4 | Same no-repeat stop. |

`open drawer` does not occur in any of the three traces. While the agent was in the kitchen, that action was legal and would have shown `drawer is open: key.`

The file does not store the plan or the prompt at the moment `open box` was chosen. Under the current loop, a later step of the same plan runs without a new model call. So the trace alone cannot separate "open box was already in the plan written in the hall" from "a new plan written in the kitchen began with open box." Either reading leaves the same fact: the legal next search step was not the one executed.

## Other failures in state-no-repeat.json

89 unsuccessful episodes. One label each, from the replay:

| episodes | pattern |
| ---: | --- |
| 30 | Agent stood in the room whose closed container holds the goal item, never selected `open` on that container, then a repeated trip was refused. |
| 22 | Agent never reached the room that holds the goal item. |
| 17 | Both recoveries were spent on some other rejected action. |
| 7 | Agent took a different object. |
| 6 | Illegal door, kitchen to bedroom or the reverse, and both recoveries were spent. |
| 4 | Step limit without the labels above. |
| 2 | Reached the closed goal container and still never selected `open`. |
| 1 | Unparsed plan: `bad subgoal: put plate on box`. |

The five frequent patterns below sum to 82. The other 7 misses are listed after them and are not folded in.

1. Missing observation of a hidden object, then no open of the closed container in the room: 30.
2. Bad room navigation that never arrives at the goal room: 22.
3. Recovery exhaustion after rejected actions: 17.
4. Wrong object taken: 7.
5. Invalid move between kitchen and bedroom: 6.

Residual 7, outside those five:

| episodes | what the trace shows | tasks |
| ---: | --- | --- |
| 4 | Step limit, and the travel-refusal label used for the 30 does not apply | react `box-book-fridge`, react `box-plate-box`, react `room-plate-hall`, tool `box-plate-drawer` |
| 2 | Reached the closed goal container and never selected `open`, but the episode did not end on a refused repeat trip | planner `room-key-hall`, tool `box-key-box` |
| 1 | The plan text did not parse: `bad subgoal: put plate on box` | planner `box-plate-box` |

30 + 22 + 17 + 7 + 6 + 4 + 2 + 1 = 89.

`room-key-kitchen` is pattern 1 for planner, tool, and ReAct.

## Candidates

The step cap stays 24. The no-repeat rule stays. Closed containers stay closed in the observation. Telling the model "the key is in the drawer" would change the task into copying a revealed fact. That is not the next change.

1. Structured search feedback. When the goal item is not visible and this room still has a closed container, the text after a blocked step or a step that leaves the room names those still-closed containers and says one of them has to be opened before leaving. It does not say which one holds the item. Smallest change. Risk: the model can ignore the sentence, and success stays flat. Opening the fridge before the drawer is then a real search step, not a failure. Do not score that with shortest-path distance. Shortest-path distance falls only for the correct container, so it would punish a necessary wrong open.

2. A visible subgoal. Track `item is held` and then `item is at the goal`. If the item is not visible, the current subgoal is "open a still-closed container here, or go to a room not yet entered." This is candidate 1 plus an explicit predicate in the prompt. Risk: more prompt text, and a hand-written search order would solve the map without the model choosing. The subgoal should list the unopened containers, not pick one.

3. Replan only when the plan is invalid or has made no new observation. Keep a multi-step plan whose next step still passes `assess`. That part already exists. Adding "no new observation" as a stop would end the hall–kitchen cycle earlier than no-repeat does, but `state-no-repeat.json` already ends that cycle. It would not by itself make the model open the drawer. Not the first change.

## Recommendation

Candidate 1 only, inside `feedback="state"`. After a blocked action, or after a `go` that leaves a room where the goal item was not visible, append one sentence: the item is still not visible, and name the containers in the room just occupied that are still closed. Do not name their contents. Do not remove the no-repeat rule. Do not raise the 24-step cap. Write the run to a new file under `results/runs/v2/`.

Predicted risk: episodes grow by the extra opens, and some tasks still fail if the model leaves both containers closed. Predicted gain, if the sentence is followed: tasks in the group of 30 get a chance to see the hidden object instead of stopping on `already tried go`. That is not a guarantee. The measurement is the same 42 tasks, with success compared with 17, 14, and 6, and with steps and blocked actions reported beside the success counts.
