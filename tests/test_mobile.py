"""The bridge the Android app calls, the archive that moves data between devices, and what the engine may import."""
import json
import os
import sqlite3
import subprocess
import sys
import textwrap
import zipfile
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path

import pytest

from coach import athletes, config, goals, mobile, notify, profile, transfer, vault
from coach.db import DB
from tests.synth import write_fit

ROOT = Path(__file__).resolve().parent.parent
TODAY = date.today()


@pytest.fixture
def shown():
    return []


@pytest.fixture
def phone(tmp_path, monkeypatch, shown):
    monkeypatch.setenv("COACH_DATA_DIR", str(tmp_path / "phone"))
    for k in [k for k in os.environ if k.startswith(("ATHLETE_", "GOAL_", "COROS_"))]:
        monkeypatch.delenv(k)
    monkeypatch.setenv("COACH_COROS_CLIENT", "light")
    mobile._cache.clear()

    class Notifier:
        def show(self, title, message, priority):
            shown.append((title, message, priority))
            return True
    assert json.loads(mobile.init(str(tmp_path / "phone"), vault.MemoryBackend(), Notifier()))["ok"]
    yield call
    vault.use(vault.NoBackend())
    notify.set_local(None)


def call(op, athlete=None, /, **args):
    return json.loads(mobile.call(op, json.dumps(args), athlete))


def ok(op, athlete=None, /, **args):
    r = call(op, athlete, **args)
    assert r["ok"], r
    return r["data"]


def fit(path, days_ago=1):
    start = datetime.combine(TODAY - timedelta(days=days_ago), time(9), timezone.utc)
    write_fit(path, [{"m": 6000, "pace": 330, "hr": 145}], start=start)
    return path


@pytest.mark.parametrize("name", ["state", "today", "activities", "form", "recovery", "sleep", "progress", "volume", "plan", "settings",
                                  "library", "generator", "phone", "widget"])
def test_every_screen_answers_without_data(phone, name):
    ok(name)


def test_errors_are_told_in_french(phone):
    assert call("activity", label_id="x")["erreur"] == "Séance inconnue."
    assert call("plan_change", day="2020-01-01", op={})["erreur"].startswith("Ce jour")
    assert call("state", "nobody")["erreur"] == "Athlète inconnu : nobody"
    assert call("nope")["erreur"] == "Opération inconnue : nope"


def test_shared_fit_file_is_imported_and_analysed(phone, tmp_path):
    assert ok("state")["has_data"] is False
    r = ok("import_fit", path=str(fit(tmp_path / "Sortie.fit")))
    assert len(r["imported"]) == 1 and ok("state")["has_data"] is True  # the cached answer was dropped
    row = ok("activities")["rows"][0]
    assert row["name"] == "Sortie" and ok("activity", label_id=row["label_id"])["metrics"]["load"] > 0
    ok("save_verdict", label_id=row["label_id"], text="Bien.", score=8)
    assert ok("activity", label_id=row["label_id"])["coach_verdict"]["text"] == "Bien."


def test_secrets_stay_in_the_vault_of_each_athlete(phone, tmp_path):
    slug = ok("add_athlete", name="Léa")["slug"]
    ok("set_secret", slug, name="coros_password", value="hush")
    ok("set_secret", slug, name="coros_email", value="lea@example.org")
    assert ok("phone", slug)["web_login"] and not ok("phone")["web_login"]
    assert athletes.open_athlete(slug)[0].coros_password == "hush" and athletes.open_athlete()[0].coros_password is None
    assert not any(b"hush" in p.read_bytes() for p in (tmp_path / "phone").rglob("*") if p.is_file())
    assert not call("set_secret", name="other", value="x")["ok"]


def test_sync_notifies_once_and_survives_a_failure(phone, shown, monkeypatch, tmp_path):
    from coach import actions
    from coach.sources.coros_base import NeedsLogin
    from coach.sources.fit_folder import import_bytes
    from coach.sync import analyze
    monkeypatch.setattr(mobile.coros, "connected", lambda s: True)

    def fake(db, s, days=21, log=print):
        import_bytes(fit(tmp_path / "a.fit").read_bytes(), "a.fit", db, s.fit_dir)
        return analyze(s, db, log=log)
    monkeypatch.setattr(actions, "sync", fake)
    assert json.loads(mobile.sync())["data"]["lines"] == ["1 séance analysée"]
    assert len(shown) == 1 and "km" in shown[0][0]
    mobile.sync()
    assert len(shown) == 1

    def expired(*a, **k):
        raise NeedsLogin("La connexion COROS a expiré.")
    monkeypatch.setattr(actions, "sync", expired)
    r = json.loads(mobile.sync())
    assert not r["ok"] and r["login"] and shown[-1][2] == 4


def test_morning_notification_gives_the_session_of_the_day(phone, shown):
    db = athletes.open_athlete()[1]
    from tests.synth import EASY_COURSE
    db.set_meta("plan", json.dumps({"id": "1", "name": "Plan", "start": TODAY.isoformat(), "end": TODAY.isoformat()}))
    db.upsert_plan_day(TODAY.isoformat(), 0, False, [{"status": "Not started", "name": "Footing", "json": EASY_COURSE}])
    assert ok("widget")["today"]
    mobile.sync(morning=True)
    mobile.sync(morning=True)
    assert len(shown) == 1 and shown[0][0].startswith("Aujourd'hui : ")
    ok("set_notify", key="morning", on=False)
    assert [x["on"] for x in ok("phone")["notify"]] == [True, True, False]


def test_only_one_long_operation_at_a_time(phone):
    with mobile._busy:
        assert "en cours" in json.loads(mobile.sync())["erreur"]


