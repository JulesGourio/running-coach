"""Build a demo database: two fictional athletes with ten months of simulated training, to try the app without any
watch and to take screenshots.

    COACH_DATA_DIR=data-demo uv run python scripts/demo_data.py
    COACH_DATA_DIR=data-demo uv run coach app
"""
from __future__ import annotations

import math
import random
import shutil
import sys
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from coach import athletes, profile, service  # noqa: E402
from coach import goals as gl  # noqa: E402
from coach import plan_builder as pb  # noqa: E402
from coach.config import data_root  # noqa: E402
from coach.metrics.intervals import flatten_course  # noqa: E402
from coach.sync import analyze  # noqa: E402
from tests.synth import write_fit  # noqa: E402

TODAY = date.today()
MONDAY = TODAY - timedelta(days=TODAY.weekday())


def segments(course: dict, gain: float, easy_hr: float, hard_hr: float, easy: float, rng: random.Random) -> list[dict]:
    """The course as it was run: targets met to within a few seconds, recoveries included."""
    out = []
    for st in flatten_course(course):
        pace = (st.pace_lo + st.pace_hi) / 2 if st.pace_lo else easy
        fast = st.kind == "work" and pace < easy * 0.93
        pace = pace * (gain if fast else 1) + rng.gauss(0, 2 if fast else 5)
        seg = {"pace": pace, "hr": (hard_hr if fast else easy_hr if st.kind != "recovery" else easy_hr + 4) + rng.gauss(0, 2)}
        seg["sec" if st.target_type == 2 else "m"] = st.target_value
        if not fast and st.kind == "work" and seg.get("m", 0) > 2000:  # an easy run isn't a metronome
            part = seg["m"] / 4
            out += [{"pace": pace + d, "hr": seg["hr"] + h, "m": part} for d, h in ((6, -3), (0, 0), (-3, 2), (-5, 4))]
            continue
        out.append(seg)
    return out


def route(rng: random.Random, lat: float, lon: float, hilly: float):
    """A loop with a smooth random shape, and rolling terrain."""
    ph = [rng.uniform(0, 2 * math.pi) for _ in range(6)]

    def at(d: np.ndarray, total: float):
        th = 2 * np.pi * d / total
        r = total / (2 * np.pi) / 1.25 * (1 + 0.22 * np.sin(2 * th + ph[0]) + 0.13 * np.sin(3 * th + ph[1]) + 0.05 * np.sin(7 * th + ph[2]))
        y, x = r * np.sin(th + ph[3]), 1.25 * r * np.cos(th + ph[3])
        alt = 140 + hilly * (np.sin(2 * th + ph[4]) + 0.6 * np.sin(5 * th + ph[5]) + 0.25 * np.sin(11 * th))
        return lat + (y - y[0]) / 111_320, lon + (x - x[0]) / (111_320 * math.cos(math.radians(lat))), alt
    return at


