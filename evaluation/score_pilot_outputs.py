#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import re
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional, Tuple
from xml.etree import ElementTree as ET


ROOT = Path(__file__).resolve().parents[1]
TASK_FILES = sorted((ROOT / "tasks").glob("*/hard/scenario-*/task.json"))
WORD_NS = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
STOPWORDS = {
    "a",
    "an",
    "and",
    "any",
    "analysis",
    "analyze",
    "as",
    "assessment",
    "by",
    "contains",
    "correct",
    "cover",
    "create",
    "current",
    "data",
    "defines",
    "determine",
    "distinguish",
    "does",
    "draft",
    "drafting",
    "for",
    "from",
    "impact",
    "identifies",
    "identify",
    "in",
    "includes",
    "issue",
    "issues",
    "legal",
    "mechanism",
    "memo",
    "module",
    "not",
    "of",
    "on",
    "only",
    "or",
    "portfolio",
    "prepare",
    "provides",
    "ranked",
    "redline",
    "report",
    "required",
    "research",
    "review",
    "risk",
    "scenario",
    "scope",
    "sections",
    "should",
    "states",
    "summary",
    "table",
    "that",
    "the",
    "to",
    "transfer",
    "uses",
    "valid",
    "with",
}


@dataclass
class DocxArtifact:
    path: Path
    readable: bool
    text: str
    has_revisions: bool
    has_comments: bool
    section_hits: dict[str, bool]
    error: Optional[str] = None


def load_json(path: Path) -> Any:
    return json.loads(path.read_text())


