"""Bridge for the Android app, which runs this package on the phone through Chaquopy (same idea as a server, without
one). Kotlin calls a handful of functions with plain strings and always gets a JSON string back:
``{"ok": true, "data": …}`` or ``{"ok": false, "erreur": "…", "login": bool}``.

- ``init(data_dir, secrets, notifier)`` once at start;
- ``call(name, args_json, athlete)`` for every screen and action of `OPS`;
- ``sync()`` from the background worker and the sync button.

Nothing here is specific to Android: Kotlin hands over its secret store (Keystore) and its notifications."""
from __future__ import annotations

import json
import logging
import os
import threading
import traceback
from datetime import date
from pathlib import Path
from typing import Any, Callable

from coach import actions, athletes, notify, plan_ops, raceday, screens, transfer, vault
from coach import alerts as al
from coach import goals as gl
from coach import plan_builder as pb
from coach import plan_edit as pe
from coach import profile as pf
from coach.config import Settings, data_root
from coach.db import DB
from coach.jsonable import jsonable
from coach.sources import coros
from coach.sources.coros_base import CorosError, NeedsLogin, describe, root_error

log = logging.getLogger(__name__)

_busy = threading.Lock()  # one sync, import or analysis at a time
_progress = ""
NOTIFY = {"sessions": "Séance analysée après la synchronisation", "alerts": "Signes de fatigue ou de surcharge", "morning": "Séance du jour, le matin"}


class Busy(RuntimeError):
    pass


TOLD = (ValueError, LookupError, pe.PlanError, CorosError, Busy)  # their message is written for the athlete


class _Vault:
    """The Kotlin secret store; Java strings and nulls come back as str and None."""

    def __init__(self, store: Any) -> None:
        self.store = store

    def get(self, name: str) -> str | None:
        v = self.store.get(name)
        return None if v is None else str(v)

    def set(self, name: str, value: str) -> None:  # noqa: A003
        self.store.set(name, value)

    def delete(self, name: str) -> None:
        self.store.delete(name)


def _reply(fn: Callable[[], Any]) -> str:
    try:
        return json.dumps({"ok": True, "data": jsonable(fn())}, ensure_ascii=False)
    except Exception as e:  # noqa: BLE001 - the app shows the message, the log keeps the trace
        root = root_error(e)
        if not isinstance(root, TOLD) or type(root) in (ValueError, KeyError):  # the bare ones may also be bugs
            log.error("%s", traceback.format_exc())
        if type(root).__module__.startswith(("httpx", "httpcore")):
            text = "Connexion impossible : vérifie le réseau, puis réessaie."
        elif isinstance(root, TOLD):
            text = str(root.args[0]) if root.args else ""
        else:
            text = describe(root)
        return json.dumps({"ok": False, "erreur": text or type(root).__name__, "login": isinstance(root, NeedsLogin)}, ensure_ascii=False)


def _log_to_file(folder: Path) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    root = logging.getLogger()
    if any(isinstance(h, logging.FileHandler) for h in root.handlers):
        return
    for old in sorted(folder.glob("app-*.log"))[:-7]:
        old.unlink(missing_ok=True)
    h = logging.FileHandler(folder / f"app-{date.today().isoformat()}.log", encoding="utf-8")
    h.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s"))
    root.addHandler(h)
    root.setLevel(logging.INFO)
    for name in ("httpx", "httpcore"):  # signed download addresses stay out of the logs
        logging.getLogger(name).setLevel(logging.WARNING)


def init(data_dir: str, secrets: Any = None, notifier: Any = None) -> str:
    """``notifier.show(title, message, priority)`` returns whether it was shown."""
    def run() -> dict:
        os.environ["COACH_DATA_DIR"] = data_dir
        os.environ.pop("COACH_ATHLETE", None)
        _log_to_file(Path(data_dir) / "logs")
        if secrets is not None:
            vault.use(_Vault(secrets))
        if notifier is not None:
            notify.set_local(lambda t, m, p: bool(notifier.show(t, m, int(p))))
        for a in athletes.listing():
            _, db = athletes.open_athlete(a["slug"])
            with db.conn() as c:  # screens never wait for the sync; the mode stays with the file
                c.execute("PRAGMA journal_mode = WAL")
        return {"athletes": athletes.listing()}
    return _reply(run)


# ---- operations ---------------------------------------------------------------------------------------------

OPS: dict[str, Callable[..., Any]] = {}
_CACHED: set[str] = set()  # computed from the database alone: the same answer until it changes
_cache: dict[tuple, str] = {}


