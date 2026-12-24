# One published appeal case, three arms (mechanism test)

The same published case was run through LangGraph, AutoGen and a plain Python script. The test covered state handling, restart, reviewer checks, repeated notices and audit reconstruction. It did not measure decision accuracy, speed or cost.

## Data source and terms
- Source: California Department of Managed Health Care, "Independent Medical Review (IMR) Determinations, Trend," California Health and Human Services Open Data Portal, Jun. 16, 2017, updated Jun. 1, 2026. [Online]. Available: https://data.chhs.ca.gov/dataset/independent-medical-review-imr-determinations-trend. Accessed: Dec. 23, 2026.
- June 16, 2017 is the date the portal record was created. The portal has no field named "publication date".
- Terms: https://data.chhs.ca.gov/pages/terms. The State data is provided as is, without a State warranty.
- **Modified: one-record subset, selected fields, text extracted from Findings. Not official State data. Workflow events: simulated.**
- The analysis is the author's own and is not credited to the State.
- The data terms apply to `case.json` and to the case text repeated in `results/`. They are separate from any license on the code in this repository. No code license has been declared here.

## The case
- Stage: an **external appeal after a health plan denial**, not an initial prior authorization request.
- The record is relabeled `IMR-CASE-A`. The State's reference number was left out of this repository.
- Six values are dataset fields. `RequestedService` and `PriorAuthStatement` were extracted from the Findings text, and the statement is cut mid-sentence. See `field_origin` in `case.json`.
- Age range, gender, diagnosis subcategory and the rest of the narrative were left out.
- The published outcome was held back from the workflow and kept only under `held_out`.

## Simulated events
Draft, reviewers, approvals, edit, crash, notice and conflicting coverage values. "Approve" released a test packet. It did not approve a treatment. No live AI model ran.

## Versions
Python 3.12.14, langgraph 1.3.1, langgraph-checkpoint-sqlite 3.1.3, langchain 1.5.3, AutoGen 0.7.5, all pinned in `../requirements.lock`. The recorded runs used Linux x86_64 on December 24, 2026 (UTC). The other lab records used macOS.

## Run
From `lab/`:

    uv venv --python 3.12.14 .venv-l1l3
    uv pip install --python .venv-l1l3/bin/python -r requirements.lock
    .venv-l1l3/bin/python imr_case/run_langgraph.py
    .venv-l1l3/bin/python imr_case/run_autogen.py
    .venv-l1l3/bin/python imr_case/run_baseline.py
    .venv-l1l3/bin/python imr_case/conflict_and_trace.py
    .venv-l1l3/bin/python imr_case/count_lines.py

No network or API key is needed after installation. Each run overwrites its file in `results/`.

## Results
| Arm | Recorded result |
|---|---|
| LangGraph | 19 of 19 checks passed with `durability="sync"` |
| AutoGen | 7 of 7 checks passed, on a smaller set of checks |
| Plain script | 3 of 10 checks passed, 7 failed |
| Plain script fixed by hand (supplementary) | 9 of 9 checks passed. The evidence merge step was dropped from this version, so the duplicate evidence check was not run |

- With LangGraph's default durability, the completed review step was not saved in 4 of 5 hard kills, although the notice had gone out. In 3 of those 4, the stored reviewer reply let the run finish without a new approval, and the log then held two review entries for one approval. In 1, the run waited for a new approval. These counts can vary between runs.
- LangGraph supplied checkpoint, pause and resume. Approval checks, the notice key, the audit log and the conflict rule were application code.
- The conflict check for LangGraph and AutoGen ran in small separate flows.

## Limits
- One case, one machine, scripted reviewers.
- The arms ran different numbers of checks, so the totals do not rank the frameworks.
- The plain script lacked a checkpoint, enforced gate, notice key and audit log by design, so most of its failures were expected.
- AutoGen had no crash test, no stale approval after an edit and no hash-chained log.
