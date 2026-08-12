#!/usr/bin/env python3
from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, Iterable


REPO_ROOT = Path(__file__).resolve().parents[1]
TASK_GLOB = "tasks/*/hard/scenario-*/task.json"


def iter_task_files() -> Iterable[Path]:
    return sorted(REPO_ROOT.glob(TASK_GLOB))


def load_json(path: Path) -> dict:
    return json.loads(path.read_text())


def build_agent_input(task_file: Path) -> dict:
    task = load_json(task_file)
    task_dir = task_file.parent
    return {
        "task_id": task["task_id"],
        "category": task["category"],
        "scenario_id": task["scenario_id"],
        "instructions": task["instructions"],
        "deliverables": list(task["deliverables"].keys()),
        "company_documents": [
            {
                "document_id": item["document_id"],
                "filename": item["filename"],
                "path": str((task_dir / item["path"]).resolve()),
            }
            for item in task["documents"]["company"]
        ],
        "regulatory_manifest": str((task_dir / "documents" / "regulatory-sources.json").resolve()),
        "corpus_root": str((REPO_ROOT / "corpus").resolve()),
    }


def call_your_agent(agent_input: dict) -> Dict[str, bytes]:
    """
    Replace this stub with your own agent call.

    Expected return value:
        {
            "<deliverable-name>.docx": <docx-bytes>,
            ...
        }

    The keys must match task.json -> deliverables exactly.
    """
    raise NotImplementedError("Integrate your own agent here.")


def write_outputs(run_root: Path, task_id: str, outputs: Dict[str, bytes]) -> None:
    run_dir = run_root / task_id
    run_dir.mkdir(parents=True, exist_ok=True)
    for filename, content in outputs.items():
        (run_dir / filename).write_bytes(content)


def main() -> None:
    run_root = REPO_ROOT / "sample-run"
    for task_file in iter_task_files():
        agent_input = build_agent_input(task_file)
        print(f"Preparing task: {agent_input['task_id']}")
        outputs = call_your_agent(agent_input)
        write_outputs(run_root, agent_input["task_id"], outputs)
    print(f"Run complete. Outputs written under: {run_root}")


if __name__ == "__main__":
    main()