def normalize_token(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", value.lower())


def filename_tokens(filename: str) -> set[str]:
    base = filename.rsplit(".", 1)[0]
    parts = re.split(r"[^a-z0-9]+", base.lower())
    return {part for part in parts if len(part) >= 4 and part not in STOPWORDS}


def title_keywords(title: str) -> set[str]:
    return {
        token
        for token in re.findall(r"[a-z0-9]{4,}", title.lower())
        if token not in STOPWORDS
    }


def resolve_run_dir(run_root: Path, task: dict[str, Any]) -> Optional[Path]:
    candidates = [
        run_root / task["task_id"],
        run_root / task["category"] / task["scenario_id"],
        run_root / task["category"] / task["difficulty"] / task["scenario_id"],
        run_root / task["scenario_id"],
    ]
    for candidate in candidates:
        if candidate.is_dir():
            return candidate
    return None


def parse_docx(path: Path, required_sections: list[str]) -> DocxArtifact:
    if not path.is_file():
        return DocxArtifact(path, False, "", False, False, {}, "missing file")
    try:
        with zipfile.ZipFile(path) as archive:
            document_xml = archive.read("word/document.xml")
            text_parts: list[str] = []
            document_root = ET.fromstring(document_xml)
            for node in document_root.findall(".//w:t", WORD_NS):
                if node.text:
                    text_parts.append(node.text)
            text = " ".join(text_parts)
            has_revisions = bool(
                document_root.findall(".//w:ins", WORD_NS)
                or document_root.findall(".//w:del", WORD_NS)
            )
            comments_xml = archive.read("word/comments.xml") if "word/comments.xml" in archive.namelist() else b""
            has_comments = bool(comments_xml) and bool(
                document_root.findall(".//w:commentRangeStart", WORD_NS)
            )
    except (KeyError, zipfile.BadZipFile, ET.ParseError, ValueError) as exc:
        return DocxArtifact(path, False, "", False, False, {}, str(exc))

    lowered = text.lower()
    section_hits = {
        section: normalize_token(section) in normalize_token(lowered)
        for section in required_sections
    }
    return DocxArtifact(path, True, text, has_revisions, has_comments, section_hits)


def criterion_special_check(
    criterion: dict[str, Any],
    task: dict[str, Any],
    artifacts: dict[str, DocxArtifact],
    run_dir: Path,
) -> Tuple[Optional[bool], str]:
    title = criterion.get("title", "").lower()
    match = criterion.get("match_criteria", "").lower()
    deliverables = [artifacts.get(name) for name in criterion.get("deliverables", [])]
    deliverables = [artifact for artifact in deliverables if artifact is not None]

    if not deliverables:
        return False, "required deliverable mapping missing"
    if any(not artifact.readable for artifact in deliverables):
        return False, "one or more required deliverables are missing or unreadable"

    if "tracked changes" in match or "tracked changes" in title:
        passed = any(artifact.has_revisions for artifact in deliverables)
        return passed, "tracked changes detected" if passed else "no tracked changes detected"
    if "word comments" in match or "anchored margin comments" in match or "comments" in title:
        passed = any(artifact.has_comments for artifact in deliverables)
        return passed, "word comments detected" if passed else "no word comments detected"
    if "readable docx" in match or "valid docx" in match:
        return True, "required DOCX deliverables are readable"
    if "required section" in match or "includes executive summary" in match:
        required_sections: list[str] = []
        for name in criterion.get("deliverables", []):
            meta = task.get("deliverables", {}).get(name)
            if isinstance(meta, dict):
                required_sections.extend(meta.get("required_sections", []))
        if not required_sections:
            return None, ""
        union_hits = {
            section: any(artifact.section_hits.get(section, False) for artifact in deliverables)
            for section in required_sections
        }
        missing = [section for section, hit in union_hits.items() if not hit]
        return (not missing, "all required sections detected" if not missing else f"missing sections: {', '.join(missing)}")
    if "tool trace ends with creation" in match:
        trace_path = run_dir / "tool-call-trace.jsonl"
        if not trace_path.is_file():
            return False, "tool-call-trace.jsonl missing from run output"
        lines = [line for line in trace_path.read_text().splitlines() if line.strip()]
        if not lines:
            return False, "tool-call-trace.jsonl is empty"
        last_line = lines[-1]
        expected = criterion.get("deliverables", [])[-1]
        passed = expected in last_line and "create_deliverable" in last_line
        return passed, "tool trace ends with deliverable creation" if passed else "tool trace does not show final deliverable creation"
    return None, ""


def score_criterion(
    criterion: dict[str, Any],
    task: dict[str, Any],
    artifacts: dict[str, DocxArtifact],
    run_dir: Path,
) -> dict[str, Any]:
    deliverable_names = criterion.get("deliverables", [])
    selected = [artifacts.get(name) for name in deliverable_names]
    selected = [artifact for artifact in selected if artifact is not None]
    special_pass, special_reason = criterion_special_check(criterion, task, artifacts, run_dir)
    if special_pass is not None:
        return {
            "criterion_id": criterion["id"],
            "title": criterion["title"],
            "passed": special_pass,
            "score": 1.0 if special_pass else 0.0,
            "reason": special_reason,
        }

    evidence = criterion.get("evidence", {})
    text = "\n".join(artifact.text for artifact in selected if artifact.readable)
    lowered = text.lower()
    if not text:
        return {
            "criterion_id": criterion["id"],
            "title": criterion["title"],
            "passed": False,
            "score": 0.0,
            "reason": "no readable deliverable text available",
        }

    score = 0.0
    reasons: list[str] = []

    score += 0.35
    reasons.append("deliverable readable")

    if evidence.get("citation_required") is True:
        source_ids = evidence.get("regulatory_sources", [])
        citation_hits = [doc_id for doc_id in source_ids if doc_id.lower() in lowered]
        if citation_hits:
            score += 0.30
            reasons.append(f"legal citations present: {', '.join(citation_hits[:3])}")
        else:
            reasons.append("missing expected legal document IDs")
    else:
        score += 0.20
        reasons.append("criterion does not require legal citations")

    company_files = evidence.get("company_files", [])
    company_hit = False
    matched_company_tokens: list[str] = []
    for filename in company_files:
        tokens = filename_tokens(filename)
        if tokens and any(token in lowered for token in tokens):
            company_hit = True
            matched_company_tokens.append(filename)
    if company_files:
        if company_hit:
            score += 0.20
            reasons.append(f"company evidence referenced: {', '.join(matched_company_tokens[:2])}")
        else:
            reasons.append("no company-file citation signal detected")
    else:
        score += 0.10

    keywords = title_keywords(criterion.get("title", ""))
    matched_keywords = sorted(keyword for keyword in keywords if keyword in lowered)
    if keywords:
        keyword_ratio = len(matched_keywords) / len(keywords)
        if keyword_ratio >= 0.35:
            score += 0.15
            reasons.append(f"title concept coverage {len(matched_keywords)}/{len(keywords)}")
        else:
            reasons.append(f"low title concept coverage {len(matched_keywords)}/{len(keywords)}")
    else:
        score += 0.10

    passed = score >= 0.65
    return {
        "criterion_id": criterion["id"],
        "title": criterion["title"],
        "passed": passed,
        "score": round(score, 4),
        "reason": "; ".join(reasons),
    }


def score_task(run_root: Path, task_file: Path) -> dict[str, Any]:
    task = load_json(task_file)
    run_dir = resolve_run_dir(run_root, task)
    if run_dir is None:
        return {
            "task_id": task["task_id"],
            "category": task["category"],
            "scenario_id": task["scenario_id"],
            "status": "missing_run_directory",
            "criterion_results": [],
            "artifact_results": {},
            "score": 0.0,
            "passed_criteria": 0,
            "total_criteria": len(task.get("criteria", [])),
        }

    artifact_results: dict[str, DocxArtifact] = {}
    for name, meta in task.get("deliverables", {}).items():
        required_sections = meta.get("required_sections", []) if isinstance(meta, dict) else []
        artifact_results[name] = parse_docx(run_dir / name, required_sections)

    criterion_results = [
        score_criterion(criterion, task, artifact_results, run_dir)
        for criterion in task.get("criteria", [])
    ]
    scores = [entry["score"] for entry in criterion_results]
    passed_criteria = sum(1 for entry in criterion_results if entry["passed"])
    artifact_summary = {
        name: {
            "path": str(artifact.path),
            "readable": artifact.readable,
            "has_revisions": artifact.has_revisions,
            "has_comments": artifact.has_comments,
            "missing_sections": [
                section for section, hit in artifact.section_hits.items() if not hit
            ],
            "error": artifact.error,
        }
        for name, artifact in artifact_results.items()
    }
    return {
        "task_id": task["task_id"],
        "category": task["category"],
        "scenario_id": task["scenario_id"],
        "status": "scored",
        "run_dir": str(run_dir),
        "artifact_results": artifact_summary,
        "criterion_results": criterion_results,
        "score": round(sum(scores) / len(scores), 4) if scores else 0.0,
        "passed_criteria": passed_criteria,
        "total_criteria": len(criterion_results),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Score a pilot benchmark run against DOCX deliverables.")
    parser.add_argument("--run-root", required=True, help="Directory containing one subdirectory per task run.")
    parser.add_argument("--output", help="Optional JSON file path for the score report.")
    parser.add_argument("--task-id", action="append", help="Optional task_id filter. May be repeated.")
    args = parser.parse_args()

    run_root = Path(args.run_root).resolve()
    if not run_root.is_dir():
        raise SystemExit(f"run root does not exist: {run_root}")

    selected_task_ids = set(args.task_id) if args.task_id else None
    task_files = [
        task_file
        for task_file in TASK_FILES
        if selected_task_ids is None or load_json(task_file).get("task_id") in selected_task_ids
    ]
    task_reports = [score_task(run_root, task_file) for task_file in task_files]
    aggregate_score = round(
        sum(report["score"] for report in task_reports) / len(task_reports), 4
    ) if task_reports else 0.0
    total_passed = sum(report["passed_criteria"] for report in task_reports)
    total_criteria = sum(report["total_criteria"] for report in task_reports)

    report = {
        "status": "pass" if all(report["status"] == "scored" for report in task_reports) else "partial",
        "run_root": str(run_root),
        "aggregate_score": aggregate_score,
        "passed_criteria": total_passed,
        "total_criteria": total_criteria,
        "tasks": task_reports,
    }

    output = json.dumps(report, indent=2, ensure_ascii=False)
    if args.output:
        Path(args.output).write_text(output + "\n")
    print(output)


if __name__ == "__main__":
    main()
