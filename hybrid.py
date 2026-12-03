#!/usr/bin/env python3
"""Hybrid orchestrator pipeline: a paid model plans, local models build.

Runs the locally-proven pipeline from the CSV benchmark experiment:

  plan (paid, manual gate) -> local build -> sandboxed tests -> repair loop
  -> best-of-N sampling -> cross-model repair -> escalation (paid, manual gate)

Paid-model steps are deliberate manual gates: the script emits a prompt to
paste into the paid channel and accepts the response back. Everything else
runs against local Ollama models and a sandboxed Node test runner, consuming
zero paid tokens.

A task bundle is a directory containing:
  task.txt      the task specification (required)
  test.js       Node test suite; invoked as `node test.js <candidate.js>`
                and must print the node:test summary lines (required)
  plan.txt      the paid model's plan (required for `run`)
  diagnose.js   optional richer reporter printing concrete actual-vs-expected
                lines; invoked like test.js. Strongly recommended: repair
                quality was far better with concrete values in the pilot.

Usage:
  hybrid.py plan-prompt <bundle>              print planning prompt for paid model
  hybrid.py run <bundle>                      run local pipeline (exit 2 = escalate)
  hybrid.py accept <bundle> <response-file>   accept paid escalation response
  hybrid.py verify <bundle> <candidate.js>    run tests on one candidate
"""

from __future__ import annotations

import argparse
import json
import random
import re
import subprocess
import sys
import time
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Sequence

DEFAULT_WORKER = "qwen3-coder:30b"
DEFAULT_BACKUP = "devstral:24b"
DEFAULT_ROUNDS = 3
DEFAULT_SAMPLES = 6
DEFAULT_NUM_CTX = 16384
DEFAULT_TIMEOUT = 900
OLLAMA_URL = "http://127.0.0.1:11434/api/generate"
SANDBOX_EXEC = "/usr/bin/sandbox-exec"
SANDBOX_PROFILE = (
    "(version 1) (allow default) (deny network*) "
    "(deny file-write*) (deny process-fork)"
)
THINK_RE = re.compile(r"<think>.*?</think>", re.DOTALL)
CODE_BLOCK_RE = re.compile(r"```[\w-]*\n(.*?)```", re.DOTALL)
SUMMARY_RE = re.compile(r"[#ℹ]\s*(pass|fail)\s+(\d+)")

PLAN_PROMPT_TEMPLATE = """\
You are the planner. A separate local code model will implement the task
below; it will not see this conversation beyond your plan. Do not write any
source code or pseudocode. Respond only with the plan.

Give a concise implementation plan. Then add a section titled
"Spec rules that override common conventions": list every requirement that
conflicts with how such programs conventionally behave or how code models
usually write them, and restate each as an explicit MUST rule with its exact
required behavior. Local models follow their training prior unless the plan
contradicts it explicitly.

Task (verbatim):
{task}
"""

ESCALATION_PROMPT_TEMPLATE = """\
You are the repair specialist. Respond ONLY with the complete corrected
source in a single fenced code block. No explanation. Do not ask questions.

Task (verbatim):
{task}

Current best implementation (passes {passed} of {total} tests):
```javascript
{code}
```

Remaining failures:
```
{failures}
```

Fix the failures while keeping passing behavior intact.
"""


class HybridError(Exception):
    """Raised for invalid bundles, missing tools, or unusable responses."""


@dataclass(frozen=True)
class PipelineConfig:
    worker: str = DEFAULT_WORKER
    backup: str = DEFAULT_BACKUP
    rounds: int = DEFAULT_ROUNDS
    samples: int = DEFAULT_SAMPLES
    timeout: int = DEFAULT_TIMEOUT
    node: str = "/opt/homebrew/bin/node"


@dataclass
class Candidate:
    path: Path
    passed: int = -1
    failed: int = -1

    @property
    def solved(self) -> bool:
        return self.failed == 0 and self.passed > 0


def extract_code_block(text: str) -> str:
    """Return the single fenced code block in a model response."""
    blocks = CODE_BLOCK_RE.findall(THINK_RE.sub("", text))
    if len(blocks) != 1:
        raise HybridError(
            f"expected exactly one fenced code block, found {len(blocks)}"
        )
    return blocks[0]


def parse_test_summary(output: str) -> tuple[int, int]:
    """Parse node:test summary counts from spec or TAP reporter output."""
    passed = failed = -1
    for kind, count in SUMMARY_RE.findall(output):
        if kind == "pass":
            passed = int(count)
        else:
            failed = int(count)
    return passed, failed


