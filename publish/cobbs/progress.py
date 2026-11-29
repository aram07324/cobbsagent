"""Timestamped phase timing for progress output."""

from __future__ import annotations

from datetime import datetime
import time


def log_phase(phase: str, started_at: float) -> None:
    timestamp = datetime.now().astimezone().isoformat(timespec="milliseconds")
    elapsed = time.perf_counter() - started_at
    print(f"{timestamp} [phase={phase}] elapsed={elapsed:.3f}s")
