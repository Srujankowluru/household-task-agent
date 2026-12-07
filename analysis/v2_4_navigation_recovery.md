# Household V2.4 — navigation and recovery investigation

No code was changed. No new model run. The visible-goal loop stays the current V2 candidate. Source: `results/runs/v2/state-visible-goal-priority.json`, planner 21/42, tool 17/42, ReAct 19/42, 57 successful architecture-task episodes out of 126.

69 unsuccessful episodes. The labels below are the same one-label replay used for the visible-goal report. They sum to 69.

| label | episodes |
| --- | ---: |
| never reached the room that holds the item | 22 |
| recovery exhaustion on some other rejected action | 21 |
| closed container, then travel refused | 13 |
| took a different object | 5 |
| illegal door, both recoveries spent | 5 |
| step limit, other | 1 |
| reached the closed container and never selected open | 1 |
| unparsed plan | 1 |

The first three are 56 of the 69. Every trace below was replayed from the saved actions. The saved row does not store the raw model text. Observations are the tool results in the trace. Room, held object, and whether a container was open were reconstructed by applying the successful actions to `starting_world`. Retrieved skills for these instructions are the container locations, the hall connections, and either "look before you act" or "put it on the floor". None of those notes says which object starts inside which container.

The map the agent is given, in the system prompt and in those skills, is: the hall connects to the kitchen and the bedroom; the kitchen and the bedroom do not connect; the fridge and the drawer are in the kitchen; the cabinet is in the bedroom; the box is in the hall. Closed contents are not in `describe()`.

## 1. The 22 navigation misses

All 22 start in the hall. None of them proposes `go` to the room that holds the item. None attempts a kitchen-to-bedroom door. The episode ends by repeating a legal trip on the wing they did search, until `already tried go` (17 episodes, both recoveries spent) or the 24-step limit (5 episodes).

| episodes | what the trace shows | tasks |
| ---: | --- | --- |
| 15 | Tea is in the bedroom cabinet. The first move is `go kitchen`. The agent opens the fridge, the drawer, or both, sees the apple and the key, and never proposes the bedroom. | planner, tool, and ReAct: `box-tea-box`, `box-tea-drawer`, `box-tea-fridge`, `room-tea-hall`, `room-tea-kitchen` |
| 7 | The apple or the key is in the kitchen. The goal location is the bedroom or the cabinet, and the first move is `go bedroom`. The agent opens the cabinet, sees the tea, and never proposes the kitchen. | planner `box-key-cabinet`, `room-apple-bedroom`; ReAct `box-key-cabinet`, `room-apple-bedroom`, `room-key-bedroom`; tool `room-apple-bedroom`, `room-key-bedroom` |

Against the requested cause list:

| cause | episodes |
| --- | ---: |
| invalid room transition | 0 |
| room adjacency misunderstood | 0 |
| navigation loop, as the way the episode stops | 22 |
| destination forgotten after it had been chosen | 0 |
| incorrect exploration: the other wing is never chosen | 22 |
| item's container missing from the observation | 22 |
| container rooms missing from the prompt | 0 |
| recovery budget is what finally stops the repeated trip | 17 |
| step limit stops the same repeated trip | 5 |

The loop is the ending, not a separate exploration policy. They did not forget a route to the item's room. They never selected that room. The put-destination is often the room they did visit. After the searched wing's containers are open, the observation shows the other objects and not the goal. The bedroom, or the kitchen, is still unvisited, and the prompt already says which containers are there. The traces do not show the agent being told that the tea is in the cabinet or that the apple is in the fridge.

Planner `room-tea-kitchen`, 13 steps. Go to the kitchen, `open box` blocked, open the fridge (`apple`), open the drawer (`key`), return to the hall, `take tea` blocked, go back to the kitchen, `open box` blocked again, then three `already tried go` back to the hall. `go bedroom` does not occur.

Planner `room-apple-bedroom`, 11 steps. Go to the bedroom, `open box` blocked, open the cabinet (`tea`), `take apple` blocked, return to the hall, `take apple` blocked, go back to the bedroom, `open box` blocked, then three `already tried go` to the hall. `go kitchen` does not occur.

## 2. The 21 recovery-exhaustion misses

The later rejects repeat the first failed idea. A new observation did not move the agent to a different kind of action. Five rejection strings account for most of the rejected steps in these 21 episodes:

| rejected steps | cause | what it means |
| ---: | --- | --- |
| 47 | `already tried go from this state` | That trip was already taken from this world. The repeat does not change the room. |
| 15 | `plate is not here` | `take plate` in the hall or the kitchen. The plate is on the bedroom floor. Those episodes never enter the bedroom. |
| 7 | `already tried take from this state` | The same take was already attempted, usually after the object was put back down. |
| 6 | `box is not in the kitchen` | `open box` while standing in the kitchen. The prompt says the box is in the hall. |
| 3 | `no door from kitchen to bedroom` | Direct kitchen-to-bedroom move. The observation's door list says the only door is the hall. These three are ReAct applies, so the trace marks them failed rather than blocked, and the illegal-door label did not catch them. |

One underlying problem per episode:

