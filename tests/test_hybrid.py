import io
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import hybrid


GOOD_CODE = "module.exports = { solve: () => 42 };\n"


def make_bundle(root: Path, with_plan: bool = True) -> hybrid.Bundle:
    (root / "task.txt").write_text("Implement solve() returning 42.")
    (root / "test.js").write_text("// invoked with candidate path\n")
    if with_plan:
        (root / "plan.txt").write_text("1. Return 42.")
    return hybrid.Bundle(root)


class FakeGenerator:
    """Returns scripted fenced responses in order, then repeats the last."""

    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def __call__(self, model, prompt, temperature, seed):
        self.calls.append({"model": model, "prompt": prompt})
        response = self.responses[0]
        if len(self.responses) > 1:
            self.responses.pop(0)
        return response, {"model": model, "completion_tokens": 10}


class FakeTester:
    """Returns scripted (pass, fail) results in order, then repeats the last."""

    def __init__(self, results):
        self.results = list(results)

    def __call__(self, candidate):
        result = self.results[0]
        if len(self.results) > 1:
            self.results.pop(0)
        passed, failed = result
        return passed, failed, f"output pass={passed} fail={failed}"


def fenced(code: str) -> str:
    return f"```javascript\n{code}```"


class ExtractCodeBlockTests(unittest.TestCase):
    def test_extracts_single_block_and_strips_thinking(self):
        text = "<think>CSV is tricky</think>Sure:\n" + fenced(GOOD_CODE)

        self.assertEqual(hybrid.extract_code_block(text), GOOD_CODE)

    def test_rejects_zero_or_multiple_blocks(self):
        with self.assertRaises(hybrid.HybridError):
            hybrid.extract_code_block("no code here")
        with self.assertRaises(hybrid.HybridError):
            hybrid.extract_code_block(fenced("a\n") + "\n" + fenced("b\n"))


class ParseTestSummaryTests(unittest.TestCase):
    def test_parses_spec_and_tap_reporters(self):
        self.assertEqual(
            hybrid.parse_test_summary("ℹ tests 7\nℹ pass 6\nℹ fail 1"), (6, 1)
        )
        self.assertEqual(hybrid.parse_test_summary("# pass 7\n# fail 0"), (7, 0))

    def test_missing_summary_reports_unknown(self):
        self.assertEqual(hybrid.parse_test_summary("node crashed"), (-1, -1))


class PipelineTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)
        self.bundle = make_bundle(self.root)
        self.config = hybrid.PipelineConfig(rounds=2, samples=2)
        stop = patch("hybrid.stop_ollama_model")
        stop.start()
        self.addCleanup(stop.stop)

    def tearDown(self):
        self.temp_dir.cleanup()

    def make_pipeline(self, generator, tester):
        return hybrid.Pipeline(self.bundle, self.config, generator, tester)

    def test_solves_locally_without_escalation(self):
        pipeline = self.make_pipeline(
            FakeGenerator([fenced(GOOD_CODE)]), FakeTester([(7, 0)])
        )

        self.assertEqual(pipeline.run(), "solved")
        self.assertTrue(pipeline.best.solved)

    def test_repair_feedback_includes_current_code(self):
        generator = FakeGenerator([fenced("v1\n"), fenced(GOOD_CODE)])
        tester = FakeTester([(5, 2), (5, 2), (7, 0)])
        pipeline = self.make_pipeline(generator, tester)

        self.assertEqual(pipeline.run(), "solved")
        repair_prompt = generator.calls[1]["prompt"]
        self.assertIn("v1", repair_prompt)
        self.assertIn("pass=5 fail=2", repair_prompt)

    def test_keeps_best_candidate_across_regression(self):
        generator = FakeGenerator([fenced(f"v{i}\n") for i in range(10)])
        # build 5/7, repair regresses twice -> stall; samples don't beat it.
        tester = FakeTester([(5, 2), (5, 2), (4, 3), (5, 2), (3, 4), (3, 4)])
        pipeline = self.make_pipeline(generator, tester)
        pipeline.run()

        self.assertEqual(pipeline.best.passed, 5)

    def test_escalation_writes_lean_prompt_and_results(self):
        generator = FakeGenerator([fenced("wrong\n")])
        tester = FakeTester([(5, 2)])
        pipeline = self.make_pipeline(generator, tester)

        self.assertEqual(pipeline.run(), "escalate")
        prompt = pipeline.escalation_prompt()
        self.assertIn("wrong", prompt)
        self.assertIn("passes 5 of 7 tests", prompt)
        self.assertLess(len(prompt), 8000)

        results_path = pipeline.write_results("escalated")
        results = json.loads(results_path.read_text())
        self.assertEqual(results["status"], "escalated")
        self.assertEqual(results["best_pass"], 5)
        self.assertGreater(results["local_calls"], 0)

    def test_missing_plan_raises_clear_error(self):
        with tempfile.TemporaryDirectory() as other:
            bundle = make_bundle(Path(other), with_plan=False)
            pipeline = hybrid.Pipeline(
                bundle,
                self.config,
                FakeGenerator([fenced(GOOD_CODE)]),
                FakeTester([(7, 0)]),
            )

            with self.assertRaises(hybrid.HybridError):
                pipeline.run()

    def test_failed_extractions_still_count_as_local_calls(self):
        pipeline = self.make_pipeline(
            FakeGenerator(["not a fenced block"]), FakeTester([(7, 0)])
        )
        self.assertEqual(pipeline.run(), "escalate")
        results = json.loads(pipeline.write_results("failed").read_text())
        self.assertEqual(results["local_calls"], 3)

    def test_no_samples_does_not_repeat_the_repair_budget(self):
        generator = FakeGenerator([fenced("v1\n"), fenced("v2\n"), fenced(GOOD_CODE)])
        tester = FakeTester([(4, 1), (4, 1), (4, 1), (5, 0)])
        config = hybrid.PipelineConfig(rounds=1, samples=0)
        pipeline = hybrid.Pipeline(
            self.bundle, config, generator, tester, enable_backup=False
        )
        self.assertEqual(pipeline.run(), "escalate")
        self.assertEqual(len(generator.calls), 2)


class SandboxedTesterTests(unittest.TestCase):
    def test_nonzero_runner_cannot_report_success(self):
        with tempfile.TemporaryDirectory() as directory:
            bundle = make_bundle(Path(directory))
            tester = hybrid.make_sandboxed_tester(
                bundle, hybrid.PipelineConfig(), bundle.root / "test.js"
            )
            result = subprocess.CompletedProcess([], 1, stdout="ℹ pass 1\nℹ fail 0", stderr="crash")
            with patch("hybrid.subprocess.run", return_value=result):
                with self.assertRaisesRegex(hybrid.HybridError, "test runner failed"):
                    tester(bundle.root / "candidate.js")

    def test_explicit_worker_keep_alive_is_sent_to_ollama(self):
        response = io.BytesIO(b'{"response":"ok","eval_count":1}')
        with patch("hybrid.urllib.request.urlopen", return_value=response) as urlopen:
            hybrid.ollama_generate("worker", "task", 0, keep_alive="30s", response_format="json")
        request = urlopen.call_args.args[0]
        self.assertEqual(json.loads(request.data)["keep_alive"], "30s")
        self.assertEqual(json.loads(request.data)["format"], "json")


class PlanPromptTests(unittest.TestCase):
    def test_plan_prompt_demands_explicit_override_rules(self):
        prompt = hybrid.PLAN_PROMPT_TEMPLATE.format(task="do the thing")

        self.assertIn("Spec rules that override common conventions", prompt)
        self.assertIn("do the thing", prompt)
        self.assertIn("Do not write any\nsource code", prompt)


if __name__ == "__main__":
    unittest.main()
