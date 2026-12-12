# Chapter 5 lab (synthetic, mechanism tests only)

Run from this folder with the pinned environment:

    uv venv --python 3.12 .venv-l1l3
    uv pip install --python .venv-l1l3/bin/python -r requirements.lock pytest
    .venv-l1l3/bin/python -m pytest tests -q
    .venv-l1l3/bin/python -m experiments.l1_state_reducers
    .venv-l1l3/bin/python -m experiments.l2_checkpoint_resume
    .venv-l1l3/bin/python -m experiments.l3_routing_cycles
    .venv-l1l3/bin/python -m experiments.l4_human_gate
    .venv-l1l3/bin/python -m experiments.l5_memory
    .venv-l1l3/bin/python -m experiments.l6_autogen_resume
    .venv-l1l3/bin/python -m experiments.l7_failure_injection
    .venv-l1l3/bin/python -m experiments.l8_replay_metrics
    .venv-l1l3/bin/python summarize_runs.py     # writes RUN_SUMMARY.md

- `pa_lab/`: fictional fixtures, pure reducers, run-record writer. `experiments/`: L1 to L8. `runs/`: one JSON record per run (the record is the log of record) plus `L1.log` to `L5.log` (UTC; only L1 writes a log line, the others are empty by design). `runs/superseded/`: earlier runs on older code (first L1 run had a log timestamp mislabeled as UTC; fixed).
- Every variant declares its expectation in code before it runs. A missed expectation is recorded, not hidden.
- No API key, no network calls; model is `FakeListChatModel`. Nothing here is a real patient, payer, policy or clinical criterion.

## Which matrix rows each result bears on (research/08_evidence_matrix_section3.md)
| Lab variant | Matrix rows |
|---|---|
| L1 a1, a2 | S3-09 (replace by default; concurrent writes without a reducer) |
| L1 b, b2, c | S3-08, S3-10 (reducers, application conflict rule) |
| L1 d, e | S3-10 (Overwrite) |
| L2 a | S3-14, S3-15, S3-19, S3-24, S3-25 |
| L2 b | S3-19, S3-20 |
| L2 c | S3-14 (in-memory backend not durable across processes) |
| L3 a1 to a4 | S3-11 (routing, loops) |
| L3 a5 | S3-12 (recursion limit) |
| L3 b1 to b3 | S3-13 (silent join) |
| L4 a, b, c | S3-24, S3-25, S3-26 (resume value, edit creates a new version) |
| L4 d, e, f, g | S3-26 (schema validation is not authorization; stale, unauthorized and malformed responses blocked by application code) |
| L4 h (negative control) | S3-26 (without the node's checks the same bad approval finalizes: gate_violations = 1) |
| L5 a | S3-19, S3-23 (thread state vs store) |
| L5 b, d | S3-21 (namespace is a prefix convention; version and date scoping and access control are application logic) |
| L5 c1, c2 | S3-22 (semantic search returns ranked results with no relevance cut-off; similarity is not applicability) |
| L5 e, f | S3-14, S3-18; audit-record separation (checkpoints, store and audit log have different lifecycles) |
Not yet covered: durability modes (S3-16), encryption (S3-17), time travel (S3-28, S3-29), retry policy and error handler (S3-30), failure injection (L7), replay and evaluation metrics (L8), AutoGen (L6). The L5 store is InMemoryStore with a stand-in embedding; semantic quality, a persistent store backend and access control are not tested.

## L6 (AutoGen 0.7.5): what the application can build on save_state/load_state
`autogen-ext==0.7.5` was added to the lock for `ReplayChatCompletionClient` (the deterministic model). The persistence layer under test is `pa_lab/state_store.py`, written by the application.
| Lab variant | Result (see RUN_SUMMARY.md) | Matrix 09 rows it bears on |
|---|---|---|
| L6 a | BUILT: save to SQLite in process 1, load in process 2, resume at the right agent | S4-08, S4-32 |
| L6 b | PREDICTION FALSIFIED: stopping the stream (aclose) does not stop the run; the original run kept executing, so a resumed team repeated the draft step (2 model calls) | S4-08 |
| L6 b2 | BUILT with CancellationToken: cancel, save, resume once cleanly | S4-08 |
| L6 c, d | BUILT: per-step checkpoints by running one message per run(); resume from an earlier checkpoint re-executes later steps | S4-08, S4-32 |
| L6 e | Thread identity exists only because the application keys its own store | S4-33 |
| L6 f | Saved state includes message_thread, next_speaker_index and per-agent message buffers | S4-08 |
| L6 g | Resuming twice from one checkpoint repeats the notify step; an application idempotency key prevents the duplicate notice | S4-36 (idempotent not documented) |
| L6 h | Gate validation is application code; without it a bad approval finalizes | S4-12 |
Disclosure: two scratch probes (not records) were run before L6 to learn the API shape. Probe 1 showed save_state during a run raised no error (contradicting my first guess), and variant b's expectation was written after that. It was still falsified, for a different reason (the abandoned run kept executing). L6 results are for RoundRobinGroupChat with deterministic custom agents only; GraphFlow (experimental), SelectorGroupChat and the AutoGen 0.2 API were not tested.

## L7 (failure injection) and L8 (replay and evaluation): LangGraph rows they bear on (research/08)
| Lab variant | Matrix rows |
|---|---|
| L7 a1, a4 | S3-30 (non-retryable exceptions are not retried by default; the handler fires immediately), S3-12 context |
| L7 a2, b1 | S3-30 (retry policy recovers a retryable failure) |
| L7 a3, b2 | S3-30 (handler runs only after retries are exhausted and routes to manual review) |
| L7 a1, b3 | uncaught exception leaves state intact at the failed node; escalation by update_state is application policy |
| L7 d | S3-15 (pending writes: the successful parallel branch is not re-run) |
| L7 c1, c2, c3 | process crash: state intact, fallback to manual review, keyed notice not duplicated; S3-24/S3-25 (idempotency) |
| L7 c5 | S3-16 (durability sync vs exit) |
| L7 c4 | S3-16 observation only (default durability; no prediction judged) |
| L8 b, c, d, e | S3-28, S3-29 (replay and fork re-execute; replay from the final checkpoint is a no-op) |
| L8 a, b, f | Table 3 mechanism metrics (route and output consistency, step count, latency, token proxy; cost N/A) |
Disclosure: a third scratch probe (not a record) established the retry, error-handler and update_state API shapes before L7 was written; L7's expectations were declared in code afterwards.
Latency numbers are elapsed times of trivial in-process nodes on one machine; they must not be quoted as turnaround, cost or throughput. Tokens are a whitespace proxy; cost is N/A.