| episodes | underlying problem | tasks |
| ---: | --- | --- |
| 10 | The plate is on the bedroom floor. The agent searches the hall and the kitchen, is told the plate is not there, and shuttles between those two rooms. | planner `box-plate-box`, `box-plate-drawer`, `room-plate-hall`, `room-plate-kitchen`; ReAct `box-plate-box`, `box-plate-drawer`, `room-plate-kitchen`; tool `box-plate-box`, `box-plate-drawer`, `room-plate-kitchen` |
| 4 | The goal object was collected, then put down in the current room. The goal room is a different room, and the recoveries were already spent. | planner `room-apple-hall` puts the apple on the kitchen floor; planner `room-key-hall` puts the key on the kitchen floor and picks it up again; planner `room-coin-kitchen` puts the coin on the hall floor and the next put is refused; ReAct `room-milk-hall` puts the milk back on the kitchen floor and repeats `take` |
| 2 | The agent reaches the goal room while holding the object, leaves, and the return is refused before the object is put into the container. | ReAct `box-apple-cabinet`, `box-coin-cabinet` |
| 2 | Put into the box while it is still closed, then leave the hall, then `open box` from the kitchen is rejected and the return to the hall is refused. | tool `box-apple-box`, `box-milk-box` |
| 2 | `go bedroom` directly from the kitchen. The door does not exist. The same go is then repeated. | ReAct `box-milk-cabinet` (holding the milk), `box-plate-cabinet` (plate never found) |
| 1 | The goal room is visited first and that trip is repeated. The item's room is never entered. | ReAct `room-milk-bedroom`: milk is on the kitchen floor; the agent goes to the bedroom, returns to the hall, and repeats `go bedroom` |

Invalid versus premature:

- `plate is not here`, `box is not in the kitchen`, and `no door` are invalid in the current room. The observation, or the prompt's map, already says so.
- `fridge is closed` and `drawer is closed` on planner `room-apple-hall` and `room-key-hall` are premature. The next action opens the container and the take succeeds. The episode is lost later, when the object is put on the kitchen floor instead of being carried to the hall.
- `box is closed` on the two tool box tasks is premature. `open box` was legal in the hall, before the agent left.
- `already tried go` is a repeat of a trip that was legal the first time.

The current plan could have been repaired from the observation in the door and wrong-room cases: the kitchen observation says `Doors to: hall`, and `plate is not here` plus two open containers that do not contain the plate leaves the bedroom unvisited. The traces keep issuing the same action instead.

## 3. The 13 container-search misses

These are the same label as the earlier closed-container category, not a new mechanism. All 13 reach the item's room while that container is still closed. All 13 leave that room without opening it. The search sentence is stored on a blocked action in 9 of the 13. The other 4 are ReAct episodes. A failed ReAct apply is not marked blocked, and the one-time leave reminder does not add a trace step, so those four traces do not contain the sentence even when the code would have shown it.

| episodes | what happens | tasks |
| ---: | --- | --- |
| 1 | In the kitchen, the cue names the fridge and the drawer. The agent opens the fridge, sees the apple, closes the fridge, and never opens the drawer. | planner `box-key-box` |
| 2 | Stands in the item's room, opens nothing there, and leaves. The later return is refused. | tool `room-tea-bedroom` (cabinet stays closed), tool `room-coin-bedroom` (box stays closed) |
| 10 | Leaves the item's room and opens containers in a different room. The goal container stays closed. | ReAct `room-apple-hall`, `room-coin-bedroom`, `room-coin-kitchen`, `room-key-hall`; tool `box-coin-cabinet`, `box-coin-drawer`, `box-coin-fridge`, `box-key-box`, `box-key-cabinet`, `room-coin-kitchen` |

The coin starts in the closed box in the hall, which is the starting room. Those episodes leave the hall and search the kitchen or the bedroom. The cue is allowed to defer the first leave only. The second `go` from the same state runs, which is how they leave with the box still closed.

## 4. Smallest next change

Do not add a prompt sentence. Do not raise the recovery budget or the 24-step limit. Do not change the visible-goal rule. A connectivity graph is not the first fix for the 22: those episodes never try the illegal door. The graph is the right small fix for the separate illegal-door cluster, including the ReAct `no door` steps inside the recovery set. That cluster is smaller.

The change that matches the 22, the 10 plate episodes, and `room-milk-bedroom` is a visited-room check, using only rooms the agent has already entered and doors the prompt already lists:

When the goal item is not visible and is not held, and every container in the current room is open, do not execute a `go` back into a wing that has already been searched if another room has not been visited. Move toward that unvisited room through the hall.

This does not name the item's container. It fires only after the local containers are open, so it does not pull the agent away from a closed drawer. The visible-goal rule still takes an object that the observation already shows.

Expected effect: the 15 tea episodes can enter the bedroom after the kitchen containers are open, and the 7 bedroom-first episodes can enter the kitchen after the cabinet is open. The plate episodes that never leave the hall-kitchen shuttle can enter the bedroom, where the plate is on the floor. Possible regressions: a successful plan that leaves a fully searched room for a reason other than search could be redirected; a model that refuses the redirected room could spend its recoveries there instead of on the old shuttle. Tasks that already succeed without visiting both wings should be unchanged, because the check does not run while a local container is closed or the goal item is visible. The 13 container misses stay out of this change: their local container is still closed, so the redirect must not send them away.
