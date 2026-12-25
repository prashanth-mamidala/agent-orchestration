# Run log
- 2026-12-25 00:23:25 UTC: `CRITERIA.md` frozen (SHA-256 in `CRITERIA.sha256`), before any arm code existed.
- 2026-12-25 00:24:26 UTC: first and only scored run started. No error, no timeout, no code change after it.
- 2026-12-25 00:26 UTC: one manual start of `agent.py` in a scratch folder to look at start-up time. Not scored.
- `count_lines.py` was written during the scored run. It does not touch the arm.
- After the scored run, `run_langgraph.py` was run once in a scratch copy of the lab: 19 of 19. The repository copy was not run.
