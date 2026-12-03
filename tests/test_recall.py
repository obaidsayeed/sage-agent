import json
import io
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
