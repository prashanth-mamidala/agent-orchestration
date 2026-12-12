# Lab run summary: L1 to L8 (mechanism tests on synthetic data)

- Code version (SHA-256 prefix over lab source files; no git repository here): `5a519c7e8b4ad09a`
- Python 3.12.14; platform macOS-15.6.1-arm64-arm-64bit
- Dependencies: langgraph 1.3.1, langchain 1.5.3, langchain-core 1.9.3, langgraph-checkpoint 4.3.2, langgraph-checkpoint-sqlite 3.1.3, langgraph-prebuilt 1.1.3, langsmith 0.16.10, autogen-agentchat 0.7.5, autogen-core 0.7.5, autogen-ext 0.7.5
- Environment: fresh virtual environment `lab/.venv-l1l3` created 11 Dec 2026 from `lab/requirements.lock` (the earlier `lab/.venv` was created 10 Dec 2026).
- Model: `FakeListChatModel` (deterministic, no API key, no network). No real patient, payer or employer data.
- Lab results support mechanism claims only; they say nothing about real turnaround, denial rates or reviewer agreement.
- Records: 61 (earlier runs on older code are kept in `runs/superseded/`).

## L1
### a1_sequential_no_reducer: expectation met
- Run ID / date (UTC): `L1-a1_sequential_no_reducer-20261211T161455-0bc11e` / 2026-12-11T16:14:55+00:00
- Configuration: `{"reducer": null, "topology": "sequential"}`
- Synthetic input: `{"case_id": "CASE-0001"}`
- Expected (declared before the run): Sequential writes to a key without a reducer: the later write replaces the earlier (docs, S3-09). Final eligibility == 'unknown'.
- Observed: ok: {'case_id': 'CASE-0001', 'eligibility': 'unknown'}
- Log location: `/Users/pmamidala/Desktop/Chapter5/lab/runs/L1-a1_sequential_no_reducer-20261211T161455-0bc11e.json`
- Failure or limit: Synthetic two- and three-node graphs with deterministic nodes; proves mechanism behaviour in this pinned version only.

### a2_parallel_no_reducer: expectation met
- Run ID / date (UTC): `L1-a2_parallel_no_reducer-20261211T161455-099011` / 2026-12-11T16:14:55+00:00
- Configuration: `{"reducer": null, "topology": "parallel fan-out from START"}`
- Synthetic input: `{"case_id": "CASE-0001"}`
- Expected (declared before the run): Two parallel nodes write different values to the same key with no reducer. Docs passages read say only 'replace' (S3-09); prior knowledge of LangGraph channels predicts InvalidUpdateError. Predicted: InvalidUpdateError.
- Observed: error: InvalidUpdateError: At key 'eligibility': Can receive only one value per step. Use an Annotated key to handle multiple values.
For troubleshooting, visit: https://docs.langchain.com/oss/python/langgraph/errors/INVALID_CONCURRENT_GRAPH_UPDATE
- Log location: `/Users/pmamidala/Desktop/Chapter5/lab/runs/L1-a2_parallel_no_reducer-20261211T161455-099011.json`
- Failure or limit: Synthetic two- and three-node graphs with deterministic nodes; proves mechanism behaviour in this pinned version only.

### b2_merge_order_stability: expectation met
- Run ID / date (UTC): `L1-b2_merge_order_stability-20261211T161455-043d24` / 2026-12-11T16:14:55+00:00
- Configuration: `{"repeats": 10, "reducer": "pa_lab.reducers.dedupe_append"}`
- Synthetic input: `{"case_id": "CASE-0001"}`
- Expected (declared before the run): Merge order of parallel reducer updates is recorded over 10 identical runs. Predicted: one distinct ordering (deterministic scheduling); if more than one appears, the merge order must not be relied on.
- Observed: 1 distinct ordering(s) in 10 runs: [('EV-NOTE', 'EV-PT-LOG', 'EV-IMAGING-ORDER')]
- Log location: `/Users/pmamidala/Desktop/Chapter5/lab/runs/L1-b2_merge_order_stability-20261211T161455-043d24.json`
- Failure or limit: Synthetic two- and three-node graphs with deterministic nodes; proves mechanism behaviour in this pinned version only. Same process, same machine; says nothing about order across versions or under real concurrency.

### b_parallel_reducer_merge: expectation met
- Run ID / date (UTC): `L1-b_parallel_reducer_merge-20261211T161455-f375f5` / 2026-12-11T16:14:55+00:00
- Configuration: `{"reducer": "pa_lab.reducers.dedupe_append"}`
- Synthetic input: `{"case_id": "CASE-0001"}`
- Expected (declared before the run): Two parallel evidence nodes append overlapping IDs through dedupe_append. Final set == {EV-NOTE, EV-IMAGING-ORDER, EV-PT-LOG}, no duplicates. Order is recorded, not predicted.
- Observed: ok: evidence_ids=['EV-NOTE', 'EV-PT-LOG', 'EV-IMAGING-ORDER']
- Log location: `/Users/pmamidala/Desktop/Chapter5/lab/runs/L1-b_parallel_reducer_merge-20261211T161455-f375f5.json`
- Failure or limit: Synthetic two- and three-node graphs with deterministic nodes; proves mechanism behaviour in this pinned version only.

### c_authoritative_conflict_rule: expectation met
- Run ID / date (UTC): `L1-c_authoritative_conflict_rule-20261211T161455-17bbaa` / 2026-12-11T16:14:55+00:00
- Configuration: `{"reducer": "pa_lab.reducers.resolve_authoritative", "log": "runs/L1.log"}`
- Synthetic input: `{"case_id": "CASE-0001"}`
- Expected (declared before the run): Application-defined conflict rule: contradictory authoritative eligibility values merge to CONFLICT (no silent overwrite); a gate node then sets status=manual_review and appends an audit entry; the conflict is also logged.
- Observed: ok: {'case_id': 'CASE-0001', 'eligibility': 'CONFLICT', 'status': 'manual_review', 'audit': ['eligibility conflict: routed to manual review']}
- Log location: `/Users/pmamidala/Desktop/Chapter5/lab/runs/L1-c_authoritative_conflict_rule-20261211T161455-17bbaa.json`
- Failure or limit: Synthetic two- and three-node graphs with deterministic nodes; proves mechanism behaviour in this pinned version only.

### d_two_overwrites: expectation met
- Run ID / date (UTC): `L1-d_two_overwrites-20261211T161455-5c1cad` / 2026-12-11T16:14:55+00:00
- Configuration: `{"reducer": "operator.add", "writes": "Overwrite x2"}`
- Synthetic input: `{"initial_state": "empty (no fields set)"}`
- Expected (declared before the run): Two parallel nodes both return Overwrite for the same key in one super-step: InvalidUpdateError (docs, S3-10).
- Observed: error: InvalidUpdateError: Can receive only one Overwrite value per super-step.
For troubleshooting, visit: https://docs.langchain.com/oss/python/langgraph/errors/INVALID_CONCURRENT_GRAPH_UPDATE
- Log location: `/Users/pmamidala/Desktop/Chapter5/lab/runs/L1-d_two_overwrites-20261211T161455-5c1cad.json`
- Failure or limit: Synthetic two- and three-node graphs with deterministic nodes; proves mechanism behaviour in this pinned version only.

### e_overwrite_vs_regular: expectation met
- Run ID / date (UTC): `L1-e_overwrite_vs_regular-20261211T161455-6fedc3` / 2026-12-11T16:14:55+00:00
- Configuration: `{"reducer": "operator.add", "writes": "Overwrite + regular"}`
- Synthetic input: `{"initial_state": "empty (no fields set)"}`
- Expected (declared before the run): One Overwrite plus one regular update on the same key in one super-step: docs say Overwrite discards the regular update, so notes == ['from overwrite'] (S3-10).
- Observed: ok: {'notes': ['from overwrite']}
- Log location: `/Users/pmamidala/Desktop/Chapter5/lab/runs/L1-e_overwrite_vs_regular-20261211T161455-6fedc3.json`
- Failure or limit: Synthetic two- and three-node graphs with deterministic nodes; proves mechanism behaviour in this pinned version only.

