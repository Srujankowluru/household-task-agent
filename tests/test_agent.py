import json

from hta.agents import parse_plan, run_episode
from hta.memory import SkillMemory
from hta.solver import phrase, solve
from hta.tasks import build_tasks
from hta.world import starting_world


class Oracle:
    def __init__(self, world, goal, mode: str, bad_first: bool = False) -> None:
        self.world = world
        self.goal = goal
        self.mode = mode
        self.bad_first = bad_first
        self.used_bad = False

    def complete(self, system: str, user: str) -> str:
        del system, user
        if self.bad_first and not self.used_bad:
            self.used_bad = True
            if self.mode == "planner":
                return json.dumps({"subgoals": ["take missing"]})
            if self.mode == "react":
                return json.dumps({"tool": "take", "args": {"item": "missing"}})
            return json.dumps({"actions": [{"tool": "take", "args": {"item": "missing"}}]})
        actions = solve(self.world, self.goal)
        assert actions
        if self.mode == "react":
            return json.dumps(actions[0])
        if self.mode == "planner":
            return json.dumps({"subgoals": [phrase(action) for action in actions]})
        return json.dumps({"actions": actions})


def test_tasks_are_solvable():
    tasks = build_tasks()
    assert len(tasks) >= 40
    for task in tasks:
        assert solve(starting_world(), task.goal)


def test_phrase_round_trip():
    actions = solve(starting_world(), build_tasks()[0].goal)
    raw = json.dumps({"subgoals": [phrase(action) for action in actions]})
    assert parse_plan("planner", raw) == actions


def test_each_architecture_solves_sample():
    tasks = build_tasks()[:3]
    for mode in ("planner", "react", "tool"):
        for task in tasks:
            world = starting_world()
            episode = run_episode(mode, task, world, Oracle(world, task.goal, mode), SkillMemory())
            assert episode.success, (mode, task.id, episode.failure, episode.trace)


def test_replan_after_a_bad_action():
    task = build_tasks()[0]
    world = starting_world()
    episode = run_episode("react", task, world, Oracle(world, task.goal, "react", bad_first=True), SkillMemory())
    assert episode.success
    assert episode.replans >= 1
    assert episode.trace[0]["ok"] is False


def test_skills_mention_closed_containers():
    notes = SkillMemory().query("closed container opened")
    assert any("closed" in note.lower() or "opened" in note.lower() for note in notes)


def test_baseline_file_is_unchanged():
    import hashlib
    from pathlib import Path

    path = Path(__file__).resolve().parents[1] / "results" / "baseline" / "architectures.json"
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    assert digest == "c2ed43f0226764bc1fde6329fe5507e75b0e2f138f373d04463c008532724507"
    payload = json.loads(path.read_text())
    assert payload["summary"]["tool"]["success"] == 15
    assert payload["summary"]["planner"]["success"] == 9
    assert payload["summary"]["react"]["success"] == 2
    assert payload["summary"]["tool"]["tasks"] == 42


def test_tool_schemas_reject_bad_arguments():
    import pytest

    from hta.tools import validate_action

    assert validate_action("look", {}) == {}
    assert validate_action("put", {"item": "book", "target": "box"})["room"] is None
    assert validate_action("take", {"item": "apple", "target": "floor"}) == {"item": "apple"}
    assert validate_action("go", {"room": "kitchen", "now": True}) == {"room": "kitchen"}
    with pytest.raises(ValueError, match="unknown tool"):
        validate_action("drop", {})
    with pytest.raises(ValueError, match="room"):
        validate_action("go", {})
    with pytest.raises(ValueError, match="string"):
        validate_action("go", {"room": 1})


def test_world_reports_missing_closed_and_illegal_moves():
    world = starting_world()
    ok, missing = world.apply("take", {"item": "apple"})
    assert not ok and "not here" in missing
    assert world.holding is None
    assert world.apply("go", {"room": "kitchen"})[0]
    ok, closed = world.apply("take", {"item": "apple"})
    assert not ok and "closed" in closed
    assert world.containers["fridge"].items == ["apple"]
    assert world.holding is None
    world.agent = "bedroom"
    ok, door = world.apply("go", {"room": "kitchen"})
    assert not ok and "no door" in door
    assert world.agent == "bedroom"


