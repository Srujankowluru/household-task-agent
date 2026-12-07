"""Typed arguments for the six household tools, checked before the world changes."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, ValidationError, field_validator

from hta.world import DOORS, World


class _Strict(BaseModel):
    # Ignore unused keys. The world already read only the fields it knows.
    model_config = ConfigDict(extra="ignore", strict=True)


def _nonempty(value: str) -> str:
    if not value.strip():
        raise ValueError("must not be empty")
    return value


class LookArgs(_Strict):
    """look has no arguments."""


class GoArgs(_Strict):
    room: str

    @field_validator("room")
    @classmethod
    def room_text(cls, value: str) -> str:
        return _nonempty(value)


class OpenArgs(_Strict):
    name: str

    @field_validator("name")
    @classmethod
    def name_text(cls, value: str) -> str:
        return _nonempty(value)


class CloseArgs(_Strict):
    name: str

    @field_validator("name")
    @classmethod
    def name_text(cls, value: str) -> str:
        return _nonempty(value)


class TakeArgs(_Strict):
    item: str

    @field_validator("item")
    @classmethod
    def item_text(cls, value: str) -> str:
        return _nonempty(value)


class PutArgs(_Strict):
    item: str
    target: str
    room: str | None = None

    @field_validator("item", "target")
    @classmethod
    def required_text(cls, value: str) -> str:
        return _nonempty(value)

    @field_validator("room")
    @classmethod
    def optional_room(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return _nonempty(value)


SCHEMAS: dict[str, type[_Strict]] = {
    "look": LookArgs,
    "go": GoArgs,
    "open": OpenArgs,
    "close": CloseArgs,
    "take": TakeArgs,
    "put": PutArgs,
}


def format_error(exc: ValidationError) -> str:
    parts = []
    for err in exc.errors():
        loc = ".".join(str(item) for item in err["loc"]) or "args"
        parts.append(f"{loc}: {err['msg']}")
    return "; ".join(parts)


def validate_action(tool: str, args: object) -> dict:
    """Return cleaned arguments, or raise ValueError without touching the world."""
    if not isinstance(args, dict):
        raise ValueError("args must be an object")
    model = SCHEMAS.get(tool)
    if model is None:
        raise ValueError(f"unknown tool {tool}")
    try:
        parsed = model.model_validate(args)
    except ValidationError as exc:
        raise ValueError(format_error(exc)) from exc
    return parsed.model_dump()


def assess(world: World, tool: str, args: dict) -> tuple[Literal["run", "skip", "replan"], str]:
    """Decide whether the next planned action still fits the current world.

    `skip` means the action is already true, so the plan can continue.
    `replan` means executing it would fail, so the model should see this state first.
    """
    if tool == "look":
        return "run", ""
    if tool == "go":
        room = args["room"]
        if room == world.agent:
            return "skip", f"already in the {room}"
        if (world.agent, room) not in DOORS:
            return "replan", f"no door from {world.agent} to {room}"
        return "run", ""
    if tool == "open":
        box = _box(world, args["name"])
        if box is None:
            return "replan", f"{args['name']} is not in the {world.agent}"
        if box.open:
            return "skip", f"{args['name']} is already open"
        return "run", ""
    if tool == "close":
        box = _box(world, args["name"])
        if box is None:
            return "replan", f"{args['name']} is not in the {world.agent}"
        if not box.open:
            return "skip", f"{args['name']} is already closed"
        return "run", ""
    if tool == "take":
        item = args["item"]
        if world.holding == item:
            return "skip", f"already holding {item}"
        if world.holding:
            return "replan", f"already holding {world.holding}"
        if item in world.floor.get(world.agent, []):
            return "run", ""
        for name, box in world.containers.items():
            if box.room == world.agent and item in box.items:
                if not box.open:
                    return "replan", f"{name} is closed"
                return "run", ""
        return "replan", f"{item} is not here"
    if tool == "put":
        item = args["item"]
        target = args["target"]
        room = args.get("room")
        if world.holding != item:
            return "replan", f"not holding {item}"
        if room and room != world.agent:
            return "replan", f"go to the {room} before putting {item} down"
        if target in {"floor", world.agent}:
            return "run", ""
        box = _box(world, target)
        if box is None:
            return "replan", f"{target} is not in the {world.agent}"
        if not box.open:
            return "replan", f"{target} is closed"
        return "run", ""
    return "replan", f"unknown tool {tool}"


def _box(world: World, name: str):
    box = world.containers.get(name)
    if box is None or box.room != world.agent:
        return None
    return box
