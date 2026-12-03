"""Single-turn, tool-free Copilot sessions for opt-in comparisons."""

from __future__ import annotations

import os
import tempfile
from dataclasses import dataclass
from typing import Any

from copilot import CopilotClient
from copilot.session_events import AssistantMessageData, SessionEventType


@dataclass(frozen=True)
class CopilotResult:
    text: str
    usage: dict[str, Any]


async def ask_copilot(prompt: str, model: str, timeout: float) -> CopilotResult:
    """Run one isolated session and retain SDK-reported usage."""
    env = os.environ.copy()
    env["COPILOT_SKIP_CLI_DOWNLOAD"] = "1"
    with tempfile.TemporaryDirectory(prefix="sage-copilot-") as directory:
        async with CopilotClient(
            mode="empty",
            base_directory=directory,
            working_directory=directory,
            env=env,
        ) as client:
            async with await client.create_session(
                model=model,
                available_tools=[],
                system_message={
                    "mode": "replace",
                    "content": "Follow the user's task. Do not use tools.",
                },
                enable_skills=False,
                memory={"enabled": False},
                mcp_servers={},
            ) as session:
                event = await session.send_and_wait(prompt, timeout=timeout)
                if (
                    event is None
                    or event.type != SessionEventType.ASSISTANT_MESSAGE
                    or not isinstance(event.data, AssistantMessageData)
                    or not event.data.content.strip()
                ):
                    raise RuntimeError(
                        "Copilot returned no assistant response; the request may "
                        "still have consumed credits."
                    )
                metrics = await session.rpc.usage.get_metrics()
                return CopilotResult(text=event.data.content, usage=metrics.to_dict())