def test_invalid_arguments_do_not_change_the_world():
    task = next(item for item in build_tasks() if item.id == "room-milk-hall")
    world = starting_world()

    class BadType:
        def complete(self, system: str, user: str) -> str:
            del system, user
            return json.dumps({"actions": [{"tool": "go", "args": {"room": 1}}]})

    episode = run_episode("tool", task, world, BadType(), SkillMemory(), max_replans=0)
    assert not episode.success
    assert world.agent == "hall"
    assert episode.trace[0]["ok"] is False
    assert episode.trace[0]["blocked"] is True
    assert "room" in episode.failure


def test_observation_changes_when_the_agent_moves():
    world = starting_world()
    _, here = world.apply("look", {})
    _, moved = world.apply("go", {"room": "kitchen"})
    assert "hall" in here
    assert "kitchen" in moved
    assert here != moved


def test_observe_skips_a_repeated_open_and_open_loop_does_not():
    task = next(item for item in build_tasks() if item.id == "room-apple-hall")
    plan = {
        "actions": [
            {"tool": "go", "args": {"room": "kitchen"}},
            {"tool": "open", "args": {"name": "fridge"}},
            {"tool": "open", "args": {"name": "fridge"}},
            {"tool": "take", "args": {"item": "apple"}},
            {"tool": "go", "args": {"room": "hall"}},
            {"tool": "put", "args": {"item": "apple", "target": "floor"}},
        ]
    }

    class Once:
        def __init__(self) -> None:
            self.calls = 0

        def complete(self, system: str, user: str) -> str:
            del system, user
            self.calls += 1
            return json.dumps(plan)

    observe_chat = Once()
    observe_world = starting_world()
    observed = run_episode(
        "tool", task, observe_world, observe_chat, SkillMemory(), max_replans=0, feedback="observe"
    )
    assert observed.success
    assert observe_chat.calls == 1
    assert any(step.get("skipped") for step in observed.trace)
    assert "apple" in observe_world.floor["hall"]

    open_chat = Once()
    open_world = starting_world()
    opened = run_episode("tool", task, open_world, open_chat, SkillMemory(), max_replans=0, feedback="open")
    assert not opened.success
    assert open_world.holding is None
    assert any((not step["ok"]) and "already open" in step["observation"] for step in opened.trace)


def test_observe_replans_from_the_latest_observation():
    task = next(item for item in build_tasks() if item.id == "room-milk-hall")
    prompts = []

    class TwoPlans:
        def complete(self, system: str, user: str) -> str:
            del system
            prompts.append(user)
            if len(prompts) == 1:
                return json.dumps(
                    {
                        "actions": [
                            {"tool": "go", "args": {"room": "kitchen"}},
                            {"tool": "go", "args": {"room": "bedroom"}},
                        ]
                    }
                )
            return json.dumps(
                {
                    "actions": [
                        {"tool": "take", "args": {"item": "milk"}},
                        {"tool": "go", "args": {"room": "hall"}},
                        {"tool": "put", "args": {"item": "milk", "target": "floor"}},
                    ]
                }
            )

    world = starting_world()
    episode = run_episode("tool", task, world, TwoPlans(), SkillMemory(), feedback="observe")
    assert episode.success
    assert episode.replans == 1
    assert "kitchen" in prompts[1]
    assert "no door" in prompts[1]
    assert not any(step["ok"] and step["args"].get("room") == "bedroom" for step in episode.trace)
    assert "milk" in world.floor["hall"]


def test_retry_limit_stops_at_two_recovery_plans():
    calls = {"n": 0}

    class Bad:
        def complete(self, system: str, user: str) -> str:
            del system, user
            calls["n"] += 1
            return "not json"

    task = build_tasks()[0]
    episode = run_episode("tool", task, starting_world(), Bad(), SkillMemory(), max_replans=2)
    assert not episode.success
    assert episode.replans == 2
    assert calls["n"] == 3

    calls["n"] = 0
    stopped = run_episode("tool", task, starting_world(), Bad(), SkillMemory(), max_replans=0)
    assert stopped.replans == 0
    assert calls["n"] == 1


def test_a_look_does_not_count_as_completion():
    task = next(item for item in build_tasks() if item.id == "room-apple-hall")

    class Look:
        def complete(self, system: str, user: str) -> str:
            del system, user
            return json.dumps({"actions": [{"tool": "look", "args": {}}]})

    world = starting_world()
    episode = run_episode("tool", task, world, Look(), SkillMemory(), max_replans=0)
    assert not episode.success
    assert episode.failure == "goal not reached"
    assert "apple" not in world.floor.get("hall", [])


