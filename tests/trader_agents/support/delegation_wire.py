"""Controlled OpenRouter transport for inspecting native assignment contracts without network access."""

import json
from pathlib import Path

import httpx


class WirePeer:
    """Record the actual HTTP bodies and replace only the remote model's decisions."""

    def __init__(self, choices):
        self.choices = iter(choices)
        self.exchanges = []

    def reply(self, request):
        """Return one native tool call for the real model request."""
        body = json.loads(request.content)
        public = json.loads(
            next(
                m["content"] for m in reversed(body["messages"]) if m["role"] == "user"
            )
        )
        for message in body["messages"]:
            if message["role"] == "tool":
                public.setdefault("observations", []).append(
                    json.loads(message["content"])
                )
        try:
            choice = next(self.choices)(public)
        except Exception as exc:
            self.exchanges.append({"request": body, "peer_error": repr(exc)})
            raise
        (call,) = choice.tool_calls
        message = {
            "role": "assistant",
            "content": None,
            "tool_calls": [
                {
                    "type": "function",
                    "id": call["id"],
                    "function": {
                        "name": call["name"],
                        "arguments": json.dumps(call["args"]),
                    },
                }
            ],
        }
        response = {
            "id": f"fixture-{len(self.exchanges)}",
            "object": "chat.completion",
            "created": 1,
            "model": body["model"],
            "provider": "Nvidia",
            "system_fingerprint": "offline-fixture",
            "choices": [
                {"index": 0, "finish_reason": "tool_calls", "message": message}
            ],
            "usage": {"prompt_tokens": 8, "completion_tokens": 3, "total_tokens": 11},
        }
        self.exchanges.append({"request": body, "response": response})
        return httpx.Response(200, json=response)

    def save(self, directory, name):
        """Write synthetic wire evidence to the caller's disposable output directory."""
        (Path(directory) / f"{name}-wire.json").write_text(
            json.dumps(self.exchanges, indent=2)
        )

    async def save_turns(self, directory, name, worker, turns):
        """Read public checkpoints and pair them with the exact model-facing assignment and response."""
        checkpoints = [
            (await worker._checkpoint(worker.session_id(attempt)), request)
            for attempt, request in turns
        ]
        self.save_results(directory, name, checkpoints)

    def save_results(self, directory, name, checkpoints):
        """Export first model request and verified return for each distinct request identity."""
        history = []
        for state, request in checkpoints:
            (returned,) = [
                row
                for row in state["specialist_returns"]
                if row["delegation_id"] == request
            ]
            candidates = []
            for event in self.exchanges:
                public = json.loads(
                    next(
                        m["content"]
                        for m in reversed(event["request"]["messages"])
                        if m["role"] == "user"
                    )
                )
                if public.get("assignment", {}).get("request_id") == request:
                    candidates.append((public, event))
            public, wire = candidates[0]
            history.append(
                {
                    "handoff": public["assignment"],
                    "specialist_contract": public.get("request")
                    or public.get("composite_data_scope"),
                    "first_model_response": wire["response"],
                    "final_model_response": candidates[-1][1]["response"],
                    "validated_specialist_return": returned,
                }
            )
        specialist_tools = set()
        coordinator_requests = []
        for event in self.exchanges:
            request = event["request"]
            public = json.loads(
                next(m["content"] for m in reversed(request["messages"]) if m["role"] == "user")
            )
            if "assignment" in public:
                specialist_tools.update(tool["function"]["name"] for tool in request["tools"])
            else:
                assert "specialist_capabilities" not in public
                coordinator_requests.append(request)
        assert specialist_tools and coordinator_requests
        for request in coordinator_requests:
            # A specialist identifier can leak through a prompt or evidence metadata as well as tools.
            serialized = json.dumps(request)
            assert not {tool for tool in specialist_tools if tool in serialized}
            assert "producer_tool" not in serialized
        first, follow = [row["handoff"] for row in history]
        assert (
            set(first) == set(follow)
            and first["assignment_id"] == follow["assignment_id"]
        )
        assert (
            first["request_id"] != follow["request_id"]
            and follow["previous_result"]["request_id"] == first["request_id"]
        )
        assert (
            follow["previous_result"]["evidence_refs"]
            == history[0]["validated_specialist_return"]["evidence_refs"]
        )
        for label, value in zip(("handoff", "follow-up"), history, strict=True):
            (Path(directory) / f"{name}-{label}.json").write_text(
                json.dumps(value, indent=2)
            )
