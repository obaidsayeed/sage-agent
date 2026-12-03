import io
import json
import subprocess
import unittest
from unittest.mock import patch

import student
from hybrid import HybridError


class StudentTests(unittest.TestCase):
    def test_preflight_refuses_existing_models(self):
        with patch("student._loaded_models", return_value=[{"identifier": "other"}]):
            with patch("pathlib.Path.is_file", return_value=True), patch("os.access", return_value=True):
                with self.assertRaisesRegex(HybridError, "already has loaded models"):
                    student.preflight()

    def test_refine_uses_and_releases_only_its_instance(self):
        identifiers = []
        commands = []

        def run(args, **kwargs):
            commands.append(args)
            if args[1] == "load":
                identifiers.append(args[args.index("--identifier") + 1])
                return subprocess.CompletedProcess(args, 0, stdout="", stderr="")
            if args[1] == "ps":
                models = [] if not identifiers else [
                    {"identifier": identifiers[0], "status": "idle", "queued": 0}
                ]
                return subprocess.CompletedProcess(args, 0, stdout=json.dumps(models), stderr="")
            return subprocess.CompletedProcess(args, 0, stdout="", stderr="")

        def urlopen(request, timeout):
            payload = json.loads(request.data)
            self.assertEqual(payload["model"], identifiers[0])
            self.assertEqual(payload["reasoning"], "off")
            return io.BytesIO(json.dumps({
                "model_instance_id": identifiers[0],
                "output": [{"type": "message", "content": "Student plan"}],
                "stats": {"total_output_tokens": 2},
            }).encode())

        with patch("student.subprocess.run", side_effect=run), patch(
            "student.urllib.request.urlopen", side_effect=urlopen
        ):
            result = student.refine_plan("task", "teacher", 10)

        self.assertEqual(result.plan, "Student plan")
        self.assertEqual(result.stats["total_output_tokens"], 2)
        unloads = [command for command in commands if command[1] == "unload"]
        self.assertEqual(unloads, [[str(student.CLI), "unload", identifiers[0]]])

    def test_busy_student_is_not_unloaded(self):
        identifiers = []
        commands = []

        def run(args, **kwargs):
            commands.append(args)
            if args[1] == "load":
                identifiers.append(args[args.index("--identifier") + 1])
                return subprocess.CompletedProcess(args, 0, stdout="", stderr="")
            models = [] if not identifiers else [
                {"identifier": identifiers[0], "status": "generating", "queued": 0}
            ]
            return subprocess.CompletedProcess(args, 0, stdout=json.dumps(models), stderr="")

        def urlopen(request, timeout):
            return io.BytesIO(json.dumps({
                "model_instance_id": identifiers[0],
                "output": [{"type": "message", "content": "plan"}],
                "stats": {"total_output_tokens": 2},
            }).encode())

        with patch("student.subprocess.run", side_effect=run), patch(
            "student.urllib.request.urlopen", side_effect=urlopen
        ):
            with self.assertRaisesRegex(HybridError, "busy"):
                student.refine_plan("task", "teacher", 10)
        self.assertFalse(any(command[1] == "unload" for command in commands))

    def test_truncated_student_plan_is_not_used(self):
        identifiers = []
        commands = []

        def run(args, **kwargs):
            commands.append(args)
            if args[1] == "load":
                identifiers.append(args[args.index("--identifier") + 1])
                return subprocess.CompletedProcess(args, 0, stdout="", stderr="")
            if args[1] == "ps":
                models = [] if not identifiers else [
                    {"identifier": identifiers[0], "status": "idle", "queued": 0}
                ]
                return subprocess.CompletedProcess(args, 0, stdout=json.dumps(models), stderr="")
            return subprocess.CompletedProcess(args, 0, stdout="", stderr="")

        def urlopen(request, timeout):
            return io.BytesIO(json.dumps({
                "model_instance_id": identifiers[0],
                "output": [{"type": "message", "content": "unfinished"}],
                "stats": {"total_output_tokens": student.MAX_OUTPUT_TOKENS - 1},
            }).encode())

        with patch("student.subprocess.run", side_effect=run), patch(
            "student.urllib.request.urlopen", side_effect=urlopen
        ):
            with self.assertRaisesRegex(HybridError, "may be truncated"):
                student.refine_plan("task", "teacher", 10)
        self.assertTrue(any(command[1] == "unload" for command in commands))


if __name__ == "__main__":
    unittest.main()
