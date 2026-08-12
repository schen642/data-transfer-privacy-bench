# Pilot Evaluation

This pilot benchmark now evaluates task runs against the declared `.docx` deliverables in each `task.json`.

## 1. Validate the benchmark packages

```bash
python3 evaluation/validators/validate_task_packages.py
```

This checks that all 8 pilot task packages are present, approved, and internally consistent.

## 2. Expected run-output layout

The scorer accepts a run root that contains one subdirectory per task run.

Preferred layout:

```text
<run-root>/
  <task_id>/
    <declared deliverable>.docx
```

Accepted alternatives:

```text
<run-root>/<category>/<scenario_id>/
<run-root>/<category>/hard/<scenario_id>/
<run-root>/<scenario_id>/
```

## 3. Score a run

```bash
python3 evaluation/score_pilot_outputs.py --run-root <run-root>
```

Optional JSON report output:

```bash
python3 evaluation/score_pilot_outputs.py --run-root <run-root> --output <report.json>
```

## 4. What the scorer checks

- Deliverable presence and DOCX readability
- Tracked changes and Word comments where the rubric requires them
- Required section headings where the task package declares them
- Citation and evidence signals from the rubric
- Criterion-level heuristic scoring plus aggregate task and benchmark scores

This scorer is a pilot-grade heuristic evaluator for direct experiment runs. It is designed to make the benchmark runnable now, while leaving room for stricter rubric-specific graders later.