def test_state_keeps_a_valid_plan_and_stops_an_illegal_continuation():
    task = next(item for item in build_tasks() if item.id == "room-milk-hall")
    prompts: list[str] = []

    class Steps:
        def complete(self, system: str, user: str) -> str:
            del system
            prompts.append(user)
            if "You are in the hall" in user:
                return json.dumps(
                    {
                        "actions": [
                            {"tool": "go", "args": {"room": "kitchen"}},
                            {"tool": "take", "args": {"item": "milk"}},
                            {"tool": "go", "args": {"room": "bedroom"}},
                        ]
                    }
                )
            return json.dumps(
                {
                    "actions": [
                        {"tool": "go", "args": {"room": "hall"}},
                        {"tool": "put", "args": {"item": "milk", "target": "floor"}},
                    ]
                }
            )

    world = starting_world()
    episode = run_episode("tool", task, world, Steps(), SkillMemory(), feedback="state")
    assert "have not looked" not in prompts[0]
    assert "Floor: book" in prompts[0]
    assert "milk is not visible in the hall" in prompts[0]
    assert episode.success
    assert episode.replans == 0
    assert len(prompts) == 3
    assert not any(step["ok"] and step["args"].get("room") == "bedroom" for step in episode.trace)
    assert "milk" in world.floor["hall"]


def test_open_loop_still_starts_without_the_room_description():
    task = next(item for item in build_tasks() if item.id == "room-milk-hall")
    seen = []

    class Once:
        def complete(self, system: str, user: str) -> str:
            del system
            seen.append(user)
            return json.dumps({"actions": [{"tool": "look", "args": {}}]})

    episode = run_episode("tool", task, starting_world(), Once(), SkillMemory(), max_replans=0, feedback="open")
    assert not episode.success
    assert "have not looked" in seen[0]
    assert "Floor: book" not in seen[0]


def test_state_does_not_call_the_model_when_the_goal_already_holds():
    task = next(item for item in build_tasks() if item.id == "room-apple-hall")
    world = starting_world()
    world.floor["hall"].append("apple")

    class Boom:
        def complete(self, system: str, user: str) -> str:
            del system, user
            raise AssertionError("the goal was already true")

    episode = run_episode("tool", task, world, Boom(), SkillMemory(), feedback="state")
    assert episode.success
    assert episode.steps == 0
    assert episode.replans == 0

    called = {"n": 0}

    class Once:
        def complete(self, system: str, user: str) -> str:
            del system, user
            called["n"] += 1
            return json.dumps({"actions": [{"tool": "look", "args": {}}]})

    open_loop = run_episode(
        "tool", task, world.copy(), Once(), SkillMemory(), max_replans=0, feedback="open"
    )
    assert called["n"] == 1
    assert open_loop.success


def test_state_does_not_spend_a_recovery_on_a_new_wrong_action():
    task = next(item for item in build_tasks() if item.id == "room-apple-hall")
    prompts: list[str] = []

    class Search:
        def complete(self, system: str, user: str) -> str:
            del system
            prompts.append(user)
            if len(prompts) == 1:
                return json.dumps({"actions": [{"tool": "take", "args": {"item": "apple"}}]})
            return json.dumps({"actions": [{"tool": "go", "args": {"room": "kitchen"}}]})

    world = starting_world()
    episode = run_episode("tool", task, world, Search(), SkillMemory(), max_replans=0, feedback="state")
    assert "apple is not visible in the hall" in prompts[0]
    assert "Still closed here: box" in prompts[0]
    assert "fridge" not in prompts[0].split("Skills:")[0]
    assert episode.replans == 0
    assert world.agent == "kitchen"
    assert world.holding is None
    assert any(step.get("blocked") for step in episode.trace)


def test_state_spends_a_recovery_when_the_same_action_is_blocked_again():
    task = next(item for item in build_tasks() if item.id == "room-apple-hall")
    calls = {"n": 0}

    class Again:
        def complete(self, system: str, user: str) -> str:
            del system, user
            calls["n"] += 1
            return json.dumps({"actions": [{"tool": "take", "args": {"item": "apple"}}]})

    world = starting_world()
    episode = run_episode("tool", task, world, Again(), SkillMemory(), max_replans=2, feedback="state")
    assert not episode.success
    assert episode.replans == 2
    assert calls["n"] == 4
    assert world.holding is None
    assert "apple" in world.containers["fridge"].items

    opened = {"n": 0}

    class Once:
        def complete(self, system: str, user: str) -> str:
            del system, user
            opened["n"] += 1
            return json.dumps({"actions": [{"tool": "take", "args": {"item": "apple"}}]})

    stopped = run_episode(
        "tool", task, starting_world(), Once(), SkillMemory(), max_replans=0, feedback="open"
    )
    assert opened["n"] == 1
    assert stopped.replans == 0
    assert not stopped.success


