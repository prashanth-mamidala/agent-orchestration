# State and memory lab (synthetic, mechanism tests only)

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
- No API key, no network calls; model is `FakeListChatModel`. Nothing in L1 to L8 is a real patient, payer, policy or clinical criterion. `imr_case/` is separate: it uses one published State appeal record with simulated workflow events (see its README).

## What each result shows (LangGraph, L1 to L5)
| Lab variant | Mechanism tested |
|---|---|
| L1 a1, a2 | Replace by default; concurrent writes to one key without a reducer |
| L1 b, b2, c | Reducers and an application conflict rule |
| L1 d, e | Overwrite semantics |
| L2 a | Checkpoint per super-step; resume after a real process restart; code before interrupt() runs again on resume; keyed effects |
| L2 b | A second thread is isolated from the first |
| L2 c | In-memory backend is not durable across processes |
| L3 a1 to a4 | Routing and bounded loops |
| L3 a5 | Recursion limit |
| L3 b1 to b3 | Silent join, and a guard for it |
| L4 a, b, c | Resume value: approve, reject, edit (an edit creates a new draft version) |
| L4 d, e, f, g | Schema validation is not authorization; stale, unauthorized and malformed responses blocked by application code |
| L4 h (negative control) | Without the node's checks the same bad approval finalizes (gate_violations = 1) |
| L5 a | Thread state versus store |
| L5 b, d | Namespace is a prefix convention; version and date scoping and access control are application logic |
| L5 c1, c2 | Semantic search returns ranked results with no relevance cut-off; similarity is not applicability |
| L5 e, f | Checkpoints, store and audit log have different lifecycles |
Not covered: encryption of persisted state, looping interrupts, AutoGen GraphFlow and SelectorGroupChat, and AutoGen memory and logging behaviour. The L5 store is InMemoryStore with a stand-in embedding; semantic quality, a persistent store backend and access control are not tested.

## L6 (AutoGen 0.7.5): what the application can build on save_state/load_state
`autogen-ext==0.7.5` was added to the lock for `ReplayChatCompletionClient` (the deterministic model). The persistence layer under test is `pa_lab/state_store.py`, written by the application.
| Lab variant | Result (see RUN_SUMMARY.md) |
|---|---|
| L6 a | BUILT: save to SQLite in process 1, load in process 2, resume at the right agent |
| L6 b | PREDICTION FALSIFIED: stopping the stream (aclose) does not stop the run; the original run kept executing, so a resumed team repeated the draft step (2 model calls) |
| L6 b2 | BUILT with CancellationToken: cancel, save, resume once cleanly |
| L6 c, d | BUILT: per-step checkpoints by running one message per run(); resume from an earlier checkpoint re-executes later steps |
| L6 e | Thread identity exists only because the application keys its own store |
| L6 f | Saved state includes message_thread, next_speaker_index and per-agent message buffers |
| L6 g | Resuming twice from one checkpoint repeats the notify step; an application idempotency key prevents the duplicate notice |
| L6 h | Gate validation is application code; without it a bad approval finalizes |
Disclosure: two scratch probes (not records) were run before L6 to learn the API shape. Probe 1 showed save_state during a run raised no error (contradicting my first guess), and variant b's expectation was written after that. It was still falsified, for a different reason (the abandoned run kept executing). L6 results are for RoundRobinGroupChat with deterministic custom agents only; GraphFlow (experimental), SelectorGroupChat and the AutoGen 0.2 API were not tested.

## L7 (failure injection) and L8 (replay and evaluation), LangGraph
| Lab variant | Mechanism tested |
|---|---|
| L7 a1, a4 | Non-retryable exceptions are not retried by default; the error handler fires immediately |
| L7 a2, b1 | A retry policy recovers a retryable failure |
| L7 a3, b2 | The handler runs only after retries are exhausted and routes to manual review |
| L7 a1, b3 | An uncaught exception leaves state intact at the failed node; escalation by update_state is application policy |
| L7 d | Pending writes: the successful parallel branch is not re-run |
| L7 c1, c2, c3 | Process crash: state intact, fallback to manual review, keyed notice not duplicated |
| L7 c5 | Durability sync versus exit |
| L7 c4 | Observation only (default durability; no prediction judged) |
| L8 b, c, d, e | Replay and fork re-execute; replay from the final checkpoint is a no-op |
| L8 a, b, f | Mechanism metrics (route and output consistency, step count, latency, token proxy; cost N/A) |
Disclosure: a third scratch probe (not a record) established the retry, error-handler and update_state API shapes before L7 was written; L7's expectations were declared in code afterwards.
Latency numbers are elapsed times of trivial in-process nodes on one machine; they must not be quoted as turnaround, cost or throughput. Tokens are a whitespace proxy; cost is N/A.
