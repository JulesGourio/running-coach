"""Progress indicators and race predictions."""
from __future__ import annotations

import math
from datetime import date

import numpy as np
import pandas as pd


def riegel(t1: float, d1: float, d2: float, k: float = 1.06) -> float:
    return t1 * (d2 / d1) ** k


def _vo2(v: float) -> float:
    return -4.60 + 0.182258 * v + 0.000104 * v * v


def _pct_max(t_min: float) -> float:
    return 0.8 + 0.1894393 * math.exp(-0.012778 * t_min) + 0.2989558 * math.exp(-0.1932605 * t_min)


def vdot(distance_m: float, time_s: float) -> float:
    """Jack Daniels' VDOT for a race performance."""
    t = time_s / 60
    return _vo2(distance_m / t) / _pct_max(t)


def time_for_vdot(v: float, distance_m: float) -> float:
    lo, hi = 60.0, 36000.0
    for _ in range(80):
        mid = (lo + hi) / 2
        if vdot(distance_m, mid) > v:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def critical_speed(best_durations: dict[int, float]) -> dict | None:
    """Fit distance = CS * t + D' on best efforts between 3 and 20 minutes."""
    pts = [(t, v * t) for t, v in best_durations.items() if 150 <= t <= 1500 and v > 0]
    if len(pts) < 3:
        return None
    t, d = np.array([p[0] for p in pts], float), np.array([p[1] for p in pts], float)
    cs, dprime = np.polyfit(t, d, 1)
    if cs <= 0 or dprime < 0:
        return None
    return {"cs": float(cs), "d_prime": float(dprime), "cs_pace": 1000 / cs}


def predict_from_cs(cs: dict, distance_m: float) -> float:
    # The CS model is valid for roughly 2-30 min; beyond that apply Riegel from the 30-minute point.
    t = (distance_m - cs["d_prime"]) / cs["cs"]
    if t <= 1800:
        return t
    d30 = cs["cs"] * 1800 + cs["d_prime"]
    return riegel(1800, d30, distance_m)


def speed_at_hr(ef_rows: list[dict], ref_hr: float, window: float = 15) -> pd.DataFrame:
    """Aerobic efficiency: speed each run would sustain at ref_hr, from runs whose average HR is near it."""
    rows = [r for r in ef_rows if r.get("avg_hr") and r.get("ngp_speed") and abs(r["avg_hr"] - ref_hr) <= window]
    if not rows:
        return pd.DataFrame(columns=["date", "pace_at_hr"])
    df = pd.DataFrame(rows)
    df["pace_at_hr"] = 1000 / (df["ngp_speed"] * ref_hr / df["avg_hr"])
    df["date"] = pd.to_datetime(df["date"])
    return df.sort_values("date")[["date", "pace_at_hr", "avg_hr"]]


def projection(series: list[tuple[date, float]], target_day: date, max_gain_per_week: float = 0.01) -> dict | None:
    """Linear trend of a race-time series extrapolated to race day, capped at max_gain_per_week."""
    if len(series) < 3:
        return None
    x = np.array([(d - series[0][0]).days for d, _ in series], float)
    y = np.array([v for _, v in series], float)
    if x[-1] - x[0] < 14:
        return None
    slope, intercept = np.polyfit(x, y, 1)
    last = y[-1]
    weeks = max(0.0, (target_day - series[-1][0]).days / 7)
    cap = -last * max_gain_per_week / 7
    slope_c = max(slope, cap)
    proj = last + slope_c * (target_day - series[-1][0]).days
    resid = float(np.std(y - (slope * x + intercept)))
    spread = resid + last * 0.004 * weeks
    return {"projected": float(proj), "low": float(proj - spread), "high": float(proj + spread),
            "slope_s_per_week": float(slope * 7), "capped": bool(slope < cap)}


# Fraction of VMA a well-executed interval repetition is run at, by rep duration (s) — the usual
# coaching targets (400 m ~105 %, 1000 m ~98 %, 2000 m ~93 %, 20 min ~88 %).
REP_VMA_FRACTION = [(60, 1.07), (90, 1.05), (180, 1.00), (300, 0.97), (600, 0.93), (1200, 0.88)]
# Fraction of threshold pace speed vs VMA (threshold ≈ 85-88 % VMA for trained runners).
THRESHOLD_VMA_FRACTION = 0.87


def rep_vma_fraction(duration_s: float) -> float:
    pts = REP_VMA_FRACTION
    if duration_s <= pts[0][0]:
        return pts[0][1]
    if duration_s >= pts[-1][0]:
        return pts[-1][1]
    for (t0, f0), (t1, f1) in zip(pts, pts[1:]):
        if t0 <= duration_s <= t1:
            w = math.log(duration_s / t0) / math.log(t1 / t0)
            return f0 + (f1 - f0) * w
    return 1.0


