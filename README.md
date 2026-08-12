# Data Transfer Privacy Bench

`data-transfer-privacy-bench` is a pilot benchmark for cross-border data transfer legal work. It packages 8 hard scenarios, a closed-world legal corpus, and a heuristic scorer so that another team can download the repository, connect their own agent, generate the required `.docx` deliverables, and score the run locally.

## What Is In This Repository

- `tasks/`: benchmark task packages
- `corpus/`: regulatory source files available to the agent
- `evaluation/`: validator, scorer, and evaluation rubrics
- `taxonomy/`: benchmark metadata
- `design/`: lightweight benchmark design metadata
- `examples/`: adapter and output-format examples

## Task Contract

Each task package lives under:

```text
tasks/<category>/hard/<scenario-id>/
```

For each task, your agent should:

1. Read `task.json`
2. Read only the listed company files under `documents/company/`
3. Read `documents/regulatory-sources.json` as a manifest
4. Read the actual legal text from the top-level `corpus/`
5. Produce only the `.docx` deliverables declared in `task.json`

The most important fields in each `task.json` are:

- `instructions`
- `documents.company`
- `documents.regulatory_sources_manifest`
- `deliverables`
- `benchmark_interface.fixed_output`

## Installation

Python 3.9+ is sufficient for the validator, scorer, and the sample adapter.

Create and activate your preferred virtual environment, then run:

```bash
pip install -r requirements.txt
```

The core benchmark tooling currently uses only the Python standard library, so `requirements.txt` is intentionally minimal.

## Validate The Benchmark

Before running any agent, validate the benchmark packages:

```bash
python3 run_harness.py validate
```

You should see a `status: pass` result.

## Run Your Agent

This repository does not include a full agent harness. Instead, it defines a stable I/O contract so you can plug in your own agent.

A minimal adapter example is provided here:

```text
examples/minimal_agent_adapter.py
```

The runnable harness entrypoint is:

```bash
python3 run_harness.py run --adapter <module.path:AdapterClass> --score
```

That adapter example shows how to:

- enumerate task packages
- read task metadata
- prepare inputs for your own agent
- write outputs into the required run directory layout

For an end-to-end smoke test, this repository also includes a dummy adapter that simply copies the first company `.docx` file into each requested deliverable:

```bash
python3 run_harness.py run --adapter examples.copy_first_docx_adapter:CopyFirstDocxAdapter --limit 1 --score
```

That smoke-test adapter is only for verifying the harness path. It is not a meaningful legal baseline.

## Output Directory Convention

The recommended run layout is:

```text
runs/<run-id>/
  run_config.json
  run_summary.json
  task_status.jsonl
  outputs/
    <task_id>/
      <declared deliverable>.docx
  score_report.json
```

Example:

```text
runs/20260812-120000/
  outputs/
    contract-markup-analysis-hard-scenario-01/
      deviation-report.docx
    transfer-mechanism-drafting-hard-scenario-04/
      scc-addendum.docx
      client-cover-memo.docx
```

Alternative layouts accepted by the scorer are also supported:

```text
<run-root>/<category>/<scenario_id>/
<run-root>/<category>/hard/<scenario_id>/
<run-root>/<scenario_id>/
```

A sample directory-layout example is included under:

```text
examples/sample-run-layout/
```

## Score A Run

Once your agent has written all required `.docx` outputs, score the run with:

```bash
python3 run_harness.py score --run-dir runs/<run-id>
```

To also save the score report:

```bash
python3 run_harness.py score --run-dir runs/<run-id> --output <report.json>
```

## Sample Files

- Sample run layout: `examples/sample-run-layout/`
- Sample score report: `examples/sample-score-report.json`

## Notes

- This is a benchmark package plus scorer, not a full multi-agent orchestration platform.
- No A2A protocol is required unless your own agent system requires it.
- The benchmark is designed so that outside users can connect their own agent stack with minimal custom glue code.

## License

The repository's original benchmark packaging, evaluation code, adapter examples, and documentation are released under the MIT License in the root `LICENSE` file.

Regulatory texts and other third-party source materials preserved in `corpus/` remain subject to their original provenance and usage conditions; the repository-level MIT License does not relicense those materials.
