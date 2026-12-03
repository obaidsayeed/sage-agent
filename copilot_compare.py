#!/usr/bin/env python3
"""Opt-in Copilot planning and paid-only versus hybrid comparisons."""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import math
import os
import shutil
import sys
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path
from typing import Any, Awaitable, Callable, Protocol

import hybrid
import project_runner
import student


MODEL = "gpt-6.1-terra"
BASELINE_PROMPT = """\
Implement the following task. Respond only with the complete JavaScript
source in one fenced code block. Do not use tools or ask questions.

Task (verbatim):
{task}
"""
PLAN_PROMPT = """\
Plan for a local JavaScript worker in at most three short bullet points.
Do not write code. Identify essential steps and strict or nonstandard
requirements and edge cases.

Task (verbatim):
{task}
"""
PROJECT_BASELINE_PROMPT = """\
Implement the following task. Do not use tools or ask questions.

Task (verbatim):
{task}

{output_instruction}
"""


class PaidResult(Protocol):
    text: str
    usage: dict[str, Any]


PaidCall = Callable[[str, str, float], Awaitable[PaidResult]]


def preflight(bundle: hybrid.Bundle, config: hybrid.PipelineConfig) -> None:
    """Verify local prerequisites before making a paid request."""
    for path in (Path(config.node), Path(hybrid.SANDBOX_EXEC)):
        if not path.is_file() or not os.access(path, os.X_OK):
            raise hybrid.HybridError(f"required executable is unavailable: {path}")
    try:
        with urllib.request.urlopen("http://127.0.0.1:11434/api/tags", timeout=5) as response:
            data = json.load(response)
        with urllib.request.urlopen("http://127.0.0.1:11434/api/ps", timeout=5) as response:
            active = json.load(response)
    except (OSError, urllib.error.URLError, json.JSONDecodeError) as exc:
        raise hybrid.HybridError(f"Ollama is unavailable: {exc}") from exc
    if not isinstance(data, dict):
        raise hybrid.HybridError("Ollama returned an invalid model list")
    models = data.get("models")
    if not isinstance(models, list) or not all(isinstance(item, dict) for item in models):
        raise hybrid.HybridError("Ollama returned an invalid model list")
    names = {item.get("name") for item in models}
    worker = config.worker
    if ":" not in worker.rsplit("/", 1)[-1]:
        worker += ":latest"
    if worker not in names:
        raise hybrid.HybridError(f"Ollama worker is not installed: {config.worker}")
    if not isinstance(active, dict) or not isinstance(active.get("models"), list):
        raise hybrid.HybridError("Ollama returned an invalid active-model list")
    if active["models"]:
        raise hybrid.HybridError(
            "Ollama already has loaded models; wait for them to unload before comparing"
        )
    if not bundle.task.strip():
        raise hybrid.HybridError("task.txt is empty")


def usage_estimate(usage: dict[str, Any]) -> float | None:
    """Convert SDK nano-AIU to a labeled USD-equivalent estimate, when reported."""
    if usage.get("aiCreditsStatus") != "complete":
        return None
    value = usage.get("totalNanoAiu")
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    if not math.isfinite(value) or value < 0:
        return None
    return value / 100_000_000_000


def total_paid_usage(calls: list[dict[str, Any]]) -> float | None:
    """Return a complete estimate only when every started call was measured."""
    if not calls:
        return None
    estimates = [
        usage_estimate(call["usage"]) if isinstance(call.get("usage"), dict) else None
        for call in calls
    ]
    return sum(value for value in estimates if value is not None) if all(
        value is not None for value in estimates
    ) else None


def snapshot_bundle(source: hybrid.Bundle, destination: Path) -> hybrid.Bundle:
    destination.mkdir(parents=True, exist_ok=False)
    for name in ("task.txt", "test.js", "diagnose.js"):
        path = source.root / name
        if path.is_file():
            shutil.copyfile(path, destination / name)
    if isinstance(source, project_runner.ProjectBundle):
        shutil.copyfile(source.root / "project.json", destination / "project.json")
        source.copy_project(source.project_dir, destination / "project")
        return project_runner.ProjectBundle(destination)
    return hybrid.Bundle(destination)