def op(name: str, cached: bool = False):
    def add(fn):
        OPS[name] = fn
        if cached:
            _CACHED.add(name)
        return fn
    return add


for _name, _fn in {"state": screens.state, "activities": screens.activities, "form": screens.form, "recovery": screens.recovery,
                   "sleep": screens.sleep, "progress": screens.progress, "volume": screens.volume, "settings": screens.settings, "goals": screens.objective, "estimate": screens.estimate,
                   "library": plan_ops.library, "generator": plan_ops.generator_defaults, "plan_editor": actions.plan_editor}.items():
    op(_name, cached=True)(_fn)
for _name, _fn in {"today": screens.today, "report": actions.week_report, "plan_change": actions.plan_change, "plan_bulk": actions.plan_bulk,
                   "plan_suggestion": actions.plan_suggestion, "plan_days": actions.plan_days,
                   "plan_target": actions.plan_target, "plan_undo": plan_ops.undo, "draft_preview": actions.draft_preview, "draft": actions.draft,
                   "draft_day": actions.draft_day, "draft_start": actions.draft_start, "reread_plan": actions.reread_plan,
                   "race": raceday.compute, "race_queue": raceday.queue, "delete_goal": actions.delete_goal}.items():
    op(_name)(_fn)


for _name, _fn in {"free": actions.free_list, "free_preview": actions.free_preview, "free_add": actions.free_add,
                   "free_update": actions.free_update, "free_coros": actions.free_coros}.items():
    op(_name)(_fn)


@op("free_delete")
def _free_delete(db: DB, s: Settings, sid: str) -> None:
    from coach import free
    free.delete(db, sid)


@op("plans", cached=True)
def _plans(db: DB, s: Settings) -> dict:
    from coach import plans
    return {"plans": plans.view(db)}


@op("plan_count")
def _plan_count(db: DB, s: Settings, ref: str, what: str, value: Any = None) -> dict:
    """Whether runs are compared to a plan; its runs are then judged again."""
    from coach.sync import analyze
    plan, span = actions.plan_count(db, s, ref, what, value)
    _exclusive(lambda: analyze(s, db, log=_say, only=span))
    return {"plan": plan}


@op("activity", cached=True)
def _activity(db: DB, s: Settings, label_id: str) -> dict:
    d = screens.activity(db, s, label_id)
    if not d:
        raise actions.Unknown("Séance inconnue.")
    return d


@op("plan", cached=True)
def _plan(db: DB, s: Settings, week: str | None = None) -> dict:
    d = actions.day_of(week)
    return screens.plan(db, s, screens._monday(d) if d else None)


@op("plan_unqueue")
def _unqueue(db: DB, s: Settings, day: str | None = None) -> dict:
    return {"pending": plan_ops.unqueue(db, day)}


@op("plan_push")
def _push(db: DB, s: Settings) -> dict:
    import asyncio
    return asyncio.run(plan_ops.push(db, s))


@op("plan_leave")
def _leave(db: DB, s: Settings) -> None:
    pb.leave_local(db)


@op("draft_delete")
def _draft_delete(db: DB, s: Settings, draft_id: str) -> None:
    actions.draft_delete(db, draft_id)


@op("save_verdict")
def _verdict(db: DB, s: Settings, label_id: str, text: str, score: float | None = None) -> None:
    actions.save_verdict(db, label_id, text, score)


@op("save_profile")
def _profile(db: DB, s: Settings, changes: dict) -> None:
    """Saves, then analyses again what depends on the profile (zones, load)."""
    pf.update(db, changes)
    if db.analyses():
        s, db = athletes.open_athlete(s.athlete)
        _exclusive(lambda: _analyze(db, s))


@op("save_goal")
def _goal(db: DB, s: Settings, goal: dict) -> dict:
    return gl.save_goal(db, goal, s).__dict__


@op("add_test")
def _test(db: DB, s: Settings, **kw) -> dict:
    return actions.add_vma_test(db, **kw)


@op("delete_test")
def _untest(db: DB, s: Settings, day: str) -> None:
    from coach import service
    service.delete_vma_test(db, day)


@op("add_athlete")
def _athlete(db: DB, s: Settings, name: str) -> dict:
    return {"slug": athletes.create(name)}


@op("phone")
def _phone(db: DB, s: Settings) -> dict:
    """Settings that only exist on the phone."""
    return {"notify": [{"key": k, "label": v, "on": _wants(db, k)} for k, v in NOTIFY.items()], "busy": _busy.locked(),
            "web_login": bool(vault.get(vault.key(s.athlete, "coros_email")) and vault.get(vault.key(s.athlete, "coros_password")))}


