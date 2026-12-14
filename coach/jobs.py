"""Long operations started from the app (COROS sync, login, analysis): one at a time per athlete, in a thread, with
their messages readable while they run."""
from __future__ import annotations

import threading
import uuid
from typing import Callable

_jobs: dict[str, dict] = {}
_lock = threading.Lock()


class Busy(RuntimeError):
    pass


def start(athlete: str, name: str, work: Callable[[Callable[[str], None]], object]) -> dict:
    with _lock:
        running = next((j for j in _jobs.values() if j["athlete"] == athlete and j["status"] == "running"), None)
        if running:
            raise Busy(f"Déjà en cours : {running['name']}.")
        for k in [k for k, j in _jobs.items() if j["status"] != "running"][:-20]:
            del _jobs[k]
        job = _jobs[uuid.uuid4().hex] = {"athlete": athlete, "name": name, "status": "running", "log": [], "error": None}
        job["id"] = next(k for k, v in _jobs.items() if v is job)

    def run() -> None:
        try:
            result = work(job["log"].append)
            job["result"] = result if isinstance(result, (dict, list, str, int)) else None
            job["status"] = "done"
        except Exception as e:  # noqa: BLE001 - every failure is shown in the app
            from coach.sources.coros_base import NeedsLogin, describe, root_error
            job["error"], job["needs_login"] = describe(e), isinstance(root_error(e), NeedsLogin)
            job["status"] = "failed"
    threading.Thread(target=run, name=f"coach-{name}", daemon=True).start()
    return job


def get(athlete: str, job_id: str) -> dict | None:
    j = _jobs.get(job_id)
    return j if j and j["athlete"] == athlete else None
