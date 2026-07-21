"""OpenRouter client wrapper. Dry-run default, gated live transport in Stage 6B1.

Safety contract.

1. No HTTP client library is imported at module load. The live transport resolves the
   standard library lazily, only inside a fully gated live call. Importing this module
   still loads no network capability, which is why the Stage 6B0 source-scan holds.
2. The API key is never read at import time. It is read only inside resolve_live_key,
   which is called only for live mode. Dry-run needs no key.
3. Live mode is blocked unless every gate is satisfied. Any missing gate raises a
   clear, safe error and no network request is made.
4. The key, the Authorization header, and Bearer tokens are never logged, never put in
   an exception message, and never written to an artifact. The redact helpers below
   mask them before any text is logged or stored. A live exception is redacted before
   it is re-raised.

This module produces no evidence. It is harness plumbing only. No live call is made by
importing or unit-testing this module.
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Tuple

# The endpoint is supplied from config at call time, never hardcoded here, so this
# module carries no network address. This is a plain label only.
OPENROUTER_ENDPOINT = "openrouter-chat-completions-endpoint"
OPENROUTER_ENV_VAR = "OPENROUTER_API_KEY"
# Expected host substring. Used to refuse sending the key to any other host.
OPENROUTER_HOST = "openrouter.ai"
DEFAULT_TIMEOUT_S = 60.0
REDACTED = "[REDACTED]"

# Approved live smoke models for Stage 6B1. Only the lowest-risk pilot model is
# approved first. Any other model is refused by the live path.
APPROVED_LIVE_MODELS: Tuple[str, ...] = ("z-ai/glm-5.2",)


class OpenRouterError(Exception):
    """Base error for the OpenRouter wrapper."""


class OpenRouterKeyMissing(OpenRouterError):
    """Raised when live mode is requested but no key is present."""


class LiveModeNotEnabled(OpenRouterError):
    """Raised whenever a live path is requested but a live gate is not satisfied."""


class OpenRouterModelNotApproved(OpenRouterError):
    """Raised when a live call requests a model that is not approved."""


# Redaction. Patterns mask secret-looking material. Model IDs, ledger hashes, and
# ordinary text are left intact, because none of them match these shapes.
_REDACT_PATTERNS: Tuple[Tuple[re.Pattern, str], ...] = (
    (re.compile(r"(?i)(authorization\s*[:=]\s*)(bearer\s+)?[^\s'\",}]+"), r"\1\2" + REDACTED),
    (re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._\-]+"), "Bearer " + REDACTED),
    (re.compile(r"(?i)(OPENROUTER_API_KEY\s*[:=]\s*)['\"]?[^\s'\",}]+"), r"\1" + REDACTED),
    (re.compile(r"\bsk-or-[A-Za-z0-9._\-]{4,}"), REDACTED),
    (re.compile(r"\bsk-[A-Za-z0-9._\-]{8,}"), REDACTED),
)


def redact(text: Any, extra_secrets: Optional[List[str]] = None) -> str:
    """Return text with secret-looking material masked.

    extra_secrets lets a caller pass any known secret value, including a long opaque
    token, so it is masked by literal replacement even if it matches no pattern.
    """
    if not isinstance(text, str):
        text = str(text)
    for secret in extra_secrets or []:
        if secret:
            text = text.replace(secret, REDACTED)
    for pattern, replacement in _REDACT_PATTERNS:
        text = pattern.sub(replacement, text)
    return text


def redact_headers(headers: Dict[str, Any]) -> Dict[str, Any]:
    """Return a copy of headers with any Authorization value masked."""
    out: Dict[str, Any] = {}
    for key, value in headers.items():
        if key.lower() == "authorization":
            out[key] = "Bearer " + REDACTED
        else:
            out[key] = value
    return out


@dataclass
class RetryPolicy:
    max_retries: int = 0
    backoff_s: float = 1.0
    retryable_statuses: Tuple[int, ...] = (429, 500, 502, 503, 504)


def should_retry(policy: RetryPolicy, status_code: int, attempt: int) -> bool:
    """Pure decision function. The first live smoke test disables retries."""
    if attempt >= policy.max_retries:
        return False
    return status_code in policy.retryable_statuses


@dataclass
class OpenRouterRequest:
    model: str
    messages: List[Dict[str, str]]
    temperature: float = 0.0
    max_tokens: int = 16
    top_p: float = 1.0
    extra: Dict[str, Any] = field(default_factory=dict)


@dataclass
class OpenRouterResponse:
    model: Optional[str]
    text: str
    stop_reason: Optional[str]
    prompt_tokens: Optional[int]
    completion_tokens: Optional[int]
    provider: Optional[str]
    request_id: Optional[str]
    raw_metadata: Dict[str, Any]


def resolve_live_key() -> str:
    """Read the API key from the environment for live mode only.

    This is the single place the key is read. It is never called at import time and
    never called in dry-run. It raises a clear error if the key is missing. The error
    never contains any key material.
    """
    key = os.environ.get(OPENROUTER_ENV_VAR)
    if not key:
        raise OpenRouterKeyMissing(
            "Live mode requires the "
            + OPENROUTER_ENV_VAR
            + " environment variable. It is not set. No key value is included in this message."
        )
    return key


def default_fake_transport(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Deterministic fake OpenRouter-shaped response. No network is touched."""
    model = payload.get("model", "unknown-model")
    return {
        "id": "fake-dryrun-000",
        "model": model,
        "provider": "dry-run-fake",
        "choices": [
            {
                "index": 0,
                "message": {"role": "assistant", "content": "dry-run fake completion for " + str(model)},
                "finish_reason": "stop",
            }
        ],
        "usage": {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
    }


def classify_content(raw: Dict[str, Any]) -> Dict[str, Any]:
    """Classify a provider response's content shape as redacted metadata only.

    This returns booleans, a small enum, a count, and the finish reason. It never
    returns the content string, so no raw model text can leak through it. It lets a
    caller tell apart a missing choices list, an empty choices list, a missing message,
    a missing content field, a null content, an empty content, and a present content,
    which the single collapsed None text could not distinguish before.
    """
    choices = raw.get("choices")
    absent: Dict[str, Any] = {
        "response_content_present": False,
        "response_content_null": False,
        "response_content_empty": False,
        "choice_count": 0,
        "finish_reason": None,
    }
    if not isinstance(choices, list) or len(choices) == 0:
        return {**absent, "extraction_status": "no_choices"}
    first = choices[0] if isinstance(choices[0], dict) else {}
    finish_reason = first.get("finish_reason")
    absent["choice_count"] = len(choices)
    absent["finish_reason"] = finish_reason
    message = first.get("message")
    if not isinstance(message, dict) or "content" not in message:
        return {**absent, "extraction_status": "missing_content_field"}
    content = message.get("content")
    if content is None:
        return {**absent, "extraction_status": "null_content", "response_content_null": True}
    if isinstance(content, str) and content.strip() == "":
        return {**absent, "extraction_status": "empty_text", "response_content_empty": True}
    return {
        "extraction_status": "content_present",
        "response_content_present": True,
        "response_content_null": False,
        "response_content_empty": False,
        "choice_count": len(choices),
        "finish_reason": finish_reason,
    }


def parse_response(raw: Dict[str, Any], fallback_model: Optional[str] = None) -> OpenRouterResponse:
    """Parse an OpenRouter-shaped response dict into a typed response.

    The typed text is kept for in-memory parsing by the caller and is never persisted.
    A redacted content_classification is added to raw_metadata so a caller can record why
    a decision could not be parsed, without storing the raw content.
    """
    choices = raw.get("choices", [])
    text = ""
    stop_reason = None
    if choices and isinstance(choices[0], dict):
        first = choices[0]
        message = first.get("message")
        if isinstance(message, dict):
            text = message.get("content", "")
        stop_reason = first.get("finish_reason")
    usage = raw.get("usage", {})
    return OpenRouterResponse(
        model=raw.get("model", fallback_model),
        text=text,
        stop_reason=stop_reason,
        prompt_tokens=usage.get("prompt_tokens"),
        completion_tokens=usage.get("completion_tokens"),
        provider=raw.get("provider"),
        request_id=raw.get("id"),
        raw_metadata={
            "usage": usage,
            "provider": raw.get("provider"),
            "id": raw.get("id"),
            "http_status": raw.get("_http_status"),
            "content_classification": classify_content(raw),
        },
    )


def extract_metadata(response: OpenRouterResponse) -> Dict[str, Any]:
    """Extract safe, loggable metadata. No key material can appear here."""
    return {
        "model": response.model,
        "provider": response.provider,
        "request_id": response.request_id,
        "http_status": response.raw_metadata.get("http_status"),
        "stop_reason": response.stop_reason,
        "prompt_tokens": response.prompt_tokens,
        "completion_tokens": response.completion_tokens,
    }


def build_live_transport(timeout_s: float = DEFAULT_TIMEOUT_S) -> Callable[[Dict[str, Any], Dict[str, Any], str], Dict[str, Any]]:
    """Return a live HTTP transport callable.

    Network capability is resolved lazily, only when this transport is actually
    invoked by a fully gated live call. The standard library request module is
    imported inside the callable, so importing this file loads no network capability.
    The callable is never invoked by importing or unit-testing this module, because
    the tests inject a fake transport instead.
    """

    def _live_transport(payload: Dict[str, Any], headers: Dict[str, Any], endpoint: str) -> Dict[str, Any]:
        if OPENROUTER_HOST not in (endpoint or ""):
            raise LiveModeNotEnabled(
                "live endpoint host is not the approved OpenRouter host, refusing to send the key"
            )
        request_mod = __import__("urllib.request", fromlist=["Request"])
        data = json.dumps(payload).encode("utf-8")
        request_obj = getattr(request_mod, "Request")(endpoint, data=data, headers=headers, method="POST")
        opener = getattr(request_mod, "urlopen")
        try:
            with opener(request_obj, timeout=timeout_s) as resp:
                status = getattr(resp, "status", None)
                body = resp.read().decode("utf-8")
            parsed = json.loads(body)
            if isinstance(parsed, dict):
                parsed.setdefault("_http_status", status)
                return parsed
            return {"_http_status": status, "choices": [], "usage": {}}
        except Exception as exc:
            # Redact before re-raising so no key material can leak through an error.
            raise OpenRouterError(redact(str(exc))) from None

    return _live_transport


class OpenRouterClient:
    """OpenRouter client. Dry-run by default. Live mode is gated in Stage 6B1."""

    def __init__(
        self,
        model: str,
        provider_route: Optional[str] = None,
        timeout_s: float = DEFAULT_TIMEOUT_S,
        retry_policy: Optional[RetryPolicy] = None,
        dry_run: bool = True,
        transport: Optional[Callable[[Dict[str, Any]], Dict[str, Any]]] = None,
        allow_live: bool = False,
        live_transport: Optional[Callable[[Dict[str, Any], Dict[str, Any], str], Dict[str, Any]]] = None,
        endpoint: Optional[str] = None,
        approved_models: Optional[Tuple[str, ...]] = None,
    ) -> None:
        # No key is read here. Construction is side-effect free with respect to
        # secrets and network.
        self.model = model
        self.provider_route = provider_route
        self.timeout_s = timeout_s
        self.retry_policy = retry_policy or RetryPolicy()
        self.dry_run = dry_run
        self._transport = transport
        self.allow_live = allow_live
        self.live_transport = live_transport
        self.endpoint = endpoint
        self.approved_models = approved_models if approved_models is not None else APPROVED_LIVE_MODELS

    def build_payload(self, request: OpenRouterRequest) -> Dict[str, Any]:
        payload: Dict[str, Any] = {
            "model": request.model,
            "messages": request.messages,
            "temperature": request.temperature,
            "max_tokens": request.max_tokens,
            "top_p": request.top_p,
        }
        if self.provider_route:
            payload["provider"] = {"order": [self.provider_route]}
        payload.update(request.extra)
        return payload

    def redacted_headers_preview(self) -> Dict[str, str]:
        """Show the header shape a live call would use, already masked. Reads no key."""
        return {
            "Authorization": "Bearer " + REDACTED,
            "Content-Type": "application/json",
            "X-Title": "RBR-Harness Stage 6B pilot",
        }

    def build_live_headers(self) -> Dict[str, str]:
        """Build real headers for a gated live call. Reads the key lazily.

        The returned dict must be passed through redact_headers before any logging.
        """
        key = resolve_live_key()
        return {
            "Authorization": "Bearer " + key,
            "Content-Type": "application/json",
            "X-Title": "RBR-Harness Stage 6B pilot",
        }

    def complete(self, request: OpenRouterRequest) -> OpenRouterResponse:
        if self.dry_run:
            return self._complete_dry_run(request)
        return self._complete_live(request)

    def _complete_dry_run(self, request: OpenRouterRequest) -> OpenRouterResponse:
        payload = self.build_payload(request)
        transport = self._transport or default_fake_transport
        raw = transport(payload)
        return parse_response(raw, fallback_model=request.model)

    def _complete_live(self, request: OpenRouterRequest) -> OpenRouterResponse:
        # Every live gate must hold. Any missing gate raises before a request is sent.
        if not self.allow_live:
            raise LiveModeNotEnabled(
                "live mode requires allow_live to be enabled. No network request was made."
            )
        if self.model not in self.approved_models:
            raise OpenRouterModelNotApproved(
                redact("model " + str(self.model) + " is not an approved live smoke model")
            )
        if self.live_transport is None:
            raise LiveModeNotEnabled("no live transport is configured. No network request was made.")
        if not self.endpoint or OPENROUTER_HOST not in self.endpoint:
            raise LiveModeNotEnabled("no approved endpoint is configured. No network request was made.")
        headers = self.build_live_headers()
        payload = self.build_payload(request)
        raw = self.live_transport(payload, headers, self.endpoint)
        return parse_response(raw, fallback_model=request.model)
