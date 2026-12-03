"""Local LM Studio student planner with an isolated model instance."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from hybrid import HybridError


MODEL = "qwen/qwen3.6-35b-a3b"
CLI = Path.home() / ".lmstudio" / "bin" / "lms"
BASE_URL = "http://127.0.0.1:1234"
MAX_OUTPUT_TOKENS = 768


@dataclass(frozen=True)
class StudentResult:
    plan: str
    stats: dict[str, Any]
    elapsed_seconds: float


def _cli_json(*args: str) -> Any:
    try:
        result = subprocess.run(
            [str(CLI), *args], capture_output=True, text=True, timeout=30
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise HybridError(f"LM Studio command failed: {exc}") from exc
    if result.returncode:
        raise HybridError(
            f"LM Studio command failed: {(result.stderr or result.stdout).strip()}"
        )
    try:
        return json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        raise HybridError("LM Studio returned invalid JSON") from exc


def _loaded_models() -> list[dict[str, Any]]:
    data = _cli_json("ps", "--json")
    if not isinstance(data, list) or not all(isinstance(item, dict) for item in data):
        raise HybridError("LM Studio returned an invalid active-model list")
    return data


def preflight() -> None:
    """Verify the student is available without loading or stopping a model."""
    if not CLI.is_file() or not os.access(CLI, os.X_OK):
        raise HybridError(f"LM Studio CLI is unavailable: {CLI}")
    if _loaded_models():
        raise HybridError("LM Studio already has loaded models; wait before comparing")
    try:
        with urllib.request.urlopen(f"{BASE_URL}/api/v1/models", timeout=5) as response:
            data = json.load(response)
    except (OSError, urllib.error.URLError, json.JSONDecodeError) as exc:
        raise HybridError(f"LM Studio server is unavailable: {exc}") from exc
    if not isinstance(data, dict) or not isinstance(data.get("models"), list):
        raise HybridError("LM Studio returned an invalid model list")
    if not any(isinstance(item, dict) and item.get("key") == MODEL for item in data["models"]):
        raise HybridError(f"LM Studio student model is not installed: {MODEL}")


def _release(identifier: str) -> None:
    matches = [item for item in _loaded_models() if item.get("identifier") == identifier]
    if not matches:
        return
    if len(matches) != 1 or matches[0].get("status") != "idle" or matches[0].get("queued") != 0:
        raise HybridError(
            f"Student instance {identifier} is busy; left it to its idle timeout"
        )
    try:
        result = subprocess.run(
            [str(CLI), "unload", identifier], capture_output=True, text=True, timeout=30
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise HybridError(f"Could not release student instance {identifier}: {exc}") from exc
    if result.returncode:
        raise HybridError(
            f"Could not release student instance {identifier}: "
            f"{(result.stderr or result.stdout).strip()}"
        )


def refine_plan(task: str, teacher_plan: str, timeout: int) -> StudentResult:
    """Refine the teacher's plan locally, then release only our model instance."""
    if _loaded_models():
        raise HybridError("LM Studio already has loaded models; wait before using the student")
    identifier = f"sage-student-{uuid.uuid4().hex}"
    started = time.monotonic()
    try:
        loaded = subprocess.run(
            [
                str(CLI), "load", MODEL, "--identifier", identifier,
                "--ttl", "30", "--context-length", "8192", "--yes",
            ],
            capture_output=True,
            text=True,
            timeout=120,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise HybridError(f"Could not load student model: {exc}") from exc
    if loaded.returncode:
        raise HybridError(f"Could not load student model: {(loaded.stderr or loaded.stdout).strip()}")

    try:
        prompt = (
            "You are a student orchestrator. Refine the teacher's guidance into "
            "at most three short bullet points for the local coding worker. "
            "Preserve every task requirement; if guidance conflicts with the task, "
            "follow the task. Do not write source code or examples.\n\n"
            f"Task:\n{task}\n\nTeacher guidance:\n{teacher_plan}"
        )
        request = urllib.request.Request(
            f"{BASE_URL}/api/v1/chat",
            data=json.dumps(
                {
                    "model": identifier,
                    "input": prompt,
                    "reasoning": "off",
                    "max_output_tokens": MAX_OUTPUT_TOKENS,
                    "temperature": 0,
                    "stream": False,
                    "store": False,
                }
            ).encode(),
            headers={"Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                data = json.load(response)
        except (OSError, urllib.error.URLError, json.JSONDecodeError) as exc:
            raise HybridError(f"Student inference failed: {exc}") from exc
        if not isinstance(data, dict) or data.get("model_instance_id") != identifier:
            raise HybridError("LM Studio returned an unexpected student instance")
        output = data.get("output")
        if not isinstance(output, list):
            raise HybridError("LM Studio returned an invalid student response")
        parts = [
            item.get("content")
            for item in output
            if isinstance(item, dict)
            and item.get("type") == "message"
            and isinstance(item.get("content"), str)
        ]
        plan = "\n".join(parts).strip()
        if not plan:
            raise HybridError("LM Studio returned no student plan")
        stats = data.get("stats")
        if not isinstance(stats, dict):
            raise HybridError("LM Studio returned no student usage statistics")
        output_tokens = stats.get("total_output_tokens")
        if (
            isinstance(output_tokens, bool)
            or not isinstance(output_tokens, int)
            or output_tokens < 0
        ):
            raise HybridError("LM Studio returned invalid student token statistics")
        if output_tokens >= MAX_OUTPUT_TOKENS - 1:
            raise HybridError("Student plan may be truncated at the output limit")
        return StudentResult(plan=plan, stats=stats, elapsed_seconds=time.monotonic() - started)
    finally:
        try:
            _release(identifier)
        except HybridError as exc:
            print(f"warning: {exc}", file=sys.stderr)
            raise
