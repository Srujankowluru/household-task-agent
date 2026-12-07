"""Commands: python -m hta eval, demo, ablation, report."""

from __future__ import annotations

import argparse
from pathlib import Path

from hta.agents import run_episode
from hta.config import MAX_REPLANS, MODEL
from hta.evaluate import ablation, evaluate
from hta.llm import OllamaChat
from hta.memory import SkillMemory
from hta.report import write_report
from hta.tasks import build_tasks
from hta.world import starting_world


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=("eval", "demo", "ablation", "report"))
    parser.add_argument("--model", default=MODEL)
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--mode", default="react", choices=("planner", "react", "tool"))
    parser.add_argument("--feedback", default="open", choices=("open", "observe", "state"))
    parser.add_argument("--max-replans", type=int, default=MAX_REPLANS)
    parser.add_argument("--task", default=None)
    parser.add_argument("--out", default=None)
    args = parser.parse_args()
    if args.command == "eval":
        evaluate(
            args.model,
            args.limit,
            Path(args.out) if args.out else None,
            args.feedback,
            args.max_replans,
        )
        return
    if args.command == "ablation":
        ablation(args.model, args.limit, Path(args.out) if args.out else None)
        return
    if args.command == "report":
        path = write_report()
        print(path)
        return
    tasks = build_tasks()
    task = next((item for item in tasks if item.id == args.task), tasks[0])
    episode = run_episode(
        args.mode,
        task,
        starting_world(),
        OllamaChat(args.model),
        SkillMemory(),
        max_replans=args.max_replans,
        feedback=args.feedback,
    )
    print(task.instruction)
    for step in episode.trace:
        print(f"{'ok' if step['ok'] else 'fail':4} {step['tool']} {step['args']} -> {step['observation']}")
    print("success" if episode.success else f"failed: {episode.failure}")


if __name__ == "__main__":
    main()
