# Household task agent

![Tests](https://github.com/Srujankowluru/household-task-agent/actions/workflows/tests.yml/badge.svg)

<p align="center">
  <strong>Planning, tool use, observation and recovery in a small text household world</strong><br/>
  <em>Three agent architectures · 42 reachable tasks · Qwen2.5 7B Instruct</em>
</p>

![Latest household-agent run](docs/figures/architectures.png)

## Interview snapshot

The latest measured run completed **63/126 architecture-episodes**: planner **21/42**, tool-level **17/42**, and ReAct **25/42**. These are three evaluations over the same 42-task set, not 126 unique tasks.

| Architecture | Frozen first run | Latest V2.4 | Difference |
| --- | ---: | ---: | ---: |
| Tool-level | 15/42 (35.7%) | 17/42 (40.5%) | +2 |
| Planner | 9/42 (21.4%) | 21/42 (50.0%) | +12 |
| ReAct | 2/42 (4.8%) | 25/42 (59.5%) | +23 |
| **Combined episodes** | **26/126** | **63/126** | **+37** |

The frozen baseline and latest V2.4 are separate runs with later changes to the execution loop. Read the run history before treating this as a controlled single-variable comparison.

## Environment and agent loop

The world contains three rooms and four closed containers. The agent can look, move, open, close, take and put, and can hold one object. Success is checked against the world state after tool execution; the model cannot simply declare success.

```mermaid
flowchart TD
  A[Task] --> B[Retrieve three skill notes]
  B --> C[Model proposes plan or action]
  C --> D[Validate tool and arguments]
  D --> E{World-state assessment}
  E -->|Already true| F[Skip redundant action]
  E -->|Would fail| G[Return observation and recover]
  E -->|Legal| H[Apply action to world]
  H --> I{Goal holds?}
  I -->|Yes| J[Success]
  I -->|No| K{Recovery budget left?}
  K -->|Yes| C
  K -->|No| L[Stop]
  F --> C
  G --> K
```

Three model interfaces share the environment:

| Mode | Model output | Feedback cadence |
| --- | --- | --- |
| Tool-level | Full tool list | Replan after the list is abandoned |
| Planner | Subgoal lines parsed into tools | Replan after the list is abandoned |
| ReAct | One tool action | Model is called after each action |

Pydantic validates the six tool argument models before the world is changed. Retrieval uses Chroma with a hashed bag-of-words representation; it is not a neural embedding model. A BFS solver builds the reachable task set and scripted tests, but the live model does not call BFS.

## Results and iteration

The baseline used Qwen2.5 7B Instruct through Ollama at temperature 0. The best later result is in `results/runs/v2/state-exploration-recovery.json`.

| Development step | Planner | Tool | ReAct |
| --- | ---: | ---: | ---: |
| Replan every step | 17/42 | 7/42 | 6/42 |
| Keep a valid plan | 17/42 | 15/42 | 6/42 |
| Refuse repeated state-action pairs | 17/42 | 14/42 | 6/42 |
| Name closed containers in guidance | 18/42 | 16/42 | 11/42 |
| Prioritize a visible goal object | 21/42 | 17/42 | 19/42 |
| Redirect a return to a searched room | **21/42** | **17/42** | **25/42** |

The final exploration step increased the combined result from 57/126 to 63/126, all six additional successes coming from ReAct. Navigation misses fell from 22 to 17, and no task solved in the previous V2 stage was lost. Planner and tool-level scores did not improve in that final step.

- [Complete results and run-by-run comparisons](docs/results.md)
- [V2.4 exploration-recovery analysis](analysis/v2_4_exploration_recovery.md)
- [Failure taxonomy and baseline notes](analysis/failure_analysis.md)

## Reproduce

```bash
python3 -m venv .venv
.venv/bin/pip install -e . pytest
PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 .venv/bin/pytest -q
.venv/bin/python -m hta demo --mode tool --feedback observe --task box-book-box
```

For measured model runs, start Ollama with `qwen2.5:7b-instruct`. Evaluation commands write new run files under `results/runs/`; the frozen baseline files are protected from overwrite. Tests use a scripted model and do not require the GPU.

## Scope and limitations

This is a **text planning benchmark**, not ALFWorld and not a robot controller. The environment is small, only 42 reachable tasks are measured, and the skill notes do not reveal hidden object locations. Seventeen episodes in the latest run still fail to reach the other wing. Results are useful for studying planning and recovery behaviour, not for claiming general household or physical-robot competence.
