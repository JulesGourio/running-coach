"""Several athletes on one install. Each has their own folder (database, FIT files, COROS token): nothing is shared.
The main athlete keeps the root of the data folder, where a single-athlete install already has its files."""
from __future__ import annotations

import json
import re
import unicodedata

from coach import vault
from coach.config import Settings, data_root, get_settings
from coach.db import DB

MAIN = "principal"
SLUG = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,38}[a-z0-9])?")


class UnknownAthlete(KeyError):
    pass


def _registry():
    return data_root() / "athletes.json"


def _extra() -> list[dict]:
    try:
        return json.loads(_registry().read_text(encoding="utf-8"))
    except FileNotFoundError:
        return []


def listing() -> list[dict]:
    from coach import profile
    out = []
    for slug in [MAIN, *(a["slug"] for a in _extra())]:
        _, db = open_athlete(slug)
        out.append({"slug": slug, "name": profile.load(db).name or ("Athlète principal" if slug == MAIN else slug)})
    return out


def register(slugs: list[str]) -> None:
    have = {a["slug"] for a in _extra()}
    new = [{"slug": x} for x in slugs if x not in have]
    if new:
        data_root().mkdir(parents=True, exist_ok=True)
        _registry().write_text(json.dumps([*_extra(), *new], ensure_ascii=False, indent=1), encoding="utf-8")


def create(name: str) -> str:
    from coach import profile
    name = name.strip()
    base = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    base = re.sub(r"[^a-z0-9]+", "-", base).strip("-")[:36].strip("-")
    if not base:
        raise ValueError("Donne un nom à l'athlète.")
    taken = {MAIN, *(a["slug"] for a in _extra())}
    slug, n = base, 2
    while slug in taken:
        slug, n = f"{base}-{n}", n + 1
    register([slug])
    _, db = open_athlete(slug)
    profile.update(db, {"name": name})
    return slug


def open_athlete(slug: str | None = None) -> tuple[Settings, DB]:
    from coach import profile
    s = get_settings(slug)
    if s.athlete != MAIN and (not SLUG.fullmatch(s.athlete) or s.athlete not in {a["slug"] for a in _extra()}):
        raise UnknownAthlete(f"Athlète inconnu : {s.athlete}")
    s.data_dir.mkdir(parents=True, exist_ok=True)
    s.fit_dir.mkdir(parents=True, exist_ok=True)
    db = DB(s.db_path)
    region = profile.load(db).coros_region
    if region:
        s.use_region(region)
    s.coros_email = vault.get(vault.key(s.athlete, "coros_email")) or s.coros_email  # phone only (Android Keystore)
    s.coros_password = vault.get(vault.key(s.athlete, "coros_password")) or s.coros_password
    return s, db
