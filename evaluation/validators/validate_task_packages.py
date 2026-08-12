#!/usr/bin/env python3
from __future__ import annotations

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
TASK_ROOT = ROOT / "tasks"
EXPECTED_TOOLS = {
    "list_documents",
    "read_document",
    "search_legal_sources",
    "read_legal_source",
    "get_source_metadata",
    "create_deliverable",
}


def load(path: Path):
    return json.loads(path.read_text())


def corpus_metadata_index() -> dict[str, Path]:
    index: dict[str, Path] = {}
    for path in (ROOT / "corpus").rglob("*.json"):
        try:
            data = load(path)
        except (json.JSONDecodeError, UnicodeDecodeError):
            continue
        if isinstance(data, dict) and data.get("document_id"):
            index[data["document_id"]] = path
    return index


def main() -> None:
    errors: list[str] = []
    task_files = sorted(TASK_ROOT.glob("*/hard/scenario-*/task.json"))
    if len(task_files) != 8:
        errors.append(f"expected 8 task packages, found {len(task_files)}")
    metadata_index = corpus_metadata_index()
    scenario_ids = []
    for task_file in task_files:
        base = task_file.parent
        task = load(task_file)
        scenario_ids.append(task.get("scenario_id"))
        if task.get("difficulty") != "hard":
            errors.append(f"{base}: difficulty is not hard")
        benchmark_interface = task.get("benchmark_interface")
        if not isinstance(benchmark_interface, dict):
            errors.append(f"{base}: missing benchmark_interface")
        else:
            if benchmark_interface.get("version") != "benchmark-io-v1":
                errors.append(f"{base}: unexpected benchmark_interface version")
            fixed_input = benchmark_interface.get("fixed_input", {})
            if fixed_input.get("prompt_field") != "instructions":
                errors.append(f"{base}: prompt field must be instructions")
            if fixed_input.get("company_documents_field") != "documents.company":
                errors.append(f"{base}: company documents field must be documents.company")
            if fixed_input.get("regulatory_manifest_field") != "documents.regulatory_sources_manifest":
                errors.append(f"{base}: regulatory manifest field must be documents.regulatory_sources_manifest")
            if fixed_input.get("closed_world_sources_only") is not True:
                errors.append(f"{base}: closed_world_sources_only must be true")
            fixed_output = benchmark_interface.get("fixed_output", {})
            if fixed_output.get("response_format") != "docx":
                errors.append(f"{base}: response format must be docx")
            response_files = fixed_output.get("response_files")
            deliverables = list(task.get("deliverables", {}).keys())
            if response_files != deliverables:
                errors.append(f"{base}: response files must match deliverables in order")
            primary_artifact_file = fixed_output.get("primary_artifact_file")
            if primary_artifact_file != (deliverables[0] if deliverables else None):
                errors.append(f"{base}: primary_artifact_file must match the first deliverable")
            if not fixed_output.get("primary_artifact_kind"):
                errors.append(f"{base}: primary_artifact_kind is required")
            if not benchmark_interface.get("agent_contract"):
                errors.append(f"{base}: agent_contract is required")
        company_names = {x["filename"] for x in task["documents"]["company"]}
        manifest_config = task["documents"].get("regulatory_sources_manifest", {})
        if manifest_config.get("path") != "documents/regulatory-sources.json":
            errors.append(f"{base}: invalid regulatory-source manifest configuration")
        manifest_path = base / "documents" / "regulatory-sources.json"
        if not manifest_path.is_file():
            errors.append(f"{base}: missing regulatory-sources.json")
            manifest = {"sources": []}
        else:
            manifest = load(manifest_path)
        if manifest.get("direct_scenario_copies") is not False:
            errors.append(f"{manifest_path}: direct_scenario_copies must be false")
        source_ids = {x["document_id"] for x in manifest.get("sources", [])}
        for item in task["documents"]["company"]:
            path = base / item["path"]
            if item.get("classification") != "company" or not path.is_file():
                errors.append(f"{base}: invalid company document {item}")
        if (base / "documents" / "regulatory").exists():
            errors.append(f"{base}: scenario contains a prohibited regulatory copy directory")
        for item in manifest.get("sources", []):
            required = {
                "document_id",
                "jurisdiction",
                "regulation_name",
                "why_needed",
                "suggested_provisions_or_topics",
                "corpus_metadata_path",
            }
            if required - set(item) or not item.get("suggested_provisions_or_topics"):
                errors.append(f"{manifest_path}: incomplete regulatory source entry {item}")
            metadata_path = ROOT / item.get("corpus_metadata_path", "")
            if item["document_id"] not in metadata_index or metadata_index.get(item["document_id"]) != metadata_path:
                errors.append(f"{base}: regulatory source not resolved uniquely in corpus: {item['document_id']}")
                continue
            metadata = load(metadata_path)
            if metadata.get("document_id") != item["document_id"]:
                errors.append(f"{metadata_path}: document ID mismatch")
            if not any(metadata.get(field) not in [None, "", []] for field in ["source", "source_provider", "official_title", "short_title", "title"]):
                errors.append(f"{metadata_path}: missing source/provenance information")
            if not any(metadata.get(field) not in [None, "", []] for field in ["version", "version_date", "version_type", "legal_status"]):
                errors.append(f"{metadata_path}: missing version information")
            if not any(metadata.get(field) not in [None, "", []] for field in [
                "effective_date",
                "entry_into_force_date",
                "application_date",
                "adoption_date",
                "publication_date",
                "initial_adoption_date",
                "final_adoption_date",
                "version_date",
                "snapshot_date",
                "checked_at",
            ]):
                errors.append(f"{metadata_path}: missing effective-date information")
            official_url = metadata.get("official_link", metadata.get("official_url"))
            official_status = metadata.get("official_link_status", "provided" if official_url else "unavailable_in_supplied_corpus")
            if official_status not in ["provided", "unavailable_in_supplied_corpus"]:
                errors.append(f"{metadata_path}: invalid official-link status")
        rubric_path = base / task["rubric_file"]
        rubric = load(rubric_path)
        if task.get("criteria") != rubric.get("criteria"):
            errors.append(f"{base}: task/rubric criteria mismatch")
        evaluation = ROOT / task["evaluation_rubric"]
        if not evaluation.is_file() or load(evaluation) != rubric:
            errors.append(f"{base}: evaluation rubric mismatch")
        for criterion in rubric["criteria"]:
            evidence = criterion.get("evidence", {})
            companies = evidence.get("company_files", [])
            sources = evidence.get("regulatory_sources", [])
            if not companies:
                errors.append(f"{base}: {criterion['id']} lacks company evidence")
            if set(companies) - company_names:
                errors.append(f"{base}: {criterion['id']} references unknown company file")
            if set(sources) - source_ids:
                errors.append(f"{base}: {criterion['id']} references unknown regulatory source")
            citation_required = evidence.get("citation_required") is True
            if citation_required and not sources:
                errors.append(f"{base}: {criterion['id']} requires citations but lacks regulatory evidence")
            if not citation_required and sources:
                errors.append(f"{base}: {criterion['id']} lists regulatory evidence but does not require citations")
        tools = load(base / task["tools_config"])
        names = {x["name"] for x in tools.get("tools", [])}
        if names != EXPECTED_TOOLS:
            errors.append(f"{base}: incorrect tool set {sorted(names)}")
        if tools.get("open_web_search") is not False or not tools.get("trace", {}).get("required"):
            errors.append(f"{base}: web-search or trace configuration invalid")
        corpus_access = tools.get("corpus_access", {})
        if corpus_access.get("manifest") != "documents/regulatory-sources.json" or corpus_access.get("read_document_legal_sources_allowed") is not False:
            errors.append(f"{base}: corpus-only legal-source access configuration invalid")
        review_status = load(base / "review-status.json").get("status")
        if review_status != "approved":
            errors.append(f"{base}: invalid review status {review_status!r}")
    if len(scenario_ids) != len(set(scenario_ids)):
        errors.append("scenario IDs are not globally unique")
    if sorted(scenario_ids) != [f"scenario-{i:02d}" for i in range(1, 9)]:
        errors.append(f"unexpected scenario sequence: {scenario_ids}")
    categories = load(ROOT / "taxonomy/categories.json")
    if len(categories) != 18:
        errors.append(f"taxonomy must contain 18 categories, found {len(categories)}")
    category_ids = {category["id"] for category in categories}
    for task_file in task_files:
        task_category = load(task_file).get("category")
        if task_category not in category_ids:
            errors.append(f"{task_file.parent}: category is absent from taxonomy: {task_category}")
    if errors:
        raise SystemExit("\n".join(errors))
    print(json.dumps({"status": "pass", "tasks": len(task_files), "scenarios": scenario_ids, "categories": len(categories)}))


if __name__ == "__main__":
    main()