def past_training(db, s, params: dict, easy_hr: float, hard_hr: float, months: int, skip: float, seed: int, home, hilly: float, current: pb.Params | None = None) -> None:
    """Weeks written by the plan builder, then run with small imperfections."""
    rng = random.Random(seed)
    n_weeks = int(months * 4.35)
    start = MONDAY - timedelta(weeks=n_weeks)
    vma_now = params["vma"]
    blocks = []
    for k in range(0, n_weeks, 10):  # ten-week blocks, the athlete a little fitter at each one
        vma = vma_now * (1 - 0.0011 * (n_weeks - k))
        p = pb.Params(name="x", program=["foncier", "vma", "maintien"][len(blocks) % 3], race_date=start + timedelta(weeks=k + 10, days=-1), weeks=10,
                      run_days=params["run_days"], quality=2, start_km=params["start_km"] * (0.75 + 0.06 * k / 10), vma=vma,
                      peak_km=params["peak_km"] * (0.7 + 0.06 * k / 10), threshold_pace=1000 / (vma * 0.87))
        blocks.append((p, pb.build(p)["days"]))
    if current:  # the last weeks follow the plan in progress
        plan = pb.build(current)
        blocks = [(p, {d: c for d, c in days.items() if d < plan["start"]}) for p, days in blocks] + [(current, plan["days"])]
    n = 0
    for p, days in blocks:
        easy = sum(pb.easy_pace(p.vma)) / 2
        for day, (course, *_) in sorted(days.items()):
            d = date.fromisoformat(day)
            if d >= TODAY or rng.random() < skip or course.get("sportType") == 4:
                continue
            segs = segments(course, rng.gauss(1, 0.008), easy_hr, hard_hr, easy, rng)
            label = f"demo{n:04d}"
            st = datetime.combine(d, time(rng.choice([6, 7, 12, 18]), rng.randrange(0, 55, 5)), tzinfo=timezone.utc)
            path = write_fit(s.fit_dir / f"{label}.fit", segs, start=st, drift_bpm_per_h=rng.uniform(1, 9), route=route(rng, *home, hilly),
                             cadence=168 + rng.gauss(0, 2), noise=rng.randrange(10**6))
            db.upsert_activity({"label_id": label, "sport_type": 100, "date": day, "start_ts": int(st.timestamp()), "name": course["courseName"],
                                "type": "Course", "source": "démo"})
            db.set_fit_path(label, str(path))
            n += 1
    for k in range(int(months * 3)):  # other sports, known by their summary only
        d = TODAY - timedelta(days=rng.randrange(1, int(months * 30)))
        kind, code, km, kmh = rng.choice([("Vélo", 200, rng.uniform(25, 70), 25), ("Randonnée", 104, rng.uniform(8, 18), 4.2), ("Renforcement", 402, 0, 0)])
        db.upsert_activity({"label_id": f"other{k}", "sport_type": code, "date": d.isoformat(), "name": kind, "type": kind, "distance_km": km or None,
                            "duration_s": km / kmh * 3600 if kmh else 2700, "avg_hr": rng.uniform(105, 132), "source": "démo"})


def nights(db, months: int, rhr: float, hrv: float, seed: int, mean_min: float) -> None:
    rng = random.Random(seed + 1)
    n = int(months * 30)
    for i in range(n):
        d = TODAY - timedelta(days=n - 1 - i)
        tired = 1 if n - 22 <= i <= n - 19 else 0
        wave = math.sin(i / 11)
        h = hrv + 3 * wave + rng.gauss(0, 4) - 17 * tired + 4 * i / n
        db.upsert_daily(d.isoformat(), hrv=round(h), hrv_lo=hrv - 11, hrv_hi=hrv + 14, hrv_base=hrv, hrv_eval="Below normal" if tired else "Normal",
                        rhr=round(rhr - wave + rng.gauss(0, 1.1) + 6 * tired - 2 * i / n), sleep_score=max(40, min(98, round(rng.gauss(80, 7) - 20 * tired))))
        main = max(280, rng.gauss(mean_min + (25 if d.weekday() in (5, 6) else 0), 34) - 70 * tired)
        awake = max(4, rng.gauss(18, 8))
        bed = datetime.combine(d - timedelta(days=1), time(23, 0)) + timedelta(minutes=rng.gauss(5, 24))
        wake = bed + timedelta(minutes=main + awake)
        deep, rem = rng.gauss(18, 2.5), rng.gauss(22, 2.5)
        aw = awake / (main + awake) * 100
        naps = []
        if d.weekday() == 6 and rng.random() < 0.35:
            a = datetime.combine(d, time(14, 10))
            naps = [{"start": f"{a:%Y-%m-%d %H:%M}", "end": f"{a + timedelta(minutes=25):%Y-%m-%d %H:%M}"}]
        db.upsert_sleep({"date": d.isoformat(), "score": max(40, min(98, round(rng.gauss(80, 7) - 20 * tired))), "total_min": main + 25 * len(naps), "main_min": main,
                         "main_period_min": main + awake, "deep_pct": deep, "rem_pct": rem, "awake_pct": aw, "light_pct": 100 - deep - rem - aw,
                         "awake_min": awake, "awake_count": rng.randrange(0, 4), "bedtime": f"{bed:%Y-%m-%d %H:%M}", "waketime": f"{wake:%Y-%m-%d %H:%M}",
                         "naps_min": 25 * len(naps), "naps": naps})