def ollama_generate(
    model: str,
    prompt: str,
    temperature: float,
    seed: int | None = None,
    timeout: int = DEFAULT_TIMEOUT,
    keep_alive: str | None = None,
    response_format: str | None = None,
) -> tuple[str, dict]:
    """One local Ollama generation. Returns (response text, usage metadata)."""
    options: dict = {"num_ctx": DEFAULT_NUM_CTX, "temperature": temperature}
    if seed is not None:
        options["seed"] = seed
    payload: dict[str, Any] = {
        "model": model, "prompt": prompt, "stream": False, "options": options
    }
    if keep_alive is not None:
        payload["keep_alive"] = keep_alive
    if response_format is not None:
        payload["format"] = response_format
    req = urllib.request.Request(
        OLLAMA_URL,
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"},
    )
    t0 = time.monotonic()
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.load(resp)
    meta = {
        "model": model,
        "prompt_tokens": data.get("prompt_eval_count"),
        "completion_tokens": data.get("eval_count"),
        "duration_s": round(time.monotonic() - t0, 3),
    }
    return data.get("response", ""), meta


def stop_ollama_model(model: str) -> None:
    """Best-effort unload so only one large model occupies memory."""
    try:
        subprocess.run(
            ["ollama", "stop", model], capture_output=True, text=True, timeout=120
        )
    except (OSError, subprocess.SubprocessError):
        pass


class Bundle:
    """A task bundle directory with spec, tests, and generated candidates."""

    def __init__(self, root: Path):
        self.root = root
        if not (root / "task.txt").is_file():
            raise HybridError(f"missing task.txt in {root}")
        if not (root / "test.js").is_file():
            raise HybridError(f"missing test.js in {root}")
        self.candidates_dir = root / "candidates"

    @property
    def task(self) -> str:
        return (self.root / "task.txt").read_text()

    @property
    def plan(self) -> str:
        path = self.root / "plan.txt"
        if not path.is_file():
            raise HybridError(
                f"missing plan.txt in {self.root}; generate it with the "
                "plan-prompt command and a paid model first"
            )
        return path.read_text()

    @property
    def diagnose(self) -> Path | None:
        path = self.root / "diagnose.js"
        return path if path.is_file() else None

    def candidate_path(self, name: str) -> Path:
        self.candidates_dir.mkdir(parents=True, exist_ok=True)
        return self.candidates_dir / name


