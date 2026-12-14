"""Moving everything between the PC and the phone: one zip with each athlete's database and FIT files.

`uv run coach export <file.zip>` writes it on the PC; the phone imports it (Réglages → Importer) and can write one back
the same way (`uv run coach import-archive <file.zip>`). Logins are never in it: each device signs in on its own."""
from __future__ import annotations

import os
import re
import shutil
import sqlite3
import tempfile
import zipfile
from datetime import datetime
from pathlib import Path

from coach import athletes
from coach import goals as gl
from coach import profile as pf
from coach.config import Settings, data_root
from coach.db import DB

REQUIRED_TABLES = {"activities", "analyses", "daily", "meta"}
# the only files read from an archive: nothing can be written outside the data folder
MEMBER = re.compile(r"(athletes/[a-z0-9-]{1,40}/)?(coach\.sqlite|fit/[A-Za-z0-9][\w. -]*\.fit)")
MAX_UNPACKED = 8 * 2**30


def _copy_db(src: Path, dest: Path) -> None:
    """A consistent copy even while the database is being written (SQLite backup API)."""
    a, b = sqlite3.connect(src), sqlite3.connect(dest)
    try:
        a.backup(b)
    finally:
        a.close()
        b.close()


def _carry_env(s: Settings, copy: Path) -> None:
    """What .env says about the main athlete becomes a real profile in the archive: the other device has no .env."""
    db = DB(copy)
    p = pf.load(db)
    env = {k: getattr(s, k) for k in ("hr_max", "hr_rest", "lthr", "threshold_pace", "sex") if getattr(s, k) and not getattr(p, k)}
    if env:
        try:
            pf.update(db, env)
        except pf.ProfileError:
            pass  # an impossible value in .env stays on the PC
    if db.get_meta("goals") is None and (goals := gl.all_goals(db, s)):
        gl._save(db, goals)
    if not p.coros_region and s.coros_region != "eu":
        pf.update(db, {"coros_region": s.coros_region})


def export_archive(dest: Path) -> dict:
    n_act = n_fit = 0
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    slugs = [a["slug"] for a in athletes.listing()]
    with tempfile.TemporaryDirectory() as tmp, zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED) as z:
        for slug in slugs:
            s, db = athletes.open_athlete(slug)
            copy, prefix = Path(tmp) / f"{slug}.sqlite", "" if slug == athletes.MAIN else f"athletes/{slug}/"
            _copy_db(s.db_path, copy)
            _carry_env(s, copy)
            z.write(copy, prefix + "coach.sqlite")
            acts = db.activities(sports="all")
            n_act += len(acts)
            for name in {Path(a["fit_path"]).name: a["fit_path"] for a in acts if a.get("fit_path")}.items():
                if Path(name[1]).exists() and MEMBER.fullmatch(f"fit/{name[0]}"):
                    z.write(name[1], f"{prefix}fit/{name[0]}")
                    n_fit += 1
    return {"file": str(dest), "athletes": len(slugs), "activities": n_act, "fit": n_fit}


def check_database(path: Path) -> int:
    """Integrity and required tables; returns the number of activities."""
    con = sqlite3.connect(path)
    try:
        if con.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise ValueError("Base abîmée (contrôle d'intégrité).")
        missing = REQUIRED_TABLES - {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if missing:
            raise ValueError("Ce n'est pas une base de l'app.")
        return con.execute("SELECT COUNT(*) FROM activities").fetchone()[0]
    except sqlite3.DatabaseError:
        raise ValueError("Ce n'est pas une base de l'app.") from None
    finally:
        con.close()


def _unpack(path: Path, tmp: Path) -> None:
    if not zipfile.is_zipfile(path):  # a bare database, copied by hand
        shutil.copyfile(path, tmp / "coach.sqlite")
        return
    with zipfile.ZipFile(path) as z:
        items = [i for i in z.infolist() if MEMBER.fullmatch(i.filename)]
        if not any(i.filename == "coach.sqlite" for i in items):
            raise ValueError("Archive inconnue : crée-la avec « uv run coach export » sur le PC ou « Exporter » sur le téléphone.")
        if sum(i.file_size for i in items) > MAX_UNPACKED:
            raise ValueError("Archive trop volumineuse.")
        for i in items:
            target = tmp / i.filename
            target.parent.mkdir(parents=True, exist_ok=True)
            with z.open(i) as src, open(target, "wb") as out:
                shutil.copyfileobj(src, out)


def import_archive(path: Path) -> dict:
    """Replace the athletes found in the archive. Each database replaced is kept next to the new one
    (`coach-avant-import-<date>.sqlite`); athletes absent from the archive and the COROS logins don't change."""
    root = data_root()
    root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=root, prefix="import-") as t:
        tmp = Path(t)
        _unpack(Path(path), tmp)
        found = {athletes.MAIN: tmp} | {p.name: p for p in sorted((tmp / "athletes").glob("*")) if (p / "coach.sqlite").exists()}
        if bad := [n for n in found if not athletes.SLUG.fullmatch(n)]:
            raise ValueError(f"Athlète illisible dans l'archive : {bad[0]}")
        total = sum(check_database(d / "coach.sqlite") for d in found.values())  # everything is checked before anything changes
        stamp, n_fit = datetime.now().strftime("%Y%m%d-%H%M%S"), 0
        for slug, d in found.items():
            home = root if slug == athletes.MAIN else root / "athletes" / slug
            (home / "fit").mkdir(parents=True, exist_ok=True)
            for f in (d / "fit").glob("*.fit"):
                os.replace(f, home / "fit" / f.name)
            con = sqlite3.connect(d / "coach.sqlite")
            try:
                for label, fp in con.execute("SELECT label_id, fit_path FROM activities WHERE fit_path IS NOT NULL").fetchall():
                    here = home / "fit" / Path(fp.replace("\\", "/")).name
                    n_fit += here.exists()
                    # a missing file is forgotten: the next sync downloads it again
                    con.execute("UPDATE activities SET fit_path=? WHERE label_id=?", (str(here) if here.exists() else None, label))
                con.commit()
                con.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            finally:
                con.close()
            db = home / "coach.sqlite"
            if db.exists():
                _copy_db(db, home / f"coach-avant-import-{stamp}.sqlite")
            for side in ("-wal", "-shm"):
                Path(str(db) + side).unlink(missing_ok=True)
            os.replace(d / "coach.sqlite", db)
        athletes.register([n for n in found if n != athletes.MAIN])
    return {"athletes": len(found), "activities": total, "fit": n_fit}
