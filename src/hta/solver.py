"""Shortest action sequence that reaches a goal. Used by tests, not by the live model."""

from __future__ import annotations

from collections import deque

from hta.world import DOORS, Goal, World, satisfied


def _key(world: World) -> tuple:
    floor = tuple((room, tuple(sorted(items))) for room, items in sorted(world.floor.items()))
    boxes = tuple(
        (name, box.room, box.open, tuple(sorted(box.items)))
        for name, box in sorted(world.containers.items())
    )
    return (world.agent, world.holding, floor, boxes)


def candidates(world: World) -> list[dict]:
    actions: list[dict] = []
    for room in world.neighbours():
        actions.append({"tool": "go", "args": {"room": room}})
    for name, box in world.containers.items():
        if box.room != world.agent:
            continue
        if box.open:
            actions.append({"tool": "close", "args": {"name": name}})
            for item in box.items:
                if world.holding is None:
                    actions.append({"tool": "take", "args": {"item": item}})
        else:
            actions.append({"tool": "open", "args": {"name": name}})
    for item in world.floor.get(world.agent, []):
        if world.holding is None:
            actions.append({"tool": "take", "args": {"item": item}})
    if world.holding:
        actions.append({"tool": "put", "args": {"item": world.holding, "target": "floor"}})
        for name, box in world.containers.items():
            if box.room == world.agent and box.open:
                actions.append({"tool": "put", "args": {"item": world.holding, "target": name}})
    return actions


def solve(world: World, goal: Goal, max_depth: int = 12) -> list[dict] | None:
    if satisfied(world, goal):
        return []
    queue: deque[tuple[World, list[dict]]] = deque([(world.copy(), [])])
    seen = {_key(world)}
    while queue:
        current, path = queue.popleft()
        if len(path) >= max_depth:
            continue
        for action in candidates(current):
            nxt = current.copy()
            ok, _ = nxt.apply(action["tool"], action["args"])
            if not ok:
                continue
            marker = _key(nxt)
            if marker in seen:
                continue
            seen.add(marker)
            step = path + [action]
            if satisfied(nxt, goal):
                return step
            queue.append((nxt, step))
    return None


def phrase(action: dict) -> str:
    tool = action["tool"]
    args = action["args"]
    if tool == "go":
        return f"go to {args['room']}"
    if tool == "open":
        return f"open {args['name']}"
    if tool == "close":
        return f"close {args['name']}"
    if tool == "take":
        return f"take {args['item']}"
    if tool == "put" and args.get("target") == "floor":
        return f"put {args['item']} on floor"
    if tool == "put":
        return f"put {args['item']} in {args['target']}"
    if tool == "look":
        return "look"
    raise ValueError(tool)


def connected(room: str, other: str) -> bool:
    return (room, other) in DOORS