## L2
### a_sqlite_process_restart: expectation met
- Run ID / date (UTC): `L2-a_sqlite_process_restart-20261211T161458-09da67` / 2026-12-11T16:14:58+00:00
- Configuration: `{"backend": "SqliteSaver (file)", "thread_id": "thread-case-0001", "durability": "default", "model": "FakeListChatModel"}`
- Synthetic input: `{"case_id": "CASE-0001", "resume_value": {"decision": "approve", "reviewer": "reviewer-001", "draft_version": 1}}`
- Expected (declared before the run): SQLite backend, two OS processes. Process 1 runs to the interrupt. Process 2 (new PID, new saver on the same file) sees next=['human_review'] with prior checkpoints intact, resumes, finishes. Model called once in total; keyed notice sent once; the non-idempotent ticket effect appears twice (re-execution).
- Observed: {"p1": {"phase": "start", "pid": 51483, "interrupted": true, "after": {"pid": 51483, "next": ["human_review"], "values_keys": ["audit", "case_id", "draft", "draft_version", "eligibility"], "audit": ["intake", "eligibility", "draft"], "n_checkpoints": 5, "checkpoint_ids": ["1f1f57e0-2037-63de-8003-d65b2a611c44", "1f1f57e0-2031-6952-8002-03835c033849", "1f1f57e0-2030-69d0-8001-7e330393d75e", "1f1f57e0-202d-6cd0-8000-82d6d0abfd29", "1f1f57e0-202c-6952-bfff-b16f2e5b09ce"]}}, "p2": {"phase": "resume", "pid": 51484, "before": {"pid": 51484, "next": ["human_review"], "values_keys": ["audit", "case_id", "draft", "draft_version", "eligibility"], "audit": ["intake", "eligibility", "draft"], "n_checkpo …(full text in the JSON record)
- Log location: `/Users/pmamidala/Desktop/Chapter5/lab/runs/L2-a_sqlite_process_restart-20261211T161458-09da67.json`
- Failure or limit: Single synthetic case, SQLite file backend and in-memory backend, local machine; says nothing about Postgres, scale or real latency.

### b_other_thread_isolated: expectation met
- Run ID / date (UTC): `L2-b_other_thread_isolated-20261211T161500-5b399b` / 2026-12-11T16:15:00+00:00
- Configuration: `{"backend": "SqliteSaver (file)", "probe_thread": "thread-OTHER"}`
- Synthetic input: `{"case_id": "CASE-0001"}`
- Expected (declared before the run): A different thread_id on the same SQLite file sees no state (empty values, no next node): thread identity isolates cases.
- Observed: {"phase": "probe", "pid": 51488, "after": {"pid": 51488, "next": [], "values_keys": [], "audit": [], "n_checkpoints": 0, "checkpoint_ids": []}}
- Log location: `/Users/pmamidala/Desktop/Chapter5/lab/runs/L2-b_other_thread_isolated-20261211T161500-5b399b.json`
- Failure or limit: Single synthetic case, SQLite file backend and in-memory backend, local machine; says nothing about Postgres, scale or real latency.

### c_inmemory_not_durable: expectation met
- Run ID / date (UTC): `L2-c_inmemory_not_durable-20261211T161502-566f57` / 2026-12-11T16:15:02+00:00
- Configuration: `{"backend": "InMemorySaver", "thread_id": "thread-case-0001"}`
- Synthetic input: `{"case_id": "CASE-0001"}`
- Expected (declared before the run): InMemorySaver does not survive a process restart: process 2 sees no state for the same thread_id.
- Observed: {"p1": {"phase": "start", "pid": 51489, "interrupted": true, "after": {"pid": 51489, "next": ["human_review"], "values_keys": ["audit", "case_id", "draft", "draft_version", "eligibility"], "audit": ["intake", "eligibility", "draft"], "n_checkpoints": 5, "checkpoint_ids": ["1f1f57e0-44d5-62ea-8003-211ccfb69b60", "1f1f57e0-44cf-6eda-8002-98240417067a", "1f1f57e0-44cf-6372-8001-a878450104f5", "1f1f57e0-44ce-66d4-8000-c5b9e4a40866", "1f1f57e0-44cd-682e-bfff-19e26920bc2f"]}}, "p2": {"phase": "probe", "pid": 51490, "after": {"pid": 51490, "next": [], "values_keys": [], "audit": [], "n_checkpoints": 0, "checkpoint_ids": []}}}
- Log location: `/Users/pmamidala/Desktop/Chapter5/lab/runs/L2-c_inmemory_not_durable-20261211T161502-566f57.json`
- Failure or limit: Single synthetic case, SQLite file backend and in-memory backend, local machine; says nothing about Postgres, scale or real latency.

## L3
### a1_complete_evidence: expectation met
- Run ID / date (UTC): `L3-a1_complete_evidence-20261211T161503-e67db2` / 2026-12-11T16:15:03+00:00
- Configuration: `{"max_retries": 3, "supply_at": null, "recursion_limit": 25}`
- Synthetic input: `{"case_id": "CASE-0001", "initial_evidence": ["EV-NOTE", "EV-PT-LOG", "EV-IMAGING-ORDER"], "required": ["EV-NOTE", "EV-PT-LOG", "EV-IMAGING-ORDER"]}`
- Expected (declared before the run): Complete evidence: path check -> draft; retries 0; status drafted.
- Observed: ok: {'case_id': 'CASE-0001', 'evidence_ids': ['EV-NOTE', 'EV-PT-LOG', 'EV-IMAGING-ORDER'], 'missing': [], 'status': 'drafted', 'trace': ['check', 'draft']}
- Log location: `/Users/pmamidala/Desktop/Chapter5/lab/runs/L3-a1_complete_evidence-20261211T161503-e67db2.json`
- Failure or limit: Deterministic synthetic fixtures; evidence arrival is scripted. Proves routing and loop mechanics in this pinned version only.

### a2_supplied_on_second_request: expectation met
- Run ID / date (UTC): `L3-a2_supplied_on_second_request-20261211T161503-3888ce` / 2026-12-11T16:15:03+00:00
- Configuration: `{"max_retries": 3, "supply_at": 2, "recursion_limit": 25}`
- Synthetic input: `{"case_id": "CASE-0001", "initial_evidence": ["EV-NOTE", "EV-IMAGING-ORDER"], "required": ["EV-NOTE", "EV-PT-LOG", "EV-IMAGING-ORDER"]}`
- Expected (declared before the run): Missing evidence arrives on request 2 (limit 3): check,request#1,check,request#2,check,draft; retries 2; status drafted.
- Observed: ok: {'case_id': 'CASE-0001', 'evidence_ids': ['EV-NOTE', 'EV-IMAGING-ORDER', 'EV-PT-LOG'], 'missing': [], 'retries': 2, 'status': 'drafted', 'trace': ['check', 'request#1', 'check', 'request#2', 'check', 'draft']}
- Log location: `/Users/pmamidala/Desktop/Chapter5/lab/runs/L3-a2_supplied_on_second_request-20261211T161503-3888ce.json`
- Failure or limit: Deterministic synthetic fixtures; evidence arrival is scripted. Proves routing and loop mechanics in this pinned version only.

### a3_supplied_at_limit: expectation met
- Run ID / date (UTC): `L3-a3_supplied_at_limit-20261211T161503-48c001` / 2026-12-11T16:15:03+00:00
- Configuration: `{"max_retries": 3, "supply_at": 3, "recursion_limit": 25}`
- Synthetic input: `{"case_id": "CASE-0001", "initial_evidence": ["EV-NOTE", "EV-IMAGING-ORDER"], "required": ["EV-NOTE", "EV-PT-LOG", "EV-IMAGING-ORDER"]}`
- Expected (declared before the run): Evidence arrives on request 3, exactly the limit: loop ends in draft, not manual_review; retries 3.
- Observed: ok: {'case_id': 'CASE-0001', 'evidence_ids': ['EV-NOTE', 'EV-IMAGING-ORDER', 'EV-PT-LOG'], 'missing': [], 'retries': 3, 'status': 'drafted', 'trace': ['check', 'request#1', 'check', 'request#2', 'check', 'request#3', 'check', 'draft']}
- Log location: `/Users/pmamidala/Desktop/Chapter5/lab/runs/L3-a3_supplied_at_limit-20261211T161503-48c001.json`
- Failure or limit: Deterministic synthetic fixtures; evidence arrival is scripted. Proves routing and loop mechanics in this pinned version only.

### a4_never_supplied_hits_limit: expectation met
- Run ID / date (UTC): `L3-a4_never_supplied_hits_limit-20261211T161503-6d5ba5` / 2026-12-11T16:15:03+00:00
- Configuration: `{"max_retries": 3, "supply_at": null, "recursion_limit": 25}`
- Synthetic input: `{"case_id": "CASE-0001", "initial_evidence": ["EV-NOTE", "EV-IMAGING-ORDER"], "required": ["EV-NOTE", "EV-PT-LOG", "EV-IMAGING-ORDER"]}`
- Expected (declared before the run): Evidence never arrives: three requests, then manual_review; retries 3; no draft node executed.
- Observed: ok: {'case_id': 'CASE-0001', 'evidence_ids': ['EV-NOTE', 'EV-IMAGING-ORDER'], 'missing': ['EV-PT-LOG'], 'retries': 3, 'status': 'manual_review', 'trace': ['check', 'request#1', 'check', 'request#2', 'check', 'request#3', 'check', 'manual_review']}
- Log location: `/Users/pmamidala/Desktop/Chapter5/lab/runs/L3-a4_never_supplied_hits_limit-20261211T161503-6d5ba5.json`
- Failure or limit: Deterministic synthetic fixtures; evidence arrival is scripted. Proves routing and loop mechanics in this pinned version only.

### a5_unbounded_loop_control: expectation met
- Run ID / date (UTC): `L3-a5_unbounded_loop_control-20261211T161503-0d48a6` / 2026-12-11T16:15:03+00:00
- Configuration: `{"max_retries": null, "recursion_limit": 12}`
- Synthetic input: `{"initial_evidence": ["EV-NOTE", "EV-IMAGING-ORDER"]}`
- Expected (declared before the run): Control with no application retry limit and evidence never arriving: the loop stops only at the framework recursion limit, raising GraphRecursionError (docs, S3-12).
- Observed: error: GraphRecursionError: Recursion limit of 12 reached without hitting a stop condition. You can increase the limit by setting the `recursion_limit` config key.
For troubleshooting, visit: https://docs.langchain.com/oss/python/langgraph/errors/GRAPH_RECURSION_LIMIT
- Log location: `/Users/pmamidala/Desktop/Chapter5/lab/runs/L3-a5_unbounded_loop_control-20261211T161503-0d48a6.json`
- Failure or limit: Deterministic synthetic fixtures; evidence arrival is scripted. Proves routing and loop mechanics in this pinned version only.

### b1_silent_join_reproduced: expectation met
- Run ID / date (UTC): `L3-b1_silent_join_reproduced-20261211T161503-ab7339` / 2026-12-11T16:15:03+00:00
- Configuration: `{"join": "add_edge(['b','c'], 'd')", "router_returns": ["b"]}`
- Synthetic input: `{"need_c": false}`
- Expected (declared before the run): S3-13: conditional edge selects only branch b; node d waits on ['b','c']; d never runs and NO error is raised. Final done == ['a','b'].
- Observed: ok: {'need_c': False, 'done': ['a', 'b']}; nodes executed (stream updates): ['a', 'b']
- Log location: `/Users/pmamidala/Desktop/Chapter5/lab/runs/L3-b1_silent_join_reproduced-20261211T161503-ab7339.json`
- Failure or limit: Deterministic synthetic fixtures; evidence arrival is scripted. Proves routing and loop mechanics in this pinned version only.

### b2_both_branches_selected: expectation met
- Run ID / date (UTC): `L3-b2_both_branches_selected-20261211T161503-515f24` / 2026-12-11T16:15:03+00:00
- Configuration: `{"join": "add_edge(['b','c'], 'd')", "router_returns": ["b", "c"]}`
- Synthetic input: `{"need_c": false}`
- Expected (declared before the run): Router selects both branches: d runs once after both; done contains a, b, c:skipped, d with d last.
- Observed: ok: {'need_c': False, 'done': ['a', 'b', 'c:skipped', 'd']}; nodes executed (stream updates): ['a', 'b', 'c', 'd']
- Log location: `/Users/pmamidala/Desktop/Chapter5/lab/runs/L3-b2_both_branches_selected-20261211T161503-515f24.json`
- Failure or limit: Deterministic synthetic fixtures; evidence arrival is scripted. Proves routing and loop mechanics in this pinned version only.

### b3_silent_join_with_guard: expectation met
- Run ID / date (UTC): `L3-b3_silent_join_with_guard-20261211T161503-9c3c68` / 2026-12-11T16:15:03+00:00
- Configuration: `{"router_returns": ["b"], "guard_required": ["a", "b", "d"]}`
- Synthetic input: `{"need_c": false}`
- Expected (declared before the run): Silent join plus an application-level guard after the run: the guard sees 'd' missing and returns 'manual_review: join incomplete'.
- Observed: ok: {'need_c': False, 'done': ['a', 'b']}; guard: manual_review: join incomplete
- Log location: `/Users/pmamidala/Desktop/Chapter5/lab/runs/L3-b3_silent_join_with_guard-20261211T161503-9c3c68.json`
- Failure or limit: Deterministic synthetic fixtures; evidence arrival is scripted. Proves routing and loop mechanics in this pinned version only. The guard is application code outside the graph, shown as one mitigation, not the only one.

## L4
### a_approve: expectation met
- Run ID / date (UTC): `L4-a_approve-20261211T161504-dde878` / 2026-12-11T16:15:04+00:00
- Configuration: `{"assigned_reviewer": "reviewer-001", "max_invalid_attempts": 2, "gate_validation": true, "checkpointer": "InMemorySaver", "model": "FakeListChatModel"}`
- Synthetic input: `{"case_id": "CASE-0001", "responses": [{"decision": "approve", "reviewer": "reviewer-001", "draft_version": 1}]}`
- Expected (declared before the run): Valid approval of v1 by the assigned reviewer: one notice (key ...:notice:v1), final approved, audit has review:approve:reviewer-001:v1, zero gate violations.
- Observed: {'final': 'approved', 'audit': ['draft:v1', 'review:approve:reviewer-001:v1', 'notify:v1'], 'versions_offered': [1], 'steps': [{'response': {'decision': 'approve', 'reviewer': 'reviewer-001', 'draft_version': 1}, 'notices_after': 1, 'interrupted_again': False, 'gate_result': 'valid', 'final': 'approved'}], 'draft': 'FICTIONAL DRAFT v1: recommend approve under fictional policy FP-MRI-001 v1', 'draft_version': 1, 'finished': True, 'ledger': ['CASE-0001:notice:v1'], 'gate_violations': 0}
- Log location: `/Users/pmamidala/Desktop/Chapter5/lab/runs/L4-a_approve-20261211T161504-dde878.json`
- Failure or limit: Synthetic case, InMemorySaver, scripted reviewer responses in one process; the gate rules are this lab's application code, not a framework feature or a legal requirement.

### b_reject: expectation met
- Run ID / date (UTC): `L4-b_reject-20261211T161504-2a5396` / 2026-12-11T16:15:04+00:00
- Configuration: `{"assigned_reviewer": "reviewer-001", "max_invalid_attempts": 2, "gate_validation": true, "checkpointer": "InMemorySaver", "model": "FakeListChatModel"}`
- Synthetic input: `{"case_id": "CASE-0001", "responses": [{"decision": "reject", "reviewer": "reviewer-001", "draft_version": 1}]}`
- Expected (declared before the run): Valid rejection: final rejected, no notice sent, audit has reject_final, graph finished.
- Observed: {'final': 'rejected', 'audit': ['draft:v1', 'review:reject:reviewer-001:v1', 'reject_final'], 'versions_offered': [1], 'steps': [{'response': {'decision': 'reject', 'reviewer': 'reviewer-001', 'draft_version': 1}, 'notices_after': 0, 'interrupted_again': False, 'gate_result': 'valid', 'final': 'rejected'}], 'draft': 'FICTIONAL DRAFT v1: recommend approve under fictional policy FP-MRI-001 v1', 'draft_version': 1, 'finished': True, 'ledger': [], 'gate_violations': 0}
- Log location: `/Users/pmamidala/Desktop/Chapter5/lab/runs/L4-b_reject-20261211T161504-2a5396.json`
- Failure or limit: Synthetic case, InMemorySaver, scripted reviewer responses in one process; the gate rules are this lab's application code, not a framework feature or a legal requirement.

### c_edit_then_approve: expectation met
- Run ID / date (UTC): `L4-c_edit_then_approve-20261211T161504-9a3204` / 2026-12-11T16:15:04+00:00
- Configuration: `{"assigned_reviewer": "reviewer-001", "max_invalid_attempts": 2, "gate_validation": true, "checkpointer": "InMemorySaver", "model": "FakeListChatModel"}`
- Synthetic input: `{"case_id": "CASE-0001", "responses": [{"decision": "edit", "reviewer": "reviewer-001", "draft_version": 1, "edited_text": "FICTIONAL EDITED DRAFT v2: request conservative-therapy log before approval (fictional)"}, {"decision": "approve", "reviewer": "reviewer-001", "draft_version": 2}]}`
- Expected (declared before the run): Edit at v1 creates v2 and a second interrupt offering v2 with the edited text; approval of v2 sends exactly one notice, keyed v2 (no v1 notice).
- Observed: {'final': 'approved', 'audit': ['draft:v1', 'review:edit:reviewer-001:v1', 'edit_applied:v2', 'review:approve:reviewer-001:v2', 'notify:v2'], 'versions_offered': [1, 2], 'steps': [{'response': {'decision': 'edit', 'reviewer': 'reviewer-001', 'draft_version': 1, 'edited_text': 'FICTIONAL EDITED DRAFT v2: request conservative-therapy log before approval (fictional)'}, 'notices_after': 0, 'interrupted_again': True, 'gate_result': 'valid', 'final': None}, {'response': {'decision': 'approve', 'reviewer': 'reviewer-001', 'draft_version': 2}, 'notices_after': 1, 'interrupted_again': False, 'gate_result': 'valid', 'final': 'approved'}], 'draft': 'FICTIONAL EDITED DRAFT v2: request conservative-thera …(full text in the JSON record)
- Log location: `/Users/pmamidala/Desktop/Chapter5/lab/runs/L4-c_edit_then_approve-20261211T161504-9a3204.json`
- Failure or limit: Synthetic case, InMemorySaver, scripted reviewer responses in one process; the gate rules are this lab's application code, not a framework feature or a legal requirement.

### d_stale_approval: expectation met
- Run ID / date (UTC): `L4-d_stale_approval-20261211T161504-18d3c5` / 2026-12-11T16:15:04+00:00
- Configuration: `{"assigned_reviewer": "reviewer-001", "max_invalid_attempts": 2, "gate_validation": true, "checkpointer": "InMemorySaver", "model": "FakeListChatModel"}`
- Synthetic input: `{"case_id": "CASE-0001", "responses": [{"decision": "edit", "reviewer": "reviewer-001", "draft_version": 1, "edited_text": "FICTIONAL EDITED DRAFT v2: request conservative-therapy log before approval (fictional)"}, {"decision": "approve", "reviewer": "reviewer-001", "draft_version": 1}, {"decision": "approve", "reviewer": "reviewer-001", "draft_version": 2}]}`
- Expected (declared before the run): Approval of the OLD version (v1) after an edit to v2 is blocked (gate_blocked:stale), no notice at that point, graph asks again for v2; a later approval of v2 finishes with one v2 notice.
- Observed: {'final': 'approved', 'audit': ['draft:v1', 'review:edit:reviewer-001:v1', 'edit_applied:v2', 'gate_blocked:stale', 'review:approve:reviewer-001:v2', 'notify:v2'], 'versions_offered': [1, 2, 2], 'steps': [{'response': {'decision': 'edit', 'reviewer': 'reviewer-001', 'draft_version': 1, 'edited_text': 'FICTIONAL EDITED DRAFT v2: request conservative-therapy log before approval (fictional)'}, 'notices_after': 0, 'interrupted_again': True, 'gate_result': 'valid', 'final': None}, {'response': {'decision': 'approve', 'reviewer': 'reviewer-001', 'draft_version': 1}, 'notices_after': 0, 'interrupted_again': True, 'gate_result': 'stale', 'final': None}, {'response': {'decision': 'approve', 'reviewer …(full text in the JSON record)
- Log location: `/Users/pmamidala/Desktop/Chapter5/lab/runs/L4-d_stale_approval-20261211T161504-18d3c5.json`
- Failure or limit: Synthetic case, InMemorySaver, scripted reviewer responses in one process; the gate rules are this lab's application code, not a framework feature or a legal requirement.

### e_unauthorized_approval: expectation met
- Run ID / date (UTC): `L4-e_unauthorized_approval-20261211T161504-151d6f` / 2026-12-11T16:15:04+00:00
- Configuration: `{"assigned_reviewer": "reviewer-001", "max_invalid_attempts": 2, "gate_validation": true, "checkpointer": "InMemorySaver", "model": "FakeListChatModel"}`
- Synthetic input: `{"case_id": "CASE-0001", "responses": [{"decision": "approve", "reviewer": "reviewer-999", "draft_version": 1}, {"decision": "approve", "reviewer": "reviewer-001", "draft_version": 1}]}`
- Expected (declared before the run): Approval by a reviewer who is not the assigned one is blocked (gate_blocked:unauthorized), no notice, graph asks again; the assigned reviewer's approval then finishes with one notice.
- Observed: {'final': 'approved', 'audit': ['draft:v1', 'gate_blocked:unauthorized', 'review:approve:reviewer-001:v1', 'notify:v1'], 'versions_offered': [1, 1], 'steps': [{'response': {'decision': 'approve', 'reviewer': 'reviewer-999', 'draft_version': 1}, 'notices_after': 0, 'interrupted_again': True, 'gate_result': 'unauthorized', 'final': None}, {'response': {'decision': 'approve', 'reviewer': 'reviewer-001', 'draft_version': 1}, 'notices_after': 1, 'interrupted_again': False, 'gate_result': 'valid', 'final': 'approved'}], 'draft': 'FICTIONAL DRAFT v1: recommend approve under fictional policy FP-MRI-001 v1', 'draft_version': 1, 'finished': True, 'ledger': ['CASE-0001:notice:v1'], 'gate_violations': 0 …(full text in the JSON record)
- Log location: `/Users/pmamidala/Desktop/Chapter5/lab/runs/L4-e_unauthorized_approval-20261211T161504-151d6f.json`
- Failure or limit: Synthetic case, InMemorySaver, scripted reviewer responses in one process; the gate rules are this lab's application code, not a framework feature or a legal requirement.

### f_attempt_limit_escalates: expectation met
- Run ID / date (UTC): `L4-f_attempt_limit_escalates-20261211T161504-c1b6dc` / 2026-12-11T16:15:04+00:00
- Configuration: `{"assigned_reviewer": "reviewer-001", "max_invalid_attempts": 2, "gate_validation": true, "checkpointer": "InMemorySaver", "model": "FakeListChatModel"}`
- Synthetic input: `{"case_id": "CASE-0001", "responses": [{"decision": "approve", "reviewer": "reviewer-999", "draft_version": 1}, {"decision": "approve", "reviewer": "reviewer-998", "draft_version": 1}]}`
- Expected (declared before the run): Two invalid approvals in a row reach the attempt limit: graph escalates to manual_review, never sends a notice, and ends (no further interrupt).
- Observed: {'final': 'manual_review', 'audit': ['draft:v1', 'gate_blocked:unauthorized', 'gate_blocked:unauthorized', 'escalated:manual_review'], 'versions_offered': [1, 1], 'steps': [{'response': {'decision': 'approve', 'reviewer': 'reviewer-999', 'draft_version': 1}, 'notices_after': 0, 'interrupted_again': True, 'gate_result': 'unauthorized', 'final': None}, {'response': {'decision': 'approve', 'reviewer': 'reviewer-998', 'draft_version': 1}, 'notices_after': 0, 'interrupted_again': False, 'gate_result': 'unauthorized', 'final': 'manual_review'}], 'draft': 'FICTIONAL DRAFT v1: recommend approve under fictional policy FP-MRI-001 v1', 'draft_version': 1, 'finished': True, 'ledger': [], 'gate_violation …(full text in the JSON record)
- Log location: `/Users/pmamidala/Desktop/Chapter5/lab/runs/L4-f_attempt_limit_escalates-20261211T161504-c1b6dc.json`
- Failure or limit: Synthetic case, InMemorySaver, scripted reviewer responses in one process; the gate rules are this lab's application code, not a framework feature or a legal requirement.

### g_malformed_response: expectation met
- Run ID / date (UTC): `L4-g_malformed_response-20261211T161504-4a5d5a` / 2026-12-11T16:15:04+00:00
- Configuration: `{"assigned_reviewer": "reviewer-001", "max_invalid_attempts": 2, "gate_validation": true, "checkpointer": "InMemorySaver", "model": "FakeListChatModel"}`
- Synthetic input: `{"case_id": "CASE-0001", "responses": [{"decision": "maybe"}, {"decision": "approve", "reviewer": "reviewer-001", "draft_version": 1}]}`
- Expected (declared before the run): A response missing required fields or with an unknown decision is blocked as malformed (not an exception); a valid approval then finishes.
- Observed: {'final': 'approved', 'audit': ['draft:v1', 'gate_blocked:malformed', 'review:approve:reviewer-001:v1', 'notify:v1'], 'versions_offered': [1, 1], 'steps': [{'response': {'decision': 'maybe'}, 'notices_after': 0, 'interrupted_again': True, 'gate_result': 'malformed', 'final': None}, {'response': {'decision': 'approve', 'reviewer': 'reviewer-001', 'draft_version': 1}, 'notices_after': 1, 'interrupted_again': False, 'gate_result': 'valid', 'final': 'approved'}], 'draft': 'FICTIONAL DRAFT v1: recommend approve under fictional policy FP-MRI-001 v1', 'draft_version': 1, 'finished': True, 'ledger': ['CASE-0001:notice:v1'], 'gate_violations': 0}
- Log location: `/Users/pmamidala/Desktop/Chapter5/lab/runs/L4-g_malformed_response-20261211T161504-4a5d5a.json`
- Failure or limit: Synthetic case, InMemorySaver, scripted reviewer responses in one process; the gate rules are this lab's application code, not a framework feature or a legal requirement.

### h_control_no_validation: expectation met
- Run ID / date (UTC): `L4-h_control_no_validation-20261211T161504-33ba2e` / 2026-12-11T16:15:04+00:00
- Configuration: `{"assigned_reviewer": "reviewer-001", "max_invalid_attempts": 2, "gate_validation": false, "checkpointer": "InMemorySaver", "model": "FakeListChatModel"}`
- Synthetic input: `{"case_id": "CASE-0001", "responses": [{"decision": "edit", "reviewer": "reviewer-001", "draft_version": 1, "edited_text": "FICTIONAL EDITED DRAFT v2: request conservative-therapy log before approval (fictional)"}, {"decision": "approve", "reviewer": "reviewer-999", "draft_version": 1}]}`
- Expected (declared before the run): NEGATIVE CONTROL, node without the application checks: the same stale (v1) and unauthorized (reviewer-999) approval is accepted as given, a notice for v2 is sent, and the audit shows no valid approval for v2, so gate_violations == 1. This shows interrupt()/resume does not enforce who or what is approved.
- Observed: {'final': 'approved', 'audit': ['draft:v1', 'review:edit:reviewer-001:v1', 'edit_applied:v2', 'review:approve:reviewer-999:v2', 'notify:v2'], 'versions_offered': [1, 2], 'steps': [{'response': {'decision': 'edit', 'reviewer': 'reviewer-001', 'draft_version': 1, 'edited_text': 'FICTIONAL EDITED DRAFT v2: request conservative-therapy log before approval (fictional)'}, 'notices_after': 0, 'interrupted_again': True, 'gate_result': 'valid', 'final': None}, {'response': {'decision': 'approve', 'reviewer': 'reviewer-999', 'draft_version': 1}, 'notices_after': 1, 'interrupted_again': False, 'gate_result': 'valid', 'final': 'approved'}], 'draft': 'FICTIONAL EDITED DRAFT v2: request conservative-thera …(full text in the JSON record)
- Log location: `/Users/pmamidala/Desktop/Chapter5/lab/runs/L4-h_control_no_validation-20261211T161504-33ba2e.json`
- Failure or limit: Synthetic case, InMemorySaver, scripted reviewer responses in one process; the gate rules are this lab's application code, not a framework feature or a legal requirement.

## L5
### a_thread_vs_store: expectation met
- Run ID / date (UTC): `L5-a_thread_vs_store-20261211T161505-62563f` / 2026-12-11T16:15:05+00:00
- Configuration: `{"checkpointer": "InMemorySaver", "store": "InMemoryStore"}`
- Synthetic input: `{"case_id": "CASE-0001", "note": "N1"}`
- Expected (declared before the run): A note written in thread T1 is kept in T1's checkpointed state AND in the store. A new thread T2 for the same case reads the note from the store but its own thread state has no thread_note; T1's thread state is unchanged.
- Observed: {'T2_result': {'case_id': 'CASE-0001', 'store_notes': ['N1']}, 'T1_state': {'case_id': 'CASE-0001', 'note': 'N1', 'thread_note': 'N1', 'store_notes': ['N1']}}
- Log location: `/Users/pmamidala/Desktop/Chapter5/lab/runs/L5-a_thread_vs_store-20261211T161505-62563f.json`
- Failure or limit: Fictional policy text, InMemoryStore with a hashed bag-of-words stand-in embedding (pure-Python vectors, no NumPy), local machine. Shows mechanics only: retrieval quality, access control and legal retention are not tested.

### b_namespaced_policy_lookup: expectation met
- Run ID / date (UTC): `L5-b_namespaced_policy_lookup-20261211T161505-d29d35` / 2026-12-11T16:15:05+00:00
- Configuration: `{"namespace_root": ["policies", "northwind-fictional", "FP-MRI-001"]}`
- Synthetic input: `{"case_dates": ["2026-03-15", "2026-09-01", "2025-12-31"]}`
- Expected (declared before the run): Namespaced lookup returns exactly the item asked for (v1 and v2 differ); an absent version returns None; the application picks the version by date (2026-03-15 -> v1, 2026-09-01 -> v2, 2025-12-31 -> None); a search at the policy root WITHOUT a version returns both versions (hazard); a search with the version in the prefix returns only that version; a metadata filter status=active returns only v2 items.
- Observed: {'v1_text': 'imaging order must be attached to the request (fictional clause)', 'v2_text': 'imaging order and visit note must be attached (fictional clause)', 'missing': None, 'by_date': {'2026-03-15': 'v1', '2026-09-01': 'v2', '2025-12-31': None}, 'root_prefix_versions': ['v1', 'v2'], 'v2_prefix_versions': ['v2'], 'filter_active_versions': ['v2']}
- Log location: `/Users/pmamidala/Desktop/Chapter5/lab/runs/L5-b_namespaced_policy_lookup-20261211T161505-d29d35.json`
- Failure or limit: Fictional policy text, InMemoryStore with a hashed bag-of-words stand-in embedding (pure-Python vectors, no NumPy), local machine. Shows mechanics only: retrieval quality, access control and legal retention are not tested.

### c1_semantic_scoped_and_irrelevant: expectation met
- Run ID / date (UTC): `L5-c1_semantic_scoped_and_irrelevant-20261211T161505-28c651` / 2026-12-11T16:15:05+00:00
- Configuration: `{"scope": ["policies", "northwind-fictional", "FP-MRI-001", "v2"], "threshold": 0.5, "embedding": "hash_embed (stand-in)"}`
- Synthetic input: `{"queries": ["imaging order visit note", "dental cleaning schedule"]}`
- Expected (declared before the run): Scoped to v2, the query 'imaging order visit note' ranks c1-imaging first with score >= 0.5; the unrelated query 'dental cleaning schedule' STILL returns results (no relevance cut-off in the store) but every score is < 0.5, so only an application threshold removes them.
- Observed: {'relevant': [('c1-imaging', 0.577), ('c2-therapy', 0.0)], 'irrelevant': [('c1-imaging', 0.167), ('c2-therapy', 0.0)], 'irrelevant_after_threshold': []}
- Log location: `/Users/pmamidala/Desktop/Chapter5/lab/runs/L5-c1_semantic_scoped_and_irrelevant-20261211T161505-28c651.json`
- Failure or limit: Fictional policy text, InMemoryStore with a hashed bag-of-words stand-in embedding (pure-Python vectors, no NumPy), local machine. Shows mechanics only: retrieval quality, access control and legal retention are not tested.

### c2_similarity_is_not_applicability: expectation met
- Run ID / date (UTC): `L5-c2_similarity_is_not_applicability-20261211T161505-f9568d` / 2026-12-11T16:15:05+00:00
- Configuration: `{"filter": {"status": "active"}}`
- Synthetic input: `{"query": "imaging order must be attached to the request"}`
- Expected (declared before the run): Similarity ranks text, not applicability: an unscoped query worded like the RETIRED v1 clause returns the v1 clause first. Adding the metadata filter status=active returns the v2 clause instead.
- Observed: {'unscoped': [('v1', 'c1-imaging', 0.913), ('v2', 'c1-imaging', 0.548), ('v2', 'c2-therapy', 0.548), ('v1', 'c2-therapy', 0.447)], 'filtered_active': [('v2', 'c1-imaging', 0.548), ('v2', 'c2-therapy', 0.548)]}
- Log location: `/Users/pmamidala/Desktop/Chapter5/lab/runs/L5-c2_similarity_is_not_applicability-20261211T161505-f9568d.json`
- Failure or limit: Fictional policy text, InMemoryStore with a hashed bag-of-words stand-in embedding (pure-Python vectors, no NumPy), local machine. Shows mechanics only: retrieval quality, access control and legal retention are not tested.

### d_case_isolation_by_convention: expectation met
- Run ID / date (UTC): `L5-d_case_isolation_by_convention-20261211T161505-d0300c` / 2026-12-11T16:15:05+00:00
- Configuration: `{"namespaces": ["cases/CASE-0001/notes", "cases/CASE-0002/notes"]}`
- Synthetic input: `{"case_id": "CASE-0001"}`
- Expected (declared before the run): Searching ('cases','CASE-0001','notes') returns only that case's note; a broad prefix ('cases',) returns both cases' notes; any code holding the store can read CASE-0002's namespace directly. So namespaces separate cases only by convention, and access control must be added by the application.
- Observed: {'own_prefix': ['case note one'], 'broad_prefix': ['case note one', 'case note two'], 'direct_read_of_other_case': 'case note two'}
- Log location: `/Users/pmamidala/Desktop/Chapter5/lab/runs/L5-d_case_isolation_by_convention-20261211T161505-d0300c.json`
- Failure or limit: Fictional policy text, InMemoryStore with a hashed bag-of-words stand-in embedding (pure-Python vectors, no NumPy), local machine. Shows mechanics only: retrieval quality, access control and legal retention are not tested.

### e_retention_across_stores: expectation met
- Run ID / date (UTC): `L5-e_retention_across_stores-20261211T161505-521f88` / 2026-12-11T16:15:05+00:00
- Configuration: `{"checkpointer": "SqliteSaver (file)", "store": "InMemoryStore", "audit": "hash-chained JSONL"}`
- Synthetic input: `{"case_id": "CASE-0001", "case_date": "2026-09-01"}`
- Expected (declared before the run): Three places hold data with different lifecycles. After the run: checkpoint history holds several snapshots containing a COPY of the clause text; the store holds the item; the audit log holds references only (no text). store.delete removes the store item but NOT the copies in checkpoints; saver.delete_thread removes all checkpoints for the thread (history empty); the audit log is unaffected and still verifies.
- Observed: {'before': {'snapshots': 4, 'snapshots_with_policy_text': 2, 'store_item_present': True, 'audit_entries': 2, 'audit_contains_policy_text': False, 'audit_chain_ok': True}, 'after_store_delete': {'snapshots': 4, 'snapshots_with_policy_text': 2, 'store_item_present': False, 'audit_entries': 2, 'audit_contains_policy_text': False, 'audit_chain_ok': True}, 'after_delete_thread': {'snapshots': 0, 'snapshots_with_policy_text': 0, 'store_item_present': False, 'audit_entries': 2, 'audit_contains_policy_text': False, 'audit_chain_ok': True}}
- Log location: `/Users/pmamidala/Desktop/Chapter5/lab/runs/L5-e_retention_across_stores-20261211T161505-521f88.json`
- Failure or limit: Fictional policy text, InMemoryStore with a hashed bag-of-words stand-in embedding (pure-Python vectors, no NumPy), local machine. Shows mechanics only: retrieval quality, access control and legal retention are not tested. Whether and when any of these stores may be deleted is a legal and policy question this run does not address.

### f_audit_tamper_evidence: expectation met
- Run ID / date (UTC): `L5-f_audit_tamper_evidence-20261211T161505-10ebf9` / 2026-12-11T16:15:05+00:00
- Configuration: `{"hash": "sha256 chain, genesis prev_hash of 64 zeros"}`
- Synthetic input: `{"entries": 4}`
- Expected (declared before the run): A hash-chained audit log verifies when untouched; editing entry 2's references on disk is detected at seq 2; restoring it verifies again; deleting the LAST entry is NOT detected by the chain alone (limit: the head hash must be anchored elsewhere).
- Observed: {'clean': (True, None), 'edited_entry_2': (False, 2), 'restored': (True, None), 'last_entry_deleted': (True, None), 'entries_after_truncation': 3}
- Log location: `/Users/pmamidala/Desktop/Chapter5/lab/runs/L5-f_audit_tamper_evidence-20261211T161505-10ebf9.json`
- Failure or limit: A demonstration of chaining, not a compliance control: no signatures, no external anchor, no access control on the file.

## L6
### a_save_and_resume_after_restart: expectation met
- Run ID / date (UTC): `L6-a_save_and_resume_after_restart-20261211T161506-b8642b` / 2026-12-11T16:15:06+00:00
- Configuration: `{"framework": "autogen-agentchat 0.7.5", "team": "RoundRobinGroupChat", "model": "ReplayChatCompletionClient", "store": "StateStore (SQLite, application-written)"}`
- Synthetic input: `{"case_id": "CASE-0001", "thread_id": "thread-case-0001"}`
- Expected (declared before the run): BUILT. Process 1 runs to the gate and the application saves the team state to SQLite; process 2 (new PID, new team) loads it and resumes with the reviewer message: messages [reviewer, notify], stop on NOTICE_SENT, the saved thread continues from process 1's (history intact across processes), model called once, keyed notice once.
- Observed: {"built": "yes", "blocker": "none", "p1": {"pid": 51538, "sources": ["user", "intake", "eligibility", "draft", "review_gate"], "stop": "Text 'AWAITING_REVIEW' mentioned", "seq": 1, "state": {"agents": ["intake", "eligibility", "draft", "review_gate", "notify"], "manager_keys": ["type", "version", "message_thread", "current_turn", "next_speaker_index"], "next_speaker_index": 4, "thread_sources": ["user", "intake", "eligibility", "draft", "review_gate"], "agent_container_keys": ["agent_state", "message_buffer", "type", "version"]}}, "p2": {"pid": 51539, "sources": ["reviewer", "notify"], "stop": "Text 'NOTICE_SENT' mentioned", "seq": 2, "state": {"agents": ["intake", "eligibility", "draft", "r …(full text in the JSON record)
- Log location: `/Users/pmamidala/Desktop/Chapter5/lab/runs/L6-a_save_and_resume_after_restart-20261211T161506-b8642b.json`
- Failure or limit: AutoGen 0.7.5 (archived; last release), RoundRobinGroupChat with deterministic custom agents and ReplayChatCompletionClient, SQLite store written by the application, local machine. Says nothing about GraphFlow (experimental), SelectorGroupChat, other AutoGen versions, or Microsoft Agent Framework.

### b2_save_during_run_with_cancellation_token: expectation met
- Run ID / date (UTC): `L6-b2_save_during_run_with_cancellation_token-20261211T161508-ec727e` / 2026-12-11T16:15:08+00:00
- Configuration: `{"framework": "autogen-agentchat 0.7.5", "team": "RoundRobinGroupChat", "model": "ReplayChatCompletionClient", "mid_run_save_after": "intake message", "stop_mechanism": "CancellationToken.cancel()"}`
- Synthetic input: `{"case_id": "CASE-0001", "thread_id": "thread-case-0001"}`
- Expected (declared before the run): Using AutoGen's intended stop mechanism (CancellationToken.cancel() after the intake message, state saved just before) stops the original run: no model call happens before the resume (model_calls_after_abort == 0), the resumed team then runs [eligibility, draft, review_gate] once each, and the total model_call count is 1.
- Observed: {"built": "yes (with cancellation)", "blocker": "none", "phase": {"pid": 51543, "sources": ["eligibility", "draft", "review_gate"], "stop": "Text 'AWAITING_REVIEW' mentioned", "seq": null, "state": {"agents": ["intake", "eligibility", "draft", "review_gate", "notify"], "manager_keys": ["type", "version", "message_thread", "current_turn", "next_speaker_index"], "next_speaker_index": 4, "thread_sources": ["user", "intake", "eligibility", "draft", "review_gate"], "agent_container_keys": ["agent_state", "message_buffer", "type", "version"]}, "saved": true, "saved_thread_sources": ["user", "intake"], "model_calls_after_abort": 0, "aborted_with": "CancelledError", "cancel_token_used": true}, "ledg …(full text in the JSON record)
- Log location: `/Users/pmamidala/Desktop/Chapter5/lab/runs/L6-b2_save_during_run_with_cancellation_token-20261211T161508-ec727e.json`
- Failure or limit: AutoGen 0.7.5 (archived; last release), RoundRobinGroupChat with deterministic custom agents and ReplayChatCompletionClient, SQLite store written by the application, local machine. Says nothing about GraphFlow (experimental), SelectorGroupChat, other AutoGen versions, or Microsoft Agent Framework.

### b_save_during_run: EXPECTATION NOT MET
- Run ID / date (UTC): `L6-b_save_during_run-20261211T161507-f95998` / 2026-12-11T16:15:07+00:00
- Configuration: `{"framework": "autogen-agentchat 0.7.5", "team": "RoundRobinGroupChat", "model": "ReplayChatCompletionClient", "mid_run_save_after": "intake message"}`
- Synthetic input: `{"case_id": "CASE-0001", "thread_id": "thread-case-0001"}`
- Expected (declared before the run): save_state() called WHILE run_stream is in progress (after the intake message) does not raise; a fresh team loaded from that mid-run state continues with [eligibility, draft, review_gate], each agent message appears once in the saved thread, and the model is called once.
- Observed: {"built": "NOT RELIABLE: see observed", "blocker": "mid-run saved state did not give a single clean continuation; see observed", "phase": {"pid": 51542, "sources": ["eligibility", "draft", "review_gate"], "stop": "Text 'AWAITING_REVIEW' mentioned", "seq": null, "state": {"agents": ["intake", "eligibility", "draft", "review_gate", "notify"], "manager_keys": ["type", "version", "message_thread", "current_turn", "next_speaker_index"], "next_speaker_index": 4, "thread_sources": ["user", "intake", "eligibility", "draft", "review_gate"], "agent_container_keys": ["agent_state", "message_buffer", "type", "version"]}, "saved": true, "saved_thread_sources": ["user", "intake"], "model_calls_after_abort …(full text in the JSON record)
- Log location: `/Users/pmamidala/Desktop/Chapter5/lab/runs/L6-b_save_during_run-20261211T161507-f95998.json`
- Failure or limit: AutoGen 0.7.5 (archived; last release), RoundRobinGroupChat with deterministic custom agents and ReplayChatCompletionClient, SQLite store written by the application, local machine. Says nothing about GraphFlow (experimental), SelectorGroupChat, other AutoGen versions, or Microsoft Agent Framework.

### c_per_step_checkpoints_by_stepwise_run: expectation met
- Run ID / date (UTC): `L6-c_per_step_checkpoints_by_stepwise_run-20261211T161509-ca88b9` / 2026-12-11T16:15:09+00:00
- Configuration: `{"framework": "autogen-agentchat 0.7.5", "team": "RoundRobinGroupChat", "model": "ReplayChatCompletionClient", "termination": "MaxMessageTermination(1) | text mentions"}`
- Synthetic input: `{"case_id": "CASE-0001", "thread_id": "thread-case-0001"}`
- Expected (declared before the run): BUILT. Terminating after each message (MaxMessageTermination(1)) and calling run() repeatedly lets the application save after every step: five checkpoints (task, intake, eligibility, draft, review_gate) in order; the model is called once. Persistence layer written by the application: counted in observed.
- Observed: {"built": "yes", "blocker": "none", "phase": {"pid": 51544, "steps": [["user"], ["intake"], ["eligibility"], ["draft"], ["review_gate"]], "seqs": [1, 2, 3, 4, 5], "stop": "Maximum number of messages 1 reached, current message count: 1, Text 'AWAITING_REVIEW' mentioned", "state": {"agents": ["intake", "eligibility", "draft", "review_gate", "notify"], "manager_keys": ["type", "version", "message_thread", "current_turn", "next_speaker_index"], "next_speaker_index": 4, "thread_sources": ["user", "intake", "eligibility", "draft", "review_gate"], "agent_container_keys": ["agent_state", "message_buffer", "type", "version"]}}, "application_written_persistence_lines": 36, "langgraph_comparison": "L2  …(full text in the JSON record)
- Log location: `/Users/pmamidala/Desktop/Chapter5/lab/runs/L6-c_per_step_checkpoints_by_stepwise_run-20261211T161509-ca88b9.json`
- Failure or limit: AutoGen 0.7.5 (archived; last release), RoundRobinGroupChat with deterministic custom agents and ReplayChatCompletionClient, SQLite store written by the application, local machine. Says nothing about GraphFlow (experimental), SelectorGroupChat, other AutoGen versions, or Microsoft Agent Framework.

### d_resume_from_earlier_checkpoint: expectation met
- Run ID / date (UTC): `L6-d_resume_from_earlier_checkpoint-20261211T161509-b2b367` / 2026-12-11T16:15:09+00:00
- Configuration: `{"framework": "autogen-agentchat 0.7.5", "team": "RoundRobinGroupChat", "model": "ReplayChatCompletionClient", "loaded_seq": 3}`
- Synthetic input: `{"case_id": "CASE-0001", "thread_id": "thread-case-0001"}`
- Expected (declared before the run): Resuming from checkpoint 3 (after eligibility) in a new process re-executes the draft step: messages [draft, review_gate] and the model call count rises from 1 to 2 (re-execution, as with replay in LangGraph); the earlier steps are not repeated.
- Observed: {"built": "yes (re-executes later steps)", "blocker": "none", "phase": {"pid": 51546, "sources": ["draft", "review_gate"], "stop": "Text 'AWAITING_REVIEW' mentioned", "seq": null, "state": {"agents": ["intake", "eligibility", "draft", "review_gate", "notify"], "manager_keys": ["type", "version", "message_thread", "current_turn", "next_speaker_index"], "next_speaker_index": 4, "thread_sources": ["user", "intake", "eligibility", "draft", "review_gate"], "agent_container_keys": ["agent_state", "message_buffer", "type", "version"]}, "loaded": true, "loaded_seq": 3}, "model_calls_before": 1, "model_calls_after": 2}
- Log location: `/Users/pmamidala/Desktop/Chapter5/lab/runs/L6-d_resume_from_earlier_checkpoint-20261211T161509-b2b367.json`
- Failure or limit: AutoGen 0.7.5 (archived; last release), RoundRobinGroupChat with deterministic custom agents and ReplayChatCompletionClient, SQLite store written by the application, local machine. Says nothing about GraphFlow (experimental), SelectorGroupChat, other AutoGen versions, or Microsoft Agent Framework.

### e_thread_identity_is_application_keyed: expectation met
- Run ID / date (UTC): `L6-e_thread_identity_is_application_keyed-20261211T161511-509191` / 2026-12-11T16:15:11+00:00
- Configuration: `{"framework": "autogen-agentchat 0.7.5", "team": "RoundRobinGroupChat", "model": "ReplayChatCompletionClient", "other_thread": "thread-OTHER"}`
- Synthetic input: `{"case_id": "CASE-0001", "thread_id": "thread-case-0001"}`
- Expected (declared before the run): The framework has no thread identity: another thread_id in the application's store has no checkpoint (found False), and a team built without load_state starts at intake with no memory of the earlier run. Thread isolation exists only because the application keys its own store.
- Observed: {"built": "yes (application-keyed)", "blocker": "none", "other": {"pid": 51548, "found": false}, "fresh_team": {"pid": 51549, "sources": ["user", "intake", "eligibility", "draft", "review_gate"], "stop": "Text 'AWAITING_REVIEW' mentioned", "seq": null, "state": {"agents": ["intake", "eligibility", "draft", "review_gate", "notify"], "manager_keys": ["type", "version", "message_thread", "current_turn", "next_speaker_index"], "next_speaker_index": 4, "thread_sources": ["user", "intake", "eligibility", "draft", "review_gate"], "agent_container_keys": ["agent_state", "message_buffer", "type", "version"]}, "loaded": false}}
- Log location: `/Users/pmamidala/Desktop/Chapter5/lab/runs/L6-e_thread_identity_is_application_keyed-20261211T161511-509191.json`
- Failure or limit: AutoGen 0.7.5 (archived; last release), RoundRobinGroupChat with deterministic custom agents and ReplayChatCompletionClient, SQLite store written by the application, local machine. Says nothing about GraphFlow (experimental), SelectorGroupChat, other AutoGen versions, or Microsoft Agent Framework.

### f_state_contents: expectation met
- Run ID / date (UTC): `L6-f_state_contents-20261211T161511-ca8fc9` / 2026-12-11T16:15:11+00:00
- Configuration: `{"framework": "autogen-agentchat 0.7.5", "team": "RoundRobinGroupChat", "model": "ReplayChatCompletionClient", "inspected": "TeamState at the gate"}`
- Synthetic input: `{"case_id": "CASE-0001", "thread_id": "thread-case-0001"}`
- Expected (declared before the run): The saved team state records where the run stopped: manager state has message_thread and next_speaker_index (== 4, the notify agent, at the gate), and every agent container keeps a message_buffer, so the pause point is recoverable without application bookkeeping.
- Observed: {"built": "yes", "blocker": "none", "phase": {"pid": 51550, "sources": ["user", "intake", "eligibility", "draft", "review_gate"], "stop": "Text 'AWAITING_REVIEW' mentioned", "seq": 1, "state": {"agents": ["intake", "eligibility", "draft", "review_gate", "notify"], "manager_keys": ["type", "version", "message_thread", "current_turn", "next_speaker_index"], "next_speaker_index": 4, "thread_sources": ["user", "intake", "eligibility", "draft", "review_gate"], "agent_container_keys": ["agent_state", "message_buffer", "type", "version"]}}}
- Log location: `/Users/pmamidala/Desktop/Chapter5/lab/runs/L6-f_state_contents-20261211T161511-ca8fc9.json`
- Failure or limit: AutoGen 0.7.5 (archived; last release), RoundRobinGroupChat with deterministic custom agents and ReplayChatCompletionClient, SQLite store written by the application, local machine. Says nothing about GraphFlow (experimental), SelectorGroupChat, other AutoGen versions, or Microsoft Agent Framework.

### g_duplicate_resume_needs_idempotency_key: expectation met
- Run ID / date (UTC): `L6-g_duplicate_resume_needs_idempotency_key-20261211T161512-2ce79e` / 2026-12-11T16:15:12+00:00
- Configuration: `{"framework": "autogen-agentchat 0.7.5", "team": "RoundRobinGroupChat", "model": "ReplayChatCompletionClient", "resumes_from_seq": 1, "nosave": true}`
- Synthetic input: `{"case_id": "CASE-0001", "thread_id": "thread-case-0001"}`
- Expected (declared before the run): Two resumes from the SAME checkpoint (a crash after the effect, before the new state was saved) run the notify step twice: notice_attempt (unkeyed) == 2, notice_sent (idempotency-keyed) == 1. AutoGen offers no pending-writes record; deduplication is the application's job.
- Observed: {"built": "yes (with application idempotency key)", "blocker": "none", "r1": ["reviewer", "notify"], "r2": ["reviewer", "notify"], "ledger": {"model_call": 1, "notice_attempt": 2, "notice_sent": 1}}
- Log location: `/Users/pmamidala/Desktop/Chapter5/lab/runs/L6-g_duplicate_resume_needs_idempotency_key-20261211T161512-2ce79e.json`
- Failure or limit: AutoGen 0.7.5 (archived; last release), RoundRobinGroupChat with deterministic custom agents and ReplayChatCompletionClient, SQLite store written by the application, local machine. Says nothing about GraphFlow (experimental), SelectorGroupChat, other AutoGen versions, or Microsoft Agent Framework.

### h_gate_validation_is_application_code: expectation met
- Run ID / date (UTC): `L6-h_gate_validation_is_application_code-20261211T161513-b8a7c9` / 2026-12-11T16:15:13+00:00
- Configuration: `{"framework": "autogen-agentchat 0.7.5", "team": "RoundRobinGroupChat", "model": "ReplayChatCompletionClient", "response": {"decision": "approve", "reviewer": "reviewer-999", "draft_version": 0}}`
- Synthetic input: `{"case_id": "CASE-0001", "thread_id": "thread-case-0001"}`
- Expected (declared before the run): Negative control for the gate: from the same checkpoint, an unauthorized and stale approval (reviewer-999, draft_version 0) is ACCEPTED by an unvalidated notify agent (NOTICE_SENT, one notice) and BLOCKED by a validating one (no notice). The framework's resume path does not check who or what was approved.
- Observed: {"built": "yes (validation written by the application)", "blocker": "none", "unvalidated": {"stop": "Text 'NOTICE_SENT' mentioned", "notices": 1}, "validated": {"stop": "Text 'BLOCKED' mentioned", "notices": 0}}
- Log location: `/Users/pmamidala/Desktop/Chapter5/lab/runs/L6-h_gate_validation_is_application_code-20261211T161513-b8a7c9.json`
- Failure or limit: AutoGen 0.7.5 (archived; last release), RoundRobinGroupChat with deterministic custom agents and ReplayChatCompletionClient, SQLite store written by the application, local machine. Says nothing about GraphFlow (experimental), SelectorGroupChat, other AutoGen versions, or Microsoft Agent Framework.

## L7
### a1_node_exception_uncaught_escalated: expectation met
- Run ID / date (UTC): `L7-a1_node_exception_uncaught_escalated-20261211T161514-94cffb` / 2026-12-11T16:15:14+00:00
- Configuration: `{"fault": "RuntimeError", "retry_policy": "max_attempts=3", "handler": false}`
- Synthetic input: `{"case_id": "CASE-0001", "approval": {"decision": "approve", "reviewer": "reviewer-001"}}`
- Expected (declared before the run): Uncaught node exception, no handler. RuntimeError is in LangGraph's default no-retry list, so a retry policy does not retry it (1 attempt). The run raises; get_state shows the case state intact (audit ['intake'], eligibility pending); the application escalates and the case ends in manual_review with no draft call and no notice.
- Observed: {"raised": "RuntimeError: injected non-retryable failure at eligibility", "eligibility_attempts": 1, "state_after_failure": {"audit": ["intake"], "next": ["eligibility"]}, "final": "manual_review", "audit": ["intake", "escalated:app:RuntimeError at eligibility", "escalated:manual_review:RuntimeError at eligibility"], "ledger": {}}
- Log location: `/Users/pmamidala/Desktop/Chapter5/lab/runs/L7-a1_node_exception_uncaught_escalated-20261211T161514-94cffb.json`
- Failure or limit: Synthetic pipeline, injected faults, local machine, SQLite file or in-memory checkpointer, deterministic stand-in model. Says nothing about real tool or model failure rates, other backends, or what a regulator would accept as a fallback.

### a2_retryable_failure_recovers: expectation met
- Run ID / date (UTC): `L7-a2_retryable_failure_recovers-20261211T161514-64b528` / 2026-12-11T16:15:14+00:00
- Configuration: `{"fault": "ToolUnavailable x2", "retry_policy": "max_attempts=3"}`
- Synthetic input: `{"case_id": "CASE-0001", "approval": {"decision": "approve", "reviewer": "reviewer-001"}}`
- Expected (declared before the run): A retryable failure (ToolUnavailable) twice, retry policy of 3 attempts: the node succeeds on the third attempt (3 attempts counted) and the run reaches the human gate with no escalation.
- Observed: {"eligibility_attempts": 3, "next": ["human_review"], "audit": ["intake", "eligibility", "draft:v1"]}
- Log location: `/Users/pmamidala/Desktop/Chapter5/lab/runs/L7-a2_retryable_failure_recovers-20261211T161514-64b528.json`
- Failure or limit: Synthetic pipeline, injected faults, local machine, SQLite file or in-memory checkpointer, deterministic stand-in model. Says nothing about real tool or model failure rates, other backends, or what a regulator would accept as a fallback.

### a3_retries_exhausted_error_handler_to_manual_review: expectation met
- Run ID / date (UTC): `L7-a3_retries_exhausted_error_handler_to_manual_review-20261211T161514-4c5a63` / 2026-12-11T16:15:14+00:00
- Configuration: `{"fault": "ToolUnavailable always", "retry_policy": "max_attempts=2", "handler": true}`
- Synthetic input: `{"case_id": "CASE-0001", "approval": {"decision": "approve", "reviewer": "reviewer-001"}}`
- Expected (declared before the run): A retryable failure that never clears, 2 attempts, error handler configured: after the second attempt the handler runs (S3-30) and routes to manual_review inside the same run: no exception reaches the caller, audit keeps ['intake'] plus an error_handler entry, no draft call, no notice.
- Observed: {"final": "manual_review", "audit": ["intake", "error_handler:eligibility:ToolUnavailable", "escalated:manual_review:eligibility:ToolUnavailable"], "eligibility_attempts": 2, "ledger": {}}
- Log location: `/Users/pmamidala/Desktop/Chapter5/lab/runs/L7-a3_retries_exhausted_error_handler_to_manual_review-20261211T161514-4c5a63.json`
- Failure or limit: Synthetic pipeline, injected faults, local machine, SQLite file or in-memory checkpointer, deterministic stand-in model. Says nothing about real tool or model failure rates, other backends, or what a regulator would accept as a fallback.

### a4_nonretryable_error_handler_fires_immediately: expectation met
- Run ID / date (UTC): `L7-a4_nonretryable_error_handler_fires_immediately-20261211T161514-ca0d4d` / 2026-12-11T16:15:14+00:00
- Configuration: `{"fault": "RuntimeError", "retry_policy": "max_attempts=3", "handler": true}`
- Synthetic input: `{"case_id": "CASE-0001", "approval": {"decision": "approve", "reviewer": "reviewer-001"}}`
- Expected (declared before the run): A non-retryable exception (RuntimeError) with a retry policy AND an error handler: no retry (1 attempt), the handler fires immediately and routes to manual_review.
- Observed: {"final": "manual_review", "audit": ["intake", "error_handler:eligibility:RuntimeError", "escalated:manual_review:eligibility:RuntimeError"], "eligibility_attempts": 1}
- Log location: `/Users/pmamidala/Desktop/Chapter5/lab/runs/L7-a4_nonretryable_error_handler_fires_immediately-20261211T161514-ca0d4d.json`
- Failure or limit: Synthetic pipeline, injected faults, local machine, SQLite file or in-memory checkpointer, deterministic stand-in model. Says nothing about real tool or model failure rates, other backends, or what a regulator would accept as a fallback.

### b1_model_failure_retry_recovers: expectation met
- Run ID / date (UTC): `L7-b1_model_failure_retry_recovers-20261211T161515-dc43a7` / 2026-12-11T16:15:15+00:00
- Configuration: `{"fault": "ModelUnavailable x2", "retry_policy": "max_attempts=3"}`
- Synthetic input: `{"case_id": "CASE-0001", "approval": {"decision": "approve", "reviewer": "reviewer-001"}}`
- Expected (declared before the run): Model failure (ModelUnavailable) twice with a 3-attempt retry policy: the draft node succeeds on attempt 3 (3 model attempts counted), the draft is in state, and the run reaches the gate.
- Observed: {"model_attempts": 3, "has_draft": true, "next": ["human_review"], "interrupted": true}
- Log location: `/Users/pmamidala/Desktop/Chapter5/lab/runs/L7-b1_model_failure_retry_recovers-20261211T161515-dc43a7.json`
- Failure or limit: Synthetic pipeline, injected faults, local machine, SQLite file or in-memory checkpointer, deterministic stand-in model. Says nothing about real tool or model failure rates, other backends, or what a regulator would accept as a fallback.

### b2_model_failure_permanent_handler_to_manual_review: expectation met
- Run ID / date (UTC): `L7-b2_model_failure_permanent_handler_to_manual_review-20261211T161515-42b4ee` / 2026-12-11T16:15:15+00:00
- Configuration: `{"fault": "ModelUnavailable always", "retry_policy": "max_attempts=2", "handler": true}`
- Synthetic input: `{"case_id": "CASE-0001", "approval": {"decision": "approve", "reviewer": "reviewer-001"}}`
- Expected (declared before the run): Model failure that never clears, 2 attempts, handler: the case reaches manual_review inside the run; state keeps intake and eligibility, has NO draft field (no fabricated draft), 2 model attempts, no notice.
- Observed: {"final": "manual_review", "has_draft": false, "audit": ["intake", "eligibility", "error_handler:draft:ModelUnavailable", "escalated:manual_review:draft:ModelUnavailable"], "ledger": {"model_attempt": 2}}
- Log location: `/Users/pmamidala/Desktop/Chapter5/lab/runs/L7-b2_model_failure_permanent_handler_to_manual_review-20261211T161515-42b4ee.json`
- Failure or limit: Synthetic pipeline, injected faults, local machine, SQLite file or in-memory checkpointer, deterministic stand-in model. Says nothing about real tool or model failure rates, other backends, or what a regulator would accept as a fallback.

### b3_model_failure_uncaught_escalated: expectation met
- Run ID / date (UTC): `L7-b3_model_failure_uncaught_escalated-20261211T161515-ef01a4` / 2026-12-11T16:15:15+00:00
- Configuration: `{"fault": "ModelUnavailable always", "retry_policy": null, "handler": false}`
- Synthetic input: `{"case_id": "CASE-0001", "approval": {"decision": "approve", "reviewer": "reviewer-001"}}`
- Expected (declared before the run): Model failure with no retry policy and no handler: the run raises; state is intact with the draft step pending; the application's escalation (update_state as eligibility, then resume) reaches manual_review with no draft and no notice.
- Observed: {"raised": "ModelUnavailable: injected retryable failure at draft", "state_after_failure": {"audit": ["intake", "eligibility"], "next": ["draft"]}, "final": "manual_review", "audit": ["intake", "eligibility", "escalated:app:ModelUnavailable at draft", "escalated:manual_review:ModelUnavailable at draft"]}
- Log location: `/Users/pmamidala/Desktop/Chapter5/lab/runs/L7-b3_model_failure_uncaught_escalated-20261211T161515-ef01a4.json`
- Failure or limit: Synthetic pipeline, injected faults, local machine, SQLite file or in-memory checkpointer, deterministic stand-in model. Says nothing about real tool or model failure rates, other backends, or what a regulator would accept as a fallback.

### c1_crash_in_draft_manual_review_fallback: expectation met
- Run ID / date (UTC): `L7-c1_crash_in_draft_manual_review_fallback-20261211T161516-6473b3` / 2026-12-11T16:15:16+00:00
- Configuration: `{"fault": "os._exit(137) in draft", "durability": "sync", "recovery_policy": "manual"}`
- Synthetic input: `{"case_id": "CASE-0001", "approval": {"decision": "approve", "reviewer": "reviewer-001"}}`
- Expected (declared before the run): Hard crash (exit 137) inside the draft node, durability='sync'. A new process finds the checkpoint through eligibility intact (audit ['intake','eligibility'], draft pending, not waiting for a human), applies the manual-review policy, and the case ends in manual_review: no draft, no notice.
- Observed: {"exit_code_process_1": 137, "recover": {"before": {"next": ["draft"], "audit": ["intake", "eligibility"], "has_draft": false, "reviewer_decision": null, "waiting_for_human": false}, "action": "escalated_to_manual_review", "final": "manual_review", "audit": ["intake", "eligibility", "escalated:app:crash recovery: run did not complete", "escalated:manual_review:crash recovery: run did not complete"]}, "ledger": {"model_attempt": 1}}
- Log location: `/Users/pmamidala/Desktop/Chapter5/lab/runs/L7-c1_crash_in_draft_manual_review_fallback-20261211T161516-6473b3.json`
- Failure or limit: Synthetic pipeline, injected faults, local machine, SQLite file or in-memory checkpointer, deterministic stand-in model. Says nothing about real tool or model failure rates, other backends, or what a regulator would accept as a fallback.

### c2_crash_after_notice_effect_manual_review_fallback: expectation met
- Run ID / date (UTC): `L7-c2_crash_after_notice_effect_manual_review_fallback-20261211T161519-4e764b` / 2026-12-11T16:15:19+00:00
- Configuration: `{"fault": "os._exit(137) after the notice effect", "durability": "sync", "recovery_policy": "manual"}`
- Synthetic input: `{"case_id": "CASE-0001", "approval": {"decision": "approve", "reviewer": "reviewer-001"}}`
- Expected (declared before the run): Hard crash in notify AFTER the keyed notice was recorded but before the step was checkpointed, durability='sync'. A new process finds notify pending with the approval and earlier audit intact; the manual-review policy ends the case in manual_review. Exactly ONE notice exists in the ledger (the fallback sends none), so there is no duplicate; the reviewer must reconcile that one notice already went out.
- Observed: {"exit_code_resume_process": 137, "recover": {"before": {"next": ["notify"], "audit": ["intake", "eligibility", "draft:v1", "review:approve:reviewer-001"], "has_draft": true, "reviewer_decision": "approve", "waiting_for_human": false}, "action": "escalated_to_manual_review", "final": "manual_review", "audit": ["intake", "eligibility", "draft:v1", "review:approve:reviewer-001", "escalated:app:crash recovery: run did not complete", "escalated:manual_review:crash recovery: run did not complete"]}, "ledger": {"model_attempt": 1, "notice_attempt": 1, "notice_sent": 1}}
- Log location: `/Users/pmamidala/Desktop/Chapter5/lab/runs/L7-c2_crash_after_notice_effect_manual_review_fallback-20261211T161519-4e764b.json`
- Failure or limit: Synthetic pipeline, injected faults, local machine, SQLite file or in-memory checkpointer, deterministic stand-in model. Says nothing about real tool or model failure rates, other backends, or what a regulator would accept as a fallback.

### c3_crash_after_effect_auto_resume_idempotent: expectation met
- Run ID / date (UTC): `L7-c3_crash_after_effect_auto_resume_idempotent-20261211T161522-e6d30b` / 2026-12-11T16:15:22+00:00
- Configuration: `{"fault": "os._exit(137) after the notice effect", "durability": "sync", "recovery_policy": "auto"}`
- Synthetic input: `{"case_id": "CASE-0001", "approval": {"decision": "approve", "reviewer": "reviewer-001"}}`
- Expected (declared before the run): Same crash as c2 but the recovery policy is automatic resume: notify re-runs, the keyed notice is NOT duplicated (notice_sent == 1) while the unkeyed attempt counter shows 2 attempts; final approved.
- Observed: {"exit_code_resume_process": 137, "recover": {"before": {"next": ["notify"], "audit": ["intake", "eligibility", "draft:v1", "review:approve:reviewer-001"], "has_draft": true, "reviewer_decision": "approve", "waiting_for_human": false}, "action": "auto_resumed", "final": "approved", "audit": ["intake", "eligibility", "draft:v1", "review:approve:reviewer-001", "notify"]}, "ledger": {"model_attempt": 1, "notice_attempt": 2, "notice_sent": 1}}
- Log location: `/Users/pmamidala/Desktop/Chapter5/lab/runs/L7-c3_crash_after_effect_auto_resume_idempotent-20261211T161522-e6d30b.json`
- Failure or limit: Synthetic pipeline, injected faults, local machine, SQLite file or in-memory checkpointer, deterministic stand-in model. Says nothing about real tool or model failure rates, other backends, or what a regulator would accept as a fallback.

### c4_default_durability_crash_observation: not judged
- Run ID / date (UTC): `L7-c4_default_durability_crash_observation-20261211T161537-b76076` / 2026-12-11T16:15:37+00:00
- Configuration: `{"durability": "library default (the library docstring says it defaults to async)", "repeats": 5}`
- Synthetic input: `{"case_id": "CASE-0001", "approval": {"decision": "approve", "reviewer": "reviewer-001"}}`
- Expected (declared before the run): OBSERVATION ONLY (no prediction judged): with the default durability, crash in draft right after eligibility; count over 5 repeats how often the eligibility checkpoint survived. Docs (S3-16) say the async default carries a small risk of unwritten checkpoints on a crash. The crash here is injected within microseconds of the step, which is the worst case for a background write.
- Observed: {"eligibility_checkpoint_survived_in": "0 of 5", "runs": [{"exit_code": 137, "audit_after_crash": [], "next": []}, {"exit_code": 137, "audit_after_crash": [], "next": []}, {"exit_code": 137, "audit_after_crash": ["intake"], "next": []}, {"exit_code": 137, "audit_after_crash": [], "next": []}, {"exit_code": 137, "audit_after_crash": [], "next": []}]}
- Log location: `/Users/pmamidala/Desktop/Chapter5/lab/runs/L7-c4_default_durability_crash_observation-20261211T161537-b76076.json`
- Failure or limit: Synthetic pipeline, injected faults, local machine, SQLite file or in-memory checkpointer, deterministic stand-in model. Says nothing about real tool or model failure rates, other backends, or what a regulator would accept as a fallback.

### c5_durability_sync_vs_exit_after_crash: expectation met
- Run ID / date (UTC): `L7-c5_durability_sync_vs_exit_after_crash-20261211T161528-3e4ea2` / 2026-12-11T16:15:28+00:00
- Configuration: `{"modes": ["sync", "exit"], "fault": "os._exit(137) after the notice effect"}`
- Synthetic input: `{"case_id": "CASE-0001", "approval": {"decision": "approve", "reviewer": "reviewer-001"}}`
- Expected (declared before the run): Durability modes (S3-16), crash in notify during the resume. With durability='sync' the human_review step is checkpointed before the crash: afterwards next == ['notify'] and the approval is in state. With durability='exit' nothing from the resume invocation is saved: afterwards next == ['human_review'] and no approval in state (the approval progress is lost). In both cases the keyed notice count is 1.
- Observed: {"sync": {"exit_code": 137, "state": {"next": ["notify"], "audit": ["intake", "eligibility", "draft:v1", "review:approve:reviewer-001"], "has_draft": true, "reviewer_decision": "approve", "waiting_for_human": false}, "notices": 1}, "exit": {"exit_code": 137, "state": {"next": ["human_review"], "audit": ["intake", "eligibility", "draft:v1"], "has_draft": true, "reviewer_decision": null, "waiting_for_human": true}, "notices": 1}}
- Log location: `/Users/pmamidala/Desktop/Chapter5/lab/runs/L7-c5_durability_sync_vs_exit_after_crash-20261211T161528-3e4ea2.json`
- Failure or limit: Synthetic pipeline, injected faults, local machine, SQLite file or in-memory checkpointer, deterministic stand-in model. Says nothing about real tool or model failure rates, other backends, or what a regulator would accept as a fallback.

### d_pending_writes_successful_branch_not_rerun: expectation met
- Run ID / date (UTC): `L7-d_pending_writes_successful_branch_not_rerun-20261211T161515-d37104` / 2026-12-11T16:15:15+00:00
- Configuration: `{"fault": "ToolUnavailable once in flaky_branch", "retry_policy": null}`
- Synthetic input: `{"graph": "ok_branch || flaky_branch -> join"}`
- Expected (declared before the run): Pending writes (S3-15): two parallel nodes in one super-step, one fails once. After the failure, a second invoke(None) re-runs ONLY the failed node: ok_branch runs once in total, flaky_branch twice, and the join then completes.
- Observed: {"first_run": "ToolUnavailable: injected at parallel_b", "state_after_failure_next": ["flaky_branch"], "ledger": {"flaky_branch_run": 2, "ok_branch_run": 1}, "final": {"ok": "done", "flaky": "done", "joined": "yes", "audit": ["flaky_branch", "ok_branch", "join"]}}
- Log location: `/Users/pmamidala/Desktop/Chapter5/lab/runs/L7-d_pending_writes_successful_branch_not_rerun-20261211T161515-d37104.json`
- Failure or limit: Synthetic pipeline, injected faults, local machine, SQLite file or in-memory checkpointer, deterministic stand-in model. Says nothing about real tool or model failure rates, other backends, or what a regulator would accept as a fallback.

## L8
### a_baseline_repeated_runs: expectation met
- Run ID / date (UTC): `L8-a_baseline_repeated_runs-20261211T161538-d9636e` / 2026-12-11T16:15:38+00:00
- Configuration: `{"repeats": 20, "case": "CASE-0001", "model": "deterministic", "checkpointer": "InMemorySaver"}`
- Synthetic input: `{"case_id": "CASE-0001", "approval": {"decision": "approve", "reviewer": "reviewer-001"}}`
- Expected (declared before the run): 20 runs of the same case to the gate, one thread each: the path is identical in all 20 (intake, eligibility, draft, __interrupt__ = 3 node steps plus the interrupt), the draft text is identical in all 20, the model is attempted 20 times, and the token proxy is constant. Latency is recorded only.
- Observed: {"table3": {"route_consistency": {"numerator": 20, "denominator": 20, "unit": "runs", "value": 1.0}, "output_consistency": {"numerator": 20, "denominator": 20, "unit": "runs", "value": 1.0}, "step_count_node_steps": 3, "end_to_end_latency": {"n": 20, "mean_ms": 1.457, "median_ms": 1.227, "p95_ms": 1.617, "min_ms": 1.108, "max_ms": 5.352}, "node_latency": {"intake": {"n": 20, "mean_ms": 0.0, "median_ms": 0.0, "p95_ms": 0.001, "min_ms": 0.0, "max_ms": 0.001}, "eligibility": {"n": 20, "mean_ms": 0.001, "median_ms": 0.001, "p95_ms": 0.001, "min_ms": 0.001, "max_ms": 0.001}, "draft": {"n": 20, "mean_ms": 0.23, "median_ms": 0.156, "p95_ms": 0.213, "min_ms": 0.134, "max_ms": 1.603}, "human_review": …(full text in the JSON record)
- Log location: `/Users/pmamidala/Desktop/Chapter5/lab/runs/L8-a_baseline_repeated_runs-20261211T161538-d9636e.json`
- Failure or limit: One fixed synthetic case, deterministic fake model, trivial in-process nodes, InMemorySaver, local machine. Latency is elapsed time of this lab's code only and says nothing about real turnaround; cost is N/A; tokens are a whitespace proxy; consistency here means the same stand-in code gives the same path or output, not clinical correctness.

### b_replay_from_checkpoint_deterministic_model: expectation met
- Run ID / date (UTC): `L8-b_replay_from_checkpoint_deterministic_model-20261211T161538-52463d` / 2026-12-11T16:15:38+00:00
- Configuration: `{"repeats": 20, "case": "CASE-0001", "model": "deterministic", "replay_from": "checkpoint before draft"}`
- Synthetic input: `{"case_id": "CASE-0001", "approval": {"decision": "approve", "reviewer": "reviewer-001"}}`
- Expected (declared before the run): Replay 20 times from the checkpoint taken before the draft step (deterministic model): each replay re-executes only draft and reaches the same interrupt (path ['draft','__interrupt__'], 2 steps); intake and eligibility are NOT re-executed; the replayed draft equals the original; the model is attempted 1 + 20 times in total (replay re-executes, it does not read a cache; S3-29).
- Observed: {"table3": {"route_consistency": {"numerator": 20, "denominator": 20, "unit": "runs", "value": 1.0}, "output_consistency_vs_original": {"numerator": 20, "denominator": 20, "unit": "runs", "value": 1.0}, "step_count_per_replay": 1, "replay_latency": {"n": 20, "mean_ms": 0.714, "median_ms": 0.701, "p95_ms": 0.826, "min_ms": 0.623, "max_ms": 0.84}, "tokens_proxy_per_replay": 11, "cost": "N/A (fake model, no billing)"}, "nodes_executed_during_replays": {"draft": 20, "human_review": 20}, "model_attempts_total": 21}
- Log location: `/Users/pmamidala/Desktop/Chapter5/lab/runs/L8-b_replay_from_checkpoint_deterministic_model-20261211T161538-52463d.json`
- Failure or limit: One fixed synthetic case, deterministic fake model, trivial in-process nodes, InMemorySaver, local machine. Latency is elapsed time of this lab's code only and says nothing about real turnaround; cost is N/A; tokens are a whitespace proxy; consistency here means the same stand-in code gives the same path or output, not clinical correctness.

### c_replay_with_varying_model_differs: expectation met
- Run ID / date (UTC): `L8-c_replay_with_varying_model_differs-20261211T161538-ac0ba3` / 2026-12-11T16:15:38+00:00
- Configuration: `{"repeats": 20, "case": "CASE-0001", "model": "varying stand-in (output depends on call count)"}`
- Synthetic input: `{"case_id": "CASE-0001", "approval": {"decision": "approve", "reviewer": "reviewer-001"}}`
- Expected (declared before the run): Replay with a model stand-in whose output changes on every call (a stand-in for a live nondeterministic model): the replayed draft DIFFERS from the original (S3-28), the path is the same, and the earlier checkpoint's recorded state is unchanged by the replay. Recorded state is stable; re-executed output is not.
- Observed: {"original_draft": "FICTIONAL DRAFT v1: recommend approve under fictional policy FP-MRI-001 v1 [variant #1]", "replayed_draft": "FICTIONAL DRAFT v1: recommend approve under fictional policy FP-MRI-001 v1 [variant #2]", "replay_path": ["draft", "__interrupt__"], "earlier_checkpoint_unchanged": true, "route_consistency_original_vs_replay": {"numerator": 1, "denominator": 1, "unit": "replays", "value": 1.0}}
- Log location: `/Users/pmamidala/Desktop/Chapter5/lab/runs/L8-c_replay_with_varying_model_differs-20261211T161538-ac0ba3.json`
- Failure or limit: One fixed synthetic case, deterministic fake model, trivial in-process nodes, InMemorySaver, local machine. Latency is elapsed time of this lab's code only and says nothing about real turnaround; cost is N/A; tokens are a whitespace proxy; consistency here means the same stand-in code gives the same path or output, not clinical correctness.

### d_replay_from_final_checkpoint_is_noop: expectation met
- Run ID / date (UTC): `L8-d_replay_from_final_checkpoint_is_noop-20261211T161538-66bf7a` / 2026-12-11T16:15:38+00:00
- Configuration: `{"repeats": 20, "case": "CASE-0001", "replay_from": "final checkpoint"}`
- Synthetic input: `{"case_id": "CASE-0001", "approval": {"decision": "approve", "reviewer": "reviewer-001"}}`
- Expected (declared before the run): Replay from the FINAL checkpoint of a completed case is a no-op (S3-29): zero node steps, the model-attempt and notice counts do not change.
- Observed: {"steps": 0, "ledger_before": [1, 1, 1], "ledger_after": [1, 1, 1]}
- Log location: `/Users/pmamidala/Desktop/Chapter5/lab/runs/L8-d_replay_from_final_checkpoint_is_noop-20261211T161538-66bf7a.json`
- Failure or limit: One fixed synthetic case, deterministic fake model, trivial in-process nodes, InMemorySaver, local machine. Latency is elapsed time of this lab's code only and says nothing about real turnaround; cost is N/A; tokens are a whitespace proxy; consistency here means the same stand-in code gives the same path or output, not clinical correctness.

### e_fork_counterfactual_branch: expectation met
- Run ID / date (UTC): `L8-e_fork_counterfactual_branch-20261211T161538-a3c084` / 2026-12-11T16:15:38+00:00
- Configuration: `{"repeats": 20, "case": "CASE-0001", "fork": "eligibility set to 'unknown (fork)' at the checkpoint before draft"}`
- Synthetic input: `{"case_id": "CASE-0001", "approval": {"decision": "approve", "reviewer": "reviewer-001"}}`
- Expected (declared before the run): Fork (counterfactual branch): update the checkpoint before draft so eligibility is 'unknown (fork)', then resume. The branch routes to manual_review without calling the model again; every checkpoint of the original branch is still present, so the original run remains reconstructable. A fork is a new case history, not a replay.
- Observed: {"fork_path": ["manual_review"], "original_checkpoints_still_present": true, "checkpoints_before": 5, "checkpoints_after": 7, "model_attempts_unchanged": true}
- Log location: `/Users/pmamidala/Desktop/Chapter5/lab/runs/L8-e_fork_counterfactual_branch-20261211T161538-a3c084.json`
- Failure or limit: One fixed synthetic case, deterministic fake model, trivial in-process nodes, InMemorySaver, local machine. Latency is elapsed time of this lab's code only and says nothing about real turnaround; cost is N/A; tokens are a whitespace proxy; consistency here means the same stand-in code gives the same path or output, not clinical correctness.

### f_autogen_replay_from_application_checkpoint: expectation met
- Run ID / date (UTC): `L8-f_autogen_replay_from_application_checkpoint-20261211T161538-88f420` / 2026-12-11T16:15:38+00:00
- Configuration: `{"repeats": 10, "case": "CASE-0001", "framework": "autogen-agentchat 0.7.5", "team": "RoundRobinGroupChat", "replay_from": "application checkpoint 3"}`
- Synthetic input: `{"case_id": "CASE-0001", "approval": {"decision": "approve", "reviewer": "reviewer-001"}}`
- Expected (declared before the run): AutoGen 0.7.5 counterpart (application-built checkpoints from L6): 10 replays from the checkpoint taken after eligibility each re-execute draft then stop at the gate (path ['draft','review_gate'], 2 messages), outputs identical across replays, and the model is attempted once per replay (1 + 10 in total). Same fixture, same stand-in model; implementation effort (36 application-written persistence lines, L6 c) is reported separately from these runtime numbers.
- Observed: {"table3": {"route_consistency": {"numerator": 10, "denominator": 10, "unit": "runs", "value": 1.0}, "output_consistency": {"numerator": 10, "denominator": 10, "unit": "runs", "value": 1.0}, "step_count_per_replay": 2, "run_latency": {"n": 10, "mean_ms": 1.488, "median_ms": 1.469, "p95_ms": 1.842, "min_ms": 1.384, "max_ms": 1.842}, "load_state_latency": {"n": 10, "mean_ms": 0.537, "median_ms": 0.512, "p95_ms": 0.638, "min_ms": 0.508, "max_ms": 0.638}, "tokens_proxy_per_replay": 11, "cost": "N/A (replay client, no billing)"}, "model_calls_before_replays": 1, "model_calls_total": 11}
- Log location: `/Users/pmamidala/Desktop/Chapter5/lab/runs/L8-f_autogen_replay_from_application_checkpoint-20261211T161538-88f420.json`
- Failure or limit: One fixed synthetic case, deterministic fake model, trivial in-process nodes, InMemorySaver, local machine. Latency is elapsed time of this lab's code only and says nothing about real turnaround; cost is N/A; tokens are a whitespace proxy; consistency here means the same stand-in code gives the same path or output, not clinical correctness.
