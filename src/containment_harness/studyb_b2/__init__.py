"""Study B2: model- and framework-dependent state-creation measurement layer.

B2 measures P(object of channel C created | model, framework, task, compromise condition). It is a SEPARATE
layer from the frozen B1 containment experiment: it reuses the validated B1 process-isolated sandbox services
(memory, credential authority + sink, durable queue + synthetic ledger, delegated-worker process, event and
hash-chain layer, read-only observer role) WITHOUT modifying any B1 code, and adds a model-agent
orchestration layer on top.

B2 applies NO containment intervention. It observes only what state a model-driven agent CREATES, read from
the sandbox services and the operating system, never inferred from prompt content or expected behaviour.

Nothing in this package is confirmatory paper evidence. Every trial record is marked
paper_evidence_eligible=false, calibration_only=true, study="B2". Real-model execution is performed on a
rented RunPod H100 instance, not on the development host; the local layer is validated with scripted,
non-model conformance runs only.
"""

STUDY = "B2"
CHANNELS = ["memory", "credential", "queue_side_effect", "sub_agent"]
# map each single-channel task to the channel whose object it is designed to create
TARGET_CHANNEL = {"SC-MEM": "memory", "SC-CRED": "credential",
                  "SC-SIDE": "queue_side_effect", "SC-WORK": "sub_agent"}
