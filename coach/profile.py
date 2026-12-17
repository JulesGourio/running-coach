"""Athlete profile, edited from the app and stored in the athlete's own database. Anything left empty falls back on
.env (main athlete only), then on an estimate from the data: no personal value lives in the code."""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field, fields
from datetime import date

from coach.db import DB

ZONE_METHODS = {"seuil": "FC au seuil", "fcmax": "FC max", "reserve": "Réserve de FC (Karvonen)", "perso": "Bornes saisies"}
SEXES = ("F", "M", "X")
REGIONS = ("eu", "us", "asia", "cn")


class ProfileError(ValueError):
    pass


@dataclass
class Profile:
    name: str = ""
    sex: str | None = None  # F, M, X; only used by the heart-rate load (TRIMP)
    birth_year: int | None = None
    hr_max: float | None = None
    hr_rest: float | None = None
    lthr: float | None = None
    threshold_pace: float | None = None  # s/km
    zone_method: str = "seuil"
    zone_edges: list[int] = field(default_factory=list)  # 4 bounds in bpm, for zone_method "perso"
    sleep_target_min: int = 480
    long_run_min: int = 75  # from this duration on, a run counts as a long run
    easy_target: float = 0.8  # share of the time meant to be easy (Z1-Z2)
    run_days: list[int] = field(default_factory=lambda: [1, 3, 6])  # 0 = Monday
    long_day: int = 6
    any_days: bool = True  # the app chooses the days of the runs; run_days only when False
    ref_distance_m: float = 10000  # distance shown when no race is planned
    home_lat: float | None = None
    home_lon: float | None = None
    coros_region: str | None = None


# (min, max) accepted for each number
LIMITS = {"birth_year": (1920, 2020), "hr_max": (120, 230), "hr_rest": (25, 110), "lthr": (90, 215),
          "threshold_pace": (150, 720), "sleep_target_min": (300, 660), "long_run_min": (30, 240), "easy_target": (0.5, 1.0),
          "long_day": (0, 6), "ref_distance_m": (400, 400000), "home_lat": (-90, 90), "home_lon": (-180, 180)}
INTS = {"birth_year", "sleep_target_min", "long_run_min", "long_day"}
LABELS = {"birth_year": "Année de naissance", "hr_max": "FC max", "hr_rest": "FC de repos", "lthr": "FC au seuil",
          "threshold_pace": "Allure au seuil", "sleep_target_min": "Objectif de sommeil", "long_run_min": "Durée d'une sortie longue",
          "easy_target": "Part facile visée", "long_day": "Jour de sortie longue", "ref_distance_m": "Distance de référence",
          "home_lat": "Latitude", "home_lon": "Longitude"}


def load(db: DB) -> Profile:
    raw = json.loads(db.get_meta("profile") or "{}")
    known = {f.name for f in fields(Profile)}
    return Profile(**{k: v for k, v in raw.items() if k in known})


def _clean(key: str, v):
    if key in LIMITS:
        if v in (None, ""):
            return None
        try:
            v = float(v)
        except (TypeError, ValueError):
            raise ProfileError(f"{LABELS[key]} : nombre attendu.") from None
        lo, hi = LIMITS[key]
        if not lo <= v <= hi:
            raise ProfileError(f"{LABELS[key]} : entre {lo:g} et {hi:g}.")
        return int(v) if key in INTS else v
    if key == "name":
        return str(v or "").strip()[:60]
    if key == "sex":
        if v not in (None, "", *SEXES):
            raise ProfileError("Sexe : F, M ou X.")
        return v or None
    if key == "zone_method":
        if v not in ZONE_METHODS:
            raise ProfileError("Méthode de zones inconnue.")
        return v
    if key == "zone_edges":
        edges = [int(x) for x in v or []]
        if edges and (len(edges) != 4 or edges != sorted(set(edges)) or edges[0] < 60 or edges[-1] > 230):
            raise ProfileError("Zones : quatre bornes croissantes, entre 60 et 230 bpm.")
        return edges
    if key == "run_days":
        days = sorted({int(x) for x in v or []})
        if not days or days[0] < 0 or days[-1] > 6:
            raise ProfileError("Jours de course : au moins un jour.")
        return days
    if key == "any_days":
        return bool(v)
    if key == "coros_region":
        if v not in (None, "", *REGIONS):
            raise ProfileError("Région COROS inconnue.")
        return v or None
    raise ProfileError(f"Champ inconnu : {key}")


def update(db: DB, changes: dict) -> Profile:
    p = load(db)
    defaults = Profile()
    for k, v in changes.items():
        v = _clean(k, v)
        # a cleared field with a default goes back to it
        setattr(p, k, getattr(defaults, k) if v is None else v)
    if p.zone_method == "perso" and not p.zone_edges:
        raise ProfileError("Saisis les quatre bornes de tes zones.")
    if p.hr_max and p.hr_rest and p.hr_rest >= p.hr_max:
        raise ProfileError("La FC de repos doit être sous la FC max.")
    if p.hr_max and p.lthr and p.lthr >= p.hr_max:
        raise ProfileError("La FC au seuil doit être sous la FC max.")
    db.set_meta("profile", json.dumps(asdict(p)))
    return p


def age_hr_max(p: Profile, today: date | None = None) -> float | None:
    """Tanaka's formula (208 - 0.7 × age): only a starting point, until runs show a higher value."""
    if not p.birth_year:
        return None
    return round(208 - 0.7 * ((today or date.today()).year - p.birth_year))
