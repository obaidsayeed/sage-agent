import asyncio
import json
import os
import platform
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import copilot_compare
import hybrid
import project_runner


def fenced(updates):
    return "```json\n" + json.dumps({"files": updates}) + "\n```"


class ProjectRunnerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root / "task.txt").write_text("Update both modules.")
        (self.root / "test.js").write_text("// external tests")
        (self.root / "project" / "src").mkdir(parents=True)
        (self.root / "project" / "src" / "route.js").write_text("old route")
        (self.root / "project" / "src" / "service.js").write_bytes(b"old service\r\n")
        (self.root / "project" / "secret.txt").write_text("not declared")
        self.write_manifest(
            ["src/route.js", "src/service.js"],
            ["src/route.js", "src/service.js"],
        )

    def write_manifest(self, files, editable):
        (self.root / "project.json").write_text(json.dumps({"files": files, "editable": editable}))

    def test_snapshot_contains_only_declared_files_and_preserves_bytes(self):
        bundle = project_runner.ProjectBundle(self.root)
        copy = copilot_compare.snapshot_bundle(bundle, self.root / "snapshot")
        self.assertIsInstance(copy, project_runner.ProjectBundle)
        self.assertFalse((copy.project_dir / "secret.txt").exists())
        self.assertEqual((copy.project_dir / "src/service.js").read_bytes(), b"old service\r\n")
        self.assertNotIn("not declared", copy.task_with_context())

    def test_manifest_rejects_unsafe_and_conflicting_paths(self):
        for path in ("../outside", "/absolute.js", "src/../file.js", r"src\file.js", "."):
            with self.subTest(path=path):
                self.write_manifest([path], [path])
                with self.assertRaises(hybrid.HybridError):
                    project_runner.ProjectBundle(self.root)
        for files in (["src/a", "src/a/b"], ["src/A.js", "src/a.js"]):
            with self.subTest(files=files):
                self.write_manifest(files, files)
                with self.assertRaises(hybrid.HybridError):
                    project_runner.ProjectBundle(self.root)

    def test_symlinked_source_is_rejected(self):
        outside = self.root / "outside.js"
        outside.write_text("outside")
        link = self.root / "project" / "src" / "link.js"
        os.symlink(outside, link)
        self.write_manifest(["src/link.js"], ["src/link.js"])
        with self.assertRaisesRegex(hybrid.HybridError, "symlink"):
            project_runner.ProjectBundle(self.root)

    def test_response_rejects_undeclared_paths_before_creating_candidate(self):
        bundle = project_runner.ProjectBundle(self.root)
        for updates in (
            {"../outside.js": "bad"},
            {"src/not-declared.js": "bad"},
            {"src/route.js": None},
        ):
            with self.subTest(updates=updates):
                destination = self.root / "candidate"
                with self.assertRaises(hybrid.HybridError):
                    bundle.materialize(fenced(updates), destination, bundle.project_dir)
                self.assertFalse(destination.exists())
        with self.assertRaisesRegex(hybrid.HybridError, "duplicate JSON key"):
            bundle.materialize(
                '```json\n{"files":{"src/route.js":"one","src/route.js":"two"}}\n```',
                self.root / "candidate",
                bundle.project_dir,
            )

    def test_new_allowed_file_and_read_only_context(self):
        self.write_manifest(
            ["src/route.js", "src/service.js", "src/new.js"],
            ["src/route.js", "src/new.js"],
        )
        bundle = project_runner.ProjectBundle(self.root)
        self.assertIsNone(bundle.context(bundle.project_dir)["src/new.js"])
        with self.assertRaisesRegex(hybrid.HybridError, "not editable"):
            bundle.materialize(
                fenced({"src/service.js": "no"}), self.root / "rejected", bundle.project_dir
            )
        candidate = bundle.materialize(
            fenced({"src/new.js": "new"}), self.root / "candidate", bundle.project_dir
        )
        self.assertEqual((candidate / "src/new.js").read_text(), "new")
        self.assertEqual((candidate / "src/service.js").read_bytes(), b"old service\r\n")
        self.assertFalse((bundle.project_dir / "src/new.js").exists())

    def test_project_json_can_contain_code_fence_text(self):
        bundle = project_runner.ProjectBundle(self.root)
        code = 'module.exports = "``` <think>keep this</think>";'
        candidate = bundle.materialize(
            fenced({"src/route.js": code}), self.root / "candidate", bundle.project_dir
        )
        self.assertEqual((candidate / "src/route.js").read_text(), code)

    def test_plain_json_project_response_is_accepted(self):
        bundle = project_runner.ProjectBundle(self.root)
        response = json.dumps({"files": {"src/route.js": "new route"}})
        candidate = bundle.materialize(response, self.root / "candidate", bundle.project_dir)
        self.assertEqual((candidate / "src/route.js").read_text(), "new route")

    def test_repair_keeps_previous_edits_without_mutating_original(self):
        bundle = project_runner.ProjectBundle(self.root)
        (self.root / "plan.txt").write_text("Update both files.")
        responses = iter([
            fenced({"src/route.js": "new route"}),
            fenced({"src/service.js": "new service"}),
        ])
        prompts = []

        def generate(model, prompt, temperature, seed):
            prompts.append(prompt)
            return next(responses), {"model": model, "completion_tokens": 1}

        def test(candidate):
            passed = int((candidate / "src/route.js").read_text() == "new route")
            passed += int((candidate / "src/service.js").read_text() == "new service")
            return passed, 2 - passed, "test failure"

        pipeline = project_runner.ProjectPipeline(
            bundle, hybrid.PipelineConfig(rounds=1, samples=0),
            generate, test, enable_backup=False,
        )
        self.assertEqual(pipeline.run(), "solved")
        self.assertIsNotNone(pipeline.best)
        assert pipeline.best is not None
        self.assertEqual((pipeline.best.path / "src/route.js").read_text(), "new route")
        self.assertEqual((pipeline.best.path / "src/service.js").read_text(), "new service")
        self.assertEqual((bundle.project_dir / "src/route.js").read_text(), "old route")
        self.assertIn('Editable paths: ["src/route.js", "src/service.js"]', prompts[1])

    def test_invalid_model_edit_is_reported_without_creating_candidate(self):
        bundle = project_runner.ProjectBundle(self.root)
        (self.root / "plan.txt").write_text("Plan")
        pipeline = project_runner.ProjectPipeline(
            bundle, hybrid.PipelineConfig(rounds=1, samples=0),
            lambda *args: (fenced({"../escape.js": "bad"}), {"completion_tokens": 1}),
            lambda path: (1, 0, ""), enable_backup=False,
        )
        self.assertEqual(pipeline.run(), "escalate")
        self.assertIsNone(pipeline.best)
        self.assertIn("invalid project path", pipeline.events[0]["error"])
        self.assertTrue(Path(pipeline.events[0]["response_file"]).is_file())
        self.assertFalse((self.root / "escape.js").exists())

    def test_paid_and_hybrid_use_isolated_snapshots(self):
        bundle = project_runner.ProjectBundle(self.root)
        original_route = bundle.project_dir / "src/route.js"
        prompts = []
        updates = {"src/route.js": "new route", "src/service.js": "new service"}

        async def paid(prompt, model, timeout):
            prompts.append(prompt)
            if len(prompts) == 1:
                original_route.write_text("changed after snapshot")
                text = fenced(updates)
            else:
                text = "Plan"
            return SimpleNamespace(
                text=text, usage={"aiCreditsStatus": "complete", "totalNanoAiu": 10}
            )

        def test_factory(bundle, config, script, **kwargs):
            def test(candidate):
                ok = (
                    (candidate / "src/route.js").read_text() == "new route"
                    and (candidate / "src/service.js").read_text() == "new service"
                )
                return (2, 0, "") if ok else (1, 1, "failure")
            return test

        with (
            patch("hybrid.make_sandboxed_tester", side_effect=test_factory),
            patch("hybrid.ollama_generate", return_value=(fenced(updates), {"completion_tokens": 1})),
        ):
            report_path = asyncio.run(
                copilot_compare.run_comparison(
                    bundle, hybrid.PipelineConfig(), paid, mode="both", model="test", paid_timeout=10
                )
            )
        report = json.loads(report_path.read_text())
        self.assertEqual(report["paid_only"]["status"], "solved")
        self.assertEqual(report["hybrid"]["status"], "solved")
        self.assertEqual(len(report["project_sha256"]), 64)
        self.assertTrue(all("old route" in prompt for prompt in prompts))
        self.assertTrue(all("not declared" not in prompt for prompt in prompts))
        paid_project = report_path.parent / "paid" / "candidates" / "paid"
        final_project = report_path.parent / "hybrid" / "final-project"
        self.assertNotEqual(paid_project, final_project)
        self.assertEqual((paid_project / "src/route.js").read_text(), "new route")
        self.assertEqual((final_project / "src/service.js").read_text(), "new service")
        self.assertEqual(original_route.read_text(), "changed after snapshot")

    def test_paid_repair_keeps_prior_project_edits_and_accounts_for_both_calls(self):
        bundle = project_runner.ProjectBundle(self.root)
        responses = iter([
            fenced({"src/route.js": "new route"}),
            fenced({"src/service.js": "new service"}),
            "Plan",
        ])
        prompts = []

        async def paid(prompt, model, timeout):
            prompts.append(prompt)
            return SimpleNamespace(
                text=next(responses),
                usage={"aiCreditsStatus": "complete", "totalNanoAiu": 10},
            )

        def test_factory(bundle, config, script, **kwargs):
            def test(candidate):
                count = int((candidate / "src/route.js").read_text() == "new route")
                count += int((candidate / "src/service.js").read_text() == "new service")
                return count, 2 - count, "failure"
            return test

        with (
            patch("hybrid.make_sandboxed_tester", side_effect=test_factory),
            patch(
                "hybrid.ollama_generate",
                return_value=(
                    fenced({"src/route.js": "new route", "src/service.js": "new service"}),
                    {"completion_tokens": 1},
                ),
            ),
        ):
            report_path = asyncio.run(
                copilot_compare.run_comparison(
                    bundle, hybrid.PipelineConfig(), paid, mode="both", model="test",
                    paid_timeout=10, allow_paid_repair=True,
                )
            )
        report = json.loads(report_path.read_text())
        self.assertEqual(report["paid_only"]["status"], "solved")
        self.assertEqual(len(report["paid_only"]["paid_calls"]), 2)
        self.assertIn('Editable paths: ["src/route.js", "src/service.js"]', prompts[1])
        self.assertEqual(report["paid_only"]["estimated_usd"], 20 / 100_000_000_000)
        repaired = report_path.parent / "paid" / "candidates" / "paid-repair"
        self.assertEqual((repaired / "src/route.js").read_text(), "new route")
        self.assertEqual((repaired / "src/service.js").read_text(), "new service")

    def test_hybrid_escalation_keeps_prior_local_edits_and_accounts_for_cost(self):
        bundle = project_runner.ProjectBundle(self.root)
        responses = iter([
            fenced({"src/route.js": "new route", "src/service.js": "new service"}),
            "Plan",
            fenced({"src/service.js": "new service"}),
        ])

        async def paid(prompt, model, timeout):
            return SimpleNamespace(
                text=next(responses),
                usage={"aiCreditsStatus": "complete", "totalNanoAiu": 10},
            )

        def test_factory(bundle, config, script, **kwargs):
            def test(candidate):
                count = int((candidate / "src/route.js").read_text() == "new route")
                count += int((candidate / "src/service.js").read_text() == "new service")
                return count, 2 - count, "failure"
            return test

        with (
            patch("hybrid.make_sandboxed_tester", side_effect=test_factory),
            patch(
                "hybrid.ollama_generate",
                return_value=(fenced({"src/route.js": "new route"}), {"completion_tokens": 1}),
            ),
        ):
            report_path = asyncio.run(
                copilot_compare.run_comparison(
                    bundle, hybrid.PipelineConfig(), paid, mode="both", model="test",
                    paid_timeout=10, allow_paid_repair=True,
                )
            )
        report = json.loads(report_path.read_text())
        self.assertEqual(report["hybrid"]["status"], "solved")
        self.assertEqual(len(report["hybrid"]["paid_calls"]), 2)
        self.assertEqual(report["hybrid"]["estimated_usd"], 20 / 100_000_000_000)
        final = report_path.parent / "hybrid" / "final-project"
        self.assertEqual((final / "src/route.js").read_text(), "new route")
        self.assertEqual((final / "src/service.js").read_text(), "new service")

    @unittest.skipUnless(
        platform.system() == "Darwin"
        and Path(hybrid.SANDBOX_EXEC).is_file()
        and Path("/opt/homebrew/bin/node").is_file(),
        "requires macOS sandbox and Node",
    )
    def test_two_file_comparison_with_real_sandbox(self):
        (self.root / "project" / "src" / "route.js").write_text(
            'const { greet } = require("./service"); module.exports = { handle: greet };'
        )
        (self.root / "project" / "src" / "service.js").write_text(
            'module.exports = { greet: name => "hi " + name };'
        )
        (self.root / "test.js").write_text(
            'const {test}=require("node:test"); const assert=require("node:assert/strict");\n'
            'const {handle}=require(require("node:path").join(process.argv[2],"src/route.js"));\n'
            'test("route",()=>assert.equal(handle("Ada"),"hello Ada!"));\n'
            'test("other input",()=>assert.equal(handle("Bob"),"hello Bob!"));\n'
        )
        bundle = project_runner.ProjectBundle(self.root)
        updates = {
            "src/route.js": (
                'const { greet } = require("./service"); '
                'module.exports = { handle: name => greet(name) + "!" };'
            ),
            "src/service.js": 'module.exports = { greet: name => "hello " + name };',
        }

        async def paid(prompt, model, timeout):
            text = fenced(updates) if prompt.startswith("Implement the following task") else "Plan"
            return SimpleNamespace(
                text=text, usage={"aiCreditsStatus": "complete", "totalNanoAiu": 10}
            )

        with patch(
            "hybrid.ollama_generate",
            return_value=(fenced(updates), {"completion_tokens": 1}),
        ):
            report_path = asyncio.run(
                copilot_compare.run_comparison(
                    bundle, hybrid.PipelineConfig(), paid, mode="both", model="test", paid_timeout=10
                )
            )
        report = json.loads(report_path.read_text())
        self.assertEqual((report["paid_only"]["passed"], report["paid_only"]["failed"]), (2, 0))
        self.assertEqual((report["hybrid"]["passed"], report["hybrid"]["failed"]), (2, 0))
        self.assertIn("hi ", (bundle.project_dir / "src/service.js").read_text())


if __name__ == "__main__":
    unittest.main()
