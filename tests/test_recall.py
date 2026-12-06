import json
import io
import os
import plistlib
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

import recall


class RecallTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)
        self.store = recall.MemoryStore(self.root / "recall.db")
        # Keep the real ~/.claude/projects transcripts out of test databases.
        claude_roots = patch("recall.claude_project_roots", return_value=[])
        claude_roots.start()
        self.addCleanup(claude_roots.stop)

    def tearDown(self):
        self.store.close()
        self.temp_dir.cleanup()

    def test_pinned_memory_is_found_by_keyword_and_vector_search(self):
        self.store.add("Cross-session idea", "We planned a shared recall memory system for chat.")

        results = self.store.search("shared recall memory")

        self.assertEqual(results[0]["title"], "Cross-session idea")
        self.assertTrue(results[0]["keyword_match"])
        self.assertGreater(results[0]["vector_similarity"], 0)

    def test_pinned_secrets_are_redacted(self):
        self.store.add("Credential note", "api_key=supersecretvalue")

        result = self.store.search("Credential note")[0]

        self.assertNotIn("supersecretvalue", result["text"])
        self.assertIn("[REDACTED]", result["text"])

    def test_memory_can_be_forgotten(self):
        memory_id = self.store.add("Temporary note", "This note should be deleted.")

        self.assertTrue(self.store.forget(memory_id))
        self.assertFalse(self.store.forget(memory_id))
        self.assertEqual(self.store.status()["memories"], 0)

    def test_transcript_parser_extracts_turns_and_redacts_credentials(self):
        path = self.root / "session.json"
        payload = {
            "sessionId": "session-1",
            "requests": [
                {
                    "id": "turn-1",
                    "timestamp": 1_760_000_000_000,
                    "message": {"text": "How do we resume the design?"},
                    "response": [{"value": {"text": "Use the saved FigCraft project."}}],
                },
                {
                    "message": {"text": "Here is my api_key=supersecretvalue"},
                    "response": "Keep credentials private.",
                },
            ],
        }

        records = recall.parse_transcript(payload, path, "sample-workspace")

        self.assertEqual(len(records), 2)
        self.assertEqual(records[0].source_key, "session-1:turn-1")
        self.assertIn("saved FigCraft project", records[0].body)
        self.assertEqual(records[0].workspace, "sample-workspace")
        self.assertNotIn("supersecretvalue", records[1].body)
        self.assertTrue(records[0].occurred_at.startswith("2025-"))

    def test_episodic_json_is_loaded_and_replaced_after_change(self):
        episodic_dir = self.root / "memory" / "episodic"
        episodic_dir.mkdir(parents=True)
        episode = episodic_dir / "work.json"
        episode.write_text(
            json.dumps([{"title": "Project choice", "content": "Use local SQLite for memory."}]),
            encoding="utf-8",
        )

        first = recall.ingest_sources(
            self.store, transcript_dirs=[], episodic_dirs=[episodic_dir], session_state_dirs=[]
        )
        unchanged = recall.ingest_sources(
            self.store, transcript_dirs=[], episodic_dirs=[episodic_dir], session_state_dirs=[]
        )
        self.assertEqual(first["records_added"], 1)
        self.assertEqual(unchanged["files_changed"], 0)
        self.assertEqual(self.store.search("local SQLite")[0]["title"], "Project choice")

        episode.write_text(
            json.dumps([{"title": "Updated choice", "content": "Use local FTS5 and vectors."}]),
            encoding="utf-8",
        )
        updated = recall.ingest_sources(
            self.store, transcript_dirs=[], episodic_dirs=[episodic_dir], session_state_dirs=[]
        )
        self.assertEqual(updated["records_added"], 1)
        self.assertEqual(self.store.status()["memories"], 1)
        self.assertEqual(self.store.search("local FTS5")[0]["title"], "Updated choice")

    def test_parser_version_change_forces_reingest_of_unchanged_source(self):
        source = self.root / "chat.json"
        source.write_text(
            json.dumps({"messages": [{"role": "user", "content": "Original parser test."}]}),
            encoding="utf-8",
        )
        stat = source.stat()
        self.store.replace_file_records(
            "copilot",
            source,
            stat,
            [recall.MemoryRecord("copilot", str(source), "1", "Original", "Original body")],
        )
        self.store.connection.execute(
            "UPDATE file_state SET parser_version=? WHERE source_type='copilot'",
            (recall.PARSER_VERSION - 1,),
        )

        self.assertFalse(self.store.file_is_unchanged("copilot", source, stat))

        self.store.replace_file_records(
            "copilot",
            source,
            stat,
            [recall.MemoryRecord("copilot", str(source), "1", "Updated", "Updated body")],
        )
        self.assertTrue(self.store.file_is_unchanged("copilot", source, stat))

    def test_copilot_workspace_storage_is_scanned(self):
        storage = self.root / "workspaceStorage"
        session_dir = storage / "folder-hash" / "chatSessions"
        session_dir.mkdir(parents=True)
        (storage / "folder-hash" / "workspace.json").write_text(
            json.dumps({"folder": "file:///Users/example/project-alpha"}),
            encoding="utf-8",
        )
        (session_dir / "chat.json").write_text(
            json.dumps(
                {
                    "requests": [
                        {
                            "message": {"text": "Find the shared notes"},
                            "response": "Pinned notes live in SQLite.",
                        }
                    ]
                }
            ),
            encoding="utf-8",
        )

        summary = recall.ingest_sources(
            self.store, transcript_dirs=[storage], episodic_dirs=[], session_state_dirs=[]
        )
        result = self.store.search("shared notes")[0]

        self.assertEqual(summary["records_added"], 1)
        self.assertEqual(result["workspace"], "project-alpha")
        self.assertEqual(result["source"], "copilot")

    def test_jsonl_copilot_snapshot_is_indexed_as_a_complete_turn(self):
        transcript_dir = self.root / "emptyWindowChatSessions"
        transcript_dir.mkdir()
        transcript = transcript_dir / "session-id.jsonl"
        transcript.write_text(
            json.dumps(
                {
                    "kind": 1,
                    "v": {
                        "sessionId": "snapshot-session",
                        "requests": [
                            {
                                "requestId": "request-1",
                                "timestamp": 1_760_000_000_000,
                                "message": {
                                    "text": "How can I make the recall index automatic?",
                                    "parts": [
                                        {
                                            "kind": 1,
                                            "text": "How can I make the recall index automatic?",
                                        }
                                    ],
                                },
                                "response": [
                                    {"value": "Run ingestion on login and every 15 minutes."}
                                ],
                            }
                        ],
                    },
                }
            )
            + "\n",
            encoding="utf-8",
        )

        summary = recall.ingest_sources(
            self.store,
            transcript_dirs=[transcript_dir],
            episodic_dirs=[],
            session_state_dirs=[],
        )
        results = self.store.search("recall index automatic")

        self.assertEqual(summary["records_added"], 1)
        self.assertIn("How can I make the recall index automatic?", results[0]["text"])
        self.assertIn("every 15 minutes", results[0]["text"])
        self.assertEqual(results[0]["source"], "copilot")

    def test_agent_session_events_are_grouped_into_complete_turns(self):
        session_dir = self.root / "session-id"
        session_dir.mkdir()
        (session_dir / "workspace.yaml").write_text(
            f"cwd: {self.root / 'project-gamma'}\n",
            encoding="utf-8",
        )
        (self.root / "project-gamma").mkdir()
        events = [
            {
                "id": "user-event",
                "type": "user.message",
                "timestamp": "2026-10-19T10:00:00Z",
                "data": {
                    "turnId": "0",
                    "interactionId": "interaction-1",
                    "content": "Did we build local conversation recall?",
                },
            },
            {
                "id": "assistant-progress",
                "type": "assistant.message",
                "timestamp": "2026-10-19T10:00:02Z",
                "data": {
                    "turnId": "1",
                    "interactionId": "interaction-1",
                    "content": "I checked the repository and found the recall implementation.",
                },
            },
            {
                "id": "tool-event",
                "type": "tool.execution_complete",
                "data": {
                    "turnId": "1",
                    "interactionId": "interaction-1",
                    "content": "Ignore this tool output.",
                },
            },
            {
                "id": "assistant-final",
                "type": "assistant.message",
                "timestamp": "2026-10-19T10:00:05Z",
                "data": {
                    "turnId": "2",
                    "interactionId": "interaction-1",
                    "content": "Yes, the local recall system is implemented.",
                },
            },
        ]
        event_path = session_dir / "events.jsonl"
        event_path.write_text(
            "".join(json.dumps(event) + "\n" for event in events),
            encoding="utf-8",
        )

        summary = recall.ingest_sources(
            self.store,
            transcript_dirs=[],
            episodic_dirs=[],
            session_state_dirs=[self.root],
        )
        results = self.store.search("local conversation recall")

        self.assertEqual(summary["records_added"], 1)
        self.assertEqual(len(results), 1)
        self.assertIn("User: Did we build local conversation recall?", results[0]["text"])
        self.assertIn("Yes, the local recall system is implemented.", results[0]["text"])
        self.assertNotIn("Ignore this tool output.", results[0]["text"])
        self.assertEqual(results[0]["workspace"], "project-gamma")
        self.assertEqual(results[0]["source"], "agent-session")

    def test_default_transcript_roots_include_global_chat_session_files(self):
        global_sessions = (
            self.root
            / "Library/Application Support/Code/User/globalStorage/emptyWindowChatSessions"
        )
        global_sessions.mkdir(parents=True)
        with patch("recall.platform.system", return_value="Darwin"):
            with patch.object(Path, "home", return_value=self.root):
                roots = recall.vscode_storage_roots()

        self.assertIn(global_sessions, roots)

    def test_vscode_profile_storage_roots_are_discovered(self):
        profile_storage = (
            self.root
            / "Library/Application Support/Code/User/profiles/profile-id/workspaceStorage"
        )
        profile_storage.mkdir(parents=True)
        with patch("recall.platform.system", return_value="Darwin"):
            with patch.object(Path, "home", return_value=self.root):
                roots = recall.vscode_storage_roots()

        self.assertIn(profile_storage, roots)

    def test_default_episode_discovery_uses_workspace_metadata(self):
        storage = self.root / "workspaceStorage"
        workspace = storage / "folder-hash"
        (workspace / "chatSessions").mkdir(parents=True)
        (workspace / "workspace.json").write_text(
            json.dumps({"folder": (self.root / "project-beta").as_uri()}),
            encoding="utf-8",
        )
        episode_dir = self.root / "project-beta" / "memory" / "episodic"
        episode_dir.mkdir(parents=True)
        (episode_dir / "decision.json").write_text(
            json.dumps({"title": "Shared choice", "content": "Use one memory database."}),
            encoding="utf-8",
        )

        summary = recall.ingest_sources(
            self.store,
            transcript_dirs=[storage],
            cwd=self.root,
            session_state_dirs=[],
        )

        self.assertEqual(summary["records_added"], 1)
        self.assertEqual(self.store.search("one memory database")[0]["title"], "Shared choice")

    def test_mcp_protocol_exposes_recall_tools(self):
        messages = [
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2025-06-18",
                    "capabilities": {},
                    "clientInfo": {"name": "test", "version": "1"},
                },
            },
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
            {
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {
                    "name": "recall_pin",
                    "arguments": {"title": "MCP note", "text": "MCP memory tools work."},
                },
            },
            {
                "jsonrpc": "2.0",
                "id": 4,
                "method": "tools/call",
                "params": {
                    "name": "recall_search",
                    "arguments": {"query": "MCP memory"},
                },
            },
        ]
        output = io.StringIO()
        with patch("sys.stdin", io.StringIO("".join(json.dumps(message) + "\n" for message in messages))):
            with patch("sys.stdout", output):
                recall.serve_mcp(self.store)

        responses = [json.loads(line) for line in output.getvalue().splitlines()]
        self.assertEqual(responses[0]["result"]["serverInfo"]["name"], "genesis-recall")
        tools = {tool["name"] for tool in responses[1]["result"]["tools"]}
        self.assertIn("recall_search", tools)
        self.assertIn("recall_pin", tools)
        search_result = json.loads(responses[3]["result"]["content"][0]["text"])
        self.assertEqual(search_result["results"][0]["title"], "MCP note")

    def test_mcp_cli_serves_protocol_over_stdio(self):
        requests = [
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {"protocolVersion": "2025-06-18", "capabilities": {}},
            },
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
        ]
        process = subprocess.run(
            [
                sys.executable,
                str(Path(recall.__file__).resolve()),
                "--db",
                str(self.root / "mcp.db"),
                "mcp",
            ],
            input="".join(json.dumps(request) + "\n" for request in requests),
            text=True,
            capture_output=True,
            check=True,
        )

        responses = [json.loads(line) for line in process.stdout.splitlines()]
        self.assertEqual(responses[0]["result"]["protocolVersion"], "2025-06-18")
        self.assertIn(
            "recall_search",
            {tool["name"] for tool in responses[1]["result"]["tools"]},
        )

    def test_empty_query_and_invalid_limit_fail_clearly(self):
        with self.assertRaisesRegex(recall.RecallError, "cannot be empty"):
            self.store.search("  ")
        with self.assertRaisesRegex(recall.RecallError, "between 1 and 50"):
            self.store.search("memory", limit=51)

    def test_fresh_json_cli_keeps_stdout_machine_readable(self):
        transcript_dir = self.root / "chatSessions"
        transcript_dir.mkdir()
        (transcript_dir / "session.json").write_text(
            json.dumps(
                {
                    "requests": [
                        {
                            "message": {"text": "Where is the pinned memory?"},
                            "response": "The note is in local SQLite.",
                        }
                    ]
                }
            ),
            encoding="utf-8",
        )
        output = io.StringIO()
        errors = io.StringIO()
        with patch("sys.stdout", output), patch("sys.stderr", errors):
            exit_code = recall.main(
                [
                    "--db",
                    str(self.root / "cli.db"),
                    "search",
                    "pinned memory",
                    "--fresh",
                    "--json",
                    "--transcript-dir",
                    str(transcript_dir),
                    "--session-state-dir",
                    str(self.root / "missing-sessions"),
                    "--episodic-dir",
                    str(self.root / "missing-episodes"),
                ]
            )

        self.assertEqual(exit_code, 0)
        self.assertEqual(json.loads(output.getvalue())[0]["source"], "copilot")
        self.assertIn("Fresh ingest:", errors.getvalue())

    def _write_claude_session(self, project_dir, session_id="s1", final="Next steps: run the tests."):
        project_dir.mkdir(parents=True, exist_ok=True)
        common = {"sessionId": session_id, "cwd": "/work/demo-app", "gitBranch": "main", "isSidechain": False}
        events = [
            {"type": "ai-title", "aiTitle": "Add login form", "sessionId": session_id},
            {**common, "type": "user", "uuid": "u1", "timestamp": "2026-12-01T10:00:00Z",
             "message": {"role": "user", "content": "Add a login form to demo-app."}},
            {**common, "type": "assistant", "uuid": "a1", "timestamp": "2026-12-01T10:00:05Z",
             "message": {"role": "assistant", "content": [
                 {"type": "thinking", "thinking": "SECRET THINKING"},
                 {"type": "text", "text": "I will inspect the app first."},
                 {"type": "tool_use", "name": "Edit", "input": {"file_path": "/work/demo-app/login.py"}},
                 {"type": "tool_use", "name": "Bash", "input": {"command": "pytest", "description": "Run login tests"}},
             ]}},
            {**common, "type": "user", "uuid": "r1", "timestamp": "2026-12-01T10:00:06Z",
             "message": {"role": "user", "content": [
                 {"type": "tool_result", "tool_use_id": "t1", "content": "TOOL OUTPUT"}]}},
            {**common, "type": "user", "uuid": "m1", "isMeta": True, "timestamp": "2026-12-01T10:00:07Z",
             "message": {"role": "user", "content": "<local-command-caveat>META</local-command-caveat>"}},
            {**common, "type": "user", "uuid": "c1", "timestamp": "2026-12-01T10:00:08Z",
             "message": {"role": "user", "content": "<command-name>/clear</command-name>"}},
            {**common, "type": "user", "uuid": "x1", "isSidechain": True, "timestamp": "2026-12-01T10:00:09Z",
             "message": {"role": "user", "content": "SIDECHAIN PROMPT"}},
            {**common, "type": "assistant", "uuid": "a2", "timestamp": "2026-12-01T10:01:00Z",
             "message": {"role": "assistant", "content": [
                 {"type": "tool_use", "name": "Write", "input": {"file_path": "/work/demo-app/test_login.py"}},
                 {"type": "text", "text": "Done. Token url?token=eyJhbGciOiJIUzI1.eyJzdWIiOiIxMjM0.abcdefghijk"},
             ]}},
            {**common, "cwd": "/home/me", "type": "user", "uuid": "u2", "timestamp": "2026-12-01T11:00:00Z",
             "message": {"role": "user", "content": [{"type": "text", "text": "Now add password reset."}]}},
            {**common, "type": "assistant", "uuid": "a3", "timestamp": "2026-12-01T11:05:00Z",
             "message": {"role": "assistant", "content": [{"type": "text", "text": final}]}},
            "not an object",
        ]
        path = project_dir / f"{session_id}.jsonl"
        path.write_text("\n".join(json.dumps(event) for event in events) + "\n{broken", encoding="utf-8")
        return path

    def test_claude_session_is_indexed_as_turns_and_one_checkpoint(self):
        path = self._write_claude_session(self.root / "projects" / "-work-demo-app")

        records = recall.parse_claude_session(path)

        turns = [record for record in records if record.source_type == "claude-code"]
        checkpoints = [record for record in records if record.source_type == "checkpoint"]
        self.assertEqual([turn.title for turn in turns], ["Add a login form to demo-app.", "Now add password reset."])
        self.assertEqual(len(checkpoints), 1)
        everything = "\n".join(record.body for record in records)
        for excluded in ("SECRET THINKING", "TOOL OUTPUT", "META", "/clear", "SIDECHAIN", "eyJhbGci"):
            self.assertNotIn(excluded, everything)
        self.assertIn("token=[REDACTED]", turns[0].body)
        self.assertTrue(turns[0].body.index("Assistant: Done.") < turns[0].body.index("Earlier assistant text"))
        self.assertEqual(turns[0].workspace, "demo-app")
        checkpoint = checkpoints[0]
        self.assertEqual(checkpoint.title, "Checkpoint: Add login form")
        self.assertEqual(checkpoint.source_key, "s1")
        self.assertEqual(checkpoint.occurred_at, "2026-12-01T11:05:00+00:00")
        self.assertIn("Git branch: main", checkpoint.body)
        self.assertIn("Last request:\nNow add password reset.", checkpoint.body)
        self.assertIn("Last assistant report:\nNext steps: run the tests.", checkpoint.body)
        self.assertIn("- /work/demo-app/login.py\n- /work/demo-app/test_login.py", checkpoint.body)
        self.assertIn("First request:\nAdd a login form to demo-app.", checkpoint.body)
        self.assertIn("Recent shell actions (Bash descriptions):\n- Run login tests", checkpoint.body)
        self.assertNotIn("pytest", checkpoint.body)
        self.assertIn("Workspace: /work/demo-app", checkpoint.body)
        self.assertEqual(checkpoint.workspace, "demo-app")

    def test_claude_checkpoint_always_reports_missing_file_list(self):
        path = self.root / "s2.jsonl"
        path.write_text(
            json.dumps({"type": "user", "uuid": "u", "cwd": "/w/x", "message": {"role": "user", "content": "hi"}}),
            encoding="utf-8",
        )
        checkpoint = recall.parse_claude_session(path)[-1]
        self.assertIn("edits made with shell commands are not listed):\n- none recorded", checkpoint.body)

    def test_claude_ingest_skips_temp_projects_and_subagents_and_replaces_checkpoint(self):
        projects = self.root / "projects"
        path = self._write_claude_session(projects / "-work-demo-app")
        self._write_claude_session(projects / "-private-tmp-scratch", session_id="tmp")
        self._write_claude_session(projects / "-work-demo-app" / "s1" / "subagents", session_id="agent-1")
        sources = dict(transcript_dirs=[], episodic_dirs=[], session_state_dirs=[], claude_project_dirs=[projects])

        first = recall.ingest_sources(self.store, **sources)
        self._write_claude_session(projects / "-work-demo-app", final="Stopped before the reset email step.")
        os_stat = path.stat()
        os.utime(path, ns=(os_stat.st_atime_ns, os_stat.st_mtime_ns + 1_000_000))
        second = recall.ingest_sources(self.store, **sources)

        self.assertEqual(first["files_seen"], 1)
        self.assertEqual(first["records_added"], 3)
        self.assertEqual(second["files_changed"], 1)
        self.assertEqual(self.store.status()["by_source"], {"checkpoint": 1, "claude-code": 2})
        checkpoint = self.store.checkpoints()[0]
        self.assertIn("Stopped before the reset email step.", checkpoint["text"])

    def test_checkpoints_are_newest_first_and_filter_by_workspace(self):
        projects = self.root / "projects"
        older = self._write_claude_session(projects / "-work-demo-app", session_id="older")
        newer = self._write_claude_session(projects / "-work-demo-app", session_id="newer")
        newer.write_text(newer.read_text(encoding="utf-8").replace("2026-12-01T11:05", "2026-12-02T09:00"), encoding="utf-8")
        other = projects / "-work-other"
        other.mkdir()
        (other / "x.jsonl").write_text(
            older.read_text(encoding="utf-8").replace("/work/demo-app", "/work/other").replace("2026-12-01T11:05", "2026-12-03T09:00"),
            encoding="utf-8",
        )
        recall.ingest_sources(
            self.store, transcript_dirs=[], episodic_dirs=[], session_state_dirs=[], claude_project_dirs=[projects]
        )

        self.assertEqual([item["session"] for item in self.store.checkpoints(limit=3)], ["x", "newer", "older"])
        self.assertEqual(
            [item["session"] for item in self.store.checkpoints("/somewhere/Demo-App", limit=5)], ["newer", "older"]
        )
        with self.assertRaises(recall.RecallError):
            self.store.checkpoints(limit=11)
        with patch("recall.claude_project_roots", return_value=[projects]):
            result = recall._mcp_tool_call(self.store, "recall_checkpoint", {"workspace": "other", "limit": 1})
        self.assertEqual(result["checkpoints"][0]["session"], "x")
        self.assertIsNotNone(result["fresh_ingest"])
        self.assertNotIn("note", result)
        fallback = recall._mcp_tool_call(
            self.store, "recall_checkpoint", {"workspace": "missing", "limit": 2, "fresh": False}
        )
        self.assertEqual([item["session"] for item in fallback["checkpoints"]], ["x", "newer"])
        self.assertIn("No checkpoint matched workspace 'missing'", fallback["note"])
        self.assertIn("recall_checkpoint", {tool["name"] for tool in recall._tool_definitions()})

    def test_signed_url_tokens_and_jwts_are_redacted(self):
        text = recall._redact(
            "GET http://127.0.0.1:1/pdf?token=eyJ2IjoxLCJyZXN1bWVJZCI6ImV4YW1wbGUifQ.c2lnbmF0dXJlLWZvci10ZXN0cw&x=1 "
            "raw eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.dozjgNryP4J3jVmNHl0w5N"
        )
        self.assertNotIn("eyJ", text)
        self.assertIn("?token=[REDACTED]&x=1", text)

    def test_launch_agent_is_configured_for_login_and_15_minute_ingestion(self):
        definition = recall._launch_agent_definition(self.root / "recall.db")
        plist = plistlib.loads(plistlib.dumps(definition))

        self.assertEqual(plist["Label"], "com.sage.genesis-recall")
        self.assertTrue(plist["RunAtLoad"])
        self.assertEqual(plist["StartInterval"], 900)
        self.assertEqual(plist["ProgramArguments"][-1], "ingest")
        self.assertEqual(plist["ProgramArguments"][0], sys.executable)


if __name__ == "__main__":
    unittest.main()
