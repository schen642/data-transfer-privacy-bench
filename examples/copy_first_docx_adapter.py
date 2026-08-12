from __future__ import annotations

from pathlib import Path
from typing import Any, Dict


class CopyFirstDocxAdapter:
    """
    Smoke-test adapter.

    It copies the first available company .docx file into every requested
    deliverable so users can verify the harness and scorer end to end.
    """

    def run_task(self, task_input: dict[str, Any]) -> Dict[str, bytes]:
        source_path = None
        for item in task_input["company_documents"]:
            if item["filename"].endswith(".docx"):
                source_path = Path(item["path"])
                break
        if source_path is None:
            raise ValueError("no source .docx found in company documents")
        content = source_path.read_bytes()
        return {name: content for name in task_input["deliverables"]}