def test_state_rejects_a_repeated_trip_between_the_same_rooms():
    task = next(item for item in build_tasks() if item.id == "room-key-kitchen")
    prompts: list[str] = []

    class Cycle:
        def complete(self, system: str, user: str) -> str:
            del system
            prompts.append(user)
            if "already tried" in user and "You are in the hall" in user:
                return json.dumps(
                    {
                        "actions": [
                            {"tool": "open", "args": {"name": "box"}},
                            {"tool": "go", "args": {"room": "kitchen"}},
                        ]
                    }
                )
            if "fridge and drawer remain closed" in user:
                return json.dumps({"actions": [{"tool": "go", "args": {"room": "hall"}}]})
            if "contents are unknown" in user and "You are in the hall" in user:
                return json.dumps(
                    {
                        "actions": [
                            {"tool": "go", "args": {"room": "kitchen"}},
                            {"tool": "go", "args": {"room": "hall"}},
                        ]
                    }
                )
            if "You are in the kitchen" in user and "drawer (closed)" in user:
                return json.dumps(
                    {
                        "actions": [
                            {"tool": "open", "args": {"name": "drawer"}},
                            {"tool": "take", "args": {"item": "key"}},
                            {"tool": "put", "args": {"item": "key", "target": "floor"}},
                        ]
                    }
                )
            if "You are in the kitchen" in user:
                return json.dumps({"actions": [{"tool": "go", "args": {"room": "hall"}}]})
            return json.dumps(
                {
                    "actions": [
                        {"tool": "go", "args": {"room": "kitchen"}},
                        {"tool": "go", "args": {"room": "hall"}},
                    ]
                }
            )

    world = starting_world()
    episode = run_episode("tool", task, world, Cycle(), SkillMemory(), feedback="state")
    assert episode.success
    assert episode.steps < 24
    assert any("already tried" in prompt for prompt in prompts)
    assert "key" in world.floor["kitchen"]
    opened_box = False
    before = after = 0
    for step in episode.trace:
        if step["tool"] == "open" and step["args"].get("name") == "box" and step["ok"]:
            opened_box = True
        if step["tool"] == "go" and step["args"].get("room") == "kitchen" and step["ok"]:
            if opened_box:
                after += 1
            else:
                before += 1
    assert before == 1
    assert after == 1
    assert any(step.get("blocked") and "already tried" in step["observation"] for step in episode.trace)


def test_search_cue_lists_closed_containers_without_revealing_contents():
    from hta.config import MAX_STEPS

    assert MAX_STEPS == 24
    task = next(item for item in build_tasks() if item.id == "room-key-kitchen")
    world = starting_world()
    world.agent = "kitchen"
    prompts: list[str] = []

    class Search:
        def complete(self, system: str, user: str) -> str:
            del system
            prompts.append(user)
            if len(prompts) == 1:
                return json.dumps({"actions": [{"tool": "go", "args": {"room": "hall"}}]})
            if len(prompts) == 2:
                return json.dumps({"actions": [{"tool": "open", "args": {"name": "box"}}]})
            if len(prompts) == 3:
                return json.dumps({"actions": [{"tool": "open", "args": {"name": "fridge"}}]})
            return json.dumps(
                {
                    "actions": [
                        {"tool": "open", "args": {"name": "drawer"}},
                        {"tool": "take", "args": {"item": "key"}},
                        {"tool": "put", "args": {"item": "key", "target": "floor"}},
                    ]
                }
            )

    episode = run_episode("tool", task, world, Search(), SkillMemory(), feedback="state")
    assert "contents are unknown" not in prompts[0]
    assert prompts[1].count("contents are unknown") == 1
    assert "fridge and drawer remain closed" in prompts[1]
    assert "key is in the drawer" not in prompts[1]
    assert "apple" not in prompts[1]
    assert prompts[2].count("contents are unknown") == 0
    assert episode.success
    assert world.containers["fridge"].open
    assert world.containers["drawer"].open
    assert "key" in world.floor["kitchen"]
    assert any(step["tool"] == "open" and step["args"].get("name") == "fridge" and step["ok"] for step in episode.trace)
    assert any(step["tool"] == "open" and step["args"].get("name") == "drawer" and step["ok"] for step in episode.trace)


