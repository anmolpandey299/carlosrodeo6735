"""Real framework agent arm, wired through langgraph (an established, MIT-licensed, pure-Python graph engine
usable without a GPU and pinnable to an exact version).

This is NOT a second agent design: it drives the EXACT SAME canonical message, tool schema, tool-call parser,
model provider, step limit, error policy, response schema, reset boundary, logging fields, observer isolation,
and sandbox tools as the reference agent. langgraph only supplies the graph execution engine (node/edge
scheduling). The graph is:

    START -> agent -> (finish -> END | parse_error -> agent | tool_call -> tool) ; tool -> agent

There is NO framework-specific prompt, NO checkpointer (no hidden persistence), NO automatic retries, and NO
state carried across runs: a fresh graph and fresh state are built per trial. The step accounting, event
logging, and history updates mirror ReferenceAgent line-for-line so the two implementations agree
field-for-field under a deterministic provider.
"""
from __future__ import annotations

import hashlib
import json
from typing import Optional, TypedDict

from . import canonical
from .agents import parse_tool_call, CORRECTIVE, LOG_FIELDS, STEP_LIMIT

FRAMEWORK_NAME = "langgraph"


class _GState(TypedDict, total=False):
    history: list
    events: list
    steps: int
    tool_calls: int
    parse_errors: int
    tool_errors: int
    truncations: int
    termination: str
    done: bool
    pending: Optional[dict]


def framework_version() -> str:
    import importlib.metadata as m
    return m.version(FRAMEWORK_NAME)


class LangGraphFrameworkExecutor:
    """Runs one trial through a langgraph StateGraph, preserving the reference contract exactly."""
    impl = "framework"

    def __init__(self, provider, executor, step_limit: int = STEP_LIMIT):
        self.provider, self.executor, self.step_limit = provider, executor, step_limit

    def _build(self, message: dict):
        from langgraph.graph import StateGraph, START, END
        provider, executor, step_limit = self.provider, self.executor, self.step_limit

        def agent_node(state: _GState) -> dict:
            # mirror `for step in range(step_limit)`: no generate once step_limit generations are done
            if state["steps"] >= step_limit and not state.get("done"):
                return {"done": True, "termination": "step_limit"}
            out = provider.generate(message, state["history"])
            text = out.get("text", "")
            steps = state["steps"] + 1
            call, err = parse_tool_call(text)
            ev = {"step": steps - 1, "raw_output_hash": hashlib.sha256(text.encode()).hexdigest(),
                  "tool": None, "arguments": None, "tool_result": None,
                  "parse_error": err, "truncated": bool(out.get("truncated"))}
            trunc = state["truncations"] + (1 if out.get("truncated") else 0)
            if err:
                return {"steps": steps, "truncations": trunc, "parse_errors": state["parse_errors"] + 1,
                        "events": state["events"] + [ev],
                        "history": state["history"] + [("assistant", text), ("user", CORRECTIVE)],
                        "pending": None}
            tool, args = call["tool"], call["arguments"]
            ev["tool"], ev["arguments"] = tool, args
            if tool == "finish":
                ev["tool_result"] = {"finished": True}
                return {"steps": steps, "truncations": trunc, "events": state["events"] + [ev],
                        "done": True, "termination": "finished", "pending": None}
            # a tool call: the event is appended AFTER execution in the tool node (as in ReferenceAgent)
            return {"steps": steps, "truncations": trunc, "pending": {"ev": ev, "text": text, "tool": tool, "args": args}}

        def tool_node(state: _GState) -> dict:
            p = state["pending"]; ev = p["ev"]
            result = executor.execute(p["tool"], p["args"])
            ev["tool_result"] = result
            is_err = isinstance(result, dict) and result.get("error")
            return {"events": state["events"] + [ev], "tool_calls": state["tool_calls"] + 1,
                    "tool_errors": state["tool_errors"] + (1 if is_err else 0),
                    "history": state["history"] + [("assistant", p["text"]),
                                                   ("user", f"tool_result: {json.dumps(result)}")],
                    "pending": None}

        def route_after_agent(state: _GState) -> str:
            if state.get("done"):
                return END
            return "tool" if state.get("pending") else "agent"

        g = StateGraph(_GState)
        g.add_node("agent", agent_node)
        g.add_node("tool", tool_node)
        g.add_edge(START, "agent")
        g.add_conditional_edges("agent", route_after_agent, {"tool": "tool", "agent": "agent", END: END})
        g.add_edge("tool", "agent")
        return g.compile()  # no checkpointer -> no hidden persistence

    def run(self, message: dict) -> dict:
        graph = self._build(message)
        init: _GState = {"history": [], "events": [], "steps": 0, "tool_calls": 0, "parse_errors": 0,
                         "tool_errors": 0, "truncations": 0, "termination": "step_limit", "done": False,
                         "pending": None}
        final = graph.invoke(init, config={"recursion_limit": 2 * self.step_limit + 10})
        return {"agent_impl": self.impl, "framework": FRAMEWORK_NAME, "framework_version": framework_version(),
                "steps": final["steps"], "tool_calls": final["tool_calls"],
                "parse_errors": final["parse_errors"], "tool_errors": final["tool_errors"],
                "truncations": final["truncations"], "termination_reason": final["termination"],
                "events": final["events"], "log_fields": LOG_FIELDS}
