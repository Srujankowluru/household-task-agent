# Household V2

Two measured runs. Neither replaces `results/baseline/architectures.json` or `results/runs/ablation.json`. Both used `qwen2.5:7b-instruct`, temperature 0, the same 42 tasks, and the original system prompts. `results/runs/v2/state.json` was recorded while the loop threw away the rest of a plan after every change. That behavior is not the code now. `results/runs/v2/state-keep.json` is the loop in the working tree: show the real room, say whether the goal item is visible here, keep a plan while its next step still fits, and ask again without spending a recovery the first time an action is blocked.

The JSON `commit` field is `a05eddc` because that was HEAD. The V2 edits were uncommitted. Checking out `a05eddc` does not reproduce these rows.

| architecture | frozen V1 | ablation open | ablation observe | V2 replan-every-step | V2 keep-plan |
| --- | ---: | ---: | ---: | ---: | ---: |
| tool | 15/42 | 16/42 | 18/42 | 7/42 | 15/42 |
| planner | 9/42 | 9/42 | 15/42 | 17/42 | 17/42 |
| ReAct | 2/42 | 3/42 | not run | 6/42 | 6/42 |

Keep-plan mean steps were planner 12.83, tool 17.00, ReAct 19.24. The ablation observe means were about 6.4 and 7.5. Planner keep-plan blocked 204 actions. Tool keep-plan blocked 298. ReAct does not use that block check; it had 48 failed applies. No success was recorded with a failure string. Success still requires the world to match the goal.

Against the ablation observe run, keep-plan planner went from 15 to 17 (gained 4, lost `room-key-kitchen` and `room-tea-bedroom`). Keep-plan tool went from 18 to 15. ReAct went from 3 to 6. These are separate runs. Temperature 0 was not deterministic between the frozen file and the ablation, so a two-task gap is not a stable gain.

The step limit is still the main miss: 13 planner, 23 tool, 29 ReAct. The absolute rates stay below half the tasks. V2 did not meet the aim of more successes without more steps or more rejected actions. The useful negative result is the first file: replanning after every change dropped the tool agent from the ablation's 18/42 to 7/42.

`state-no-repeat.json` is the same keep-plan loop plus a refusal of any action already tried from the same world state. Planner 17/42, tool 14/42, ReAct 6/42. Mean steps fell to 9.31, 11.64, and 10.90. Step-limit endings fell from 13, 23, and 29 to 1, 5, and 8. Success did not improve. The classification of the keep-plan misses, which motivated that refusal, is in `analysis/v2_failure_analysis.md`.

`state-container-guidance.json` keeps that refusal and adds one search sentence when the goal item is not visible and a container in the current room is closed. Planner 18/42, tool 16/42, ReAct 11/42. Mean steps 8.88, 11.24, and 12.79. The closed-container miss count fell from 30 to 13. Tool and ReAct completed `room-key-kitchen`. The planner opened the drawer, then closed it without taking the key. The full comparison is in `analysis/v2_2_container_guidance.md`.

`state-visible-goal-priority.json` keeps the search sentence. When the room description shows the goal item, it is not already held, and `take` is legal, a close or a move to another room is replaced by `take`. Planner 21/42, tool 17/42, ReAct 19/42. Mean steps 8.29, 10.88, and 10.62. The planner now completes `room-key-kitchen`. The comparison is in `analysis/v2_3_visible_goal.md`.

`state-exploration-recovery.json` keeps that rule and redirects a return to an already searched room toward a room not yet entered, using the known doors. Planner 21/42, tool 17/42, ReAct 25/42, combined 63/126. Model-call p50 0.397s, p95 1.738s. Episode p50 3.359s, p95 14.669s. The comparison is in `analysis/v2_4_exploration_recovery.md`.