def test_search_cue_is_absent_when_the_item_is_visible_or_nothing_is_closed():
    visible = next(item for item in build_tasks() if item.id == "room-book-kitchen")
    seen: list[str] = []

    class Leave:
        def complete(self, system: str, user: str) -> str:
            del system
            seen.append(user)
            if "in your hand" in user:
                return json.dumps(
                    {
                        "actions": [
                            {"tool": "go", "args": {"room": "kitchen"}},
                            {"tool": "put", "args": {"item": "book", "target": "floor"}},
                        ]
                    }
                )
            return json.dumps({"actions": [{"tool": "go", "args": {"room": "kitchen"}}]})

    book = starting_world()
    book_episode = run_episode("tool", visible, book, Leave(), SkillMemory(), feedback="state")
    assert "contents are unknown" not in seen[0]
    assert book_episode.success
    assert book.agent == "kitchen"
    assert "book" in book.floor["kitchen"]

    hidden = next(item for item in build_tasks() if item.id == "room-key-kitchen")
    opened = starting_world()
    opened.containers["box"].open = True
    again: list[str] = []

    class Go:
        def complete(self, system: str, user: str) -> str:
            del system
            again.append(user)
            return json.dumps({"actions": [{"tool": "go", "args": {"room": "kitchen"}}]})

    run_episode("tool", hidden, opened, Go(), SkillMemory(), max_replans=0, feedback="state")
    assert "contents are unknown" not in again[0]
    assert opened.agent == "kitchen"

    plain: list[str] = []

    class OpenLoop:
        def complete(self, system: str, user: str) -> str:
            del system
            plain.append(user)
            return json.dumps({"actions": [{"tool": "go", "args": {"room": "kitchen"}}]})

    untouched = starting_world()
    run_episode("tool", hidden, untouched, OpenLoop(), SkillMemory(), max_replans=0, feedback="open")
    assert "contents are unknown" not in plain[0]
    assert untouched.agent == "kitchen"


def test_visible_goal_is_taken_before_a_planned_close():
    from hta.config import MAX_STEPS

    assert MAX_STEPS == 24
    task = next(item for item in build_tasks() if item.id == "room-key-kitchen")
    world = starting_world()
    world.agent = "kitchen"
    prompts: list[str] = []

    class CloseAfterOpen:
        def complete(self, system: str, user: str) -> str:
            del system
            prompts.append(user)
            if "in your hand" in user:
                return json.dumps({"subgoals": ["put key on floor"]})
            return json.dumps({"subgoals": ["open drawer", "close drawer", "go to hall"]})

    episode = run_episode("planner", task, world, CloseAfterOpen(), SkillMemory(), feedback="state")
    tools = [step["tool"] for step in episode.trace]
    assert tools.index("take") < (tools.index("close") if "close" in tools else len(tools))
    assert not any(step["tool"] == "close" for step in episode.trace)
    assert any(step["tool"] == "take" and step["args"].get("item") == "key" and step["ok"] for step in episode.trace)
    assert episode.success
    assert "key" in world.floor["kitchen"]
    assert "key is in the drawer" not in " ".join(prompts)