def make_sandboxed_tester(
    bundle: Bundle, config: PipelineConfig, script: Path, *, require_summary: bool = True
) -> Callable[[Path], tuple[int, int, str]]:
    """Build a tester that runs `script` on a candidate inside the sandbox."""

    def run(candidate: Path) -> tuple[int, int, str]:
        # Resolve symlinks (e.g. macOS /tmp) so Node's permission checks
        # match, and allow the candidate's directory, which may be elsewhere.
        root = bundle.root.resolve()
        real_script = script.resolve()
        real_candidate = candidate.resolve()
        cmd = [
            "env",
            "-i",
            SANDBOX_EXEC,
            "-p",
            SANDBOX_PROFILE,
            config.node,
            "--permission",
            f"--allow-fs-read={root}",
            f"--allow-fs-read={real_candidate.parent}",
            str(real_script),
            str(real_candidate),
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
        output = proc.stdout + proc.stderr
        passed, failed = parse_test_summary(output)
        if require_summary and (
            passed < 0 or failed < 0 or (proc.returncode != 0 and failed == 0)
        ):
            raise HybridError(
                f"test runner failed or did not report valid counts "
                f"(exit {proc.returncode}):\n{output}"
            )
        if not require_summary and proc.returncode != 0:
            raise HybridError(f"diagnostic runner failed (exit {proc.returncode}):\n{output}")
        return passed, failed, output

    return run


@dataclass
class Pipeline:
    """Local build-test-repair pipeline with injected model and test runners.

    generate_fn(model, prompt, temperature, seed) -> (response text, metadata)
    test_fn(candidate path) -> (passed, failed, raw output)
    diagnose_fn(candidate path) -> feedback text, or None when unavailable
    """

    bundle: Bundle
    config: PipelineConfig
    generate_fn: Callable[[str, str, float, int | None], tuple[str, dict]]
    test_fn: Callable[[Path], tuple[int, int, str]]
    diagnose_fn: Callable[[Path], str] | None = None
    enable_backup: bool = True
    events: list[dict] = field(default_factory=list)
    best: Candidate | None = None

    def build_prompt(self) -> str:
        return (
            f"Task (verbatim):\n{self.bundle.task}\n"
            f"Plan from the planning model (verbatim):\n{self.bundle.plan}\n\n"
            "Build instruction:\nImplement the task exactly. Return only the "
            "complete source as a single fenced code block. Do not include "
            "any explanation, tests, or additional code blocks."
        )

    def repair_prompt(self, code: str, feedback: str) -> str:
        return (
            f"Task (verbatim):\n{self.bundle.task}\n"
            f"Your current implementation:\n```\n{code}\n```\n\n"
            "Each line below shows test behavior of your implementation:\n"
            f"```\n{feedback}\n```\n\n"
            "Fix every failure while keeping correct behavior intact. Follow "
            "the task rules exactly. Return only the complete corrected "
            "source as a single fenced code block. No explanation."
        )

    def _generate_candidate(
        self, model: str, prompt: str, temperature: float, name: str,
        *, base: Path | None = None,
    ) -> Candidate | None:
        seed = random.randrange(1, 2**31)
        response, meta = self.generate_fn(model, prompt, temperature, seed)
        try:
            code = extract_code_block(response)
        except HybridError:
            self.events.append({"stage": name, "error": "extraction failed", **meta})
            return None
        path = self.bundle.candidate_path(f"{name}.js")
        path.write_text(code)
        candidate = Candidate(path)
        candidate.passed, candidate.failed, _ = self.test_fn(path)
        self.events.append(
            {"stage": name, "pass": candidate.passed, "fail": candidate.failed, **meta}
        )
        if self.best is None or candidate.passed > self.best.passed:
            self.best = candidate
        return candidate

    def candidate_source(self, candidate: Candidate) -> str:
        return candidate.path.read_text()

    def _feedback(self, candidate: Candidate) -> str:
        if self.diagnose_fn is not None:
            return self.diagnose_fn(candidate.path)[:6000]
        _, _, output = self.test_fn(candidate.path)
        lines = [l for l in output.splitlines() if "node:internal" not in l]
        return "\n".join(lines)[:6000]

    def _repair_loop(self, model: str, start: Candidate, label: str) -> bool:
        """Repair from `start`. Returns True when solved. Keeps best overall."""
        current = start
        stalls = 0
        for round_no in range(1, self.config.rounds + 1):
            if current.solved:
                return True
            feedback = self._feedback(current)
            prompt = self.repair_prompt(self.candidate_source(current), feedback)
            temperature = [0.2, 0.6, 1.0][(round_no - 1) % 3]
            repaired = self._generate_candidate(
                model, prompt, temperature, f"{label}-round-{round_no}", base=current.path
            )
            if repaired is None:
                continue
            if repaired.solved:
                self.best = repaired
                return True
            if repaired.passed <= current.passed:
                stalls += 1
                if stalls >= 2:
                    return False
            else:
                stalls = 0
            if repaired.passed >= current.passed:
                current = repaired
        return False

    def run(self) -> str:
        """Run all local stages. Returns 'solved' or 'escalate'."""
        initial = self._generate_candidate(
            self.config.worker, self.build_prompt(), 0.2, "build"
        )
        if initial is not None and (
            initial.solved or self._repair_loop(self.config.worker, initial, "repair")
        ):
            return "solved"

        for i in range(self.config.samples):
            sample = self._generate_candidate(
                self.config.worker, self.build_prompt(), 0.9, f"sample-{i}"
            )
            if sample is not None and sample.solved:
                return "solved"
        if self.config.samples > 0 and self.best is not None and self._repair_loop(
            self.config.worker, self.best, "repair-best"
        ):
            return "solved"

        if self.best is not None and self.enable_backup:
            stop_ollama_model(self.config.worker)
            if self._repair_loop(self.config.backup, self.best, "cross-repair"):
                return "solved"
        return "escalate"

    def escalation_prompt(self) -> str:
        if self.best is None:
            raise HybridError("no usable candidate was generated locally")
        total = self.best.passed + self.best.failed
        return ESCALATION_PROMPT_TEMPLATE.format(
            task=self.bundle.task,
            passed=self.best.passed,
            total=total,
            code=self.candidate_source(self.best),
            failures=self._feedback(self.best),
        )

    def write_results(self, status: str) -> Path:
        results = {
            "status": status,
            "best_pass": None if self.best is None else self.best.passed,
            "best_fail": None if self.best is None else self.best.failed,
            "best_file": None if self.best is None else str(self.best.path),
            "local_calls": len(self.events),
            "local_completion_tokens": (
                sum(e["completion_tokens"] for e in self.events)
                if all(e.get("completion_tokens") is not None for e in self.events)
                else None
            ),
            "events": self.events,
        }
        path = self.bundle.root / "results.json"
        path.write_text(json.dumps(results, indent=2))
        return path


def build_pipeline(
    bundle: Bundle,
    config: PipelineConfig,
    *,
    enable_backup: bool = True,
    keep_alive: str | None = None,
) -> Pipeline:
    tester = make_sandboxed_tester(bundle, config, bundle.root / "test.js")
    diagnose_fn = None
    if bundle.diagnose is not None:
        diagnose_tester = make_sandboxed_tester(
            bundle, config, bundle.diagnose, require_summary=False
        )
        diagnose_fn = lambda path: diagnose_tester(path)[2]  # noqa: E731

    def generate(model, prompt, temperature, seed):
        return ollama_generate(model, prompt, temperature, seed, config.timeout, keep_alive)

    return Pipeline(bundle, config, generate, tester, diagnose_fn, enable_backup)


def cmd_plan_prompt(bundle: Bundle) -> int:
    print(PLAN_PROMPT_TEMPLATE.format(task=bundle.task))
    return 0


def cmd_run(bundle: Bundle, config: PipelineConfig) -> int:
    pipeline = build_pipeline(bundle, config)
    status = pipeline.run()
    if status == "solved":
        assert pipeline.best is not None
        final = bundle.root / "final.js"
        final.write_text(pipeline.best.path.read_text())
        pipeline.write_results("solved")
        print(f"solved locally: {final}")
        return 0
    if pipeline.best is None:
        pipeline.write_results("failed")
        print("failed: no usable candidate generated", file=sys.stderr)
        return 1
    prompt_path = bundle.root / "escalation-prompt.txt"
    prompt_path.write_text(pipeline.escalation_prompt())
    pipeline.write_results("escalated")
    print(
        f"local ceiling at {pipeline.best.passed} passing tests; "
        f"paste {prompt_path} into the paid model, then run: "
        f"hybrid.py accept {bundle.root} <response-file>"
    )
    return 2


def cmd_accept(bundle: Bundle, config: PipelineConfig, response_file: Path) -> int:
    code = extract_code_block(response_file.read_text())
    candidate = bundle.candidate_path("escalation-final.js")
    candidate.write_text(code)
    tester = make_sandboxed_tester(bundle, config, bundle.root / "test.js")
    passed, failed, _ = tester(candidate)
    print(f"escalation result: pass={passed} fail={failed}")
    if failed == 0 and passed > 0:
        (bundle.root / "final.js").write_text(code)
        print(f"solved with escalation: {bundle.root / 'final.js'}")
        return 0
    return 1


def cmd_verify(bundle: Bundle, config: PipelineConfig, candidate: Path) -> int:
    tester = make_sandboxed_tester(bundle, config, bundle.root / "test.js")
    passed, failed, output = tester(candidate)
    print(f"pass={passed} fail={failed}")
    if passed < 0:
        print(output, file=sys.stderr)
    return 0 if failed == 0 and passed > 0 else 1


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--worker", default=DEFAULT_WORKER)
    parser.add_argument("--backup", default=DEFAULT_BACKUP)
    parser.add_argument("--rounds", type=int, default=DEFAULT_ROUNDS)
    parser.add_argument("--samples", type=int, default=DEFAULT_SAMPLES)
    parser.add_argument("--timeout", type=int, default=DEFAULT_TIMEOUT)
    parser.add_argument("--node", default="/opt/homebrew/bin/node")
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("plan-prompt", "run", "verify", "accept"):
        p = sub.add_parser(name)
        p.add_argument("bundle", type=Path)
        if name == "verify":
            p.add_argument("candidate", type=Path)
        if name == "accept":
            p.add_argument("response_file", type=Path)
    args = parser.parse_args(argv)

    config = PipelineConfig(
        worker=args.worker,
        backup=args.backup,
        rounds=args.rounds,
        samples=args.samples,
        timeout=args.timeout,
        node=args.node,
    )
    try:
        bundle = Bundle(args.bundle)
        if args.command == "plan-prompt":
            return cmd_plan_prompt(bundle)
        if args.command == "run":
            return cmd_run(bundle, config)
        if args.command == "verify":
            return cmd_verify(bundle, config, args.candidate)
        return cmd_accept(bundle, config, args.response_file)
    except HybridError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
