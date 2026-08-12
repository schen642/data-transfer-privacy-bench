from __future__ import annotations

import json
import subprocess
import sys
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, Optional

from harness.adapter import AgentAdapter


TASK_GLOB = "tasks/*/hard/scenario-*/task.json"


@dataclass
class TaskStatus:
    task_id: str
    category: str
    scenario_id: str
    status: str
    started_at: str
    finished_at: str
    output_dir: str
    error: Optional[str] = None


def load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text())


def iter_task_files(repo_root: Path) -> Iterable[Path]:
    return sorted(repo_root.glob(TASK_GLOB))


def build_task_input(repo_root: Path, task_file: Path) -> dict[str, Any]:
    task = load_json(task_file)
    task_dir = task_file.parent
    return {
        "task_id": task["task_id"],
        "category": task["category"],
        "scenario_id": task["scenario_id"],
        "difficulty": task["difficulty"],
        "title": task["title"],
        "instructions": task["instructions"],
        "deliverables": list(task["deliverables"].keys()),
        "task_file": str(task_file.resolve()),
        "task_dir": str(task_dir.resolve()),
        "rubric_file": str((task_dir / task["rubric_file"]).resolve()),
        "tools_file": str((task_dir / task["tools_config"]).resolve()),
        "company_documents": [
            {
                "document_id": item["document_id"],
                "filename": item["filename"],
                "path": str((task_dir / item["path"]).resolve()),
            }
            for item in task["documents"]["company"]
        ],
        "regulatory_manifest": str((task_dir / "documents" / "regulatory-sources.json").resolve()),
        "corpus_root": str((repo_root / "corpus").resolve()),
    }


def ensure_docx_outputs(outputs: Dict[str, bytes], expected: list[str]) -> None:
    actual = sorted(outputs.keys())
    if sorted(expected) != actual:
        raise ValueError(
            f"adapter returned unexpected deliverables. expected={expected}, actual={actual}"
        )
    for name, content in outputs.items():
        if not name.endswith(".docx"):
            raise ValueError(f"deliverable must be .docx: {name}")
        if not isinstance(content, (bytes, bytearray)):
            raise TypeError(f"deliverable content must be bytes: {name}")


def timestamp_utc() -> str:
    return datetime.now(timezone.utc).isoformat()


def make_run_dir(repo_root: Path, run_dir: Optional[Path]) -> Path:
    if run_dir is not None:
        run_dir.mkdir(parents=True, exist_ok=True)
        return run_dir
    run_id = datetime.now().strftime("%Y%m%d-%H%M%S")
    path = repo_root / "runs" / run_id
    path.mkdir(parents=True, exist_ok=True)
    return path


def append_status(path: Path, status: TaskStatus) -> None:
    with path.open("a") as handle:
        handle.write(json.dumps(asdict(status), ensure_ascii=False) + "\n")


def score_outputs(
    repo_root: Path,
    outputs_root: Path,
    report_path: Path,
    task_ids: Optional[list[str]] = None,
) -> dict[str, Any]:
    scorer = repo_root / "evaluation" / "score_pilot_outputs.py"
    command = [sys.executable, str(scorer), "--run-root", str(outputs_root), "--output", str(report_path)]
    for task_id in task_ids or []:
        command.extend(["--task-id", task_id])
    result = subprocess.run(
        command,
        check=True,
        capture_output=True,
        text=True,
    )
    return json.loads(result.stdout)


def validate_packages(repo_root: Path) -> dict[str, Any]:
    validator = repo_root / "evaluation" / "validators" / "validate_task_packages.py"
    result = subprocess.run(
        [sys.executable, str(validator)],
        check=True,
        capture_output=True,
        text=True,
    )
    return json.loads(result.stdout)


def run_tasks(
    repo_root: Path,
    adapter: AgentAdapter,
    run_dir: Path,
    task_ids: Optional[set[str]] = None,
    limit: Optional[int] = None,
    fail_fast: bool = False,
) -> dict[str, Any]:
    outputs_root = run_dir / "outputs"
    outputs_root.mkdir(parents=True, exist_ok=True)
    status_path = run_dir / "task_status.jsonl"

    selected: list[Path] = []
    for task_file in iter_task_files(repo_root):
        payload = build_task_input(repo_root, task_file)
        if task_ids and payload["task_id"] not in task_ids:
            continue
        selected.append(task_file)
    if limit is not None:
        selected = selected[:limit]

    summary = {
        "run_dir": str(run_dir),
        "outputs_root": str(outputs_root),
        "tasks_total": len(selected),
        "tasks_succeeded": 0,
        "tasks_failed": 0,
        "task_ids": [],
    }

    for task_file in selected:
        task_input = build_task_input(repo_root, task_file)
        task_id = task_input["task_id"]
        started_at = timestamp_utc()
        output_dir = outputs_root / task_id
        output_dir.mkdir(parents=True, exist_ok=True)
        summary["task_ids"].append(task_id)

        try:
            outputs = adapter.run_task(task_input)
            ensure_docx_outputs(outputs, task_input["deliverables"])
            for filename, content in outputs.items():
                (output_dir / filename).write_bytes(content)
            status = TaskStatus(
                task_id=task_id,
                category=task_input["category"],
                scenario_id=task_input["scenario_id"],
                status="succeeded",
                started_at=started_at,
                finished_at=timestamp_utc(),
                output_dir=str(output_dir),
            )
            summary["tasks_succeeded"] += 1
        except Exception as exc:  # noqa: BLE001
            status = TaskStatus(
                task_id=task_id,
                category=task_input["category"],
                scenario_id=task_input["scenario_id"],
                status="failed",
                started_at=started_at,
                finished_at=timestamp_utc(),
                output_dir=str(output_dir),
                error=str(exc),
            )
            summary["tasks_failed"] += 1
            append_status(status_path, status)
            if fail_fast:
                raise
            continue

        append_status(status_path, status)

    return summary
