from __future__ import annotations

import argparse
import json
from pathlib import Path

from harness.adapter import load_adapter
from harness.core import make_run_dir, run_tasks, score_outputs, validate_packages


def resolve_repo_root() -> Path:
    return Path(__file__).resolve().parents[1]


def cmd_validate(repo_root: Path) -> int:
    print(json.dumps(validate_packages(repo_root), indent=2, ensure_ascii=False))
    return 0


def cmd_run(repo_root: Path, args: argparse.Namespace) -> int:
    adapter = load_adapter(args.adapter)
    run_dir = make_run_dir(repo_root, Path(args.run_dir).resolve() if args.run_dir else None)
    config = {
        "adapter": args.adapter,
        "task_ids": args.task_id,
        "limit": args.limit,
        "fail_fast": args.fail_fast,
    }
    (run_dir / "run_config.json").write_text(json.dumps(config, indent=2, ensure_ascii=False) + "\n")
    summary = run_tasks(
        repo_root=repo_root,
        adapter=adapter,
        run_dir=run_dir,
        task_ids=set(args.task_id) if args.task_id else None,
        limit=args.limit,
        fail_fast=args.fail_fast,
    )
    (run_dir / "run_summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    if args.score:
        report_path = run_dir / "score_report.json"
        report = score_outputs(
            repo_root,
            run_dir / "outputs",
            report_path,
            task_ids=summary["task_ids"],
        )
        print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0


def cmd_score(repo_root: Path, args: argparse.Namespace) -> int:
    run_dir = Path(args.run_dir).resolve()
    outputs_root = run_dir / "outputs" if (run_dir / "outputs").is_dir() else run_dir
    report_path = Path(args.output).resolve() if args.output else run_dir / "score_report.json"
    report = score_outputs(repo_root, outputs_root, report_path, task_ids=args.task_id)
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Minimal harness for Data Transfer Privacy Bench")
    subparsers = parser.add_subparsers(dest="command", required=True)

    subparsers.add_parser("validate", help="Validate the benchmark packages")

    run_parser = subparsers.add_parser("run", help="Run tasks through a user-supplied adapter")
    run_parser.add_argument("--adapter", required=True, help="Adapter spec like module.submodule:ClassName")
    run_parser.add_argument("--run-dir", help="Optional explicit run directory")
    run_parser.add_argument("--task-id", action="append", help="Restrict the run to specific task IDs")
    run_parser.add_argument("--limit", type=int, help="Run only the first N selected tasks")
    run_parser.add_argument("--fail-fast", action="store_true", help="Stop on the first failed task")
    run_parser.add_argument("--score", action="store_true", help="Score the run after outputs are written")

    score_parser = subparsers.add_parser("score", help="Score a completed run")
    score_parser.add_argument("--run-dir", required=True, help="Run directory or outputs directory to score")
    score_parser.add_argument("--output", help="Optional path for the saved score report")
    score_parser.add_argument("--task-id", action="append", help="Optional task_id filter. May be repeated.")

    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    repo_root = resolve_repo_root()
    if args.command == "validate":
        return cmd_validate(repo_root)
    if args.command == "run":
        return cmd_run(repo_root, args)
    if args.command == "score":
        return cmd_score(repo_root, args)
    parser.error(f"unknown command: {args.command}")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