def summaries(db) -> None:
    """Distance, time, pace and heart rate of each run, which a watch's own list would give."""
    for label, e in db.analyses().items():
        a, m = db.activity(label), e["metrics"]
        db.upsert_activity({**a, "distance_km": m["distance_m"] / 1000, "duration_s": m["moving_s"], "avg_pace": m["avg_pace"], "avg_hr": m["avg_hr"]})


def current_plan(db, p: pb.Params) -> None:
    pb.activate_local(db, pb.save_draft(db, p, pb.build(p)))


def camille() -> None:
    """Half-marathon in nine weeks, with a race just done."""
    s, db = athletes.open_athlete(athletes.MAIN)
    profile.update(db, {"name": "Camille", "sex": "F", "birth_year": TODAY.year - 34, "run_days": [1, 3, 5, 6], "sleep_target_min": 480})
    vma = 14.6 / 3.6
    prm = {"vma": vma, "run_days": [1, 3, 5, 6], "start_km": 38, "peak_km": 50}
    race = MONDAY + timedelta(weeks=8, days=6)
    plan = pb.Params(name="Semi des Quais", goal="Semi des Quais", race_date=race, weeks=12, distance_m=21097, run_days=[1, 3, 5, 6], quality=2, start_km=38,
                     peak_km=52, vma=vma, threshold_pace=282, goal_time=6240)
    past_training(db, s, prm, 142, 173, 10, 0.07, 7, (45.7640, 4.8357), 14, plan)
    nights(db, 10, 53, 68, 7, 448)
    for k in range(40):
        d = TODAY - timedelta(weeks=39 - k)
        db.upsert_fitness(d.isoformat(), vo2max=48 + k // 10, threshold=round(296 - 0.35 * k), p5=1420 - 2 * k, p10=2960 - 4 * k, half=6600 - 9 * k, marathon=13900 - 18 * k)
    service.add_vma_test(db, (TODAY - timedelta(days=16)).isoformat(), "6min", 1470 / 360, "test 6 min, 1470 m")
    gl.save_goal(db, {"kind": "course", "label": "Semi des Quais", "date": race.isoformat(), "distance_m": 21097, "target_a": 6000, "target_b": 6240, "primary": True})
    gl.save_goal(db, {"kind": "regularite", "label": "Quatre sorties par semaine", "value": 4})
    gl.save_goal(db, {"kind": "trail", "label": "Trail des Crêtes", "date": (race + timedelta(weeks=14)).isoformat(), "distance_m": 32000, "ascent_m": 1600, "target_b": 15300})
    current_plan(db, plan)
    analyze(s, db, force=True)
    summaries(db)


def sacha() -> None:
    """Back to running after a break: no race, no plan on a watch, no sleep data."""
    slug = athletes.create("Sacha")
    s, db = athletes.open_athlete(slug)
    profile.update(db, {"birth_year": TODAY.year - 47, "run_days": [2, 6], "ref_distance_m": 5000, "long_run_min": 60})
    past_training(db, s, {"vma": 10.8 / 3.6, "run_days": [2, 6], "start_km": 12, "peak_km": 18}, 138, 166, 4, 0.2, 11, (48.1173, -1.6778), 5)
    gl.save_goal(db, {"kind": "volume", "label": "Courir 20 km par semaine", "value": 20, "primary": True})
    analyze(s, db, force=True)
    summaries(db)


def main() -> None:
    root = data_root()
    # this folder is wiped: only ever an empty one, or one made by this script
    if root.name == "data" or (root.exists() and any(root.iterdir()) and not (root / ".demo").exists()):
        sys.exit("Choisis un dossier à part, vide : COACH_DATA_DIR=data-demo uv run python scripts/demo_data.py")
    shutil.rmtree(root, ignore_errors=True)
    root.mkdir(parents=True)
    (root / ".demo").write_text("")
    camille()
    sacha()
    print(f"Données de démonstration dans {root}")


if __name__ == "__main__":
    main()
