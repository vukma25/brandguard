from __future__ import annotations

import json
import os
import sys
import threading
from typing import Any

PROGRESS_PREFIX = "BRANDGUARD_PROGRESS:"
_progress_lock = threading.Lock()


def emit_progress(
    stage: str,
    message: str,
    *,
    phase: int | None = None,
    total_phases: int | None = None,
    **details: Any,
) -> None:
    if os.getenv("BRANDGUARD_WEB_PROGRESS") != "1":
        return

    event: dict[str, Any] = {
        "stage": stage,
        "message": message,
        "state": details.pop("state", "running"),
    }
    if phase is not None:
        event["phase"] = phase
    if total_phases is not None:
        event["total_phases"] = total_phases
    event.update(details)
    with _progress_lock:
        print(
            PROGRESS_PREFIX + json.dumps(event, ensure_ascii=False),
            file=sys.stderr,
            flush=True,
        )