# ---- archive ------------------------------------------------------------------------------------------------

def test_archive_carries_every_athlete_and_the_env_profile(phone, tmp_path, monkeypatch):
    ok("import_fit", path=str(fit(tmp_path / "a.fit")))
    slug = ok("add_athlete", name="Léa")["slug"]
    ok("import_fit", slug, path=str(fit(tmp_path / "b.fit", 3)))
    (tmp_path / "phone" / ".coros_oauth_light.json").write_text('{"tokens": {"access_token": "t"}}')
    monkeypatch.setenv("ATHLETE_HR_MAX", "190")
    monkeypatch.setenv("GOAL_DATE", (TODAY + timedelta(days=50)).isoformat())
    monkeypatch.setenv("GOAL_DISTANCE_M", "21097")
    out = tmp_path / "x.zip"
    assert transfer.export_archive(out) == {"file": str(out), "athletes": 2, "activities": 2, "fit": 2}
    assert not any("oauth" in n for n in zipfile.ZipFile(out).namelist())
    for k in ("ATHLETE_HR_MAX", "GOAL_DATE", "GOAL_DISTANCE_M"):
        monkeypatch.delenv(k)

    monkeypatch.setenv("COACH_DATA_DIR", str(tmp_path / "other"))
    r = ok("import_archive", path=str(out))
    assert r == {"athletes": 2, "activities": 2, "fit": 2}
    s, db = athletes.open_athlete()
    assert profile.load(db).hr_max == 190 and goals.current(db, s).distance_m == 21097
    assert Path(db.activities()[0]["fit_path"]).parent == s.fit_dir
    assert len(athletes.open_athlete(slug)[1].activities()) == 1


def test_archive_never_writes_elsewhere_and_keeps_the_old_database(phone, tmp_path):
    DB(config.data_root() / "coach.sqlite").upsert_activity({"label_id": "old", "date": "2026-01-01"})
    src = DB(tmp_path / "new.sqlite")
    src.upsert_activity({"label_id": "new", "date": "2026-01-02"})
    src.set_fit_path("new", r"C:\data\fit\gone.fit")
    with zipfile.ZipFile(tmp_path / "b.zip", "w") as z:
        z.write(tmp_path / "new.sqlite", "coach.sqlite")
        for bad in ("../evil.fit", "fit/../../evil.fit", "athletes/../evil/coach.sqlite", "fit/.evil.fit", "/evil.fit"):
            z.writestr(bad, "x")
    assert ok("import_archive", path=str(tmp_path / "b.zip"))["activities"] == 1
    assert not list(tmp_path.rglob("*evil*"))
    db = athletes.open_athlete()[1]
    assert db.activity("new")["fit_path"] is None and db.activity("old") is None
    assert DB(next(config.data_root().glob("coach-avant-import-*.sqlite"))).activity("old")


@pytest.mark.parametrize("content", [b"not a database", b"", None])
def test_archive_refuses_anything_else(phone, tmp_path, content):
    p = tmp_path / "x.zip"
    if content is None:
        con = sqlite3.connect(p)
        con.execute("CREATE TABLE autre (x)")
        con.commit()
        con.close()
    else:
        p.write_bytes(content)
    before = ok("state")
    assert not call("import_archive", path=str(p))["ok"] and ok("state") == before


# ---- portability --------------------------------------------------------------------------------------------

PC_ONLY = ["mcp", "fastapi", "uvicorn", "starlette", "pydantic", "pydantic_core"]
PC_MODULES = ["coach.mcp_server", "coach.api", "coach.cli", "coach.sources.coros_mcp"]


def test_engine_runs_without_the_pc_libraries():
    code = textwrap.dedent(f"""
        import importlib, importlib.abc, pkgutil, sys
        class Block(importlib.abc.MetaPathFinder):
            def find_spec(self, name, path=None, target=None):
                if name.split(".")[0] in {PC_ONLY!r}:
                    raise ImportError("absent on the phone: " + name)
        sys.meta_path.insert(0, Block())
        import coach
        for m in pkgutil.walk_packages(coach.__path__, "coach."):
            if m.name not in {PC_MODULES!r}:
                importlib.import_module(m.name)
        from coach.sources import coros
        assert coros.kind() == "light"
    """)
    env = {k: v for k, v in os.environ.items() if k != "COACH_COROS_CLIENT"}
    r = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True, env=env)
    assert r.returncode == 0, r.stderr


def test_gradle_leaves_the_pc_modules_out():
    gradle = (ROOT / "android/app/build.gradle.kts").read_text(encoding="utf-8")
    for m in PC_MODULES:
        assert f'"{m.removeprefix("coach.").replace(".", "/")}.py"' in gradle


def test_the_phone_puts_a_typical_session_on_the_calendar_and_switches_a_plan_off(phone):
    day = (TODAY + timedelta(days=2)).isoformat()
    lib = ok("library")
    assert lib["items"][0]["pct"] and lib["training_kmh"]
    prev = ok("free_preview", params={"key": "1000", "level": 1})["course"]
    assert prev["vma_pct"]
    row = ok("free_add", day=day, params={"key": "1000"})
    assert [x["id"] for x in ok("free")["items"]] == [row["id"]]
    check = ok("free_coros", where="date", day=day, sid=row["id"])  # only checked: nothing goes without keep=True
    assert check["date"] == day and check["name"]
    ok("free_delete", sid=row["id"])
    assert ok("free")["items"] == []
    assert ok("plans") == {"plans": []}
    assert not call("plan_count", ref="nope", what="resume")["ok"]
