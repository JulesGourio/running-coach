"""Build a whole periodised plan (base, build, peak, taper) for a race, as local draft that can later be created in
COROS (createTrainingPlan only accepts a start within the next 14 days, so future plans live here until then)."""
from __future__ import annotations

import copy
import json
from dataclasses import asdict, dataclass, field
from datetime import date, timedelta

from coach import plan_edit as pe
from coach import workouts as wk
from coach.db import DB
from coach.goals import distance_label
from coach.metrics.progress import predict_from_vma

GOALS = {"5 km": 5000, "10 km": 10000, "Semi-marathon": 21097, "Marathon": 42195}
PROGRAMS = {
    "course": "Préparer une course",
    "trail": "Préparer un trail",
    "foncier": "Construire de l'endurance",
    "vma": "Développer la VMA",
    "maintien": "Garder la forme",
    "reprise": "Débuter ou reprendre",
}
RACES = ("course", "trail")
PHASES = {1: "Préparation", 2: "Base", 3: "Développement", 4: "Spécifique", 5: "Course", 6: "Transition"}
WEEKDAYS = ["Lundi", "Mardi", "Mercredi", "Jeudi", "Vendredi", "Samedi", "Dimanche"]
LONG_MAX = {"5 km": 16, "10 km": 20, "Semi-marathon": 24, "Marathon": 34, "Ultra": 40}
LONG_MAX_S = 3 * 3600  # and never more than about 3 hours, whatever the pace
RUN_WALK = ["mc-1", "mc-2", "mc-3", "mc-5", "mc-8", "mc-10"]


def family(distance_m: float) -> str:
    """Closest classic distance: it decides the kind of specific work and the length of the long runs."""
    for limit, name in ((7500, "5 km"), (15000, "10 km"), (30000, "Semi-marathon"), (50000, "Marathon")):
        if distance_m <= limit:
            return name
    return "Ultra"


@dataclass
class Params:
    name: str
    race_date: date  # day of the race, or last day of a plan without one
    weeks: int
    goal: str = ""  # label of the race ("10 km", "Trail des crêtes"…)
    program: str = "course"
    distance_m: float | None = None
    ascent_m: float = 0
    run_days: list[int] = field(default_factory=lambda: [1, 2, 3, 5, 6])  # 0 = Monday; the days the athlete can run
    quality: int = 2
    sessions_start: int = 0  # runs a week at the start; 0: one per day of run_days
    sessions_end: int = 0  # runs a week at the end of the build-up; 0: as many as at the start
    any_days: bool = False  # the app chooses the days (run_days is then ignored)
    start_km: float = 30
    peak_km: float = 45
    vma: float = 13.5 / 3.6  # m/s
    threshold_pace: float = 330
    goal_time: float | None = None  # s; without one, what the VMA predicts
    long_day: int = 6

    def __post_init__(self) -> None:
        if self.distance_m is None:
            self.distance_m = GOALS.get(self.goal, 10000)
        if self.any_days:
            self.run_days = list(range(7))
        if not self.sessions_start:
            self.sessions_start = len(set(self.run_days))
        if not self.sessions_end:
            self.sessions_end = self.sessions_start

    @property
    def most(self) -> int:
        return max(self.sessions_start, self.sessions_end)

    @property
    def is_race(self) -> bool:
        return self.program in RACES

    @property
    def race_time(self) -> float:
        return self.goal_time or predict_from_vma(self.vma, self.distance_m + 10 * self.ascent_m)


