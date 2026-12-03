"""Declared, isolated multi-file JavaScript task bundles."""

from __future__ import annotations

import json
import random
import re
import sys
from pathlib import Path, PurePosixPath
from typing import Any

import hybrid


OUTPUT_INSTRUCTION = """\
Return exactly one JSON object with the shape
{"files":{"relative/path.js":"complete file contents"}}.
An optional single JSON code fence is allowed.
Include only files you changed. Modify only the declared editable paths.
Do not delete files, modify tests, use external packages, make network calls,
spawn subprocesses, or write files at runtime.
"""
PROJECT_BLOCK = re.compile(r"\A\s*```(?:json)?[ \t]*\r?\n(.*)\r?\n```\s*\Z", re.DOTALL | re.IGNORECASE)
LEADING_THOUGHT = re.compile(r"\A\s*<think>.*?</think>\s*", re.DOTALL)


def _relative_path(value: Any) -> str:
    if not isinstance(value, str) or not value or "\\" in value or "\0" in value:
        raise hybrid.HybridError(f"invalid project path: {value!r}")
    path = PurePosixPath(value)
    if (
        value == "."
        or path.is_absolute()
        or path.as_posix() != value
        or any(p in (".", "..") for p in path.parts)
    ):
        raise hybrid.HybridError(f"invalid project path: {value!r}")
    return value


def _checked_path(root: Path, relative: str) -> Path:
    current = root
    if current.is_symlink():
        raise hybrid.HybridError(f"symlink in project path: {current}")
    for part in PurePosixPath(relative).parts:
        current = current / part
        if current.is_symlink():
            raise hybrid.HybridError(f"symlink in project path: {current}")
    return current


def _unique_pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key: {key}")
        result[key] = value
    return result


class ProjectBundle(hybrid.Bundle):
    """A bundle whose declared source files form the model's project context."""

    def __init__(self, root: Path):
        super().__init__(root)
        manifest = root / "project.json"
        self.project_dir = root / "project"
        if manifest.is_symlink() or self.project_dir.is_symlink():
            raise hybrid.HybridError("project manifest and directory must not be symlinks")
        if not manifest.is_file() or not self.project_dir.is_dir():
            raise hybrid.HybridError("project mode requires project.json and project/")
        try:
            data = json.loads(manifest.read_text(), object_pairs_hook=_unique_pairs)
        except (json.JSONDecodeError, UnicodeDecodeError, ValueError) as exc:
            raise hybrid.HybridError(f"invalid project.json: {exc}") from exc
        if not isinstance(data, dict) or set(data) != {"files", "editable"}:
            raise hybrid.HybridError("project.json must contain only files and editable lists")
        if not isinstance(data["files"], list) or not isinstance(data["editable"], list):
            raise hybrid.HybridError("project.json files and editable must be lists")
        self.files = [_relative_path(path) for path in data["files"]]
        self.editable = [_relative_path(path) for path in data["editable"]]
        if (
            not self.files
            or not self.editable
            or len(self.files) != len(set(self.files))
            or len(self.editable) != len(set(self.editable))
            or not set(self.editable).issubset(self.files)
            or len(self.files) != len({path.casefold() for path in self.files})
            or any(
                child.casefold().startswith(parent.casefold() + "/")
                for parent in self.files
                for child in self.files
            )
        ):
            raise hybrid.HybridError("project paths must be unique and editable must be a nonempty subset")
        self.context(self.project_dir)

    def context(self, root: Path) -> dict[str, str | None]:
        contents: dict[str, str | None] = {}
        for relative in self.files:
            path = _checked_path(root, relative)
            if not path.exists():
                if relative not in self.editable:
                    raise hybrid.HybridError(f"required project file is missing: {relative}")
                contents[relative] = None
                continue
            if not path.is_file():
                raise hybrid.HybridError(f"project path is not a file: {relative}")
            try:
                contents[relative] = path.read_bytes().decode("utf-8")
            except (OSError, UnicodeDecodeError) as exc:
                raise hybrid.HybridError(f"cannot read project file {relative}: {exc}") from exc
        return contents

    def task_with_context(self) -> str:
        return (
            f"{self.task}\n\nDeclared project files (null means a new file):\n"
            f"{json.dumps(self.context(self.project_dir), ensure_ascii=False)}\n\n"
            f"Editable paths: {json.dumps(self.editable)}"
        )

    def copy_project(self, source: Path, destination: Path) -> None:
        contents = self.context(source)
        destination.mkdir(parents=True, exist_ok=False)
        for relative, content in contents.items():
            if content is not None:
                path = _checked_path(destination, relative)
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(content.encode("utf-8"))

    def materialize(self, response: str, destination: Path, base: Path) -> Path:
        text = LEADING_THOUGHT.sub("", response, count=1).strip()
        if text.startswith("```"):
            block = PROJECT_BLOCK.fullmatch(text)
            if block is None:
                raise hybrid.HybridError("expected one complete fenced JSON project response")
            text = block.group(1)
        try:
            data = json.loads(text, object_pairs_hook=_unique_pairs)
        except (json.JSONDecodeError, ValueError) as exc:
            raise hybrid.HybridError(f"invalid project response JSON: {exc}") from exc
        if not isinstance(data, dict) or set(data) != {"files"} or not isinstance(data["files"], dict):
            raise hybrid.HybridError("project response must contain only a files object")
        updates = data["files"]
        if not updates:
            raise hybrid.HybridError("project response contains no changed files")
        for relative, content in updates.items():
            _relative_path(relative)
            if relative not in self.editable:
                raise hybrid.HybridError(f"project file is not editable: {relative}")
            if not isinstance(content, str):
                raise hybrid.HybridError(f"project file contents must be text: {relative}")
        self.copy_project(base, destination)
        for relative, content in updates.items():
            path = _checked_path(destination, relative)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content.encode("utf-8"))
        return destination


