"""Statistics over the whole running history (activity summaries, FIT or not): totals, volume by period,
year by year, records, and the best run at each classic distance."""
from __future__ import annotations

from datetime import date, timedelta

import pandas as pd

from coach.db import DB

DISTANCES = [("5 km", 4.9, 5.4), ("10 km", 9.8, 10.7), ("Semi-marathon", 20.9, 21.8), ("Marathon", 41.8, 43.0)]


RUN_TYPES = {"Course", "Trail", "Tapis", "Piste"}


def frame(db: DB, sports: str = "run") -> pd.DataFrame:
    an = db.analyses()
    rows = []
    for a in db.activities(sports=sports):
        v = (an.get(a["label_id"]) or {}).get("verdict") or {}
        run = a.get("type") in RUN_TYPES or a.get("sport_type") in (100, 101, 102, 103, None)
        rows.append({**a, "category": v.get("type_fr") or (("Trail" if a.get("type") == "Trail" else "Non analysée") if run else a.get("type")),
                     "sport": "Course à pied" if run else a.get("type"),
                     "structure": v.get("structure"), "headline": v.get("headline")})
    df = pd.DataFrame(rows)
    if df.empty:
        return df
    df["date"] = pd.to_datetime(df["date"])
    df["hours"] = df["duration_s"].fillna(0) / 3600
    df["distance_km"] = df["distance_km"].fillna(0)
    return df.sort_values("date")


def _road(df: pd.DataFrame) -> pd.DataFrame:
    return df[df["sport_type"].isin([100, 101, 103]) & (df["distance_km"] > 0)] if "sport_type" in df else df


def window(df: pd.DataFrame, start: date, end: date) -> pd.DataFrame:
    return df[(df["date"].dt.date >= start) & (df["date"].dt.date <= end)]


def totals(df: pd.DataFrame, start: date, end: date) -> dict:
    w = window(df, start, end)
    weeks = max(1.0, ((end - start).days + 1) / 7)
    km, secs = w["distance_km"].sum(), w["duration_s"].fillna(0).sum()
    road = _road(w)  # a mean pace only makes sense over road runs: trails, hikes and rides would skew it
    rkm, rsecs = road["distance_km"].sum(), road["duration_s"].fillna(0).sum()
    return {"km": float(km), "sessions": int(len(w)), "hours": float(secs / 3600), "km_week": float(km / weeks),
            "sessions_week": float(len(w) / weeks), "pace": float(rsecs / rkm) if rkm else None,
            "longest": w.loc[w["distance_km"].idxmax()].to_dict() if len(w) else None}


def previous(start: date, end: date) -> tuple[date, date]:
    span = end - start
    return start - span - timedelta(days=1), start - timedelta(days=1)


def volume(df: pd.DataFrame, freq: str) -> pd.DataFrame:
    """km per week ('W') or month ('M'), split by session type."""
    g = df.copy()
    g["period"] = g["date"].dt.to_period(freq).dt.start_time
    return g.pivot_table(index="period", columns="category", values="distance_km", aggfunc="sum", fill_value=0).sort_index()


def per_year(df: pd.DataFrame) -> pd.DataFrame:
    g = df.groupby(df["date"].dt.year)
    out = g.agg(km=("distance_km", "sum"), sessions=("label_id", "count"), hours=("hours", "sum"),
                longest=("distance_km", "max"), secs=("duration_s", "sum")).reset_index().rename(columns={"date": "year"})
    road = _road(df).groupby(_road(df)["date"].dt.year)[["duration_s", "distance_km"]].sum()
    out["pace"] = out["year"].map(lambda y: road.loc[y, "duration_s"] / road.loc[y, "distance_km"] if y in road.index and road.loc[y, "distance_km"] else None)
    return out


def best_by_distance(df: pd.DataFrame) -> list[dict]:
    """Fastest average pace among runs of each classic distance (whole-run average: races or runs of that length)."""
    out = []
    for name, lo, hi in DISTANCES:
        w = df[(df["distance_km"] >= lo) & (df["distance_km"] <= hi) & df["avg_pace"].notna()]
        if len(w):
            b = w.loc[w["avg_pace"].idxmin()]
            out.append({"distance": name, "date": b["date"].date(), "km": b["distance_km"], "time": b["duration_s"],
                        "pace": b["avg_pace"], "name": b.get("name")})
    return out


def records(df: pd.DataFrame) -> dict:
    wk = df.groupby(df["date"].dt.to_period("W").dt.start_time)["distance_km"].sum()
    mo = df.groupby(df["date"].dt.to_period("M").dt.start_time)["distance_km"].sum()
    longest = df.loc[df["distance_km"].idxmax()]
    return {"longest": longest.to_dict(), "best_week": (wk.idxmax().date(), float(wk.max())),
            "best_month": (mo.idxmax().date(), float(mo.max())), "first": df["date"].min().date(),
            "total_km": float(df["distance_km"].sum()), "total_sessions": int(len(df))}


RECORD_NAMES = {"400": "400 m", "1000": "1 km", "1609": "1 mile", "3000": "3 km", "5000": "5 km", "10000": "10 km",
                "15000": "15 km", "21097": "Semi-marathon", "30000": "30 km", "42195": "Marathon"}


def best_times(db: DB, since: str | None = None, until: str | None = None) -> dict[int, dict]:
    """Fastest time over each distance, by metres: anywhere in the runs read second by second (FIT file), and the mean
    pace of the whole run for those whose detail isn't there yet (`approx`: the real best is at least that good).
    Trails are left out: a downhill stretch isn't a record."""
    an, best = db.analyses(), {}
    for x in db.activities(since, until):
        if x.get("sport_type") == 102:
            continue
        m = (an.get(x["label_id"]) or {}).get("metrics")
        if m:
            found = {int(k): t for k, t in (m.get("records") or {}).items()}
        elif x.get("avg_pace") and x.get("distance_km") and x["avg_pace"] > 160:
            found = {int(k): x["avg_pace"] * int(k) / 1000 for k in RECORD_NAMES if 3000 <= int(k) <= x["distance_km"] * 1000}
        else:
            continue
        for k, t in found.items():
            if k not in best or t < best[k]["time"]:
                best[k] = {"time": t, "date": x["date"], "label_id": x["label_id"], "approx": not m}
    return best


def personal_records(db: DB, since: str | None = None) -> list[dict]:
    return [{"distance": RECORD_NAMES.get(str(m), str(m)), "meters": m, **r} for m, r in sorted(best_times(db, since).items())]


def coverage(db: DB) -> dict:
    """How many runs were read second by second: records can only be exact on those."""
    an, runs = db.analyses(), db.activities()
    return {"detailed": sum(1 for x in runs if x["label_id"] in an), "runs": len(runs)}