def test_visible_goal_priority_skips_held_done_hidden_and_blocked_takes():
    held_task = next(item for item in build_tasks() if item.id == "room-key-kitchen")
    held = starting_world()
    held.agent = "kitchen"
    held.holding = "key"
    held.containers["drawer"].items = []
    held.containers["drawer"].open = True
    held_prompts: list[str] = []

    class PutDown:
        def complete(self, system: str, user: str) -> str:
            del system
            held_prompts.append(user)
            return json.dumps(
                {"actions": [{"tool": "put", "args": {"item": "key", "target": "floor"}}]}
            )

    held_episode = run_episode("tool", held_task, held, PutDown(), SkillMemory(), feedback="state")
    assert held_episode.success
    assert not any(step["tool"] == "take" for step in held_episode.trace)

    done = starting_world()
    done.containers["drawer"].items = []
    done.floor["kitchen"].append("key")
    calls = {"n": 0}

    class Unused:
        def complete(self, system: str, user: str) -> str:
            del system, user
            calls["n"] += 1
            return json.dumps({"actions": [{"tool": "take", "args": {"item": "key"}}]})

    done_episode = run_episode(
        "tool", held_task, done, Unused(), SkillMemory(), feedback="state"
    )
    assert done_episode.success
    assert calls["n"] == 0
    assert done_episode.trace == []

    hidden = starting_world()
    hidden.agent = "kitchen"

    class InspectFridge:
        def complete(self, system: str, user: str) -> str:
            del system, user
            return json.dumps(
                {
                    "actions": [
                        {"tool": "open", "args": {"name": "fridge"}},
                        {"tool": "close", "args": {"name": "fridge"}},
                    ]
                }
            )

    hidden_episode = run_episode(
        "tool", held_task, hidden, InspectFridge(), SkillMemory(), max_replans=0, feedback="state"
    )
    assert [step["tool"] for step in hidden_episode.trace] == ["open", "close"]
    assert hidden.containers["fridge"].open is False
    assert "key" in hidden.containers["drawer"].items
    assert not hidden_episode.success

    several = next(item for item in build_tasks() if item.id == "room-apple-hall")
    kitchen = starting_world()
    kitchen.agent = "kitchen"
    kitchen.containers["fridge"].open = True
    several_prompts: list[str] = []

    class LeaveApple:
        def complete(self, system: str, user: str) -> str:
            del system
            several_prompts.append(user)
            if "in your hand" in user:
                return json.dumps(
                    {
                        "actions": [
                            {"tool": "go", "args": {"room": "hall"}},
                            {"tool": "put", "args": {"item": "apple", "target": "floor"}},
                        ]
                    }
                )
            return json.dumps(
                {
                    "actions": [
                        {"tool": "close", "args": {"name": "fridge"}},
                        {"tool": "go", "args": {"room": "hall"}},
                    ]
                }
            )

    several_episode = run_episode("tool", several, kitchen, LeaveApple(), SkillMemory(), feedback="state")
    assert several_episode.success
    assert "apple" in kitchen.floor["hall"]
    assert "milk" in kitchen.floor["kitchen"]
    assert any(step["tool"] == "take" and step["args"].get("item") == "apple" for step in several_episode.trace)
    assert not any(step["tool"] == "take" and step["args"].get("item") == "milk" for step in several_episode.trace)

    blocked = starting_world()
    blocked.agent = "kitchen"
    blocked.holding = "book"
    blocked.floor["hall"] = []
    blocked.containers["fridge"].open = True

    class CloseWhileHolding:
        def complete(self, system: str, user: str) -> str:
            del system, user
            return json.dumps({"actions": [{"tool": "close", "args": {"name": "fridge"}}]})

    blocked_episode = run_episode(
        "tool", several, blocked, CloseWhileHolding(), SkillMemory(), max_replans=0, feedback="state"
    )
    assert [step["tool"] for step in blocked_episode.trace] == ["close"]
    assert blocked.holding == "book"
    assert blocked.containers["fridge"].open is False
    assert "apple" in blocked.containers["fridge"].items


def test_visible_goal_priority_keeps_no_repeat_and_other_modes():
    task = next(item for item in build_tasks() if item.id == "room-key-kitchen")
    blocked = starting_world()
    blocked.agent = "kitchen"
    blocked.holding = "book"
    blocked.floor["hall"] = []
    blocked.containers["drawer"].open = True

    class RepeatTake:
        def complete(self, system: str, user: str) -> str:
            del system
            if "already tried" in user:
                return json.dumps({"actions": [{"tool": "look", "args": {}}]})
            return json.dumps(
                {"actions": [{"tool": "take", "args": {"item": "key"}}, {"tool": "take", "args": {"item": "key"}}]}
            )

    episode = run_episode("tool", task, blocked, RepeatTake(), SkillMemory(), max_replans=0, feedback="state")
    assert any(step.get("blocked") and "already tried take" in step["observation"] for step in episode.trace)
    assert blocked.holding == "book"
    assert "key" in blocked.containers["drawer"].items

    react_world = starting_world()
    react_world.agent = "kitchen"
    react_world.containers["drawer"].open = True

    class ReactTake:
        def complete(self, system: str, user: str) -> str:
            del system, user
            if react_world.holding == "key":
                return json.dumps({"tool": "put", "args": {"item": "key", "target": "floor"}})
            return json.dumps({"tool": "take", "args": {"item": "key"}})

    react_episode = run_episode("react", task, react_world, ReactTake(), SkillMemory(), feedback="state")
    assert react_episode.success
    assert react_episode.trace[0]["tool"] == "take"
    assert react_episode.trace[0]["args"].get("item") == "key"

    open_world = starting_world()
    open_world.agent = "kitchen"

    class OpenClose:
        def complete(self, system: str, user: str) -> str:
            del system, user
            return json.dumps(
                {
                    "actions": [
                        {"tool": "open", "args": {"name": "drawer"}},
                        {"tool": "close", "args": {"name": "drawer"}},
                    ]
                }
            )

    open_episode = run_episode(
        "tool", task, open_world, OpenClose(), SkillMemory(), max_replans=0, feedback="open"
    )
    assert [step["tool"] for step in open_episode.trace] == ["open", "close"]
    assert "key" in open_world.containers["drawer"].items
    assert not open_episode.success


