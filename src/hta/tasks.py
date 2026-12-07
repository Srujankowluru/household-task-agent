"""Fixed household goals. Every task starts from the same map."""

from __future__ import annotations

from dataclasses import dataclass

from hta.solver import solve
from hta.world import ROOMS, Goal, starting_world


ITEMS = ("apple", "milk", "key", "book", "plate", "tea", "coin")
CONTAINERS = ("fridge", "drawer", "cabinet", "box")


@dataclass(frozen=True)
class Task:
    id: str
    instruction: str
    goal: Goal


def build_tasks() -> list[Task]:
    world = starting_world()
    tasks: list[Task] = []
    for item in ITEMS:
        for room in ROOMS:
            goal = Goal("in_room", item, room)
            if goal.item in world.floor.get(room, []):
                continue
            if solve(world, goal) is None:
                continue
            tasks.append(Task(f"room-{item}-{room}", f"Put the {item} on the {room} floor.", goal))
    for item in ITEMS:
        for name in CONTAINERS:
            goal = Goal("in_container", item, name)
            box = world.containers[name]
            if item in box.items:
                continue
            if solve(world, goal) is None:
                continue
            tasks.append(Task(f"box-{item}-{name}", f"Put the {item} in the {name}.", goal))
    tasks.sort(key=lambda task: task.id)
    return tasks