def make_candidate(
    bundle: hybrid.Bundle, response: str, name: str, *, base: Path | None = None
) -> Path:
    if isinstance(bundle, project_runner.ProjectBundle):
        return bundle.materialize(
            response, bundle.candidate_path(name), bundle.project_dir if base is None else base
        )
    candidate = bundle.candidate_path(f"{name}.js")
    candidate.write_text(hybrid.extract_code_block(response))
    return candidate


def save_final(bundle: hybrid.Bundle, candidate: Path) -> None:
    if isinstance(bundle, project_runner.ProjectBundle):
        bundle.copy_project(candidate, bundle.root / "final-project")
    else:
        (bundle.root / "final.js").write_text(candidate.read_text())


def save_report(path: Path, report: dict[str, Any]) -> None:
    path.write_text(json.dumps(report, indent=2))


async def run_comparison(
    source: hybrid.Bundle,
    config: hybrid.PipelineConfig,
    ask_paid: PaidCall,
    *,
    mode: str,
    model: str,
    paid_timeout: float,
    student_enabled: bool = False,
    allow_paid_repair: bool = False,
) -> Path:
    """Run a bounded hybrid task and, optionally, a separate paid-only baseline."""
    root = source.root / "sage-runs" / uuid.uuid4().hex
    root.mkdir(parents=True, exist_ok=False)
    hybrid_bundle = snapshot_bundle(source, root / "hybrid")
    paid_bundle = snapshot_bundle(hybrid_bundle, root / "paid") if mode == "both" else None
    task = hybrid_bundle.task
    model_task = (
        hybrid_bundle.task_with_context()
        if isinstance(hybrid_bundle, project_runner.ProjectBundle)
        else task
    )
    report_path = root / "comparison.json"
    started = time.monotonic()
    report: dict[str, Any] = {
        "status": "in_progress",
        "mode": mode,
        "model": model,
        "task_sha256": hashlib.sha256(task.encode()).hexdigest(),
        "test_sha256": hashlib.sha256((hybrid_bundle.root / "test.js").read_bytes()).hexdigest(),
        "scope": (
            "SDK sessions and local execution for this comparison only; excludes "
            "external chat, bundle preparation, local electricity, and billing adjustments."
        ),
        "configuration": {
            "worker": config.worker,
            "project_mode": isinstance(hybrid_bundle, project_runner.ProjectBundle),
            "max_paid_only_repairs": 1 if allow_paid_repair else 0,
            "max_local_repairs": 1,
            "worker_keep_alive": "30s",
            "backup_enabled": False,
            "student_enabled": student_enabled,
            "automatic_paid_escalation": allow_paid_repair,
        },
        "paid_only": None,
        "hybrid": None,
        "paid_usage_savings_percent": None,
    }
    if isinstance(hybrid_bundle, project_runner.ProjectBundle):
        project_snapshot = {
            "files": hybrid_bundle.context(hybrid_bundle.project_dir),
            "editable": hybrid_bundle.editable,
        }
        report["project_sha256"] = hashlib.sha256(
            json.dumps(project_snapshot, sort_keys=True, ensure_ascii=False).encode()
        ).hexdigest()
    save_report(report_path, report)
    try:
        if paid_bundle is not None:
            arm_started = time.monotonic()
            paid_calls: list[dict[str, Any]] = [{"stage": "initial", "usage": None}]
            report["paid_only"] = {
                "status": "request_started", "usage": None, "paid_calls": paid_calls
            }
            save_report(report_path, report)
            print("Requesting paid-only solution from Copilot...", flush=True)
            prompt = (
                PROJECT_BASELINE_PROMPT.format(
                    task=model_task, output_instruction=project_runner.OUTPUT_INSTRUCTION
                )
                if isinstance(paid_bundle, project_runner.ProjectBundle)
                else BASELINE_PROMPT.format(task=task)
            )
            paid = await ask_paid(prompt, model, paid_timeout)
            paid_calls[0]["usage"] = paid.usage
            report["paid_only"].update(status="response_received", usage=paid.usage)
            save_report(report_path, report)
            candidate = make_candidate(paid_bundle, paid.text, "paid")
            tester = hybrid.make_sandboxed_tester(paid_bundle, config, paid_bundle.root / "test.js")
            passed, failed, output = tester(candidate)
            if failed > 0 and allow_paid_repair:
                paid_calls.append({"stage": "repair", "usage": None})
                report["paid_only"]["status"] = "repair_request_started"
                save_report(report_path, report)
                print("Requesting paid-only repair from Copilot...", flush=True)
                repair_request = (
                    project_runner.repair_prompt(
                        task, paid_bundle.context(candidate), paid_bundle.editable, output
                    )
                    if isinstance(paid_bundle, project_runner.ProjectBundle)
                    else hybrid.ESCALATION_PROMPT_TEMPLATE.format(
                        task=task, passed=passed, total=passed + failed,
                        code=candidate.read_text(), failures=output[:6000],
                    )
                )
                repair = await ask_paid(repair_request, model, paid_timeout)
                paid_calls[-1]["usage"] = repair.usage
                report["paid_only"]["status"] = "repair_response_received"
                save_report(report_path, report)
                candidate = make_candidate(paid_bundle, repair.text, "paid-repair", base=candidate)
                passed, failed, _ = tester(candidate)
            report["paid_only"].update(
                status="solved" if passed > 0 and failed == 0 else "failed",
                passed=passed,
                failed=failed,
                elapsed_seconds=time.monotonic() - arm_started,
                estimated_usd=total_paid_usage(paid_calls),
            )
            save_report(report_path, report)

        arm_started = time.monotonic()
        hybrid_calls: list[dict[str, Any]] = [{"stage": "plan", "usage": None}]
        report["hybrid"] = {
            "status": "request_started", "usage": None, "paid_calls": hybrid_calls
        }
        save_report(report_path, report)
        print("Requesting a plan from Copilot...", flush=True)
        plan = await ask_paid(
            PLAN_PROMPT.format(task=model_task), model, paid_timeout
        )
        hybrid_calls[0]["usage"] = plan.usage
        report["hybrid"].update(status="plan_received", usage=plan.usage)
        save_report(report_path, report)
        (hybrid_bundle.root / "teacher-plan.txt").write_text(plan.text)
        worker_plan = plan.text
        if student_enabled:
            preflight(hybrid_bundle, config)
            student.preflight()
            report["hybrid"]["status"] = "student_started"
            save_report(report_path, report)
            print("Refining the plan with the local student...", flush=True)
            student_result = student.refine_plan(model_task, plan.text, config.timeout)
            (hybrid_bundle.root / "student-plan.txt").write_text(student_result.plan)
            report["hybrid"]["student"] = {
                "model": student.MODEL,
                "elapsed_seconds": student_result.elapsed_seconds,
                "stats": student_result.stats,
            }
            save_report(report_path, report)
            worker_plan = (
                f"Teacher guidance:\n{plan.text}\n\nStudent plan:\n{student_result.plan}"
            )
            preflight(hybrid_bundle, config)
            student.preflight()
        (hybrid_bundle.root / "plan.txt").write_text(worker_plan)

        # A bounded fast path avoids stopping a shared Ollama model or making
        # unapproved paid escalation calls.
        bounded = hybrid.PipelineConfig(
            worker=config.worker,
            backup=config.backup,
            rounds=1,
            samples=0,
            timeout=config.timeout,
            node=config.node,
        )
        report["hybrid"]["status"] = "local_started"
        save_report(report_path, report)
        pipeline = (
            project_runner.build_pipeline(hybrid_bundle, bounded, keep_alive="30s")
            if isinstance(hybrid_bundle, project_runner.ProjectBundle)
            else hybrid.build_pipeline(hybrid_bundle, bounded, enable_backup=False, keep_alive="30s")
        )
        status = pipeline.run()
        if pipeline.best is not None:
            if status == "solved":
                save_final(hybrid_bundle, pipeline.best.path)
            else:
                (hybrid_bundle.root / "escalation-prompt.txt").write_text(
                    pipeline.escalation_prompt()
                )
                if allow_paid_repair:
                    hybrid_calls.append({"stage": "repair", "usage": None})
                    report["hybrid"]["status"] = "repair_request_started"
                    save_report(report_path, report)
                    print("Requesting hybrid repair from Copilot...", flush=True)
                    repair = await ask_paid(pipeline.escalation_prompt(), model, paid_timeout)
                    hybrid_calls[-1]["usage"] = repair.usage
                    report["hybrid"]["status"] = "repair_response_received"
                    save_report(report_path, report)
                    candidate = make_candidate(
                        hybrid_bundle, repair.text, "copilot-repair", base=pipeline.best.path
                    )
                    tester = hybrid.make_sandboxed_tester(
                        hybrid_bundle, config, hybrid_bundle.root / "test.js"
                    )
                    passed, failed, _ = tester(candidate)
                    report["hybrid"]["repair_passed"] = passed
                    report["hybrid"]["repair_failed"] = failed
                    if passed >= pipeline.best.passed:
                        pipeline.best = hybrid.Candidate(candidate, passed, failed)
                    if passed > 0 and failed == 0:
                        status = "solved"
                        save_final(hybrid_bundle, candidate)
        pipeline.write_results(status)
        report["hybrid"].update(
            status=status,
            passed=None if pipeline.best is None else pipeline.best.passed,
            failed=None if pipeline.best is None else pipeline.best.failed,
            elapsed_seconds=time.monotonic() - arm_started,
            estimated_usd=total_paid_usage(hybrid_calls),
            local_calls=len(pipeline.events),
        )
        if paid_bundle is not None:
            baseline = report["paid_only"]
            local = report["hybrid"]
            if (
                baseline["status"] == "solved"
                and local["status"] == "solved"
                and baseline["estimated_usd"] is not None
                and baseline["estimated_usd"] > 0
                and local["estimated_usd"] is not None
            ):
                report["paid_usage_savings_percent"] = (
                    1 - local["estimated_usd"] / baseline["estimated_usd"]
                ) * 100
        report["status"] = "complete"
    finally:
        if report["status"] == "in_progress":
            report["status"] = "incomplete"
        report["comparison_elapsed_seconds"] = time.monotonic() - started
        save_report(report_path, report)
    return report_path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundle", type=Path)
    parser.add_argument("--mode", choices=("hybrid", "both"), default="hybrid")
    parser.add_argument("--allow-paid", action="store_true")
    parser.add_argument("--student", action="store_true")
    parser.add_argument("--project", action="store_true")
    parser.add_argument("--allow-paid-repair", action="store_true")
    parser.add_argument("--worker", default=hybrid.DEFAULT_WORKER)
    parser.add_argument("--node", default="/opt/homebrew/bin/node")
    parser.add_argument("--timeout", type=int, default=hybrid.DEFAULT_TIMEOUT)
    args = parser.parse_args()
    if not args.allow_paid:
        parser.error("--allow-paid is required: task text and any declared project files will be sent to Copilot")
    try:
        bundle = project_runner.ProjectBundle(args.bundle) if args.project else hybrid.Bundle(args.bundle)
        config = hybrid.PipelineConfig(worker=args.worker, node=args.node, timeout=args.timeout)
        preflight(bundle, config)
        if args.student:
            student.preflight()
        try:
            from copilot_bridge import ask_copilot
        except ModuleNotFoundError as exc:
            if exc.name == "copilot":
                raise hybrid.HybridError(
                    f"Copilot SDK is missing for {sys.executable}; "
                    "install requirements-copilot.txt in that environment"
                ) from exc
            raise
        report = asyncio.run(
            run_comparison(
                bundle, config, ask_copilot, mode=args.mode, model=MODEL, paid_timeout=180,
                student_enabled=args.student, allow_paid_repair=args.allow_paid_repair,
            )
        )
        print(f"Comparison report: {report}")
        result = json.loads(report.read_text())
        if result["hybrid"]["status"] != "solved":
            print("The hybrid result did not pass.", file=sys.stderr)
            return 2
        if result["hybrid"]["estimated_usd"] is None:
            print("Copilot usage was incomplete; hybrid cost is unknown.", file=sys.stderr)
            return 1
        if args.mode == "both":
            if result["paid_only"]["status"] != "solved":
                print("The paid-only result did not pass.", file=sys.stderr)
                return 1
            if result["paid_only"]["estimated_usd"] is None:
                print("Copilot usage was incomplete; baseline cost is unknown.", file=sys.stderr)
                return 1
        return 0
    except hybrid.HybridError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
