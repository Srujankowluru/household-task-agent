"""Rooms, closed containers, and one held object."""

from __future__ import annotations

from dataclasses import dataclass, field


ROOMS = ("hall", "kitchen", "bedroom")
DOORS = {
    ("hall", "kitchen"),
    ("kitchen", "hall"),
    ("hall", "bedroom"),
    ("bedroom", "hall"),
}


@dataclass
class Container:
    room: str
    open: bool
    items: list[str]


@dataclass
class World:
    agent: str = "hall"
    holding: str | None = None
    floor: dict[str, list[str]] = field(default_factory=dict)
    containers: dict[str, Container] = field(default_factory=dict)

    def copy(self) -> World:
        return World(
            self.agent,
            self.holding,
            {room: list(items) for room, items in self.floor.items()},
            {
                name: Container(box.room, box.open, list(box.items))
                for name, box in self.containers.items()
            },
        )

    def neighbours(self) -> list[str]:
        return [room for room in ROOMS if (self.agent, room) in DOORS]

    def apply(self, tool: str, args: dict) -> tuple[bool, str]:
        if tool == "look":
            return True, self.describe()
        if tool == "go":
            return self._go(str(args.get("room", "")))
        if tool == "open":
            return self._open(str(args.get("name", "")))
        if tool == "close":
            return self._close(str(args.get("name", "")))
        if tool == "take":
            return self._take(str(args.get("item", "")))
        if tool == "put":
            return self._put(str(args.get("item", "")), str(args.get("target", "")), args.get("room"))
        return False, f"unknown tool {tool}"

    def describe(self) -> str:
        lines = [f"You are in the {self.agent}."]
        loose = ", ".join(self.floor.get(self.agent, [])) or "nothing"
        lines.append(f"Floor: {loose}.")
        for name, box in self.containers.items():
            if box.room != self.agent:
                continue
            state = "open" if box.open else "closed"
            if box.open:
                inside = ", ".join(box.items) or "empty"
                lines.append(f"{name} ({state}): {inside}.")
            else:
                lines.append(f"{name} ({state}).")
        doors = ", ".join(self.neighbours()) or "none"
        lines.append(f"Doors to: {doors}.")
        lines.append(f"Holding: {self.holding or 'nothing'}.")
        return " ".join(lines)

    def _go(self, room: str) -> tuple[bool, str]:
        if room == self.agent:
            return True, f"You are already in the {room}. " + self.describe()
        if (self.agent, room) not in DOORS:
            return False, f"no door from {self.agent} to {room}"
        self.agent = room
        return True, self.describe()

    def _box_here(self, name: str) -> Container | None:
        box = self.containers.get(name)
        if box is None or box.room != self.agent:
            return None
        return box

    def _open(self, name: str) -> tuple[bool, str]:
        box = self._box_here(name)
        if box is None:
            return False, f"{name} is not in the {self.agent}"
        if box.open:
            return False, f"{name} is already open"
        box.open = True
        inside = ", ".join(box.items) or "empty"
        return True, f"{name} is open: {inside}."

    def _close(self, name: str) -> tuple[bool, str]:
        box = self._box_here(name)
        if box is None:
            return False, f"{name} is not in the {self.agent}"
        if not box.open:
            return False, f"{name} is already closed"
        box.open = False
        return True, f"{name} is closed."

    def _take(self, item: str) -> tuple[bool, str]:
        if self.holding:
            return False, f"already holding {self.holding}"
        floor = self.floor.setdefault(self.agent, [])
        if item in floor:
            floor.remove(item)
            self.holding = item
            return True, f"took {item}"
        for name, box in self.containers.items():
            if box.room == self.agent and item in box.items:
                if not box.open:
                    return False, f"{name} is closed"
                box.items.remove(item)
                self.holding = item
                return True, f"took {item} from {name}"
        return False, f"{item} is not here"

    def _put(self, item: str, target: str, room: str | None = None) -> tuple[bool, str]:
        if self.holding != item:
            return False, f"not holding {item}"
        if room and str(room) != self.agent:
            return False, f"go to the {room} before putting {item} down"
        if target in {"floor", self.agent}:
            self.floor.setdefault(self.agent, []).append(item)
            self.holding = None
            return True, f"put {item} on the {self.agent} floor"
        box = self._box_here(target)
        if box is None:
            return False, f"{target} is not in the {self.agent}"
        if not box.open:
            return False, f"{target} is closed"
        box.items.append(item)
        self.holding = None
        return True, f"put {item} in {target}"


def starting_world() -> World:
    return World(
        agent="hall",
        holding=None,
        floor={"hall": ["book"], "kitchen": ["milk"], "bedroom": ["plate"]},
        containers={
            "fridge": Container("kitchen", False, ["apple"]),
            "drawer": Container("kitchen", False, ["key"]),
            "cabinet": Container("bedroom", False, ["tea"]),
            "box": Container("hall", False, ["coin"]),
        },
    )


@dataclass(frozen=True)
class Goal:
    kind: str
    item: str
    where: str


def satisfied(world: World, goal: Goal) -> bool:
    if goal.kind == "in_room":
        return goal.item in world.floor.get(goal.where, [])
    if goal.kind == "in_container":
        box = world.containers.get(goal.where)
        return box is not None and goal.item in box.items
    return False
