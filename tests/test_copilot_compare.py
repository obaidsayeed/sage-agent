import asyncio
import io
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import copilot_compare
import hybrid


SOURCE = "module.exports = { solve: () => 42 };\n"


class CompareTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root / "task.txt").write_text("Implement solve.")
        (self.root / "test.js").write_text("// test fixture")
        self.bundle = hybrid.Bundle(self.root)
        self.config = hybrid.PipelineConfig()

    def run_case(
        self, *, status="solved", baseline_cost=10, plan_cost=4, mode="both",
        mutate_original=False, student_enabled=False,
    ):
        calls = []

        async def paid(prompt, model, timeout):
            calls.append(prompt)
            is_baseline = prompt.startswith("Implement the following task")
            if is_baseline and mutate_original:
                (self.root / "task.txt").write_text("Changed task")
                (self.root / "test.js").write_text("Changed tests")
            return SimpleNamespace(
                text=f"```javascript\n{SOURCE}```" if is_baseline else "A plan",
                usage={
                    "aiCreditsStatus": "complete",
                    "totalNanoAiu": baseline_cost if is_baseline else plan_cost,
                },
            )

        class FakePipeline:
            def __init__(self, bundle):
                self.bundle = bundle
                self.events = [{"completion_tokens": 10}]
                path = bundle.candidate_path("build.js")
                path.write_text(SOURCE)
                self.best = hybrid.Candidate(path, 5, 0 if status == "solved" else 1)

            def run(self):
                return status

            def write_results(self, result):
                return self.bundle.root / "results.json"

            def escalation_prompt(self):
                return "Please repair."

        def fake_build(bundle, config, *, enable_backup, keep_alive):
            self.assertFalse(enable_backup)
            self.assertEqual(keep_alive, "30s")
            self.assertEqual(config.rounds, 1)
            self.assertEqual(config.samples, 0)
            return FakePipeline(bundle)

        with (
            patch("hybrid.build_pipeline", side_effect=fake_build),
            patch("hybrid.make_sandboxed_tester", return_value=lambda path: (5, 0, "")),
            patch("copilot_compare.preflight"),
            patch("student.preflight"),
            patch(
                "student.refine_plan",
                return_value=SimpleNamespace(plan="Student plan", stats={}, elapsed_seconds=1),
            ),
        ):
            path = asyncio.run(
                copilot_compare.run_comparison(
                    self.bundle, self.config, paid, mode=mode, model="test-model", paid_timeout=10,
                    student_enabled=student_enabled,
                )
            )
        return json.loads(path.read_text()), path, calls

    def test_compares_successful_runs_and_preserves_input(self):
        report, path, calls = self.run_case()
        self.assertEqual(len(calls), 2)
        self.assertEqual(report["paid_only"]["status"], "solved")
        self.assertEqual(report["hybrid"]["status"], "solved")
        self.assertEqual(report["configuration"]["max_paid_only_repairs"], 0)
        self.assertEqual(report["configuration"]["max_local_repairs"], 1)
        self.assertAlmostEqual(report["paid_usage_savings_percent"], 60)
        self.assertTrue((path.parent / "paid" / "candidates" / "paid.js").is_file())
        self.assertTrue((path.parent / "hybrid" / "final.js").is_file())
        self.assertFalse((self.root / "plan.txt").exists())

    def test_failed_or_unmeasured_hybrid_never_claims_savings(self):
        report, _, _ = self.run_case(status="escalate")
        self.assertIsNone(report["paid_usage_savings_percent"])
        report, _, _ = self.run_case(plan_cost=None)
        self.assertIsNone(report["paid_usage_savings_percent"])

    def test_hybrid_mode_does_not_make_baseline_call(self):
        report, _, calls = self.run_case(mode="hybrid")
        self.assertEqual(len(calls), 1)
        self.assertIsNone(report["paid_only"])
        self.assertIsNone(report["paid_usage_savings_percent"])

    def test_student_plan_is_combined_with_paid_guidance(self):
        report, path, _ = self.run_case(student_enabled=True)
        plan = (path.parent / "hybrid" / "plan.txt").read_text()
        self.assertIn("A plan", plan)
        self.assertIn("Student plan", plan)
        self.assertEqual(report["hybrid"]["student"]["model"], "qwen/qwen3.6-35b-a3b")

    def test_both_arms_use_same_snapshot_even_if_input_changes(self):
        _, path, calls = self.run_case(mutate_original=True)
        self.assertTrue(all("Implement solve." in prompt for prompt in calls))
        self.assertEqual(
            (path.parent / "paid" / "test.js").read_text(),
            (path.parent / "hybrid" / "test.js").read_text(),
        )

    def test_incomplete_paid_call_is_recorded(self):
        async def paid(prompt, model, timeout):
            raise RuntimeError("request failed")

        with self.assertRaisesRegex(RuntimeError, "request failed"):
            asyncio.run(
                copilot_compare.run_comparison(
                    self.bundle, self.config, paid, mode="hybrid", model="test", paid_timeout=10
                )
            )
        reports = list((self.root / "sage-runs").glob("*/comparison.json"))
        self.assertEqual(len(reports), 1)
        report = json.loads(reports[0].read_text())
        self.assertEqual(report["status"], "incomplete")
        self.assertEqual(report["hybrid"]["status"], "request_started")
        self.assertIsNone(report["hybrid"]["usage"])

    def test_paid_usage_survives_local_failure(self):
        async def paid(prompt, model, timeout):
            return SimpleNamespace(
                text="A plan",
                usage={"aiCreditsStatus": "complete", "totalNanoAiu": 12},
            )

        with patch("hybrid.build_pipeline", side_effect=RuntimeError("local failure")):
            with self.assertRaisesRegex(RuntimeError, "local failure"):
                asyncio.run(
                    copilot_compare.run_comparison(
                        self.bundle, self.config, paid, mode="hybrid", model="test", paid_timeout=10
                    )
                )
        report_path = next((self.root / "sage-runs").glob("*/comparison.json"))
        report = json.loads(report_path.read_text())
        self.assertEqual(report["status"], "incomplete")
        self.assertEqual(report["hybrid"]["status"], "local_started")
        self.assertEqual(report["hybrid"]["usage"]["totalNanoAiu"], 12)

    def test_opt_in_repairs_are_included_in_both_costs(self):
        calls = []

        async def paid(prompt, model, timeout):
            calls.append(prompt)
            is_plan = prompt.startswith("Plan for a local JavaScript")
            return SimpleNamespace(
                text="A plan" if is_plan else f"```javascript\n{SOURCE}```",
                usage={"aiCreditsStatus": "complete", "totalNanoAiu": 10},
            )

        class FakePipeline:
            def __init__(self, bundle):
                self.bundle = bundle
                self.events = [{"completion_tokens": 10}]
                path = bundle.candidate_path("build.js")
                path.write_text(SOURCE)
                self.best = hybrid.Candidate(path, 4, 1)

            def run(self):
                return "escalate"

            def write_results(self, status):
                self.written_status = status

            def escalation_prompt(self):
                return "Repair the hybrid result."

        results = iter([(4, 1, "test failure"), (5, 0, ""), (5, 0, "")])
        with (
            patch("hybrid.build_pipeline", side_effect=lambda bundle, *args, **kwargs: FakePipeline(bundle)),
            patch("hybrid.make_sandboxed_tester", return_value=lambda path: next(results)),
        ):
            path = asyncio.run(
                copilot_compare.run_comparison(
                    self.bundle, self.config, paid, mode="both", model="test",
                    paid_timeout=10, allow_paid_repair=True,
                )
            )
        report = json.loads(path.read_text())
        self.assertEqual(len(calls), 4)
        self.assertEqual(report["paid_only"]["status"], "solved")
        self.assertEqual(report["hybrid"]["status"], "solved")
        self.assertEqual(len(report["paid_only"]["paid_calls"]), 2)
        self.assertEqual(len(report["hybrid"]["paid_calls"]), 2)
        self.assertEqual(report["paid_usage_savings_percent"], 0)

    def test_cli_requires_explicit_paid_opt_in(self):
        with patch("sys.argv", ["copilot_compare.py", str(self.root)]):
            with self.assertRaises(SystemExit) as exc:
                copilot_compare.main()
        self.assertEqual(exc.exception.code, 2)

    def test_cli_surfaces_failed_work_and_unknown_costs(self):
        report_path = self.root / "report.json"

        async def fake_run(*args, **kwargs):
            return report_path

        cases = [
            ({"status": "escalate", "estimated_usd": 0.1},
             {"status": "solved", "estimated_usd": 0.1}, 2),
            ({"status": "solved", "estimated_usd": None},
             {"status": "solved", "estimated_usd": 0.1}, 1),
            ({"status": "solved", "estimated_usd": 0.1},
             {"status": "failed", "estimated_usd": 0.1}, 1),
            ({"status": "solved", "estimated_usd": 0.1},
             {"status": "solved", "estimated_usd": 0.2}, 0),
        ]
        for local, paid, expected in cases:
            with self.subTest(local=local, paid=paid):
                report_path.write_text(json.dumps({"hybrid": local, "paid_only": paid}))
                with (
                    patch("sys.argv", ["copilot_compare.py", str(self.root), "--mode", "both", "--allow-paid"]),
                    patch.dict("sys.modules", {"copilot_bridge": SimpleNamespace(ask_copilot=object())}),
                    patch("copilot_compare.preflight"),
                    patch("copilot_compare.run_comparison", side_effect=fake_run),
                ):
                    self.assertEqual(copilot_compare.main(), expected)

    def test_preflight_supports_ollama_latest_alias(self):
        responses = [
            io.BytesIO(b'{"models":[{"name":"jarvis:latest"}]}'),
            io.BytesIO(b'{"models":[]}'),
        ]
        config = hybrid.PipelineConfig(worker="jarvis")
        with (
            patch("pathlib.Path.is_file", return_value=True),
            patch("os.access", return_value=True),
            patch("urllib.request.urlopen", side_effect=responses),
        ):
            copilot_compare.preflight(self.bundle, config)

    def test_preflight_rejects_malformed_model_list(self):
        responses = [io.BytesIO(b'{"models":null}'), io.BytesIO(b'{"models":[]}')]
        with (
            patch("pathlib.Path.is_file", return_value=True),
            patch("os.access", return_value=True),
            patch("urllib.request.urlopen", side_effect=responses),
        ):
            with self.assertRaisesRegex(hybrid.HybridError, "invalid model list"):
                copilot_compare.preflight(self.bundle, self.config)

    def test_preflight_refuses_to_disturb_loaded_model(self):
        responses = [
            io.BytesIO(b'{"models":[{"name":"qwen3-coder:30b"}]}'),
            io.BytesIO(b'{"models":[{"name":"another-model"}]}'),
        ]
        with (
            patch("pathlib.Path.is_file", return_value=True),
            patch("os.access", return_value=True),
            patch("urllib.request.urlopen", side_effect=responses),
        ):
            with self.assertRaisesRegex(hybrid.HybridError, "already has loaded models"):
                copilot_compare.preflight(self.bundle, self.config)


class UsageTests(unittest.TestCase):
    def test_unknown_usage_is_not_zero_cost(self):
        for value in (
            None,
            {},
            {"aiCreditsStatus": "complete", "totalNanoAiu": None},
            {"aiCreditsStatus": "complete", "totalNanoAiu": -1},
            {"aiCreditsStatus": "partial", "totalNanoAiu": 100},
            {"aiCreditsStatus": "unavailable", "totalNanoAiu": 0},
            {"totalNanoAiu": 100},
        ):
            self.assertIsNone(copilot_compare.usage_estimate(value or {}))
        self.assertAlmostEqual(
            copilot_compare.usage_estimate(
                {"aiCreditsStatus": "complete", "totalNanoAiu": 1e9}
            ),
            0.01,
        )

    def test_partial_or_missing_repair_cost_is_unknown(self):
        complete = {"aiCreditsStatus": "complete", "totalNanoAiu": 10}
        self.assertIsNone(copilot_compare.total_paid_usage([]))
        self.assertIsNone(copilot_compare.total_paid_usage([{"usage": complete}, {"usage": None}]))


if __name__ == "__main__":
    unittest.main()