def check(p: Params) -> None:
    if p.program not in PROGRAMS:
        raise pe.PlanError("Type de plan inconnu.")
    if not 4 <= p.weeks <= 30:
        raise pe.PlanError("Un plan dure entre 4 et 30 semaines.")
    if len(set(p.run_days)) < 2 or not set(p.run_days) <= set(range(7)):
        raise pe.PlanError("Choisis au moins 2 jours de course.")
    if not (2 <= p.sessions_start <= 7 and 2 <= p.sessions_end <= 7):
        raise pe.PlanError("Entre 2 et 7 séances par semaine.")
    if p.most > len(set(p.run_days)):
        raise pe.PlanError(f"{p.most} séances par semaine demandent au moins {p.most} jours possibles.")
    if not 0 < p.start_km <= p.peak_km <= 250:
        raise pe.PlanError("Le volume au pic doit être au moins égal au volume de départ (250 km au plus).")
    if not 1.6 < p.vma < 7.5:
        raise pe.PlanError("VMA entre 6 et 26 km/h.")
    if p.is_race and not 120 <= p.race_time / (p.distance_m / 1000) <= 1400:
        raise pe.PlanError("Temps visé incohérent avec la distance.")


def phases(weeks: int, program: str = "course") -> list[tuple[int, int]]:
    """(phaseType, weeks). Race: base ~30 %, build ~40 %, peak ~20 %, race week. Otherwise a single block."""
    if program not in RACES:
        return [(3 if program == "vma" else 2, weeks)]
    race = 1
    peak = max(1, round((weeks - race) * 0.25))
    base = max(1, round((weeks - race) * 0.3))
    build = weeks - race - peak - base
    return [(2, base), (3, build), (4, peak), (5, race)]