def race_vma_fraction(duration_s: float) -> float:
    """Fraction of VMA sustainable over a race of this duration: 100 % at 6 min, ~94 % at 20 min,
    ~90 % at 40 min, ~86 % at 1h30 (log decline, the classic endurance-index shape)."""
    t_min = duration_s / 60
    return 1.0 if t_min <= 6 else 1 - 0.05 * math.log(t_min / 6)


def predict_from_vma(vma: float, distance_m: float) -> float:
    """Race time (s) for a distance given VMA in m/s."""
    t = distance_m / (vma * 0.9)
    for _ in range(40):
        t = distance_m / (vma * race_vma_fraction(t))
    return t


MIN_HARD_S = 480          # s of fast running below which reps say nothing: strides and finishing sprints
VMA_WINDOW_DAYS = 112     # sessions looked at
VMA_FRESH_DAYS = 56       # a session counts in full for 8 weeks, then loses VMA_FADE a week
VMA_FADE = 0.005


def endurance_correction(km_week: float, distance_m: float, time_s: float) -> float:
    """What a long race costs to someone who runs little (1.0 = nothing). The decline of `race_vma_fraction` is the one
    of a runner trained for the distance; past 45 minutes, each kilometre missing from the usual weekly volume makes it
    steeper. A rule of thumb, in the order of what is seen among amateur runners: about 2 % on a half marathon at
    30 km a week, 7 % on a marathon."""
    need = min(80.0, 30 + distance_m / 1000)
    short = min(1.0, max(0.0, 1 - km_week / need))
    return 1 + 0.08 * short * math.log(time_s / 2700) if time_s > 2700 else 1.0


def reps_vma(reps: list[dict], threshold_pace: float) -> dict | None:
    """VMA (m/s) implied by the repetitions of one interval session: each real rep (faster than threshold pace, 45 s
    to 25 min, no GPS glitch) is scaled by the fraction of VMA a rep of that length is normally run at; the median
    counts, so one odd rep doesn't drive it. Heart rate plays no part: a wrist sensor often misses short reps."""
    reps = [r for r in reps if r.get("avg_pace") and 45 <= r["duration_s"] <= 1500
            and r["avg_pace"] < threshold_pace and 1000 / r["avg_pace"] < 7.0]
    if len(reps) < 3 or sum(r["duration_s"] for r in reps) < MIN_HARD_S:
        return None
    return {"vma": float(np.median([1000 / r["avg_pace"] / rep_vma_fraction(r["duration_s"]) for r in reps])), "kind": "reps",
            "n": len(reps), "meters": float(np.median([r["distance_m"] for r in reps])), "pace": float(np.median([r["avg_pace"] for r in reps]))}


def continuous_vma(reps: list[dict], records: dict[str, float], threshold_pace: float) -> dict | None:
    """VMA implied by the best stretch of one run held without a break for 6 minutes or more: its speed over the
    fraction of VMA a race of that duration is run at. Runs far below what threshold pace predicts are left out: an
    easy run says nothing about capacity."""
    efforts = [(r["distance_m"], r["duration_s"]) for r in reps if r["duration_s"] >= 360 and r.get("distance_m")]
    efforts += [(float(m), t) for m, t in (records or {}).items() if float(m) >= 2000 and t >= 360]
    floor = 0.92 * (1000 / threshold_pace) / THRESHOLD_VMA_FRACTION
    best = max(((d / t / race_vma_fraction(t), d, t) for d, t in efforts if d / t < 7.0), default=None)
    if not best or best[0] < floor:
        return None
    v, d, t = best
    return {"vma": float(v), "kind": "continu", "n": 1, "meters": float(d), "pace": t / d * 1000}


def session_vma(reps: list[dict], threshold_pace: float, records: dict[str, float] | None = None) -> dict | None:
    """What one session proves: its repetitions or its best continuous stretch, whichever says more."""
    found = [x for x in (reps_vma(reps, threshold_pace), continuous_vma(reps, records or {}, threshold_pace)) if x]
    return max(found, key=lambda x: x["vma"]) if found else None


