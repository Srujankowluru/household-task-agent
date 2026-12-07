# Results

Qwen2.5 7B Instruct, temperature 0, 42 tasks, three architectures. Success is checked against the world after a tool runs. The model does not get to declare the task finished.

The number to cite is the last run: planner 21/42, tool 17/42, ReAct 25/42, which is 63 of 126 episodes. The first saved run stays in `results/architectures.json`.

| Architecture | First saved run | Best later run |
| --- | ---: | ---: |
| Planner | 9/42 | 21/42 |
| Tool | 15/42 | 17/42 |
| ReAct | 2/42 | 25/42 |

![First saved run beside the best later run](figures/architectures.png)

## The run that got worse

Replanning after every change dropped the tool agent from the neighbourhood of 15/42 to 7/42. Refusing repeated actions stopped long cycles and did not raise the success count. Naming a closed container, taking an object that is already visible, and redirecting a return to an already searched room are the changes that moved the totals.

| Run | Planner | Tool | ReAct |
| --- | ---: | ---: | ---: |
| Replan every step | 17/42 | 7/42 | 6/42 |
| Keep the plan | 17/42 | 15/42 | 6/42 |
| Refuse repeats | 17/42 | 14/42 | 6/42 |
| Name closed containers | 18/42 | 16/42 | 11/42 |
| Take a visible goal | 21/42 | 17/42 | 19/42 |
| Redirect a searched room | 21/42 | 17/42 | 25/42 |

![Six later runs](figures/changes.png)

Seventeen episodes in the last run still never reach the other wing. A plan that never names the unvisited room is not redirected.

## What the agent is looking at

![Starting rooms](figures/rooms.png)

This is a text household. It does not control a robot.
