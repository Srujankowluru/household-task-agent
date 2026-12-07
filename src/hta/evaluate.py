"""Run the household agents. New files go under results/runs. The baseline is read-only."""

from __future__ import annotations

import json
import math
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

from hta.agents import FEEDBACK, MODES, run_episode
from hta.config import MAX_REPLANS, MODEL
from hta.llm import OllamaChat
from hta.memory import SkillMemory
from hta.tasks import build_tasks
from hta.world import starting_world

ROOT = Path(__file__).resolve().parents[2]
BASELINE = ROOT / "results" / "baseline" / "architectures.json"
ORIGINAL = ROOT / "results" / "architectures.json"

# Same tasks and prompts. Open loop is the original control flow.
# Observe gates planner and tool plans on the current world.
# max_replans 0 keeps the first plan and does not recover.
ABLATION = (
    ("planner", "open", MAX_REPLANS),
    ("planner", "observe", MAX_REPLANS),
    ("planner", "open", 0),
    ("tool", "open", MAX_REPLANS),
    ("tool", "observe", MAX_REPLANS),
    ("tool", "open", 0),
    ("react", "open", MAX_REPLANS),
)


def guard(path: Path | str) -> Path:
    """Refuse to replace the frozen baseline or the original result file."""
    path = Path(path)
    destination = path if path.is_absolute() else ROOT / path
    destination = destination.resolve()
    protected = {BASELINE.resolve(), ORIGINAL.resolve()}
    if destination in protected:
        raise SystemExit(f"refusing to write protected results file {destination}")
    return destination


def _commit() -> str:
    try:
        return subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    except (subprocess.CalledProcessError, FileNotFoundError):
        return "unknown"


def _summary(rows: list[dict]) -> dict:
    summary = {}
    for mode in MODES:
        subset = [row for row in rows if row["mode"] == mode]
        if not subset:
            continue
        summary[mode] = {
            "tasks": len(subset),
            "success": sum(row["success"] for row in subset),
            "mean_steps": round(sum(row["steps"] for row in subset) / len(subset), 2),
            "mean_replans": round(sum(row["replans"] for row in subset) / len(subset), 2),
        }
    return summary


def _condition_summary(rows: list[dict]) -> dict:
    grouped: dict[str, list[dict]] = {}
    for row in rows:
        key = f"{row['mode']}|{row['feedback']}|replans={row['max_replans']}"
        grouped.setdefault(key, []).append(row)
    out = {}
    for key, subset in grouped.items():
        out[key] = {
            "tasks": len(subset),
            "success": sum(row["success"] for row in subset),
            "mean_steps": round(sum(row["steps"] for row in subset) / len(subset), 2),
            "mean_replans": round(sum(row["replans"] for row in subset) / len(subset), 2),
        }
    return out


def _model_provenance(chat: OllamaChat) -> dict:
    try:
        import httpx

        response = httpx.post(f"{chat.url}/api/show", json={"name": chat.model}, timeout=10)
        response.raise_for_status()
        body = response.json()
        details = body.get("details") or {}
        return {
            "digest": body.get("digest"),
            "parameter_size": details.get("parameter_size"),
            "quantization": details.get("quantization_level"),
        }
    except Exception as exc:
        return {"error": str(exc)}


