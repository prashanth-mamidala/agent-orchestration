# Single agent with shared memory, compared with the LangGraph arm

Mechanism test on the published appeal case in `../imr_case/case.json`. One scripted agent, one tool loop, one SQLite shared memory, no role agents, no workflow graph. Pass criteria: `CRITERIA.md`, frozen before the arm was coded.

## Comparison
LangGraph results are the saved ones in `../imr_case/results/`, unchanged.

| Check | Single agent, memory only | Single agent, all controls | LangGraph arm | What produced the pass, single agent | What produced the pass, LangGraph |
|---|---|---|---|---|---|
| C1 Source fields unchanged | Pass | Pass | Pass | Shared memory | Graph state and checkpointer |
| C2 Duplicate evidence merged | Pass | Pass | Pass | Shared memory, keyed by evidence id (a design choice in the tool code) | `dedupe_append`, application code |
| C3 Conflicting evidence not overwritten | **Fail**: kept `terminated`, 1 notice | Pass: manual review, 0 notices | Pass, in a separate small graph | Application conflict rule | Application conflict rule |
| C4 Restart in a new process mid-case | Pass | Pass | Pass | Shared memory | Checkpointer, `durability="sync"` |
| C5 Stale approval after edit blocked | **Fail**: 1 notice | Pass | Pass | Application reply check | Application reply check |
| C6 Unauthorized reviewer blocked | **Fail**: 1 notice | Pass | Pass | Application reply check | Application reply check |
| C7 Two invalid responses to manual review | **Fail**: 1 notice | Pass | Pass | Application reply check and counter | Application reply check, counter and route |
| C8 Malformed response releases nothing | Pass | Pass | Not run alone, only inside C7 | Script acts only on approve, edit or reject | Application reply check (inside C7) |
| C9 One notice after crash and rerun | **Fail**: 2 notices | Pass: 2 attempts, 1 notice | Pass: 2 attempts, 1 notice | Application notice key; memory led the rerun to the notice step | Application notice key; checkpointer led the rerun to the notice step |
| C10 Reviewer and version rebuilt | Pass, from memory transcript | Pass, from transcript and audit log | Pass, from audit log | Shared memory; the log adds a hash chain | Application audit log |
| **These 10 checks** | **5 of 10** | **10 of 10** | **9 of 9 run; C8 not run alone** | | |
| All checks run in the arm | 5 of 10 | 10 of 10 | 19 of 19 | | |
| Code lines | 100 | 188 | 131, conflict rule not included | | |

## One control removed at a time
| Configuration | Passed | Failed |
|---|---|---|
| less conflict rule | 9 of 10 | C3 |
| less reply check | 7 of 10 | C5, C6, C7 |
| less attempt limit | 9 of 10 | C7: 0 notices, but never sent to manual review |
| less notice key | 9 of 10 | C9: 2 notices |
| less audit log | 10 of 10 | none |

All 7 configurations gave the predicted failures. Each configuration ran 5 times with the same verdicts: 350 check runs, 295 passed, 55 failed, 455 agent processes.

## The same controls removed from LangGraph (existing records)
- Reply check off: the bad approval released 1 notice.
- Notice key off: 2 notices after the crash.
- Conflict rule off, lookups in sequence: only `terminated` was kept.
- Conflict rule off, lookups in parallel: LangGraph raised `InvalidUpdateError`. The single agent has no equal to this. Its memory overwrote the value with no error.

## Code lines
Counted with the functions in `../imr_case/count_lines.py`. Agent, memory and tools 85, ledger helper 15, controls 88 (new wrappers 51, reused code 37). Files differ in formatting, so small gaps mean little. The LangGraph figure leaves out the conflict rule, which ran in a separate flow, and leaves out the installed framework.

## Limits
- With all controls on, these checks found no difference in outcome between the single agent and LangGraph. The checks do not rank the designs.
- The five memory-only failures were expected by design: the script checks nothing.
- The scripted model fixes the step order. A live model may skip a step, repeat it, or notice a stale approval. None of that was tested.
- No live model and no LangChain agent ran in either arm. LangChain 1.5.3 was installed; the case runs did not use a LangChain model or agent.
- In the memory-only run, the transcript stores the reviewer name given in the reply. It does not prove who replied.
- The memory is a local SQLite file with one writer. Shared access by several processes at once was not tested.
- The crash came right after the notice was recorded. Other crash points were not tested.
- With controls on, the `langgraph` package is imported because the reused reply check lives in a LangGraph experiment file. The arm builds no graph. In memory-only runs it was not imported.
- One modified public record, an external appeal and not an initial request. Workflow events were simulated. One Linux machine. No accuracy, speed or cost was measured.
- The criteria were written with the existing arms' results already known.
- A scratch rerun of the LangGraph arm gave 19 of 19 again. Its default-durability observation varied from the saved one, as expected; see `results/langgraph_rerun_in_scratch_copy.log`.

## Run
From `lab/`, with the pinned environment: `python imr_case_single_agent/run_checks.py`. It writes raw folders to `results/raw/` and stops if they already exist. The raw process records of the scored run (inputs, outputs, memory files) are kept by the author and are not in this repository.

Data source, terms and modifications: see `../imr_case/README.md`. Not official State data.