def repair_prompt(
    task: str, context: dict[str, str | None], editable: list[str], feedback: str
) -> str:
    return (
        f"Task:\n{task}\n\nCurrent declared project files:\n"
        f"{json.dumps(context, ensure_ascii=False)}\n\nEditable paths: "
        f"{json.dumps(editable)}\n\n"
        f"Test failures:\n{feedback[:6000]}\n\n{OUTPUT_INSTRUCTION}"
    )


class ProjectPipeline(hybrid.Pipeline):
    @property
    def project_bundle(self) -> ProjectBundle:
        if not isinstance(self.bundle, ProjectBundle):
            raise hybrid.HybridError("project pipeline requires a project bundle")
        return self.bundle

    def build_prompt(self) -> str:
        return (
            f"Task:\n{self.project_bundle.task_with_context()}\n\n"
            f"Plan:\n{self.bundle.plan}\n\n{OUTPUT_INSTRUCTION}"
        )

    def candidate_source(self, candidate: hybrid.Candidate) -> str:
        return json.dumps(self.project_bundle.context(candidate.path), ensure_ascii=False)

    def repair_prompt(self, code: str, feedback: str) -> str:
        return (
            f"Task:\n{self.bundle.task}\n\nCurrent declared project files:\n{code}\n\n"
            f"Editable paths: {json.dumps(self.project_bundle.editable)}\n\n"
            f"Test failures:\n{feedback[:6000]}\n\n{OUTPUT_INSTRUCTION}"
        )

    def _generate_candidate(
        self, model: str, prompt: str, temperature: float, name: str,
        *, base: Path | None = None,
    ) -> hybrid.Candidate | None:
        response, meta = self.generate_fn(model, prompt, temperature, random.randrange(1, 2**31))
        raw_path = self.bundle.candidate_path(f"{name}.response.txt")
        raw_path.write_text(response, encoding="utf-8")
        path = self.bundle.candidate_path(name)
        try:
            self.project_bundle.materialize(
                response, path, self.project_bundle.project_dir if base is None else base
            )
        except hybrid.HybridError as exc:
            self.events.append({"stage": name, "error": str(exc), "response_file": str(raw_path), **meta})
            print(f"project candidate rejected: {exc}", file=sys.stderr)
            return None
        candidate = hybrid.Candidate(path)
        candidate.passed, candidate.failed, _ = self.test_fn(path)
        self.events.append(
            {
                "stage": name, "pass": candidate.passed, "fail": candidate.failed,
                "response_file": str(raw_path), **meta,
            }
        )
        if self.best is None or candidate.passed > self.best.passed:
            self.best = candidate
        return candidate

    def escalation_prompt(self) -> str:
        if self.best is None:
            raise hybrid.HybridError("no usable project candidate was generated locally")
        return repair_prompt(
            self.bundle.task, self.project_bundle.context(self.best.path),
            self.project_bundle.editable, self._feedback(self.best)
        )


def build_pipeline(
    bundle: ProjectBundle, config: hybrid.PipelineConfig, *, keep_alive: str
) -> ProjectPipeline:
    tester = hybrid.make_sandboxed_tester(bundle, config, bundle.root / "test.js")
    diagnose_fn = None
    if bundle.diagnose is not None:
        diagnose_tester = hybrid.make_sandboxed_tester(
            bundle, config, bundle.diagnose, require_summary=False
        )
        diagnose_fn = lambda path: diagnose_tester(path)[2]

    def generate(model: str, prompt: str, temperature: float, seed: int | None):
        return hybrid.ollama_generate(
            model, prompt, temperature, seed, config.timeout, keep_alive, response_format="json"
        )

    return ProjectPipeline(bundle, config, generate, tester, diagnose_fn, enable_backup=False)
