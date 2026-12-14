"""Import FIT files from anywhere (Garmin, Polar, Suunto, Wahoo, COROS app export…): .fit, .fit.gz (Strava export) or
a .zip of them."""
from __future__ import annotations

import gzip
import hashlib
import io
import zipfile
from pathlib import Path

from coach.db import DB
from coach.fit import read_fit

MAX_FIT = 60 * 2**20  # a 24 h recording weighs about 10 MB

# FIT sport / sub-sport -> (code as COROS numbers them, French name)
RUN = {"trail": (102, "Trail"), "treadmill": (101, "Tapis"), "indoor_running": (101, "Tapis"), "track": (103, "Piste")}
OTHER = {"hiking": (104, "Randonnée"), "walking": (900, "Marche"), "cycling": (200, "Vélo"), "swimming": (300, "Natation"),
         "training": (402, "Renforcement"), "fitness_equipment": (400, "Cardio en salle"), "rowing": (700, "Aviron"),
         "cross_country_skiing": (503, "Ski de fond"), "alpine_skiing": (500, "Ski"), "mountaineering": (105, "Alpinisme")}


def sport_of(session: dict) -> tuple[int, str]:
    sport, sub = str(session.get("sport") or "running").lower(), str(session.get("sub_sport") or "").lower()
    if sport == "running":
        return RUN.get(sub, (100, "Course"))
    if sport == "generic":
        return 100, "Course"
    return OTHER.get(sport, (999, sport.replace("_", " ").capitalize()))


def import_bytes(data: bytes, name: str, db: DB, fit_dir: Path) -> str | None:
    """Store one FIT file; its label, or None if it is already known or holds no recording."""
    label = f"file-{hashlib.sha1(data).hexdigest()[:16]}"
    if db.activity(label):
        return None
    fit_dir.mkdir(parents=True, exist_ok=True)
    dest = fit_dir / f"{label}.fit"
    dest.write_bytes(data)
    try:
        act = read_fit(dest)
    except Exception:
        dest.unlink(missing_ok=True)
        raise
    if act.records.empty or not act.start:
        dest.unlink(missing_ok=True)
        return None
    local = act.start.astimezone()
    dist = act.session.get("distance_m") or float(act.records["distance"].iloc[-1])
    dur = act.session.get("timer_s") or float(act.records["elapsed"].iloc[-1])
    start_ts = int(act.start.timestamp())
    # the same run may already be there from COROS: within two minutes of the same start
    if any(a.get("start_ts") and abs(a["start_ts"] - start_ts) < 120 and not a["label_id"].startswith("file-")
           for a in db.activities(local.date().isoformat(), local.date().isoformat(), sports="all")):
        dest.unlink(missing_ok=True)
        return None
    code, kind = sport_of(act.session)
    db.upsert_activity({
        "label_id": label, "sport_type": code, "date": local.date().isoformat(), "start_ts": start_ts,
        "name": Path(name).name.split(".")[0], "type": kind, "distance_km": dist / 1000 if dist else None, "duration_s": dur,
        "avg_pace": dur / (dist / 1000) if dist and dur and code in (100, 101, 102, 103) else None,
        "avg_hr": act.session.get("avg_hr"), "source": "fichier",
    })
    db.set_fit_path(label, str(dest))
    return label


def _bounded(stream) -> bytes:
    data = stream.read(MAX_FIT + 1)
    if len(data) > MAX_FIT:
        raise ValueError("fichier trop volumineux")
    return data


def unpack(name: str, data: bytes) -> list[tuple[str, bytes]]:
    """The FIT files inside an upload, decompressed."""
    low = name.lower()
    if low.endswith(".zip"):
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            out = []
            for i in z.infolist():
                if i.filename.lower().endswith((".fit", ".fit.gz")):
                    with z.open(i) as f:
                        out += unpack(i.filename, _bounded(f))
            return out
    if low.endswith(".fit.gz"):
        with gzip.open(io.BytesIO(data)) as f:
            return [(name, _bounded(f))]
    return [(name, data)] if low.endswith(".fit") else []


def import_upload(name: str, data: bytes, db: DB, fit_dir: Path) -> dict:
    files = unpack(name, data)
    if not files:
        raise ValueError("aucun fichier FIT (formats acceptés : .fit, .fit.gz, .zip)")
    done, known, errors = [], 0, []
    for n, content in files:
        try:
            label = import_bytes(content, n, db, fit_dir)
        except Exception as e:  # noqa: BLE001 - one unreadable file must not stop the others
            errors.append(f"{Path(n).name} : {e}")
            continue
        if label:
            done.append(label)
        else:
            known += 1
    return {"imported": done, "known": known, "errors": errors}


def import_folder(folder: Path, db: DB, fit_dir: Path, log=print) -> list[str]:
    imported = []
    for p in sorted(x for x in Path(folder).rglob("*") if x.is_file() and x.name.lower().endswith((".fit", ".fit.gz", ".zip"))):
        try:
            r = import_upload(p.name, p.read_bytes(), db, fit_dir)
        except (ValueError, OSError, zipfile.BadZipFile) as e:  # a zip without any FIT file, a damaged archive
            log(f"Ignoré : {p.name} ({e})")
            continue
        imported += r["imported"]
        for e in r["errors"]:
            log(f"Illisible : {e}")
    return imported