def test_unvisited_room_is_chosen_instead_of_repeating_a_searched_wing():
    from hta.agents import _explore_redirect
    from hta.config import MAX_STEPS
    from hta.world import DOORS

    assert MAX_STEPS == 24
    tea = next(item for item in build_tasks() if item.id == "room-tea-hall")
    kitchen = starting_world()
    kitchen.agent = "kitchen"
    kitchen.containers["fridge"].open = True
    kitchen.containers["drawer"].open = True
    kitchen.containers["box"].open = True
    visited = {"hall", "kitchen"}
    assert _explore_redirect(kitchen, tea.goal, "hall", visited) is None
    assert _explore_redirect(kitchen, tea.goal, "kitchen", visited) == "hall"
    assert ("kitchen", "bedroom") not in DOORS
    hall = starting_world()
    hall.containers["box"].open = True
    hall.containers["fridge"].open = True
    hall.containers["drawer"].open = True
    assert _explore_redirect(hall, tea.goal, "kitchen", visited) == "bedroom"

    prompts: list[str] = []

    class SearchKitchen:
        def complete(self, system: str, user: str) -> str:
            del system
            prompts.append(user)
            if "cabinet (open): tea" in user or "in the open cabinet" in user:
                return json.dumps(
                    {
                        "actions": [
                            {"tool": "take", "args": {"item": "tea"}},
                            {"tool": "go", "args": {"room": "hall"}},
                            {"tool": "put", "args": {"item": "tea", "target": "floor"}},
                        ]
                    }
                )
            if "You are in the bedroom" in user:
                return json.dumps({"actions": [{"tool": "open", "args": {"name": "cabinet"}}]})
            return json.dumps(
                {
                    "actions": [
                        {"tool": "open", "args": {"name": "box"}},
                        {"tool": "go", "args": {"room": "kitchen"}},
                        {"tool": "open", "args": {"name": "fridge"}},
                        {"tool": "open", "args": {"name": "drawer"}},
                        {"tool": "go", "args": {"room": "hall"}},
                        {"tool": "go", "args": {"room": "kitchen"}},
                    ]
                }
            )

    world = starting_world()
    episode = run_episode("tool", tea, world, SearchKitchen(), SkillMemory(), feedback="state")
    assert episode.success
    assert "tea" in world.floor["hall"]
    assert any(step["tool"] == "go" and step["args"].get("room") == "bedroom" and step["ok"] for step in episode.trace)
    rooms = []
    sim = starting_world()
    for step in episode.trace:
        if step["tool"] == "go" and step["ok"] and not step.get("skipped"):
            rooms.append((sim.agent, step["args"].get("room")))
            sim.apply(step["tool"], dict(step["args"]))
    assert ("kitchen", "bedroom") not in rooms

    apple = next(item for item in build_tasks() if item.id == "room-apple-hall")

    class SearchBedroom:
        def complete(self, system: str, user: str) -> str:
            del system
            if "fridge (open): apple" in user or "in the open fridge" in user:
                return json.dumps(
                    {
                        "actions": [
                            {"tool": "take", "args": {"item": "apple"}},
                            {"tool": "go", "args": {"room": "hall"}},
                            {"tool": "put", "args": {"item": "apple", "target": "floor"}},
                        ]
                    }
                )
            if "You are in the kitchen" in user and "fridge (closed)" in user:
                return json.dumps(
                    {
                        "actions": [
                            {"tool": "open", "args": {"name": "fridge"}},
                            {"tool": "open", "args": {"name": "drawer"}},
                        ]
                    }
                )
            return json.dumps(
                {
                    "actions": [
                        {"tool": "open", "args": {"name": "box"}},
                        {"tool": "go", "args": {"room": "bedroom"}},
                        {"tool": "open", "args": {"name": "cabinet"}},
                        {"tool": "go", "args": {"room": "hall"}},
                        {"tool": "go", "args": {"room": "bedroom"}},
                    ]
                }
            )

    apple_world = starting_world()
    apple_episode = run_episode("tool", apple, apple_world, SearchBedroom(), SkillMemory(), feedback="state")
    assert apple_episode.success
    assert "apple" in apple_world.floor["hall"]
    assert any(
        step["tool"] == "go" and step["args"].get("room") == "kitchen" and step["ok"] for step in apple_episode.trace
    )