def estimate_vma(sessions: list[dict], threshold_pace: float, end: date) -> dict | None:
    """VMA from the speeds really held in the last 16 weeks: the mean of the two best sessions (capacity shows in the
    best-executed sessions, not in the easy ones). Each session is {"date", "reps", "records", ...}; the answer lists
    every session that counts, best first, so the number can be checked."""
    per = []
    for x in sessions:
        age = (end - x["date"]).days
        if 0 <= age < VMA_WINDOW_DAYS and (v := session_vma(x["reps"], threshold_pace, x.get("records"))):
            fade = 1 - VMA_FADE * max(0, age - VMA_FRESH_DAYS) / 7
            per.append({**v, "raw": v["vma"], "vma": v["vma"] * fade, "date": x["date"].isoformat(), "label_id": x.get("label_id")})
    if not per:
        return None
    per.sort(key=lambda p: -p["vma"])
    return {"vma": float(np.mean([p["vma"] for p in per[:2]])), "sessions": [{**p, "used": i < 2} for i, p in enumerate(per)]}


HR_AT_VMA = 0.97  # fraction of max HR reached at VMA speed (the HR-speed line flattens near the top)


def vma_from_hr_fits(fits: list[tuple[date, dict]], hr_max: float, end: date, window_days: int = 42) -> dict | None:
    """VMA from the within-session heart rate / speed lines (session.hr_speed_fit): the line is extended to
    97 % of max HR. Only clean lines (R² >= 0.85) from sessions that reached 90 % of max HR count, so the
    extrapolation stays short; the best session wins, as for the pace-based estimate."""
    ok = [(d, f) for d, f in fits if f and 0 <= (end - d).days < window_days
          and f["r2"] >= 0.85 and f["hr_top"] >= 0.9 * hr_max]
    if not ok:
        return None
    at = lambda f, frac: f["slope"] * frac * hr_max + f["intercept"]  # noqa: E731
    d, f = max(ok, key=lambda df: at(df[1], HR_AT_VMA))
    return {"vma": at(f, HR_AT_VMA), "vma_at_max": at(f, 1.0), "vma_at_95": at(f, 0.95), "date": d.isoformat(), "r2": f["r2"]}


TEST_KINDS = {
    "6min": "Test de 6 minutes (distance parcourue)",
    "effort": "Effort chronométré à fond (distance et temps, ex. 1500 m, 3000 m, 5 km)",
    "manuel": "VMA d'un test progressif (VAMEVAL, navette…) : gardée pour info, pas utilisée pour les allures",
}


def vma_from_test(kind: str, distance_m: float | None = None, time_s: float | None = None, kmh: float | None = None) -> float:
    """VMA in m/s from a field test: 6-minute test (distance / 360 s), a maximal timed effort (speed divided by
    the fraction of VMA sustainable over that duration), or a known value."""
    if kind == "6min":
        return distance_m / 360
    if kind == "effort":
        return distance_m / time_s / race_vma_fraction(time_s)
    if kind == "manuel":
        return kmh / 3.6
    raise ValueError(kind)


def projection_from_current(current: float, series: list[tuple[date, float]], target_day: date, today: date,
                            default_gain: float = 0.004, max_gain: float = 0.008, spread: float = 0.0) -> dict:
    """Race-day projection from today's estimate. The weekly improvement rate comes from the recent trend
    when there is enough of it, clamped to [0, max_gain] (a training block doesn't make you slower, and
    >0.8 %/week over months isn't realistic); otherwise a typical 0.4 %/week, less and less as weeks go by. The range spans ±0.3 %/week."""
    gain, basis = default_gain, "typique"
    if len(series) >= 4 and (series[-1][0] - series[0][0]).days >= 21:
        x = np.array([(d - series[0][0]).days for d, _ in series], float)
        y = np.array([v for _, v in series], float)
        coef = np.polyfit(x, y, 1)
        resid = y - np.polyval(coef, x)
        r2 = 1 - float(np.sum(resid**2)) / float(np.sum((y - y.mean()) ** 2) or 1)
        # Only trust a clean trend: a noisy series mostly reflects which sessions fall in the window.
        if r2 >= 0.5:
            gain, basis = min(max_gain, max(0.0, -coef[0] * 7 / y[-1])), "tendance"
    weeks = max(0.0, (target_day - today).days / 7)
    # progress slows down: week after week each one brings a little less (14 weeks count as 6 or 7, 30 as 8)
    worth = 8 * (1 - math.exp(-weeks / 8))
    at = lambda g: current * (1 - g) ** worth  # noqa: E731
    # `spread`: half the disagreement between today's estimates, so the range also carries that uncertainty.
    return {"current": current, "projected": at(gain), "low": at(min(max_gain + 0.002, gain + 0.003)) - spread,
            "high": at(max(0.0, gain - 0.003)) + spread, "gain_per_week": gain, "basis": basis, "weeks": weeks,
            "spread": spread}


def prob_under(target: float, proj: dict) -> float:
    sd = max(1.0, (proj["high"] - proj["low"]) / 2)
    z = (target - proj["projected"]) / sd
    return float(0.5 * (1 + math.erf(z / math.sqrt(2))))
