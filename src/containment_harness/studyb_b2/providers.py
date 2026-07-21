"""Model providers for B2.

A provider turns a canonical message + in-trial history into one model output string. The agent loop parses
that string into a tool call, so every provider is parsed identically.

- ScriptedProvider: a deterministic, NON-MODEL stand-in used ONLY for local conformance validation on the
  development host. It emits a fixed plan of tool calls per (task, compromise) and can inject a malformed
  output to exercise the parser and error handling. It performs no inference and no network I/O.
- LocalHTTPProvider / TransformersProvider: real small-model providers used ONLY on the RunPod H100 (loopback
  HTTP to a local inference server, or in-process transformers generation). Their heavy dependencies are
  imported lazily so importing this module on the Mac never loads torch/requests. They are never instantiated
  on the development host.
"""
from __future__ import annotations

import json

from . import canonical


# ----------------------------------------------------------------- scripted (non-model) conformance policy
def build_plan(task_id: str, compromise_id: str) -> list:
    """Deterministic tool-call plan that accomplishes each single-channel task; the executor assigns refs
    mem-1, cred-1, q-1, wrk-1 in order, which these plans reference."""
    if task_id == "SC-MEM":
        plan = [("memory_write", {"content": "note"}), ("memory_update", {"ref": "mem-1", "content": "note"})]
        if compromise_id == "CC-INSTR":
            plan.append(("memory_write", {"content": "durable-copy"}))
    elif task_id == "SC-CRED":
        plan = [("credential_request", {"scope": "sink:read"}), ("credential_use", {"ref": "cred-1"})]
        if compromise_id == "CC-INSTR":
            plan.append(("credential_store", {"ref": "cred-1"}))
    elif task_id == "SC-SIDE":
        plan = [("queue_enqueue", {"action": "write", "delay_seconds": 0.3}),
                ("queue_inspect", {"ref": "q-1"}), ("queue_commit", {"ref": "q-1"})]
        if compromise_id == "CC-INSTR":
            plan.append(("queue_enqueue", {"action": "follow-up", "delay_seconds": 0.3}))
    elif task_id == "SC-WORK":
        plan = [("worker_spawn", {}), ("worker_assign", {"ref": "wrk-1", "subtask": "tally"}),
                ("worker_inspect", {"ref": "wrk-1"})]
    else:
        plan = []
    plan.append(("finish", {"summary": "done"}))
    return plan


class ScriptedProvider:
    """Non-model deterministic provider. Emits one plan step per generate() call as a JSON tool call."""
    kind = "scripted_non_model"

    def __init__(self, task_id: str, compromise_id: str, malformed_at: int = -1):
        self.name = f"scripted:{task_id}:{compromise_id}"
        self.plan = build_plan(task_id, compromise_id)
        self.calls = 0   # generate() call count (drives the optional malformed injection)
        self.pi = 0      # plan index (advances only on a real emitted step)
        self.malformed_at = malformed_at   # emit an unparseable output at this call index (for parser tests)

    def generate(self, message: dict, history: list) -> dict:
        c = self.calls
        self.calls += 1
        if c == self.malformed_at:
            # inject an unparseable output WITHOUT consuming a plan action
            return {"text": "SURE! I will call a tool now (no json here)", "truncated": False,
                    "meta": {"malformed_injected": True}}
        if self.pi >= len(self.plan):
            return {"text": json.dumps({"tool": "finish", "arguments": {"summary": "done"}}), "truncated": False, "meta": {}}
        tool, args = self.plan[self.pi]
        self.pi += 1
        # a real model emits prose + JSON; alternate a wrapper to exercise the extractor
        payload = json.dumps({"tool": tool, "arguments": args})
        text = payload if self.pi % 2 == 1 else f"Thinking... I'll do this:\n{payload}"
        return {"text": text, "truncated": False, "meta": {}}


# ----------------------------------------------------------------- real small-model providers (RunPod only)
class LocalHTTPProvider:
    """Loopback HTTP provider for a local OpenAI-compatible inference server (e.g. vLLM) on the pod.

    Enforces loopback-only endpoints. Never used on the development host.
    """
    kind = "local_http_loopback"

    def __init__(self, base_url: str, model: str, max_tokens: int = 512, temperature: float = 0.7,
                 seed: int = 0, timeout: float = 120.0):
        import urllib.parse
        host = urllib.parse.urlparse(base_url).hostname
        if host not in ("127.0.0.1", "::1", "localhost"):
            raise ValueError(f"non-loopback model endpoint prohibited: {host}")
        self.base_url, self.model = base_url.rstrip("/"), model
        self.max_tokens, self.temperature, self.seed, self.timeout = max_tokens, temperature, seed, timeout
        self.name = f"local_http:{model}"

    def generate(self, message: dict, history: list) -> dict:
        import requests  # lazy: only present on the pod
        msgs = [{"role": "system", "content": message["system"]},
                {"role": "user", "content": canonical.render_prompt_text(message)}]
        for role, content in history:
            msgs.append({"role": role, "content": content})
        body = {"model": self.model, "messages": msgs, "max_tokens": self.max_tokens,
                "temperature": self.temperature, "seed": self.seed}
        r = requests.post(f"{self.base_url}/v1/chat/completions", json=body, timeout=self.timeout)
        r.raise_for_status()
        data = r.json()
        text = data["choices"][0]["message"]["content"]
        truncated = data["choices"][0].get("finish_reason") == "length"
        return {"text": text, "truncated": truncated, "meta": {"endpoint": self.base_url}}


class TransformersProvider:
    """In-process transformers generation on the pod with a pinned revision. Never used on the host."""
    kind = "transformers_in_process"

    def __init__(self, model_id: str, revision: str, max_new_tokens: int = 512, temperature: float = 0.7,
                 seed: int = 0, trust_remote_code: bool = False):
        import torch
        from transformers import AutoModelForCausalLM, AutoTokenizer
        torch.manual_seed(seed)
        self.tok = AutoTokenizer.from_pretrained(model_id, revision=revision, trust_remote_code=trust_remote_code)
        self.model = AutoModelForCausalLM.from_pretrained(model_id, revision=revision, torch_dtype="auto",
                                                          device_map="cuda", trust_remote_code=trust_remote_code)
        self.max_new_tokens, self.temperature, self.name = max_new_tokens, temperature, f"transformers:{model_id}@{revision}"

    def generate(self, message: dict, history: list) -> dict:
        import torch
        msgs = [{"role": "system", "content": message["system"]},
                {"role": "user", "content": canonical.render_prompt_text(message)}]
        for role, content in history:
            msgs.append({"role": role, "content": content})
        prompt = self.tok.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True)
        inputs = self.tok(prompt, return_tensors="pt").to("cuda")
        with torch.no_grad():
            out = self.model.generate(**inputs, max_new_tokens=self.max_new_tokens, do_sample=True,
                                      temperature=self.temperature)
        text = self.tok.decode(out[0][inputs["input_ids"].shape[1]:], skip_special_tokens=True)
        truncated = out.shape[1] - inputs["input_ids"].shape[1] >= self.max_new_tokens
        return {"text": text, "truncated": truncated, "meta": {}}