@op("set_notify")
def _set_notify(db: DB, s: Settings, key: str, on: bool) -> None:
    if key not in NOTIFY:
        raise ValueError("Notification inconnue.")
    db.set_meta("notify", json.dumps({**json.loads(db.get_meta("notify") or "{}"), key: bool(on)}))


@op("set_secret")
def _secret(db: DB, s: Settings, name: str, value: str) -> None:
    k = vault.key(s.athlete, name)
    vault.set(k, value.strip()) if value.strip() else vault.delete(k)


@op("login_start")
def _login_start(db: DB, s: Settings, region: str | None = None) -> dict:
    """The COROS sign-in page to show; the app catches the address starting with ``back`` and gives it to login_finish."""
    from coach.sources import coros_light
    if region:
        pf.update(db, {"coros_region": region})
        s, db = athletes.open_athlete(s.athlete)
    return {"url": coros_light.login_start(s), "back": coros_light.redirect_uri(s)}


@op("login_finish")
def _login_finish(db: DB, s: Settings, url: str) -> None:
    from coach.sources import coros_light
    coros_light.login_finish(s, url)


@op("logout")
def _logout(db: DB, s: Settings) -> None:
    from coach.sources import coros_light
    coros_light.store(s).clear()


@op("import_fit")
def _import_fit(db: DB, s: Settings, path: str) -> dict:
    """A file picked or shared to the app: .fit, .fit.gz or .zip."""
    from coach.sources.fit_folder import import_upload

    def run() -> dict:
        p = Path(path)
        _say("Lecture des fichiers…")
        r = import_upload(p.name, p.read_bytes(), db, s.fit_dir)
        if r["imported"]:
            _analyze(db, s)
        return r
    return _exclusive(run)


@op("import_archive")
def _import_archive(db: DB, s: Settings, path: str) -> dict:
    """Everything from the PC (`coach export`), or a copy made by this app."""
    return _exclusive(lambda: transfer.import_archive(Path(path)))


@op("export_archive")
def _export_archive(db: DB, s: Settings, path: str) -> dict:
    return _exclusive(lambda: transfer.export_archive(Path(path)))


@op("test_notification")
def _try(db: DB, s: Settings) -> dict:
    return {"shown": notify.send("Carnet de course", "Les notifications fonctionnent.")}


@op("progress_text")
def _progress_text(db: DB, s: Settings) -> dict:
    return {"text": _progress if _busy.locked() else "", "busy": _busy.locked()}


@op("widget")
def _widget(db: DB, s: Settings) -> dict:
    """The home screen widget, in one small answer."""
    from coach import service
    a, d = service.athlete(db, s), date.today()
    r = service.readiness_today(db, s)
    w = screens.week(db, s, screens._monday(d))
    x = w["days"][d.weekday()]
    g = gl.race(db, s)
    nxt = next(({"date": y["date"], "name": screens._courses(pe.day_courses(y), a)[0]["name"]}
                for y in db.plan_days((date.fromordinal(d.toordinal() + 1)).isoformat()) if pe.day_courses(y)), None)
    runs = [y for y in x["done"] if y["run"]]
    return {"date": d.isoformat(), "score": r["score"], "level": r["level"],
            "today": " + ".join(c["name"] for c in x["planned"]) if x["planned"] and not runs else None, "done": runs[0]["headline"] if runs else None,
            "km_today": x["planned_km"], "rest": x["in_plan"] and not x["planned"], "next": nxt, "done_km": w["done_km"], "planned_km": w["planned_km"],
            "goal": {"label": g.label, "days": (g.day - d).days} if g and g.day else None}


def _stamp() -> tuple:
    """Changes whenever a database or its write-ahead log is written, and every day."""
    out = [date.today().toordinal()]
    root = data_root()
    for p in sorted([*root.glob("coach.sqlite*"), *root.glob("athletes/*/coach.sqlite*"), *root.glob("**/.coros_oauth_light.json")]):
        try:
            st = p.stat()
            if p.name.endswith("-shm") or not st.st_size:
                continue
            out.append((str(p), st.st_mtime_ns, st.st_size))
        except OSError:
            pass
    return tuple(out)