def volumes(p: Params) -> list[float]:
    """Weekly km: steady rise towards the peak with an easier week every 4th; for a race, two taper weeks at ~75 %
    and ~50 %."""
    if p.program == "maintien":
        return [round(p.start_km * (0.8 if (i + 1) % 4 == 0 else 1)) for i in range(p.weeks)]
    n_train = p.weeks - 2 if p.is_race else p.weeks
    out, v = [], p.start_km
    step = (p.peak_km - p.start_km) / max(1, n_train - 1 - n_train // 4)
    for i in range(n_train):
        if (i + 1) % 4 == 0:
            out.append(round(v * 0.8))
        else:
            out.append(round(min(p.peak_km, v)))
            v += step
    return out + ([round(p.peak_km * 0.75), round(p.peak_km * 0.5)] if p.is_race else [])


def _quality_week(phase: int, k: int, p: Params) -> list[str]:
    """Workout keys (coach.workouts) for the quality slots of week `k` of a phase."""
    at = lambda keys: keys[k % len(keys)]  # noqa: E731
    if p.program == "foncier":
        return [at(["cote-30", "seuil-10", "fartlek", "tempo-25"]), at(["seuil-10", "1-1"])]
    if p.program == "maintien":
        return [at(["30-30", "seuil-10", "fartlek", "1000"]), at(["tempo-25", "400"])]
    if p.program == "vma":
        return [at(["30-30", "400", "45-15", "500"]), at(["1000", "3min", "800", "4min"])]
    if p.program == "trail":
        return {2: [at(["cote-30", "30-30", "cote-1"]), at(["seuil-10", "tempo-25"])],
                3: [at(["cote-3", "1000", "cote-1"]), at(["seuil-15", "cote-8", "seuil-20"])],
                4: [at(["cote-8", "cote-3"]), at(["seuil-20", "tempo-25"])]}[phase]
    if phase == 2:
        return [at(["400", "30-30", "300", "1-1"]), at(["seuil-10", "seuil-15", "tempo-25"])]
    if phase == 3:
        return [at(["1000", "800", "1200", "3min"]), at(["seuil-15", "seuil-2k", "seuil-20"])]
    return {"5 km": [at(["spe-1k", "spe-400"]), at(["800", "seuil-2k"])],
            "10 km": [at(["spe-2k", "1000", "spe-1k", "800"]), at(["spe-3k", "seuil-2k", "spe-1600"])],
            "Semi-marathon": [at(["spe-3k", "seuil-20", "spe-5k"]), at(["seuil-2k", "spe-continu"])]}.get(
                family(p.distance_m), [at(["spe-5k", "seuil-20", "spe-continu"]), at(["tempo-25", "seuil-15"])])


# Where the runs go when the days don't matter, for a long run on Sunday (6): a rest day after the long run, the hard days
# apart, the easy runs between them. Another long-run day turns the whole week.
SPREAD = {2: [3, 6], 3: [1, 3, 6], 4: [1, 2, 4, 6], 5: [1, 2, 3, 5, 6], 6: [1, 2, 3, 4, 5, 6], 7: list(range(7))}


def pick_days(n: int, allowed: list[int], long_day: int, prefer: list[int] | tuple = ()) -> list[int]:
    """`n` days among those the athlete can run, the long-run day included: as evenly spread as possible (fewest days in a
    row), then the most of `prefer` (the days already used), then the closest to SPREAD."""
    from itertools import combinations
    allowed = sorted(set(allowed))
    if n >= len(allowed):
        return allowed
    long = long_day if long_day in allowed else allowed[-1]
    ideal = {(d + long - 6) % 7 for d in SPREAD[max(2, n)]}

    def key(c: tuple[int, ...]):
        gaps = [b - a for a, b in zip(c, c[1:])] + [c[0] + 7 - c[-1]]
        return (min(gaps), -gaps.count(1), len(set(prefer) & set(c)), len(ideal & set(c)), -max(gaps))
    return sorted(max((c for c in combinations(allowed, n) if long in c), key=key))


def sessions_per_week(p: Params) -> list[int]:
    """Runs of each week: from `sessions_start` to `sessions_end`, reached at three quarters of the training weeks; one
    less in an easier week and in the taper, two less in race week, when the count has grown."""
    a, b = p.sessions_start, p.sessions_end
    n_train = p.weeks - 2 if p.is_race else p.weeks
    reach = max(1, round((n_train - 1) * 0.75))
    out = []
    for i in range(p.weeks):
        if i < n_train:
            n = round(a + (b - a) * min(1.0, i / reach))
            if (i + 1) % 4 == 0 and p.program not in ("reprise", "maintien"):
                n = max(min(a, b), n - 1)
        else:
            n = max(min(a, b), b - 1) if i == n_train else max(min(a, b, 3), b - 2)
        out.append(n)
    return out


def _quality_days(candidates: list[int], long_day: int, n: int) -> list[int]:
    """Hard days as far apart as possible: never two in a row, and not the day before the long run if avoidable."""
    from itertools import combinations
    if n <= 0:
        return []
    best, best_key = candidates[:n], None
    for combo in combinations(candidates, min(n, len(candidates))):
        days = sorted(combo) + [long_day]
        gaps = [(b - a) % 7 for a, b in zip(days, days[1:])]
        key = (min(gaps) > 1, (long_day - 1) not in combo, min(gaps), sum(gaps))
        if best_key is None or key > best_key:
            best, best_key = sorted(combo), key
    return best


def easy_pace(vma: float) -> tuple[int, int]:
    """Easy range from the VMA (64-72 %), rounded to 5 s/km."""
    return int(5 * round(1000 / (vma * 0.72) / 5)), int(5 * round(1000 / (vma * 0.64) / 5))


def hms(sec: float) -> str:
    h, m, x = int(sec // 3600), int(sec % 3600 // 60), int(sec % 60)
    return f"{h}:{m:02d}:{x:02d}" if h else f"{m}:{x:02d}"


def _run_walk_week(p: Params, week: int, easy: tuple[int, int], run_days: list[int]) -> dict[int, dict]:
    """Run-walk weeks, then 25 to 35 minutes without stopping over the last ones."""
    steps = [*RUN_WALK, 25, 30]
    step = steps[round(week * (len(steps) - 1) / (p.weeks - 1))]
    if isinstance(step, str):
        course = wk.build(wk.by_key(step), p.vma, p.threshold_pace, 0, easy)
    else:
        course = {"sportType": 1, "courseName": f"Footing {step} min", "courseDescription":
                  f"{step} min de course sans s'arrêter, à une allure où tu peux parler.", "sections": [pe.section("work", "time", step * 60, easy)]}
    return {d: copy.deepcopy(course) for d in sorted(run_days)}


def _week(p: Params, ptype: int, k: int, vol: float, easy: tuple[int, int], goal_pace: float, run_days: list[int]) -> dict[int, dict]:
    """Training week: quality sessions, long run, and easy running for what is left of the volume."""
    run_days = sorted(run_days)
    long_d = p.long_day if p.long_day in run_days else run_days[-1]
    fam = family(p.distance_m)
    race_name = p.goal if p.is_race else None
    # the long run carries pace from the third quality slot on, so the sessions themselves are two at most
    both, n = _quality_week(ptype, k, p), min(2, p.quality, len(run_days) - 1)
    one = n == 1 and p.program == "course"  # a single hard session a week: speed and threshold take turns
    keys = [both[k % 2]] if one else both[:n]
    # half marathon and beyond: from the middle of the plan, every other long run holds race pace, and takes the place of
    # a hard session when there are two
    paced = p.is_race and p.program == "course" and p.distance_m > 15000 and n > 0 and p.quality < 3 and (
        ptype == 3 and k % 2 == (0 if one else 1) or ptype == 4 and k % 2 == 1)
    if paced:
        keys = ["seuil-2k"] if ptype == 4 else keys[:1]
    out: dict[int, dict] = {}
    for key, d in zip(keys, _quality_days([d for d in run_days if d != long_d], long_d, len(keys))):
        w = wk.fit_to_volume(wk.by_key(key), vol, p.vma, p.threshold_pace, goal_pace)
        out[d] = wk.build(w, p.vma, p.threshold_pace, goal_pace, easy, race=race_name)
    quality_km = sum(pe.course_km(c) for c in out.values())
    share = {2: 0.55, 3: 0.42, 4: 0.35}.get(len(run_days), 0.30)
    if p.is_race and p.distance_m > 15000:
        share += 0.05
    if len(out) > 1 and quality_km + vol * share + 5 * (len(run_days) - 1 - len(out)) > vol * 1.1:
        # the volume is still too small for two hard sessions: one a week, speed and threshold in turn
        out = dict([sorted(out.items())[(k + (ptype == 3)) % 2]])
        quality_km = sum(pe.course_km(c) for c in out.values())
    cap = min(LONG_MAX[fam] if p.is_race else 24, LONG_MAX_S / (sum(easy) / 2))
    long_km = float(max(4, round(min(cap, vol * share))))
    # many runs on a small volume: the long run gives some of its kilometres so that each easy run keeps a sensible length
    n_easy = len(run_days) - len(out) - 1
    floor = 4.5 if vol >= 25 else 3.0
    if n_easy > 0 and vol - quality_km - long_km < n_easy * floor:
        long_km = float(max(min(long_km, 8.0), round(long_km * 0.85), round(vol - quality_km - n_easy * floor)))
    if paced or ptype in (3, 4) and p.quality >= 3 and p.program in ("course", "vma"):
        pace = ((round(goal_pace) - 2, round(goal_pace) + 6) if p.is_race and p.distance_m > 15000
                else (round(p.threshold_pace) - 3, round(p.threshold_pace) + 7))
        out[long_d] = pe.build("longue_allure", {"km": long_km, "fast_km": max(1, round(min(8.0, long_km * 0.3) if ptype == 3 else min(12.0, long_km * 0.4))), "pace": pace, "easy": easy})
    else:
        out[long_d] = pe.build("longue", {"km": long_km, "easy": easy})
        if p.program == "trail":
            climb = round(p.ascent_m / (p.distance_m / 1000) * long_km * 0.8 / 50) * 50
            out[long_d]["courseDescription"] += f" Sur un parcours vallonné, vers {climb:.0f} m de D+ : marche dans les raidillons."
    easy_days = [d for d in run_days if d not in out]
    left = max(0.0, vol - quality_km - long_km)
    least = 3.5 if vol >= 25 else 2.5  # before the floor below: a footing is never under 4 km (3 km on a small volume)
    # too many runs for the volume: rather fewer runs than footings of 2 km. The day that goes is the one next to a hard day.
    while len(easy_days) > 1 and left / len(easy_days) < least:
        near = lambda d: sum(((d - x) % 7 in (1, 6)) for x in out)  # noqa: E731
        easy_days.remove(max(easy_days, key=lambda d: (near(d), -d)))
    for i, d in enumerate(easy_days):
        fast = d == long_d - 1 or i == len(easy_days) - 1  # the accelerations add a good kilometre
        km = max((4.0 if fast else 5.0) if vol >= 25 else 3.0, round((left / len(easy_days) - 1.4 * fast) * 2) / 2)
        out[d] = pe.build("footing_acc" if fast else "footing", {"km": km, "easy": easy})
    return out


def _race_week(p: Params, vol: float, easy: tuple[int, int], goal_pace: float, run_days: list[int]) -> dict[int, dict]:
    """Two or three short runs, a reminder of race pace, then the race."""
    race_wd = p.race_date.weekday()
    out = {d: pe.build("footing", {"km": max(3.0, round(vol / max(3, len(run_days)) * 2) / 2), "easy": easy})
           for d in sorted(run_days) if d < race_wd - 1}
    if race_wd >= 3:
        sharpen = wk.customise(wk.by_key("spe-1k"), reps=3, rec=120)
        if p.program == "trail" or p.distance_m > 15000:
            sharpen = wk.customise(wk.by_key("seuil-10"), reps=2, value=300)
        out[min(1, race_wd - 3)] = wk.build(sharpen, p.vma, p.threshold_pace, goal_pace, easy, race=p.goal)
    if race_wd >= 1:
        out[race_wd - 1] = pe.build("footing_acc", {"km": 4 if vol > 25 else 3, "easy": easy, "strides": 4})
    # race week is lighter, not busier: with the race, no more runs than asked; the footings furthest from it go
    plain = sorted(d for d, c in out.items() if c["courseName"].startswith("Footing") and "accélérations" not in c["courseName"])
    while plain and len(out) + 1 > max(3, len(run_days)):
        out.pop(plain.pop(0))
    advice = ("Cours à l'effort, pas à l'allure : marche dans les montées raides, mange et bois dès la première heure."
              if p.program == "trail" else "Départ prudent, accélère après la mi-course.")
    climb = f", {p.ascent_m:.0f} m de D+" if p.ascent_m else ""
    out[race_wd] = {"sportType": 1, "courseName": f"COURSE - {p.goal}"[:100],
                    "courseDescription": f"Jour J : {p.goal}{climb}, objectif {hms(p.race_time)} "
                                         f"soit {int(goal_pace // 60)}:{int(goal_pace % 60):02d}/km. {advice}",
                    "sections": [pe.section("work", "distance", p.distance_m, (round(goal_pace) - 4, round(goal_pace) + 4))]}
    return out


def build(p: Params) -> dict:
    """{"start", "weeks", "phases": [...], "days": {iso date: [course, ...]}, "overview"}."""
    check(p)
    p.goal = p.goal or distance_label(p.distance_m)
    start = p.race_date - timedelta(days=p.race_date.weekday()) - timedelta(weeks=p.weeks - 1)
    goal_pace = p.race_time / (p.distance_m / 1000)
    easy = easy_pace(p.vma)
    vols, counts = volumes(p), sessions_per_week(p)
    ph, days = [], {}
    w0 = 0
    for ptype, n in phases(p.weeks, p.program):
        ph.append({"phaseType": ptype, "name": PHASES[ptype], "start": (start + timedelta(weeks=w0)).isoformat(),
                   "end": (start + timedelta(weeks=w0 + n, days=-1)).isoformat(), "weeks": n})
        for k in range(n):
            wi = w0 + k
            run_days = pick_days(counts[wi], p.run_days, p.long_day)
            if p.program == "reprise":
                week = _run_walk_week(p, wi, easy, run_days)
            elif ptype == 5:
                week = _race_week(p, vols[wi], easy, goal_pace, run_days)
            else:
                week = _week(p, ptype, k, vols[wi], easy, goal_pace, run_days)
            for d, c in week.items():
                days[(start + timedelta(weeks=wi, days=d)).isoformat()] = [c]
        w0 += n
    # what the sessions add up to, race excluded
    real = [round(sum(pe.course_km(c) for d, cs in days.items() for c in cs
                      if 0 <= (date.fromisoformat(d) - start).days - 7 * i < 7 and not c["courseName"].startswith("COURSE")))
            for i in range(p.weeks)]
    asked = sessions_per_week(p)
    fewer = sum(1 for i in range(p.weeks) if sum(1 for d, cs in days.items() if 0 <= (date.fromisoformat(d) - start).days - 7 * i < 7) < asked[i])
    if p.is_race:
        climb = f" ({p.ascent_m:.0f} m de D+)" if p.ascent_m else ""
        overview = (f"{p.weeks} semaines vers {p.goal}{climb}, le {p.race_date.strftime('%d/%m/%Y')}, objectif {hms(p.race_time)}. ")
    else:
        overview = f"{PROGRAMS[p.program]} : {p.weeks} semaines jusqu'au {p.race_date.strftime('%d/%m/%Y')}. "
    a, b = p.sessions_start, p.sessions_end
    runs = f"{a} sorties par semaine" if a == b else f"de {a} à {b} sorties par semaine"
    if p.program == "reprise":
        overview += (f"{runs.capitalize()}, de 1 min de course pour 2 min de marche à 30 min sans s'arrêter. "
                     "Recommence la même semaine si elle a été difficile, et arrête-toi en cas de douleur.")
    else:
        load = f"de {real[0]} à {max(real)} km" if p.program != "maintien" else f"environ {p.start_km:.0f} km"
        q = min(p.quality, p.most)
        quality = f"dont {['', 'une', 'une ou deux', 'une à trois'][q]} de qualité" if q else "surtout en endurance"
        overview += (f"{runs.capitalize()}, {quality}, {load} par semaine, "
                     "semaine plus légère toutes les 4 semaines" + (", affûtage sur les 2 dernières." if p.is_race else "."))
    if fewer and p.program != "reprise":
        overview += (f" {fewer} semaine{'s ont' if fewer > 1 else ' a'} une sortie de moins que demandé : à ce volume, une de plus ferait des "
                     "footings de moins de 4 km. Monte le volume au plus fort pour les garder toutes.")
    return {"start": start.isoformat(), "weeks": p.weeks, "phases": ph, "days": days, "overview": overview,
            "volumes": real, "sessions": [sum(1 for d in days if 0 <= (date.fromisoformat(d) - start).days - 7 * i < 7) for i in range(p.weeks)]}


# ---- drafts stored locally --------------------------------------------------------------------------------

def drafts(db: DB) -> list[dict]:
    return json.loads(db.get_meta("plan_drafts") or "[]")


def save_draft(db: DB, p: Params, plan: dict, draft_id: str | None = None) -> str:
    items = [d for d in drafts(db) if d["id"] != draft_id]
    did = draft_id or f"d{len(items) + 1}-{date.today().strftime('%Y%m%d%H%M%S')}"
    items.append({"id": did, "params": {**asdict(p), "race_date": p.race_date.isoformat()}, "plan": plan,
                  "created": date.today().isoformat(), "status": "brouillon"})
    db.set_meta("plan_drafts", json.dumps(items))
    return did


def delete_draft(db: DB, draft_id: str) -> None:
    db.set_meta("plan_drafts", json.dumps([d for d in drafts(db) if d["id"] != draft_id]))


def set_draft_day(db: DB, draft_id: str, day: str, courses: list[dict]) -> None:
    items = drafts(db)
    for d in items:
        if d["id"] == draft_id:
            if courses:
                d["plan"]["days"][day] = courses
            else:
                d["plan"]["days"].pop(day, None)
    db.set_meta("plan_drafts", json.dumps(items))


def activate_local(db: DB, draft_id: str) -> None:
    """Follow a draft in the app, without a COROS watch: it becomes the current plan, edited and judged the same way."""
    d = next(x for x in drafts(db) if x["id"] == draft_id)
    plan = d["plan"]
    start = date.fromisoformat(plan["start"])
    db.clear_plan_days(plan["start"])
    for i in range(plan["weeks"] * 7):
        day = (start + timedelta(days=i)).isoformat()
        courses = [c for c in plan["days"].get(day, []) if c.get("sportType") != 4]
        db.upsert_plan_day(day, i, not courses, [{"status": "Not started", "name": c["courseName"], "json": c} for c in courses])
    db.set_meta("plan", json.dumps({"id": draft_id, "source": "local", "name": d["params"]["name"], "start": plan["start"],
                                    "end": (start + timedelta(weeks=plan["weeks"], days=-1)).isoformat(), "weeks": plan["weeks"]}))
    db.set_meta("phases", json.dumps(plan["phases"]))
    db.set_meta("plan_pending", "{}")
    db.set_meta("plan_undo", "[]")
    _set_status(db, draft_id, "suivi dans l'app")


def leave_local(db: DB) -> None:
    """Stop following a local plan: its days to come go away, past ones stay for the history."""
    plan = json.loads(db.get_meta("plan") or "null")
    if not pe.is_local(plan):
        raise pe.PlanError("Le plan en cours vient de COROS : arrête-le depuis l'app COROS.")
    db.clear_plan_days(date.today().isoformat())
    db.set_meta("plan", "null")
    db.set_meta("plan_pending", "{}")
    db.set_meta("plan_undo", "[]")
    _set_status(db, plan["id"], "brouillon")


def _set_status(db: DB, draft_id: str, status: str) -> None:
    items = drafts(db)
    for x in items:
        if x["id"] == draft_id:
            x["status"] = status
    db.set_meta("plan_drafts", json.dumps(items))


def creatable_from(draft: dict) -> date:
    """COROS accepts a new plan only if it starts within the next 14 days."""
    return date.fromisoformat(draft["plan"]["start"]) - timedelta(days=14)


def to_coros(draft: dict) -> dict:
    """createTrainingPlan arguments (ASCII names, as the watch shows them)."""
    plan, prm = draft["plan"], draft["params"]
    start = date.fromisoformat(plan["start"])
    course_list = []
    for day, cs in sorted(plan["days"].items()):
        n = (date.fromisoformat(day) - start).days
        course_list += [pe.to_coros(c, n) for c in cs if c.get("sportType") != 4]
    per = [{"phaseType": x["phaseType"], "startDate": int(x["start"].replace("-", "")),
            "endDate": int(x["end"].replace("-", "")), "durationWeeks": x["weeks"]} for x in plan["phases"]]
    return {"planInfo": {"planName": pe._ascii(prm["name"])[:90], "planOverview": pe._ascii(plan["overview"])[:800],
                         "planStartDate": start.strftime("%Y%m%d"), "totalWeeks": plan["weeks"]},
            "courseList": course_list, "phaseInfo": {"periodization": per}}


async def create_in_coros(s, db: DB, draft_id: str, client=None) -> str:
    from coach.sources import coros
    d = next(x for x in drafts(db) if x["id"] == draft_id)
    today = date.today()
    start = date.fromisoformat(d["plan"]["start"])
    if not today <= start <= today + timedelta(days=14):
        raise pe.PlanError(f"COROS n'accepte un nouveau plan que s'il démarre dans les 14 jours (celui-ci : {start:%d/%m/%Y}).")
    args = to_coros(d)
    errs = [e for c in args["courseList"] for e in pe.validate(c)]
    if errs:
        raise pe.PlanError(" ; ".join(errs[:8]))

    async def run(c):
        await c.call("queryTrainingPlanLibrary", {"statusList": [0, 1]})
        return await c.call("createTrainingPlan", args)
    msg = await run(client) if client is not None else await _with(coros.client(s), run)
    _set_status(db, draft_id, "créé dans COROS")
    return "\n".join(ln for ln in msg.splitlines() if "Plan ID" not in ln)


async def _with(ctx, fn):
    async with ctx as c:
        return await fn(c)
