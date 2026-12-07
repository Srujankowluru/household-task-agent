"""Planner, ReAct, and tool-level agents over the household tools.

`feedback="open"` executes a plan until a tool fails, then may replan.
`feedback="observe"` reads the world after each success. A later step that is
already true is skipped. A later step that would fail is not applied; the model
is asked again with that observation. ReAct already does this one action at a
time, so the observe gate is not applied to it.
`feedback="state"` is the V2 loop. It shows `world.describe()` before the first
plan and says whether the goal item is visible in this room. A plan that still
fits the world keeps running, same as observe. If that description shows the
goal item, the item is not already held, the goal is not already met, and
`take` is legal, a following close or a move to another room is dropped and
`take` runs instead. The take still goes through validation, the no-repeat
check, and `assess`. A blocked action asks for a new plan without using a
recovery, unless that same action was just blocked or the same action was
already tried from this same world state. Open and observe are unchanged. Earlier measurements stay in `results/runs/v2/state.json` and
`results/runs/v2/state-keep.json`.

`replans` counts recovery plans that were started. It does not count the first
plan, and it does not count a failure that is not followed by another plan.
The episode stops once `replans` reaches `max_replans`. With the default of 2
the agent may start the original plan plus two recoveries. The frozen baseline
used an older counter that also incremented on that last unrecovered failure,
so exhausted rows in that file show 3.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Protocol, TypedDict

from langgraph.graph import END, StateGraph

from hta.config import MAX_REPLANS, MAX_STEPS
from hta.memory import SkillMemory
from hta.tasks import Task
from hta.solver import _key
from hta.tools import assess, validate_action
from hta.world import DOORS, ROOMS, Goal, World, satisfied

MODES = ("planner", "react", "tool")
FEEDBACK = ("open", "observe", "state")
_UNSEEN = "You are in the hall. You have not looked yet. Holding nothing."

SYSTEM = {
    "planner": (
        "You plan a household task as subgoals. "
        "Reply with JSON {\"subgoals\": [\"...\"]}. "
        "Each subgoal is one of: look, go to <room>, open <name>, close <name>, "
        "take <item>, put <item> on floor, put <item> in <container>. "
        "Rooms: hall, kitchen, bedroom. The hall connects to the kitchen and the bedroom. "
        "The fridge and the drawer are in the kitchen. The cabinet is in the bedroom. The box is in the hall. "
        "Open a closed container before taking from it or putting into it. "
        "Hold one object. Do not go to the room you are already in."
    ),
    "react": (
        "You act in a household, one tool at a time. "
        "Reply with JSON {\"tool\": \"...\", \"args\": {...}}. "
        "Tools: look {}; go {room}; open {name}; close {name}; take {item}; put {item, target}. "
        "target is floor or a container name. "
        "Rooms: hall, kitchen, bedroom. The hall connects to the kitchen and the bedroom. "
        "The fridge and the drawer are in the kitchen. The cabinet is in the bedroom. The box is in the hall. "
        "If the container you need says closed, open it before take or put. "
        "Hold one object. Do not go to the room you are already in."
    ),
    "tool": (
        "You plan a household task as a list of tool calls. "
        "Reply with JSON {\"actions\": [{\"tool\": \"...\", \"args\": {...}}]}. "
        "Tools: look {}; go {room}; open {name}; close {name}; take {item}; put {item, target}. "
        "target is floor or a container name. "
        "Rooms: hall, kitchen, bedroom. The hall connects to the kitchen and the bedroom. "
        "The fridge and the drawer are in the kitchen. The cabinet is in the bedroom. The box is in the hall. "
        "Open a closed container before taking from it or putting into it. Hold one object."
    ),
}

_PATTERNS = [
    (re.compile(r"^look$"), "look", lambda _match: {}),
    (re.compile(r"^go to (\w+)$"), "go", lambda match: {"room": match.group(1)}),
    (re.compile(r"^open (\w+)$"), "open", lambda match: {"name": match.group(1)}),
    (re.compile(r"^close (\w+)$"), "close", lambda match: {"name": match.group(1)}),
    (re.compile(r"^take (\w+) from (\w+)$"), "take", lambda match: {"item": match.group(1)}),
    (re.compile(r"^take (\w+) on floor$"), "take", lambda match: {"item": match.group(1)}),
    (re.compile(r"^take (\w+)$"), "take", lambda match: {"item": match.group(1)}),
    (re.compile(r"^put (\w+) on (\w+) floor$"), "put", lambda match: {"item": match.group(1), "target": "floor", "room": match.group(2)}),
    (re.compile(r"^put (\w+) on (?:the )?floor$"), "put", lambda match: {"item": match.group(1), "target": "floor"}),
    (re.compile(r"^put (\w+) in (\w+)$"), "put", lambda match: {"item": match.group(1), "target": match.group(2)}),
]


class Chat(Protocol):
    def complete(self, system: str, user: str) -> str: ...


class AgentState(TypedDict):
    instruction: str
    skills: list
    retrieved: bool
    plan: list
    cursor: int
    observation: str
    failure: str | None
    replans: int
    steps: int
    done: bool
    trace: list
    recover: bool
    last_blocked: tuple | None


@dataclass
class Episode:
    task_id: str
    mode: str
    success: bool
    steps: int
    replans: int
    trace: list[dict] = field(default_factory=list)
    failure: str | None = None
    feedback: str = "open"


def _json_object(raw: str) -> dict:
    text = raw.strip()
    try:
        value = json.loads(text)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", text, flags=re.DOTALL)
        if not match:
            raise ValueError("no JSON object")
        value = json.loads(match.group(0))
    if not isinstance(value, dict):
        raise ValueError("JSON value is not an object")
    return value


def _subgoal(text: str) -> dict:
    cleaned = " ".join(text.lower().strip().strip(".").split())
    cleaned = cleaned.replace(" the ", " ")
    if cleaned.startswith("the "):
        cleaned = cleaned[4:]
    for pattern, tool, args in _PATTERNS:
        match = pattern.match(cleaned)
        if match:
            return {"tool": tool, "args": args(match)}
    raise ValueError(f"bad subgoal: {text}")


def parse_plan(mode: str, raw: str) -> list[dict]:
    payload = _json_object(raw)
    if mode == "react":
        tool = str(payload.get("tool", "")).lower()
        args = payload.get("args") or {}
        if not isinstance(args, dict):
            raise ValueError("args must be an object")
        return [{"tool": tool, "args": {str(key): value for key, value in args.items()}}]
    if mode == "planner":
        subgoals = payload.get("subgoals")
        if not isinstance(subgoals, list) or not subgoals:
            raise ValueError("subgoals must be a non-empty list")
        return [_subgoal(str(item)) for item in subgoals]
    actions = payload.get("actions")
    if not isinstance(actions, list) or not actions:
        raise ValueError("actions must be a non-empty list")
    plan = []
    for action in actions:
        if not isinstance(action, dict):
            raise ValueError("each action must be an object")
        tool = str(action.get("tool", "")).lower()
        args = action.get("args") or {}
        plan.append({"tool": tool, "args": {str(key): value for key, value in args.items()}})
    return plan


def _visible_here(world: World, item: str) -> bool:
    if world.holding == item:
        return True
    if item in world.floor.get(world.agent, []):
        return True
    return any(
        box.room == world.agent and box.open and item in box.items for box in world.containers.values()
    )


def _closed_here(world: World) -> list[str]:
    return [name for name, box in world.containers.items() if box.room == world.agent and not box.open]


def _visible_in_observation(observation: str, item: str) -> bool:
    """True when the observation text itself names the item in a visible slot.

    Closed containers are omitted from `describe()`, so a hidden item does not match.
    """
    floor = re.search(r"Floor: ([^.]+)\.", observation)
    if floor and item in [part.strip() for part in floor.group(1).split(",")]:
        return True
    for match in re.finditer(r"\(open\): ([^.]+)\.", observation):
        if item in [part.strip() for part in match.group(1).split(",")]:
            return True
    opened = re.search(r" is open: ([^.]+)\.", observation)
    if opened and item in [part.strip() for part in opened.group(1).split(",")]:
        return True
    return False


def _collect_before_leaving(world: World, goal: Goal) -> bool:
    """Whether take is the next legal step for a goal item the observation shows."""
    if world.holding == goal.item or satisfied(world, goal):
        return False
    if not _visible_in_observation(world.describe(), goal.item):
        return False
    status, _reason = assess(world, "take", {"item": goal.item})
    return status == "run"


def _room_searched(world: World, room: str, visited: set[str]) -> bool:
    if room not in visited:
        return False
    return not any(box.room == room and not box.open for box in world.containers.values())


def _next_hop(src: str, dest: str) -> str | None:
    if (src, dest) in DOORS:
        return dest
    if src != "hall" and (src, "hall") in DOORS and ("hall", dest) in DOORS:
        return "hall"
    return None


def _explore_redirect(world: World, goal: Goal, dest: str, visited: set[str]) -> str | None:
    """Send a return to a searched room toward an unvisited room, through the hall.

    Fires only when the goal item is still unseen, nothing in the current room
    is left to open, and the proposed room has already been searched. A move
    that is the legal next hop toward an unvisited room is left alone. Hidden
    container contents are not used.
    """
    if world.holding == goal.item or satisfied(world, goal):
        return None
    if _visible_in_observation(world.describe(), goal.item) or _closed_here(world):
        return None
    unvisited = [room for room in ROOMS if room not in visited]
    if not unvisited or dest not in visited or not _room_searched(world, dest, visited):
        return None
    hops = {hop for room in unvisited if (hop := _next_hop(world.agent, room)) is not None}
    if dest in hops:
        return None
    direct = [room for room in unvisited if (world.agent, room) in DOORS]
    if direct:
        return direct[0]
    if "hall" in hops and (world.agent, "hall") in DOORS:
        return "hall"
    return None


def _search_cue(world: World, item: str) -> str | None:
    """Point at closed containers without saying what is inside them."""
    if _visible_here(world, item):
        return None
    closed = _closed_here(world)
    if not closed:
        return None
    if len(closed) == 1:
        listed = f"{closed[0]} remains closed, and its contents are unknown"
    else:
        listed = ", ".join(closed[:-1]) + f" and {closed[-1]} remain closed, and their contents are unknown"
    inspect = "it" if len(closed) == 1 else "them"
    return (
        "The goal item is not visible in this room; "
        f"{listed}. Consider inspecting {inspect} before leaving."
    )


def _focus(world: World, item: str) -> str:
    """Say whether the goal item is visible from this room. Closed containers stay closed."""
    if world.holding == item:
        return f"{item} is in your hand."
    if item in world.floor.get(world.agent, []):
        return f"{item} is on the floor here."
    for name, box in world.containers.items():
        if box.room == world.agent and box.open and item in box.items:
            return f"{item} is in the open {name}."
    closed = _closed_here(world)
    if closed:
        return f"{item} is not visible in the {world.agent}. Still closed here: {', '.join(closed)}."
    return f"{item} is not visible in the {world.agent}."


def _prompt(
    instruction: str,
    observation: str,
    skills: list[str],
    failure: str | None,
    refresh: bool = False,
    focus: str | None = None,
) -> str:
    obs = observation or ""
    fail = failure or ""
    cue = None
    marker = "The goal item is not visible"
    if marker in fail:
        cue = fail[fail.find(marker):].strip()
        fail = fail[: fail.find(marker)].strip(" .")
        if cue in obs:
            obs = obs.replace(cue, "").strip()
    elif marker in obs:
        cue = obs[obs.find(marker):].strip()
        obs = obs[: obs.find(marker)].strip()
    lines = [f"Task: {instruction}", f"Observation: {obs}"]
    if focus:
        lines.append(focus)
    if skills:
        lines.append("Skills:")
        lines.extend(f"- {skill}" for skill in skills)
    if fail:
        lines.append(f"The last plan failed: {fail}")
        lines.append("Make a new plan from the observation.")
    elif refresh and not cue:
        lines.append("Continue from this observation. Do not repeat a step it already shows is done.")
    if cue:
        lines.append(cue)
    return "\n".join(lines)


def run_episode(
    mode: str,
    task: Task,
    world: World,
    chat: Chat,
    memory: SkillMemory,
    max_steps: int = MAX_STEPS,
    max_replans: int = MAX_REPLANS,
    feedback: str = "open",
) -> Episode:
    if mode not in MODES:
        raise ValueError(mode)
    if feedback not in FEEDBACK:
        raise ValueError(feedback)
    attempted: set[tuple] = set()
    cued: set[tuple] = set()
    visited: set[str] = {world.agent}

    def abandon(state: dict, failure: str, trace: list, steps: int, observation: str) -> dict:
        payload = {
            "trace": trace,
            "steps": steps,
            "observation": observation,
            "failure": failure,
            "plan": [],
            "cursor": 0,
            "done": False,
            "recover": False,
        }
        if state["replans"] < max_replans and steps < max_steps:
            payload["replans"] = state["replans"] + 1
            payload["recover"] = True
        return payload

    def retrieve(state: dict) -> dict:
        if state["retrieved"]:
            return {}
        return {"skills": memory.query(state["instruction"]), "retrieved": True}

    def decide(state: dict) -> dict:
        if feedback == "state" and satisfied(world, task.goal):
            return {"done": True, "failure": None, "recover": False, "plan": [], "cursor": 0}
        if state["plan"] and state["cursor"] < len(state["plan"]) and not state["failure"]:
            return {}
        raw = chat.complete(
            SYSTEM[mode],
            _prompt(
                state["instruction"],
                state["observation"],
                state["skills"],
                state["failure"],
                refresh=feedback == "state" and state["steps"] > 0 and not state["failure"],
                focus=_focus(world, task.goal.item) if feedback == "state" else None,
            ),
        )
        try:
            plan = parse_plan(mode, raw)
        except (ValueError, KeyError, json.JSONDecodeError) as exc:
            return abandon(state, str(exc), state["trace"], state["steps"], state["observation"])
        return {"plan": plan, "cursor": 0, "failure": None, "recover": False}

    def step(state: dict) -> dict:
        visited.add(world.agent)
        if not state["plan"] or state["cursor"] >= len(state["plan"]):
            return abandon(state, state["failure"] or "empty plan", state["trace"], state["steps"], state["observation"])
        action = state["plan"][state["cursor"]]
        tool = str(action.get("tool", "")).lower()
        raw_args = action.get("args") or {}
        try:
            args = validate_action(tool, raw_args)
        except ValueError as exc:
            return fail(state, tool, raw_args if isinstance(raw_args, dict) else {}, str(exc), blocked=True)

        if (
            feedback == "state"
            and _collect_before_leaving(world, task.goal)
            and (tool == "close" or (tool == "go" and args.get("room") != world.agent))
        ):
            return {
                "plan": [{"tool": "take", "args": {"item": task.goal.item}}],
                "cursor": 0,
                "failure": None,
                "recover": False,
                "observation": world.describe(),
            }

        if feedback == "state" and tool == "go" and args.get("room") != world.agent:
            hop = _explore_redirect(world, task.goal, str(args.get("room")), visited)
            if hop and hop != args.get("room") and (world.agent, hop) in DOORS:
                return {
                    "plan": [{"tool": "go", "args": {"room": hop}}],
                    "cursor": 0,
                    "failure": None,
                    "recover": False,
                    "observation": world.describe(),
                }
            cue = _search_cue(world, task.goal.item)
            marker = _key(world)
            if cue and marker not in cued:
                cued.add(marker)
                return {
                    "failure": cue,
                    "observation": world.describe(),
                    "plan": [],
                    "cursor": 0,
                    "done": False,
                    "recover": True,
                    "replans": state["replans"],
                    "trace": list(state["trace"]),
                    "steps": state["steps"],
                }

        if feedback == "state":
            pair = (_key(world), (tool, tuple(sorted((str(key), str(value)) for key, value in args.items()))))
            if pair in attempted:
                return fail(
                    state,
                    tool,
                    args,
                    f"already tried {tool} from this state. {world.describe()}",
                    blocked=True,
                )
            attempted.add(pair)

        if feedback in {"observe", "state"} and mode != "react":
            status, reason = assess(world, tool, args)
            if status == "skip":
                return succeed(state, tool, args, f"skipped: {reason}. {world.describe()}", skipped=True)
            if status == "replan":
                return fail(state, tool, args, f"{reason}. {world.describe()}", blocked=True)

        ok, observation = world.apply(tool, dict(args))
        if not ok:
            return fail(state, tool, args, observation, blocked=False)
        return succeed(state, tool, args, observation, skipped=False)

    def succeed(state: dict, tool: str, args: dict, observation: str, skipped: bool) -> dict:
        trace = list(state["trace"])
        entry = {"tool": tool, "args": args, "ok": True, "observation": observation}
        if skipped:
            entry["skipped"] = True
        trace.append(entry)
        steps = state["steps"] + 1
        cursor = state["cursor"] + 1
        done = satisfied(world, task.goal)
        if done:
            return {
                "trace": trace,
                "steps": steps,
                "observation": observation,
                "done": True,
                "failure": None,
                "recover": False,
                "cursor": cursor,
            }
        if cursor < len(state["plan"]):
            return {
                "trace": trace,
                "steps": steps,
                "observation": observation,
                "done": False,
                "failure": None,
                "recover": False,
                "cursor": cursor,
            }
        if mode == "react":
            return {
                "trace": trace,
                "steps": steps,
                "observation": observation,
                "done": False,
                "failure": None,
                "recover": False,
                "cursor": cursor,
            }
        return abandon(
            {**state, "trace": trace, "steps": steps, "observation": observation},
            "goal not reached",
            trace,
            steps,
            observation,
        )

    def fail(state: dict, tool: str, args: dict, observation: str, blocked: bool) -> dict:
        if feedback == "state":
            described = world.describe()
            if described not in observation:
                observation = f"{observation} {described}"
            if blocked:
                cue = _search_cue(world, task.goal.item)
                marker = _key(world)
                if cue and marker not in cued and cue not in observation:
                    cued.add(marker)
                    observation = f"{observation} {cue}"
        trace = list(state["trace"])
        entry = {"tool": tool, "args": args, "ok": False, "observation": observation}
        if blocked:
            entry["blocked"] = True
        trace.append(entry)
        steps = state["steps"] + 1
        if feedback == "state" and steps < max_steps:
            signature = (tool, tuple(sorted((str(key), str(value)) for key, value in args.items())))
            if signature != state.get("last_blocked"):
                return {
                    "trace": trace,
                    "steps": steps,
                    "observation": observation,
                    "failure": observation,
                    "plan": [],
                    "cursor": 0,
                    "done": False,
                    "recover": True,
                    "replans": state["replans"],
                    "last_blocked": signature,
                }
        return abandon(state, observation, trace, steps, observation)

    def after_decide(state: dict) -> str:
        if state["done"]:
            return END
        if state["plan"] and state["cursor"] < len(state["plan"]):
            return "step"
        if state["steps"] >= max_steps:
            return END
        if state["recover"]:
            return "decide"
        return END

    def after_step(state: dict) -> str:
        if state["done"] or state["steps"] >= max_steps:
            return END
        if state["failure"]:
            return "decide" if state["recover"] else END
        if state["cursor"] < len(state["plan"]):
            return "step"
        return "decide"

    graph = StateGraph(AgentState)
    graph.add_node("retrieve", retrieve)
    graph.add_node("decide", decide)
    graph.add_node("step", step)
    graph.set_entry_point("retrieve")
    graph.add_edge("retrieve", "decide")
    graph.add_conditional_edges("decide", after_decide, {"step": "step", "decide": "decide", END: END})
    graph.add_conditional_edges("step", after_step, {"step": "step", "decide": "decide", END: END})
    app = graph.compile()
    final = app.invoke(
        {
            "instruction": task.instruction,
            "skills": [],
            "retrieved": False,
            "plan": [],
            "cursor": 0,
            "observation": world.describe() if feedback == "state" else _UNSEEN,
            "failure": None,
            "replans": 0,
            "steps": 0,
            "done": False,
            "trace": [],
            "recover": False,
            "last_blocked": None,
        },
        config={"recursion_limit": 80},
    )
    return Episode(
        task_id=task.id,
        mode=mode,
        success=bool(final["done"]) and satisfied(world, task.goal),
        steps=int(final["steps"]),
        replans=int(final["replans"]),
        trace=list(final["trace"]),
        failure=None if final["done"] else (final.get("failure") or "step limit"),
        feedback=feedback,
    )
