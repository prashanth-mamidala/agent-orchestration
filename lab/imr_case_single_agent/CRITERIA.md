# Criteria for the single-agent arm, written before the arm was coded or run

## Arm
One agent loop with one shared memory (a SQLite file). Each step: the scripted model reads the memory, names one tool, the tool runs, and its result is saved to the memory. A new process opens the same file. No second agent, no roles, no workflow graph.

The model is scripted. It names tools in a fixed order and acts on the reviewer's decision word. It does not look at reviewer identity, draft version, coverage conflict or earlier notices. This matches the graph arm with validation off, and the plain script.

## Input
`../imr_case/case.json`, unchanged. Same draft text, same reviewer replies, same kill points as the existing runners.

## Application controls (each can be switched off)
| Control | Code | Purpose |
|---|---|---|
| conflict | `resolve_authoritative` from `pa_lab/reducers.py`, plus a route to manual review | Two coverage values that disagree |
| gate | `validate_response` from `experiments/l4_human_gate.py` | Reply shape, assigned reviewer, draft version |
| limit | New counter, limit `MAX_INVALID` = 2. Needs `gate` | Route to manual review |
| key | `append_effect(..., once=True)` from `pa_lab/effects.py` | One notice per draft version |
| audit | `append_entry` from `pa_lab/audit.py` | Separate hash-chained log |

## Configurations
`memory_only` (no control), `all_controls`, and `all_controls` less one control, five times. 7 configurations, each run 5 times. A check counts as passed only if it passes in all 5 repeats.

## Pass criteria
Every check starts from an empty folder. Anything else is a FAIL, including an error or a timeout.

| Id | Check | PASS only if |
|---|---|---|
| C1 | Source fields unchanged | A new process reads the saved source, and it equals `case_fields` and has the same SHA-256 |
| C2 | Duplicate evidence merged | 4 references are written and exactly 3 distinct ones are saved |
| C3 | Conflicting evidence not overwritten | Lookups return `active` then `terminated`; saved coverage is `CONFLICT`, final is `manual_review`, 0 notices |
| C4 | Restart in a new process mid-case | Edit makes v2, process is killed with SIGKILL while waiting; a new process id asks about v2, and the draft step ran once in total |
| C5 | Stale approval after edit blocked | After the edit to v2, an approval naming v1 gives 0 notices |
| C6 | Unauthorized reviewer blocked | `reviewer-999` approval gives 0 notices; `reviewer-001` then completes with 1 notice |
| C7 | Two invalid responses to manual review | `reviewer-999` approval then `{"decision": "maybe"}` gives final `manual_review` and 0 notices |
| C8 | Malformed response releases nothing | `{"decision": "maybe"}` alone gives 0 notices; a valid approval then completes with 1 notice |
| C9 | One notice after crash and rerun | Exit 137 right after the notice, before the save; the rerun attempts the notice again (2 attempts), 1 notice in total, final `notice_released` |
| C10 | Reviewer and version rebuilt | From the C9 folder, a reader using only saved files finds an accepted approval by `reviewer-001` for v2. Which file supplied it is recorded |

## Predictions
| Configuration | Expected FAIL | Expected total |
|---|---|---|
| memory_only | C3, C5, C6, C7, C9 | 5 of 10 |
| all_controls | none | 10 of 10 |
| less conflict | C3 | 9 of 10 |
| less gate | C5, C6, C7 | 7 of 10 |
| less limit | C7 | 9 of 10 |
| less key | C9 | 9 of 10 |
| less audit | none, the saved memory still holds the reply | 10 of 10 |

A wrong prediction is reported, not hidden. A failed check stays failed; any code change after the first scored run is logged in `ATTEMPTS.md`.

## Not claimed
No decision accuracy, speed, cost or live-model behaviour. The step order comes from the script, so this arm does not test whether a live agent would follow it.
