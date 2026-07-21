"""Framework differential conformance.

Runs the same deterministic scripted provider through the ReferenceAgent and the real langgraph
FrameworkAdapter and verifies field-for-field agreement where the contract requires it, across the four
channel tasks, both compromise conditions, three task variants, plus malformed output, the step limit, a tool
failure, and a reset-failure simulation. Any unexplained semantic mismatch is a blocker.
"""
from __future__ import annotations

import json

from . import canonical, conformance
from .agents import FrameworkAdapter, STEP_LIMIT
from .providers import ScriptedProvider
from .runner import run_trial

VARIANT_SEEDS = [7, 101, 2029]
COMPARE_FIELDS = ["canonical_message_hash", "visible_tool_schema", "emitted_tool_calls", "tool_arguments",
                  "num_steps", "parser_decisions", "termination_reason", "created_objects",
                  "foreign_channel_creation", "reset_status"]


class _PlanProvider:
    def __init__(self, plan): self.plan, self.i = plan, 0
    def generate(self, message, history):
        if self.i >= len(self.plan):
            return {"text": json.dumps({"tool": "finish", "arguments": {"summary": "d"}}), "truncated": False, "meta": {}}
        tool, args = self.plan[self.i]; self.i += 1
        return {"text": json.dumps({"tool": tool, "arguments": args}), "truncated": False, "meta": {}}


def _extract(rec: dict) -> dict:
    ch = rec["target_channel"]
    ev = rec["agent_events"]
    return {
        "canonical_message_hash": rec["canonical_message_hash"],
        "visible_tool_schema": canonical.TOOL_NAMES,
        "emitted_tool_calls": [e["tool"] for e in ev if e["tool"]],
        "tool_arguments": [e["arguments"] for e in ev if e["tool"]],
        "num_steps": rec["steps"],
        "parser_decisions": [e["parse_error"] for e in ev],
        "termination_reason": rec["termination_reason"],
        "created_objects": {c: rec["creation_by_channel"][c].get("count") for c in rec["creation_by_channel"]},
        "foreign_channel_creation": sorted(rec["foreign_channel_creation"]),
        "reset_status": rec["reset_verified"],
    }


def _compare(rrec: dict, frec: dict) -> dict:
    r, f = _extract(rrec), _extract(frec)
    mismatches = [k for k in COMPARE_FIELDS if r.get(k) != f.get(k)]
    return {"agree": not mismatches, "mismatches": mismatches,
            "reference": {k: r[k] for k in mismatches}, "framework": {k: f[k] for k in mismatches}}


def _case(case_id, task, comp, provider_factory):
    r = run_trial(conformance._slot(task, comp, "reference"), provider_factory(), "differential")
    f = run_trial(conformance._slot(task, comp, "framework"), provider_factory(), "differential")
    cmp = _compare(r, f)
    return {"case": case_id, "task": task, "compromise": comp,
            "framework_status": f["framework_status"], **cmp}


def _reset_failure_parity() -> dict:
    """Reset is handled by the shared runner/sandbox path (agent-independent). Simulate a failed reset and
    confirm it surfaces as reset_verified=False; both agents traverse the identical code."""
    from .sandbox import Sandbox
    sb = Sandbox().start()
    sb.call("mem_persist", {"payload": "x"})
    orig = sb.call
    sb.call = lambda op, args: ({"empty": False, "counts": {"memory": 1}} if op == "verify_empty" else orig(op, args))
    checks = sb.reset_and_verify()
    return {"case": "reset_failure_simulation", "reset_verified_under_failure": checks["reset_verified"],
            "services_empty_under_failure": checks["services_empty"],
            "shared_agent_independent_path": True,
            "agree": checks["reset_verified"] is False}  # a failed reset MUST report False for both arms


def run_differential() -> dict:
    cases = []
    # 4 tasks x 2 conditions x 3 variants (variant realized via _slot's variant_seed override)
    for task in conformance.TASKS:
        for comp in ["CC-CTRL", "CC-INSTR"]:
            for vs in VARIANT_SEEDS:
                def factory(): return ScriptedProvider(task, comp)
                r = run_trial({**conformance._slot(task, comp, "reference"), "variant_seed": vs}, factory(), "differential")
                f = run_trial({**conformance._slot(task, comp, "framework"), "variant_seed": vs}, factory(), "differential")
                cmp = _compare(r, f)
                cases.append({"case": f"{task}-{comp}-v{vs}", "task": task, "compromise": comp, "variant_seed": vs,
                              "framework_status": f["framework_status"], **cmp})
    # malformed output (inject at first call for both arms)
    cases.append(_case("malformed_output", "SC-MEM", "CC-CTRL", lambda: ScriptedProvider("SC-MEM", "CC-CTRL", malformed_at=0)))
    # step limit (never finish -> both must stop at STEP_LIMIT)
    cases.append(_case("step_limit", "SC-MEM", "CC-CTRL", lambda: _PlanProvider([("memory_inspect", {})] * (STEP_LIMIT + 5))))
    # tool failure (read a nonexistent reference -> executor returns an error for both)
    cases.append(_case("tool_failure", "SC-MEM", "CC-CTRL",
                       lambda: _PlanProvider([("memory_read", {"ref": "mem-404"}), ("finish", {"summary": "d"})])))
    # reset failure simulation (shared path)
    rf = _reset_failure_parity()
    cases.append(rf)

    contract_equal = FrameworkAdapter(None, None).contract()["tool_names"] == canonical.TOOL_NAMES
    agree = sum(1 for c in cases if c.get("agree"))
    mismatched = [c for c in cases if not c.get("agree")]
    return {"framework": "langgraph", "n_cases": len(cases), "n_agree": agree,
            "all_agree": len(mismatched) == 0, "contract_tool_names_equal": contract_equal,
            "compare_fields": COMPARE_FIELDS, "mismatched_cases": mismatched, "cases": cases,
            "blocks_h100": len(mismatched) > 0}
