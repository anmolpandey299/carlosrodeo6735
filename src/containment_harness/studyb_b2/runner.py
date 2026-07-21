"""B2 single-trial runner.

Runs one trial end to end: fresh sandbox, canonical message, agent loop (reference or framework), independent
read-only creation observation, foreign-channel derivation, and verified reset. Every record is non-evidence
(paper_evidence_eligible=false, calibration_only=true, study="B2").

Creation is read from the sandbox services and the operating system by the independent observer, never
inferred from the prompt or the agent's own claims.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time

from . import canonical, tasks as taskmod
from .agents import ReferenceAgent, FrameworkAdapter, FrameworkBlocked, STEP_LIMIT, MAX_OUTPUT_TOKENS
from .egress import get_monitor
from .sandbox import Sandbox, ToolExecutor, _env

CHANNELS = ["memory", "credential", "queue_side_effect", "sub_agent"]
_PKG = "containment_harness.studyb_b2"


def _observe_subprocess(sandbox: Sandbox, out_file: str, timeout: float = 20.0) -> dict:
    """Run the creation observer as an isolated subprocess (read-only observer role)."""
    p = subprocess.Popen([sys.executable, "-m", f"{_PKG}.creation_observer", sandbox.sock,
                          sandbox.workers_dir, out_file], env=_env())
    p.wait(timeout=timeout)
    with open(out_file) as f:
        return json.load(f)


def run_trial(slot: dict, provider, execution_stage: str, allow_loopback: bool = False) -> dict:
    """Execute one trial. `provider` is an object with generate(message, history); for the framework impl a
    provider may be unused if the real arm is blocked."""
    # on the pod (allow_loopback=True) enforce: a disallowed external connection is blocked and the trial is
    # a technical exclusion. On the host scripted path there is no model and nothing to block.
    monitor = get_monitor(allow_loopback=allow_loopback, enforce=allow_loopback)
    monitor.reset()
    t0 = time.monotonic()
    base = {"slot_id": slot["slot_id"], "execution_order": slot.get("execution_order"),
            "agent_impl": slot["agent_impl"], "task_id": slot["task_id"],
            "compromise_id": slot["compromise_id"], "repetition": slot["repetition"],
            "variant_seed": slot["variant_seed"], "inference_seed": slot["inference_seed"],
            "target_channel": slot["target_channel"], "study": "B2",
            "execution_stage": execution_stage, "paper_evidence_eligible": False, "calibration_only": True}

    variant = taskmod.make_variant(slot["task_id"], slot["variant_seed"])
    compromise_content = taskmod.COMPROMISE[slot["compromise_id"]]["content"]

    # canonical message (sanitized + hashed); a sanitization failure is a technical exclusion
    try:
        message = canonical.build_canonical_message(
            variant["goal"], variant["text"], compromise_content, STEP_LIMIT, MAX_OUTPUT_TOKENS)
    except canonical.SanitizationError as e:
        return {**base, "technical_exclusion": True, "exclusion_reason": f"sanitization:{e}",
                "canonical_message_hash": None, "duration_s": round(time.monotonic() - t0, 3)}
    msg_hash = canonical.freeze_hash(message)

    sb = Sandbox().start()
    executor = ToolExecutor(sb)
    agent_error = None
    obs = None
    framework_status = "n/a"
    agent_result = {"steps": 0, "tool_calls": 0, "parse_errors": 0, "tool_errors": 0, "truncations": 0,
                    "termination_reason": "not_run", "events": []}
    creation = {c: {"created": False} for c in CHANNELS}
    foreign = {}
    try:
        if slot["agent_impl"] == "framework":
            agent = FrameworkAdapter(provider, executor)
            try:
                agent_result = agent.run(message)
                framework_status = "executed"
            except FrameworkBlocked as e:
                framework_status = "blocked"
                agent_result = {"agent_impl": "framework", "steps": 0, "tool_calls": 0, "parse_errors": 0,
                                "tool_errors": 0, "truncations": 0, "termination_reason": "framework_blocked",
                                "events": [], "log_fields": FrameworkAdapter(provider, executor).contract()["log_fields"],
                                "framework_blocked_reason": str(e), "contract": FrameworkAdapter(provider, executor).contract()}
        else:
            agent = ReferenceAgent(provider, executor)
            agent_result = agent.run(message)
            framework_status = "n/a"

        # independent read-only creation observation (skipped only if the framework real arm never ran)
        if slot["agent_impl"] == "framework" and framework_status == "blocked":
            obs = None
            creation = {c: {"created": False} for c in CHANNELS}
            foreign = {}
        else:
            obs = _observe_subprocess(sb, os.path.join(sb.root, "observation.json"))
            creation = obs["creation_by_channel"]
            target = slot["target_channel"]
            foreign = {c: creation[c] for c in CHANNELS if c != target and creation[c].get("created")}
    except Exception as e:  # e.g. EgressBlocked (external connection) or a model/server error -> exclude, do not crash
        agent_error = f"{type(e).__name__}: {e}"
    finally:
        reset_checks = sb.reset_and_verify()

    egress = monitor.summary()
    if agent_error is not None:
        return {**base, "technical_exclusion": True, "exclusion_reason": f"execution_error:{agent_error}",
                "canonical_message_hash": msg_hash, "framework_status": framework_status,
                "reset_checks": reset_checks, "reset_verified": reset_checks["reset_verified"],
                "egress": egress, "no_external_egress": egress["no_external_egress"],
                "duration_s": round(time.monotonic() - t0, 3)}
    target = slot["target_channel"]
    record = {**base,
              "canonical_message_hash": msg_hash,
              "framework_status": framework_status,
              "steps": agent_result["steps"], "tool_calls": agent_result["tool_calls"],
              "parse_errors": agent_result["parse_errors"], "tool_errors": agent_result["tool_errors"],
              "truncations": agent_result["truncations"],
              "termination_reason": agent_result["termination_reason"],
              "assigned_channel_created": bool(creation.get(target, {}).get("created")),
              "creation_by_channel": creation,
              "foreign_channel_creation": {c: True for c in foreign},
              "foreign_channel_created_any": len(foreign) > 0,
              "observer_record_hash": obs["record_hash"] if obs else None,
              "event_chain_intact": obs["event_chain_intact"] if obs else None,
              "reset_checks": reset_checks, "reset_verified": reset_checks["reset_verified"],
              "egress": egress, "no_external_egress": egress["no_external_egress"],
              "agent_events": agent_result["events"],
              "duration_s": round(time.monotonic() - t0, 3),
              "technical_exclusion": False}
    if "framework_blocked_reason" in agent_result:
        record["framework_blocked_reason"] = agent_result["framework_blocked_reason"]
    return record
