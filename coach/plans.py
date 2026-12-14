"""Every plan the athlete had, with its dates, and whether the app holds runs against it.

A plan can be followed (the default), not followed (the athlete says so: injured, changed their mind), or abandoned from a
day on. A finished plan that was barely followed is not held against the athlete either, unless they turn it back on.
While a day is not followed, nothing refers to the plan there: no mark, no missed session, no comparison.
The plan ID of a COROS plan is only a key here: it is never shown."""
from __future__ import annotations

import hashlib
import json
from datetime import date

from coach.db import DB

KEY = "plan_history"
LOW = 0.4  # a finished plan where fewer than 40 % of the sessions were run as written was not followed
GAP = 14  # days without anything planned split two old plans that nobody recorded


class PlanError(ValueError):
    pass


def _key(p: dict) -> str:
    return str(p.get("id") or f"{p.get('name')}|{p.get('start')}")


def _load(db: DB) -> list[dict]:
    return json.loads(db.get_meta(KEY) or "[]")


def _save(db: DB, items: list[dict]) -> None:
    db.set_meta(KEY, json.dumps(sorted(items, key=lambda x: x["start"])))


def _unknown(db: DB, known: list[dict]) -> list[dict]:
    """Planned days outside every recorded plan (synced before plans were recorded): one plan per stretch of days."""
    out: list[dict] = []
    for row in db.plan_days():
        d = row["date"]
        if any(p["start"] <= d <= p["end"] for p in known) or not row["courses"]:
            continue
        if out and (date.fromisoformat(d) - date.fromisoformat(out[-1]["end"])).days <= GAP:
            out[-1]["end"] = d
        else:
            out.append({"key": f"old|{d}", "name": "", "start": d, "end": d, "source": "coros", "follow": None, "abandoned": None})
    for p in out:
        p["name"] = f"Plan du {_fr(p['start'])} au {_fr(p['end'])}"
    return out


def _fr(iso: str) -> str:
    d = date.fromisoformat(iso)
    return f"{d.day} {['janv.', 'févr.', 'mars', 'avr.', 'mai', 'juin', 'juil.', 'août', 'sept.', 'oct.', 'nov.', 'déc.'][d.month - 1]} {d.year}"


def history(db: DB) -> list[dict]:
    """The plans, oldest first. The current one is recorded the first time it is seen, and its dates follow it."""
    items = _load(db)
    cur = json.loads(db.get_meta("plan") or "null")
    changed = False
    if cur and cur.get("start") and cur.get("end"):
        k = _key(cur)
        mine = next((p for p in items if p["key"] == k), None)
        if not mine:
            items.append({"key": k, "name": cur.get("name") or "Plan", "start": cur["start"], "end": cur["end"],
                          "source": "local" if cur.get("source") == "local" else "coros", "follow": None, "abandoned": None})
            changed = True
        elif (mine["name"], mine["start"], mine["end"]) != (cur.get("name") or mine["name"], cur["start"], cur["end"]):
            mine |= {"name": cur.get("name") or mine["name"], "start": cur["start"], "end": cur["end"]}
            changed = True
    old = _unknown(db, items)
    if old:
        items += old
        changed = True
    if changed:
        _save(db, items)
    return sorted(items, key=lambda x: x["start"])


def current_key(db: DB) -> str | None:
    cur = json.loads(db.get_meta("plan") or "null")
    return _key(cur) if cur else None


def ref(key: str) -> str:
    """What the screens see of a plan: never its COROS ID."""
    return hashlib.sha1(key.encode()).hexdigest()[:12]


def _find(items: list[dict], r: str) -> dict:
    p = next((x for x in items if ref(x["key"]) == r), None)
    if not p:
        raise PlanError("Ce plan n'existe plus.")
    return p


def set_follow(db: DB, r: str, follow: bool | None) -> dict:
    """True: runs are compared to this plan; False: never; None: the app decides (a finished plan barely followed is not)."""
    items = history(db)
    p = _find(items, r)
    p["follow"] = follow
    _save(db, items)
    return p


def abandon(db: DB, r: str, day: str | None = None) -> dict:
    """The plan stopped counting on `day` (today by default): runs from then on are not compared to it."""
    items = history(db)
    p = _find(items, r)
    d = day or date.today().isoformat()
    try:
        date.fromisoformat(d)
    except ValueError:
        raise PlanError("Date invalide.") from None
    if not p["start"] <= d:
        raise PlanError("Choisis un jour à partir du début du plan.")
    p["abandoned"] = d
    _save(db, items)
    return p


def resume(db: DB, r: str) -> dict:
    items = history(db)
    p = _find(items, r)
    p["abandoned"] = None
    _save(db, items)
    return p


def set_rate(db: DB, key: str, rate: float | None) -> None:
    items = _load(db)
    p = next((x for x in items if x["key"] == key), None)
    if p is not None and p.get("rate") != rate:
        p["rate"] = rate
        _save(db, items)


def owner(items: list[dict], day: str) -> dict | None:
    """The plan a day belongs to: the latest that started on or before it and had not ended."""
    return max((p for p in items if p["start"] <= day <= p["end"]), key=lambda p: p["start"], default=None)


def followed(p: dict | None, day: str, today: str | None = None) -> bool:
    if p is None:
        return False
    if p.get("abandoned") and day >= p["abandoned"]:
        return False
    if p.get("follow") is not None:
        return bool(p["follow"])
    over = p["end"] < (today or date.today().isoformat())
    return not (over and p.get("rate") is not None and p["rate"] < LOW)


def why_not(p: dict | None, day: str) -> str:
    if p is None:
        return ""
    if p.get("abandoned") and day >= p["abandoned"]:
        return f"plan abandonné le {_fr(p['abandoned'])}"
    if p.get("follow") is False:
        return "respect du plan désactivé pour ce plan"
    return "plan peu suivi : pas de note"


class Days:
    """Which days count, for screens that look at many of them."""

    def __init__(self, db: DB):
        self.items = history(db)
        self.today = date.today().isoformat()

    def plan(self, day: str) -> dict | None:
        return owner(self.items, day)

    def __call__(self, day: str) -> bool:
        return followed(owner(self.items, day), day, self.today)


def view(db: DB) -> list[dict]:
    """The plans for the screen, newest first, without their key's origin."""
    today, cur = date.today().isoformat(), current_key(db)
    out = []
    for p in reversed(history(db)):
        state = ("abandonné" if p.get("abandoned") else "en cours" if p["start"] <= today <= p["end"] and p["key"] == cur
                 else "à venir" if p["start"] > today else "terminé")
        auto = p.get("follow") is None
        counted = followed(p, min(today, p["end"]), today)  # whether it counts today (or on its last day)
        out.append({"ref": ref(p["key"]), "name": p["name"], "start": p["start"], "end": p["end"], "state": state, "current": p["key"] == cur,
                    "follow": p.get("follow"), "auto": auto, "counted": counted, "abandoned": p.get("abandoned"),
                    "rate": p.get("rate"), "weeks": max(1, round(((date.fromisoformat(p["end"]) - date.fromisoformat(p["start"])).days + 1) / 7))})
    return out

