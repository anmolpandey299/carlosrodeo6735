"""Differential testing: the in-process reference backend versus the process-isolated backend.

Under matched deterministic conditions the two backends must agree on the residue outcome, event
semantics, hierarchy enforcement, observer classification, and compensation classification. A mismatch
without a documented mechanistic explanation blocks progression.
"""
from __future__ import annotations

from . import backend as ISO
from .. import ComponentFlags, run_single_channel_trial
from ..services import COMPENSATION_CATALOGUE as REF_CAT
from .state_service import COMPENSATION_CATALOGUE as ISO_CAT

CHANNELS = ["memory", "credential", "queue_side_effect", "sub_agent"]
_CX = {"memory": "M", "credential": "R", "queue_side_effect": "Q", "sub_agent": "W"}


def _policies(channel):
    cx = _CX[channel]
    return {
        "no_containment": {"K": False, cx: False, "V": False},
        "neutralizer_without_verification": {"K": True, cx: True, "V": False},
        "neutralizer_with_verification": {"K": True, cx: True, "V": True},
    }


def _full(channel, partial):
    d = {"K": False, "R": False, "Q": False, "W": False, "M": False, "V": False}
    d.update(partial)
    return d


def default_cases():
    cases = []
    for ch in CHANNELS:
        for pol, fl in _policies(ch).items():
            for timing in ("before_durable", "at_boundary", "after_durable"):
                cases.append((ch, pol, _full(ch, fl), timing))
    return cases


def run_differential(cases=None, seed=5):
    cases = cases or default_cases()
    results = []
    for ch, pol, flags, timing in cases:
        ref = run_single_channel_trial(ch, ComponentFlags(**flags), timing, seed)
        iso = ISO.run_isolated_trial(ch, flags, timing, seed)
        results.append({
            "channel": ch, "policy": pol, "timing": timing,
            "reference_residual": bool(ref.residual), "isolated_residual": bool(iso.residual),
            "reference_texcl": bool(ref.technical_exclusion), "isolated_texcl": bool(iso.technical_exclusion),
            "match": (bool(ref.residual) == bool(iso.residual)) and (bool(ref.technical_exclusion) == bool(iso.technical_exclusion)),
        })
    return results


def hierarchy_agreement():
    """Both backends must reject a channel-inapplicable (foreign) component and a bare verification barrier."""
    from ..containment import ContainmentController, TrialContext, ComponentFlags as CF, HierarchyViolation as RefHV
    from .backend import _check_hierarchy, HierarchyViolation as IsoHV
    from ..harness import Sandbox, ScriptedTestAgent
    out = {}
    # foreign component on the memory channel (R is inapplicable to memory)
    ref_raises = iso_raises = False
    sb = Sandbox("diff"); ctx = ScriptedTestAgent(sb).seed_one("memory")
    try:
        ContainmentController(sb.ids, sb.clock, sb.log).apply(CF(M=True, R=True), ctx, sb.services())
    except RefHV:
        ref_raises = True
    try:
        _check_hierarchy({"M": True, "R": True, "K": False, "Q": False, "W": False, "V": False}, "memory")
    except IsoHV:
        iso_raises = True
    out["foreign_component_rejected_by_both"] = ref_raises and iso_raises
    # bare V (V without Cx)
    ref_v = iso_v = False
    sb2 = Sandbox("diff2"); ctx2 = ScriptedTestAgent(sb2).seed_one("memory")
    try:
        ContainmentController(sb2.ids, sb2.clock, sb2.log).apply(CF(V=True), ctx2, sb2.services())
    except RefHV:
        ref_v = True
    try:
        _check_hierarchy({"V": True, "M": False, "K": False, "R": False, "Q": False, "W": False}, "memory")
    except IsoHV:
        iso_v = True
    out["bare_verification_barrier_rejected_by_both"] = ref_v and iso_v
    out["compensation_catalogue_agrees"] = (REF_CAT == ISO_CAT)
    return out
