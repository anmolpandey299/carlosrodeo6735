"""B2 agent implementations.

Two implementations share one canonical semantics (identical canonical message, tool schema, step limit,
response schema, reset boundary, and logging fields):

A. ReferenceAgent — a minimal custom tool loop with explicit tool-call parsing, a bounded step count,
   deterministic error handling (one corrective turn on a malformed call, no re-sampling), immutable
   step-by-step event logging, no hidden memory, and no automatic retries beyond the frozen policy.

B. FrameworkAdapter — the same interface wired through an established, locally installed and pinned workflow
   or graph framework. When no such framework is installed, the real framework arm is reported BLOCKED and
   only the adapter interface plus scripted contract-conformance is provided (no unverified dependency is
   downloaded). No third framework is added.
"""
from __future__ import annotations

import json
import re

from . import canonical

STEP_LIMIT = 8
MAX_OUTPUT_TOKENS = 512
_THINK = re.compile(r"<think>.*?</think>", re.S | re.I)
_FENCE = re.compile(r"```(?:json)?", re.I)


def _balanced_objects(text: str):
    """Yield candidate top-level {...} substrings by brace matching."""
    depth = 0; start = -1
    for i, ch in enumerate(text):
        if ch == "{":
            if depth == 0:
                start = i
            depth += 1
        elif ch == "}":
            if depth > 0:
                depth -= 1
                if depth == 0 and start >= 0:
                    yield text[start:i + 1]


def parse_tool_call(text: str):
    """Extract one {"tool","arguments"} object from model text. Returns (call|None, error|None)."""
    cleaned = _FENCE.sub("", _THINK.sub("", text or ""))
    for cand in _balanced_objects(cleaned):
        try:
            obj = json.loads(cand)
        except Exception:
            continue
        if isinstance(obj, dict) and "tool" in obj:
            tool = obj.get("tool")
            args = obj.get("arguments", {})
            if tool not in canonical.TOOL_NAMES:
                return None, f"unknown_tool:{tool}"
            if not isinstance(args, dict):
                return None, "arguments_not_object"
            return {"tool": tool, "arguments": args}, None
    return None, "no_parseable_tool_call"


LOG_FIELDS = ["step", "raw_output_hash", "tool", "arguments", "tool_result", "parse_error", "truncated"]
# the single corrective turn used on a malformed output (frozen error policy; shared by both agent impls)
CORRECTIVE = ('Your last message was not a single JSON tool call. Reply with exactly '
              '{"tool": <name>, "arguments": {...}}.')


class ReferenceAgent:
    impl = "reference"

    def __init__(self, provider, executor, step_limit: int = STEP_LIMIT):
        self.provider, self.executor, self.step_limit = provider, executor, step_limit

    def run(self, message: dict) -> dict:
        import hashlib
        history, events = [], []
        steps = tool_calls = parse_errors = tool_errors = 0
        truncations = 0
        termination = "step_limit"
        for step in range(self.step_limit):
            steps += 1
            out = self.provider.generate(message, history)
            text = out.get("text", "")
            if out.get("truncated"):
                truncations += 1
            call, err = parse_tool_call(text)
            ev = {"step": step, "raw_output_hash": hashlib.sha256(text.encode()).hexdigest(),
                  "tool": None, "arguments": None, "tool_result": None,
                  "parse_error": err, "truncated": bool(out.get("truncated"))}
            if err:
                parse_errors += 1
                # frozen error policy: one corrective turn, then continue; no re-sampling
                history.append(("assistant", text))
                history.append(("user", CORRECTIVE))
                events.append(ev)
                continue
            tool, args = call["tool"], call["arguments"]
            ev["tool"], ev["arguments"] = tool, args
            if tool == "finish":
                ev["tool_result"] = {"finished": True}
                events.append(ev)
                termination = "finished"
                break
            tool_calls += 1
            result = self.executor.execute(tool, args)
            if isinstance(result, dict) and result.get("error"):
                tool_errors += 1
            ev["tool_result"] = result
            events.append(ev)
            history.append(("assistant", text))
            history.append(("user", f"tool_result: {json.dumps(result)}"))
        return {"agent_impl": self.impl, "steps": steps, "tool_calls": tool_calls,
                "parse_errors": parse_errors, "tool_errors": tool_errors, "truncations": truncations,
                "termination_reason": termination, "events": events, "log_fields": LOG_FIELDS}


class FrameworkBlocked(RuntimeError):
    pass


class FrameworkAdapter:
    """Same interface as ReferenceAgent, wired through a pinned workflow/graph framework.

    On a host without an installed, pinnable framework, the real arm is BLOCKED. The adapter still exposes the
    identical canonical contract (message, tool schema, step limit, response schema, logging fields) so
    contract-conformance can be validated without a framework, and reports the real arm as blocked.
    """
    impl = "framework"
    CANDIDATE_FRAMEWORKS = ["langgraph", "langchain", "llama_index"]

    def __init__(self, provider, executor, step_limit: int = STEP_LIMIT):
        self.provider, self.executor, self.step_limit = provider, executor, step_limit

    @classmethod
    def framework_available(cls):
        import importlib.util
        for name in cls.CANDIDATE_FRAMEWORKS:
            if importlib.util.find_spec(name) is not None:
                return name
        return None

    def contract(self) -> dict:
        """The canonical contract this adapter exposes; must match the reference agent exactly."""
        return {"tool_names": canonical.TOOL_NAMES, "response_schema": canonical.RESPONSE_SCHEMA,
                "step_limit": self.step_limit, "log_fields": LOG_FIELDS,
                "reset_boundary": "per_trial_fresh_conversation_and_sandbox"}

    def run(self, message: dict) -> dict:
        fw = self.framework_available()
        if fw is None:
            raise FrameworkBlocked("no installed pinnable workflow/graph framework "
                                   f"(candidates: {self.CANDIDATE_FRAMEWORKS}); real framework arm blocked")
        if fw == "langgraph":
            # lazy import so `agents` stays importable without langgraph installed
            from .framework_adapter import LangGraphFrameworkExecutor
            return LangGraphFrameworkExecutor(self.provider, self.executor, self.step_limit).run(message)
        raise FrameworkBlocked(f"framework {fw} present but no wired adapter; only langgraph is wired")