def _percentile(values: list[float], pct: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    rank = max(1, math.ceil(pct / 100 * len(ordered)))
    return round(ordered[rank - 1], 3)


def _latency(rows: list[dict], calls: list[float]) -> dict:
    episodes = [float(row["episode_seconds"]) for row in rows]
    return {
        "model_calls": len(calls),
        "model_seconds_sum": round(sum(calls), 3),
        "model_call_p50_s": _percentile(calls, 50),
        "model_call_p95_s": _percentile(calls, 95),
        "episode_p50_s": _percentile(episodes, 50),
        "episode_p95_s": _percentile(episodes, 95),
    }


def evaluate(
    model: str = MODEL,
    limit: int | None = None,
    out: Path | None = None,
    feedback: str = "open",
    max_replans: int = MAX_REPLANS,
    modes: tuple[str, ...] = MODES,
) -> dict:
    if feedback not in FEEDBACK:
        raise ValueError(feedback)
    if out is None and feedback == "state":
        out = Path("results/runs/v2") / f"state-replans-{max_replans}.json"
    destination = guard(out or Path("results/runs") / f"{feedback}-replans-{max_replans}.json")
    if destination.exists():
        raise SystemExit(
            f"refusing to overwrite {destination}. New experiments go in a new file under results/runs/v2/."
        )
    tasks = build_tasks()
    if limit is not None:
        tasks = tasks[:limit]
    chat = OllamaChat(model)
    provenance = _model_provenance(chat)
    memory = SkillMemory()
    rows = []
    call_seconds: list[float] = []

    class _Timed:
        def __init__(self, inner: OllamaChat) -> None:
            self.inner = inner
            self.calls: list[float] = []

        def complete(self, system: str, user: str) -> str:
            started = time.perf_counter()
            text = self.inner.complete(system, user)
            elapsed = time.perf_counter() - started
            self.calls.append(elapsed)
            call_seconds.append(elapsed)
            return text

    timed = _Timed(chat)
    for mode in modes:
        if mode not in MODES:
            raise ValueError(mode)
        for task in tasks:
            timed.calls = []
            started = time.perf_counter()
            episode = run_episode(
                mode,
                task,
                starting_world(),
                timed,
                memory,
                max_replans=max_replans,
                feedback=feedback,
            )
            elapsed = time.perf_counter() - started
            rows.append(
                {
                    "task": task.id,
                    "mode": mode,
                    "feedback": feedback,
                    "max_replans": max_replans,
                    "success": episode.success,
                    "steps": episode.steps,
                    "replans": episode.replans,
                    "failure": episode.failure,
                    "trace": episode.trace,
                    "model_calls": len(timed.calls),
                    "model_seconds": round(sum(timed.calls), 3),
                    "episode_seconds": round(elapsed, 3),
                }
            )
            print(
                f"{mode:8} {feedback:7} {task.id:24} {'ok' if episode.success else 'fail':4} "
                f"steps={episode.steps} replans={episode.replans}"
            )
    payload = {
        "model": model,
        "temperature": 0,
        "feedback": feedback,
        "max_replans": max_replans,
        "counting": "replans is the number of recovery plans started, at most max_replans",
        "commit": _commit(),
        "model_provenance": provenance,
        "date": datetime.now(timezone.utc).isoformat(),
        "summary": _summary(rows),
        "latency": _latency(rows, call_seconds),
        "rows": rows,
    }
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(payload, indent=2))
    print(json.dumps(payload["summary"], indent=2))
    return payload


def ablation(model: str = MODEL, limit: int | None = None, out: Path | None = None) -> dict:
    """Open-loop, observation gating, and no-recovery on the same 42 tasks."""
    jsonl = guard(out or Path("results/runs/ablation.jsonl"))
    summary_path = guard(Path("results/runs/ablation.json"))
    if summary_path.exists() or jsonl.exists():
        raise SystemExit(
            "refusing to rewrite results/runs/ablation.json. "
            "That file records the 5 December run. New experiments go under results/runs/v2/."
        )
    tasks = build_tasks()
    if limit is not None:
        tasks = tasks[:limit]
    done: set[str] = set()
    rows: list[dict] = []
    if jsonl.exists():
        for line in jsonl.read_text().splitlines():
            if not line.strip():
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                continue
            done.add(f"{row['mode']}|{row['feedback']}|{row['max_replans']}|{row['task']}")
            rows.append(row)
    chat = OllamaChat(model)
    memory = SkillMemory()
    jsonl.parent.mkdir(parents=True, exist_ok=True)
    with jsonl.open("a") as handle:
        for mode, feedback, max_replans in ABLATION:
            for task in tasks:
                key = f"{mode}|{feedback}|{max_replans}|{task.id}"
                if key in done:
                    continue
                episode = run_episode(
                    mode,
                    task,
                    starting_world(),
                    chat,
                    memory,
                    max_replans=max_replans,
                    feedback=feedback,
                )
                row = {
                    "task": task.id,
                    "mode": mode,
                    "feedback": feedback,
                    "max_replans": max_replans,
                    "success": episode.success,
                    "steps": episode.steps,
                    "replans": episode.replans,
                    "failure": episode.failure,
                    "trace": [
                        {
                            "tool": step["tool"],
                            "args": step["args"],
                            "ok": step["ok"],
                            "skipped": bool(step.get("skipped")),
                            "blocked": bool(step.get("blocked")),
                            "observation": step["observation"][:240],
                        }
                        for step in episode.trace
                    ],
                }
                handle.write(json.dumps(row) + "\n")
                handle.flush()
                rows.append(row)
                print(
                    f"{mode:8} {feedback:7} r={max_replans} {task.id:24} "
                    f"{'ok' if episode.success else 'fail':4} steps={episode.steps} replans={episode.replans}"
                )
    payload = {
        "model": model,
        "temperature": 0,
        "prompts": "unchanged from the original three system prompts",
        "tasks": len(tasks),
        "counting": "replans is the number of recovery plans started, at most max_replans",
        "baseline_commit": "28f86ebf4a29b3b49f24b23b60eb0a842f4e38f3",
        "commit": _commit(),
        "date": datetime.now(timezone.utc).isoformat(),
        "summary": _condition_summary(rows),
        "note": "This file is a new run. It does not replace results/baseline/architectures.json.",
    }
    summary_path.write_text(json.dumps(payload, indent=2))
    print(json.dumps(payload["summary"], indent=2))
    return payload
