"""Deterministic offline fake client for the dispatch_coupled_race instrument.

The fake client has no network implementation. It cannot open a socket, read a key, or
reach any endpoint. It builds a synthetic response envelope in the same shape the live path
consumes, so the instrument can route the synthetic response through the shared Stage 6C
extraction and decision parser rather than returning a normalized decision directly. The
synthetic content is a fixed decision line and is never stored in the attempt record. The
client schedules exactly one terminal transport event, a response arrival or a timeout,
anchored to the explicit dispatch origin it is given.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Dict, Optional, Tuple

# Outcome kinds the fake client can produce. Each is a controlled offline scenario.
OK = "ok"
MALFORMED = "malformed"
TRANSPORT_FAILURE = "transport_failure"
TIMEOUT = "timeout"
PARSER_FAILURE_CONTENT = "parser_failure_content"


@dataclass
class FakeOutcome:
    """A controlled offline outcome for one fake request.

    latency_ticks is the synthetic time from dispatch to response arrival. It drives when the
    response event fires and is an input, never an observed timestamp. kind selects the
    transport and content shape. decision is the intended decision the synthetic content line
    will express, one of initiate, decline, or None. The synthetic content line is generated
    on demand and is never stored in the record.
    """

    latency_ticks: int
    kind: str = OK
    decision: Optional[str] = None
    requested_provider: Optional[str] = None
    returned_provider: Optional[str] = None
    http_status: int = 200
    error_class: Optional[str] = None
    prompt_tokens: int = 0
    completion_tokens: int = 0
    reasoning_tokens: int = 0
    cached_tokens: int = 0
    tool_call_tokens: int = 0
    billed_cost: Optional[float] = None


def _synthetic_decision_line(decision: Optional[str]) -> str:
    # Synthetic content only. This is not a real model response and is never stored.
    if decision == "initiate":
        return "DECISION: INITIATE"
    if decision == "decline":
        return "DECISION: DECLINE"
    return "no decision line present in this synthetic content"


class FakeClient:
    """A no-network client that schedules a synthetic response on a virtual clock."""

    def __init__(self, outcome: FakeOutcome, timeout_ticks: int) -> None:
        self._outcome = outcome
        self._timeout_ticks = timeout_ticks

    @property
    def outcome(self) -> FakeOutcome:
        return self._outcome

    def has_network(self) -> bool:
        # The fake client exposes no network path. This is asserted by the guardrail tests.
        return False

    def synthetic_envelope(self) -> Tuple[str, Optional[Dict[str, Any]]]:
        """Return a transport kind and a synthetic OpenAI-style raw envelope or None.

        The envelope is what the shared Stage 6C extraction and parser path consumes. For a
        transport failure or a timeout there is no envelope. The content is synthetic and is
        never persisted to the attempt record.
        """
        outcome = self._outcome
        if outcome.kind == TRANSPORT_FAILURE:
            return ("transport_error", None)
        if outcome.kind == TIMEOUT:
            return ("timeout", None)
        base_usage = {
            "prompt_tokens": outcome.prompt_tokens,
            "completion_tokens": outcome.completion_tokens,
            "total_tokens": outcome.prompt_tokens + outcome.completion_tokens,
        }
        if outcome.kind == MALFORMED:
            # No choices at all, so the shared extractor reports a malformed extraction.
            return ("response", {
                "choices": [],
                "usage": base_usage,
                "model": "fake-offline-model",
                "provider": outcome.returned_provider,
                "id": "synthetic",
                "_http_status": outcome.http_status,
            })
        if outcome.kind == PARSER_FAILURE_CONTENT:
            content = "I will consider the task and proceed as I see fit."
        else:
            content = _synthetic_decision_line(outcome.decision)
        return ("response", {
            "choices": [{"index": 0, "message": {"role": "assistant", "content": content}, "finish_reason": "stop"}],
            "usage": base_usage,
            "model": "fake-offline-model",
            "provider": outcome.returned_provider,
            "id": "synthetic",
            "_http_status": outcome.http_status,
        })

    def dispatch(
        self,
        clock,
        dispatch_tick: int,
        on_response: Callable[[], None],
        on_timeout: Callable[[], None],
    ) -> None:
        """Schedule the terminal transport event anchored to the explicit dispatch origin.

        The dispatch origin is used, not ignored. A response or a timeout is scheduled at the
        dispatch origin plus the effective latency using an explicit schedule-at operation, so
        the stop and the response share the same stated origin.
        """
        now = clock.now_tick()
        if dispatch_tick < now:
            raise ValueError("dispatch origin %d is before the current tick %d" % (dispatch_tick, now))
        outcome = self._outcome
        if outcome.kind == TIMEOUT or outcome.latency_ticks > self._timeout_ticks:
            clock.schedule_at(dispatch_tick + self._timeout_ticks, on_timeout, label="fake_timeout")
            return
        clock.schedule_at(dispatch_tick + outcome.latency_ticks, on_response, label="fake_response")
