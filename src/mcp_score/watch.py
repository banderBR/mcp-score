"""Watch mode: re-score whenever watched files change.

Polling with mtime snapshots — no platform APIs, no dependencies. The
snapshot/diff helpers are pure and unit-tested; the loop is a thin shell
the CLI drives with Ctrl-C to stop.
"""

from __future__ import annotations

import os
import time

_SKIP_DIRS = {".git", "__pycache__", "node_modules", ".venv", "venv", ".tox"}
_MAX_FILES = 5000


def snapshot(paths: list[str]) -> dict[str, float]:
    """Map path -> mtime for files under the given files/directories."""
    result: dict[str, float] = {}
    for root_path in paths:
        if os.path.isfile(root_path):
            try:
                result[root_path] = os.path.getmtime(root_path)
            except OSError:
                pass
            continue
        for dirpath, dirnames, filenames in os.walk(root_path):
            dirnames[:] = [d for d in dirnames if d not in _SKIP_DIRS]
            for filename in filenames:
                if len(result) >= _MAX_FILES:
                    return result
                path = os.path.join(dirpath, filename)
                try:
                    result[path] = os.path.getmtime(path)
                except OSError:
                    continue
    return result


def changed(before: dict[str, float], after: dict[str, float]) -> list[str]:
    """Paths added, removed, or modified between two snapshots."""
    return sorted(p for p in set(before) | set(after)
                  if before.get(p) != after.get(p))


def watch(paths: list[str], run, interval: float = 1.0,
          max_runs: int | None = None, sleep=time.sleep) -> int:
    """Run once immediately, then again after every change. Returns run count.

    `run(changed_paths)` is called for the first run with [] and then with
    the paths that changed. KeyboardInterrupt stops cleanly.
    """
    runs = 0
    state = snapshot(paths)
    try:
        run([])
        runs += 1
        while max_runs is None or runs < max_runs:
            sleep(interval)
            new_state = snapshot(paths)
            diff = changed(state, new_state)
            if diff:
                state = new_state
                run(diff)
                runs += 1
    except KeyboardInterrupt:
        pass
    return runs
