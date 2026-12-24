# agent-orchestration
Agent Orchestration with Lang Chain/Graph and Autogen

Small, repeatable tests of how agent orchestration handles state, checkpoints, human review, repeated effects and audit records. The scenario is a prior authorization workflow.

## Contents
| Folder | What it holds |
|---|---|
| [`lab/`](lab/README.md) | Labs L1 to L8 on fictional cases: state and reducers, checkpoint and resume, routing, human gate, memory, AutoGen resume, failure injection, replay |
| [`lab/imr_case/`](lab/imr_case/README.md) | One published California appeal record run three ways: LangGraph, AutoGen and a plain Python script |

## Versions
Python 3.12.14, langgraph 1.3.1, langchain 1.5.3 and AutoGen 0.7.5. All packages are pinned in [`lab/requirements.lock`](lab/requirements.lock).

## Run
    cd lab
    uv venv --python 3.12.14 .venv-l1l3
    uv pip install --python .venv-l1l3/bin/python -r requirements.lock
    .venv-l1l3/bin/python -m pytest tests -q
    .venv-l1l3/bin/python imr_case/run_langgraph.py

Each folder README lists the other commands. No API key or live AI model is needed.

## Data
- Labs L1 to L8 use fictional data only.
- `lab/imr_case/` uses one record from the California Department of Managed Health Care's [Independent Medical Review data](https://data.chhs.ca.gov/dataset/independent-medical-review-imr-determinations-trend). It is an external appeal after a denial, not an initial request.
- Modified: one-record subset, selected fields, text extracted from Findings. Not official State data. Workflow events: simulated.
- The [State's terms](https://data.chhs.ca.gov/pages/terms) cover that data. No code license has been declared for this repository.

## Limits
These are mechanism tests on pinned versions. They do not measure decision accuracy, turnaround, denial rates or cost, and they do not rank the frameworks.
