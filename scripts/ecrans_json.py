"""The answers of the phone's engine for the demo data, for the Android screen captures (`android/app/src/test`).

    COACH_DATA_DIR=data-demo uv run python scripts/ecrans_json.py android/app/build/ecrans

Writes one file per athlete: {operation: [{"args": {...}, "reply": {...}}, ...]}. The captures answer each call with the
entry whose arguments match, else the first one of that operation. Only reads, except that an athlete without any data
(« Vide ») is added when missing, for the captures of an empty app.
"""
from __future__ import annotations

import json
import os
import sys
from datetime import date, timedelta
from pathlib import Path

from coach import athletes, mobile

READ = ["state", "today", "plan", "plans", "free", "goals", "progress", "settings", "phone", "generator", "library",
        "activities", "report"]


def answers(slug: str) -> dict:
    out: dict[str, list] = {}

    def ask(name: str, **args) -> dict:
        r = json.loads(mobile.call(name, json.dumps(args), slug))
        out.setdefault(name, []).append({"args": args, "reply": r})
        return r.get("data") or {}

    for name in READ:
        ask(name)
    ask("activities", days=91, sport="run")
    for row in ask("activities", days=20000, sport="all").get("rows", [])[:3]:
        ask("activity", label_id=row["label_id"])
    g = ask("generator")
    if g.get("date"):
        keys = ["program", "date", "weeks", "distance_m", "ascent_m", "goal", "goal_time", "run_days", "long_day", "any_days",
                "sessions_start", "sessions_end", "quality", "start_km", "peak_km", "vma_kmh"]
        ask("draft_preview", params={k: g.get(k) for k in keys})
        if g.get("distance_m"):
            ask("estimate", distance_m=g["distance_m"], ascent_m=0, day=g["date"])
    lib = ask("library")
    for w in lib.get("items", [])[:1]:
        ask("free_preview", params={"key": w["key"], "level": 0})
    p = ask("plan")
    week = (p.get("weeks") or [{}])[0] if isinstance(p, dict) else {}
    for d in (week.get("days") or [])[:7]:
        ask("plan_editor", day=d["date"])
    tomorrow = (date.today() + timedelta(days=1)).isoformat()
    ask("plan_editor", day=tomorrow)
    return out


def main(folder: str) -> None:
    root = Path(folder)
    root.mkdir(parents=True, exist_ok=True)
    mobile.init(os.environ.get("COACH_DATA_DIR", "data"))
    if not any(a["slug"] == "vide" for a in athletes.listing()):
        athletes.create("Vide")
    for a in athletes.listing():
        (root / f"{a['slug']}.json").write_text(json.dumps(answers(a["slug"]), ensure_ascii=False))
        print(a["slug"])


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "android/app/build/ecrans")