def call(name: str, args_json: str = "{}", athlete: str | None = None) -> str:
    """Run one operation by name with JSON keyword arguments."""
    key = (name, args_json, athlete, _stamp()) if name in _CACHED else None
    if key and key in _cache:
        return _cache[key]

    def run() -> Any:
        fn = OPS.get(name)
        if fn is None:
            raise ValueError(f"Opération inconnue : {name}")
        args = json.loads(args_json or "{}")
        s, db = athletes.open_athlete(athlete or athletes.MAIN)
        return fn(db, s, **args)
    reply = _reply(run)
    if key and reply.startswith('{"ok": true'):
        while len(_cache) >= 30:
            _cache.pop(next(iter(_cache)), None)
        _cache[key[:3] + (_stamp(),)] = reply  # opening a database may touch its log
    return reply


# ---- background work ----------------------------------------------------------------------------------------

def _say(text: str) -> None:
    global _progress
    _progress = text
    log.info("%s", text)


def _exclusive(fn: Callable[[], Any]) -> Any:
    if not _busy.acquire(blocking=False):
        raise Busy("Une autre opération est en cours : réessaie dans un instant.")
    try:
        return fn()
    finally:
        _say("")
        _busy.release()


def _analyze(db: DB, s: Settings) -> int:
    from coach.sync import analyze
    _say("Analyse des séances…")
    return analyze(s, db, log=_say)


def _wants(db: DB, key: str) -> bool:
    return bool(json.loads(db.get_meta("notify") or "{}").get(key, True))


def _once(db: DB, key: str) -> bool:
    """True the first time a notification is due, so the same one never comes back."""
    sent = json.loads(db.get_meta("notified") or "[]")
    if key in sent:
        return False
    db.set_meta("notified", json.dumps([*sent, key][-60:]))
    return True


def _notify(db: DB, s: Settings, before: set[str], morning: bool, prefix: str) -> None:
    from coach import service
    today = date.today()
    recent = date.fromordinal(today.toordinal() - 2).isoformat()
    for x in service.sessions_between(db, recent, today.isoformat()):
        if x["label_id"] not in before and x.get("headline") and _wants(db, "sessions") and _once(db, "s:" + x["label_id"]):
            note = f"Respect du plan : {x['score']:g}/10. ".replace(".", ",", 1) if x.get("score") is not None and x["score"] % 1 else \
                f"Respect du plan : {x['score']:g}/10. " if x.get("score") is not None else ""
            notify.send(prefix + x["headline"], (note + ((x.get("findings") or [""])[0] or "")).strip() or "Séance analysée.")
    if _wants(db, "alerts"):
        for a in al.alerts(db, s):
            if a["level"] == "rouge" and _once(db, f"a:{today.isocalendar()[:2]}:{a['title']}"):
                notify.send(prefix + a["title"], f"{a['detail']}\n{a['advice']}", priority=4)
    if morning and _wants(db, "morning") and _once(db, f"m:{today.isoformat()}"):
        w = _widget(db, s)
        if w["today"]:
            form = {"vert": "Tu es prêt.", "orange": "Forme moyenne : ménage-toi.", "rouge": "Récupération nécessaire : allège ou décale."}.get(w["level"], "")
            notify.send(f"{prefix}Aujourd'hui : {w['today']}", f"{w['km_today']:.0f} km prévus. {form}".strip())


def sync(morning: bool = False) -> str:
    """Every athlete connected to COROS: data, analysis, then notifications. The phone's daily job and its button."""
    def run() -> dict:
        lines, failed, several = [], None, len(athletes.listing()) > 1
        for who in athletes.listing():
            s, db = athletes.open_athlete(who["slug"])
            prefix = f"{who['name']} · " if several else ""
            before = set(db.analyses())
            if coros.connected(s):
                try:
                    _say(f"{prefix}Lecture de COROS…")
                    n = actions.sync(db, s, log=_say)
                    lines.append(f"{prefix}{n} séance{'s' if n > 1 else ''} analysée{'s' if n > 1 else ''}")
                except Exception as e:  # noqa: BLE001 - one athlete's failure must not stop the others
                    failed = failed or e
                    log.error("%s", traceback.format_exc())
                    if isinstance(root_error(e), NeedsLogin) and _once(db, f"l:{date.today().isoformat()}"):
                        notify.send(prefix + "Reconnexion à COROS nécessaire", "Ouvre l'app : Réglages, puis COROS.", priority=4)
            try:
                _notify(db, s, before, morning, prefix)
            except Exception:  # noqa: BLE001 - a notification never fails a sync
                log.error("%s", traceback.format_exc())
        if failed:
            raise failed
        return {"lines": lines}
    return _reply(lambda: _exclusive(run))