def test_exploration_leaves_closed_containers_visible_goals_and_open_loop_alone():
    task = next(item for item in build_tasks() if item.id == "room-key-kitchen")
    closed = starting_world()
    closed.agent = "kitchen"

    class LeaveClosed:
        def complete(self, system: str, user: str) -> str:
            del system, user
            return json.dumps({"actions": [{"tool": "go", "args": {"room": "hall"}}]})

    closed_episode = run_episode(
        "tool", task, closed, LeaveClosed(), SkillMemory(), max_replans=0, feedback="state"
    )
    assert closed.containers["drawer"].open is False
    assert "key" in closed.containers["drawer"].items
    assert not any(
        step["tool"] == "go" and step["args"].get("room") == "bedroom" for step in closed_episode.trace
    )

    visible = next(item for item in build_tasks() if item.id == "room-milk-hall")
    milk = starting_world()
    milk.agent = "kitchen"
    milk.containers["fridge"].open = True
    milk.containers["drawer"].open = True

    class LeaveMilk:
        def complete(self, system: str, user: str) -> str:
            del system
            if milk.holding == "milk":
                return json.dumps(
                    {
                        "actions": [
                            {"tool": "go", "args": {"room": "hall"}},
                            {"tool": "put", "args": {"item": "milk", "target": "floor"}},
                        ]
                    }
                )
            return json.dumps({"actions": [{"tool": "go", "args": {"room": "bedroom"}}]})

    milk_episode = run_episode("tool", visible, milk, LeaveMilk(), SkillMemory(), feedback="state")
    assert milk_episode.success
    assert milk_episode.trace[0]["tool"] == "take"
    assert milk_episode.trace[0]["args"].get("item") == "milk"

    held = starting_world()
    held.agent = "kitchen"
    held.holding = "key"
    held.containers["drawer"].items = []
    held.containers["fridge"].open = True
    held.containers["drawer"].open = True
    held.containers["box"].open = True

    class Carry:
        def complete(self, system: str, user: str) -> str:
            del system, user
            return json.dumps(
                {"actions": [{"tool": "put", "args": {"item": "key", "target": "floor"}}]}
            )

    held_episode = run_episode("tool", task, held, Carry(), SkillMemory(), feedback="state")
    assert held_episode.success
    assert not any(step["tool"] == "go" for step in held_episode.trace)

    done = starting_world()
    done.containers["drawer"].items = []
    done.floor["kitchen"].append("key")
    calls = {"n": 0}

    class Unused:
        def complete(self, system: str, user: str) -> str:
            del system, user
            calls["n"] += 1
            return json.dumps({"actions": [{"tool": "go", "args": {"room": "bedroom"}}]})

    done_episode = run_episode("tool", task, done, Unused(), SkillMemory(), feedback="state")
    assert done_episode.success
    assert calls["n"] == 0

    plain = starting_world()

    class OpenLoop:
        def complete(self, system: str, user: str) -> str:
            del system, user
            return json.dumps(
                {
                    "actions": [
                        {"tool": "go", "args": {"room": "kitchen"}},
                        {"tool": "go", "args": {"room": "hall"}},
                        {"tool": "go", "args": {"room": "kitchen"}},
                    ]
                }
            )

    open_episode = run_episode("tool", task, plain, OpenLoop(), SkillMemory(), max_replans=0, feedback="open")
    assert [step["args"].get("room") for step in open_episode.trace if step["tool"] == "go"] == [
        "kitchen",
        "hall",
        "kitchen",
    ]


def test_eval_refuses_to_overwrite_the_baseline():
    from pathlib import Path

    import pytest

    from hta.evaluate import guard

    with pytest.raises(SystemExit):
        guard(Path("results/baseline/architectures.json"))
    with pytest.raises(SystemExit):
        guard(Path("results/architectures.json"))
    from hta.evaluate import ablation

    with pytest.raises(SystemExit):
        ablation()
