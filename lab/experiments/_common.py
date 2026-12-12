"""Helpers shared by the experiments."""
from __future__ import annotations

import logging
import time
from pathlib import Path
from typing import Any, Callable

RUNS_DIR = Path(__file__).resolve().parent.parent / "runs"


def setup_logging(name: str, runs_dir: Path = RUNS_DIR) -> logging.Logger:
    runs_dir.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger(f"pa_lab.{name}")
    logger.setLevel(logging.INFO)
    if not logger.handlers:
        handler = logging.FileHandler(runs_dir / f"{name}.log")
        formatter = logging.Formatter("%(asctime)sZ %(levelname)s %(message)s")
        formatter.converter = time.gmtime  # timestamps are UTC, matching the trailing Z
        handler.setFormatter(formatter)
        logger.addHandler(handler)
    return logger


def attempt(fn: Callable[[], Any]) -> tuple[str, Any]:
    """Run fn and report ('ok', result) or ('error', 'ExceptionType: message')."""
    try:
        return "ok", fn()
    except Exception as exc:  # observed behaviour is the data; never swallow silently
        return "error", f"{type(exc).__name__}: {str(exc)[:300]}"
