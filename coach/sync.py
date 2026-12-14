"""Fetch data from COROS into the local database, then analyze new activities."""
from __future__ import annotations

import asyncio
import hashlib
import json
from datetime import date, timedelta
from typing import Callable

import numpy as np
import pandas as pd

from coach import plans
from coach.config import Settings
from coach.db import DB
from coach.fit import read_fit
from coach.metrics.session import compute_session_metrics, effort_factor, grade_series
from coach.service import athlete
from coach.sources import coros
from coach.sources.coros_base import CorosError, CorosTools
from coach.sources.coros_web import CorosWeb
from coach.verdict import judge

Log = Callable[[str], None]


def ymd(d: date) -> str:
    return d.strftime("%Y%m%d")


async def sync_mcp(s: Settings, db: DB, days: int = 30, max_fit: int = 15, interactive: bool = False,
                   log: Log = print) -> dict:
    today = date.today()
    start = today - timedelta(days=days)
    stats = {"activities": 0, "fit": 0, "fit_errors": 0}
    async with coros.client(s, interactive=interactive) as c:
        for a in await c.sport_records(ymd(start), ymd(today), all_sports=True):
            db.upsert_activity({**a, "source": "coros"})
            stats["activities"] += 1
        stats["fit"], stats["fit_errors"] = await _download_missing(db, s, max_fit, c.download_fit, log)

        fit = await c.fitness()
        rec = await c.recovery()
        db.upsert_fitness(today.isoformat(), **(fit or {}), recovery_pct=(rec or {}).get("pct"))
        for r in await c.load(min(days, 60)):
            db.upsert_daily(r["date"], load_st=r["st"], load_lt=r["lt"], load_ratio=r["ratio"], load_comment=r["comment"])
        for r in await c.hrv(ymd(today - timedelta(days=6)), ymd(today)):
            db.upsert_daily(**r)
        for r in await c.sleep(7):
            db.upsert_daily(**r)
        for r in await c.rhr(min(days, 60)):
            db.upsert_daily(**r)

        await fetch_sleep(c, db, today - timedelta(days=max(days, 14)), today)
        await refresh_plan(c, db)
    from coach.db import now_iso
    db.set_meta("last_sync", now_iso())
    log(f"COROS : {stats['activities']} séances, {stats['fit']} fichiers FIT téléchargés.")
    return stats


async def fetch_sleep(c: CorosTools, db: DB, start: date, end: date) -> int:
    """Nightly sleep detail (phases, naps, bed/wake times), in 30-day windows."""
    n, a = 0, start
    while a <= end:
        b = min(a + timedelta(days=29), end)
        for r in await c.sleep_range(ymd(a), ymd(b)):
            db.upsert_sleep(r)
            n += 1
        a = b + timedelta(days=1)
    return n


async def sync_history(s: Settings, db: DB, days: int = 365, log: Log = print) -> dict:
    """Long history without FIT downloads (COROS limits those per day): activity summaries (date, type, distance,
    time, pace, HR) and nightly sleep. Goes back in time, up to `days` days, and stops after two empty years. FIT files
    keep coming with the regular syncs, most recent first."""
    b = date.today()
    start = b - timedelta(days=days)
    n_act = n_sleep = empty = 0
    async with coros.client(s) as c:
        while b >= start and empty < 13:
            a = max(b - timedelta(days=59), start)  # 60-day windows: COROS returns at most 200 records per call
            rows = await c.sport_records(ymd(a), ymd(b), all_sports=True)
            for r in rows:
                db.upsert_activity({**r, "source": "coros"})
            nights = await fetch_sleep(c, db, a, b)
            n_act, n_sleep, empty = n_act + len(rows), n_sleep + nights, 0 if rows or nights else empty + 1
            log(f"Séances passées, jusqu'en {a:%m/%Y} : {n_act} trouvées.")
            b = a - timedelta(days=1)
    db.set_meta("history_since", start.isoformat())
    log(f"Historique COROS : {n_act} séances, {n_sleep} nuits.")
    return {"activities": n_act, "sleep": n_sleep}


async def refresh_plan(c: CorosTools, db: DB, start: date | None = None, end: date | None = None) -> dict | None:
    """Store the in-progress plan (the whole plan by default) locally, in 28-day windows (the COROS maximum). A plan
    followed from the app only (no watch) is left alone."""
    if (json.loads(db.get_meta("plan") or "null") or {}).get("source") == "local":
        return None
    plan = await c.plan()
    if not plan:
        return None
    db.set_meta("plan", json.dumps(plan))
    p0, p1 = date.fromisoformat(plan["start"]), date.fromisoformat(plan["end"])
    a, stop = max(start or p0, p0), min(end or p1, p1)
    while a <= stop:
        b = min(a + timedelta(days=27), stop)
        details = await c.plan_details(plan["id"], ymd(a), ymd(b))
        if details["phases"]:
            db.set_meta("phases", json.dumps(details["phases"]))
        for d in details["days"]:
            db.upsert_plan_day(d["date"], d["day_no"], d["rest"], d["courses"])
        a = b + timedelta(days=1)
    return plan


def sync_web(s: Settings, db: DB, days: int = 30, max_fit: int = 15, log: Log = print) -> dict:
    today = date.today()
    web = CorosWeb(s.coros_email, s.coros_password, s.coros_region)
    acts = web.activities(ymd(today - timedelta(days=days)), ymd(today))
    for a in acts:
        db.upsert_activity({**a, "source": "coros-web"})

    async def dl(label, sport, dest):
        return web.download_fit(label, sport, dest)

    n, errs = asyncio.run(_download_missing(db, s, max_fit, dl, log))
    log(f"COROS (API non officielle) : {len(acts)} séances, {n} fichiers FIT téléchargés.")
    return {"activities": len(acts), "fit": n, "fit_errors": errs}


async def _download_missing(db: DB, s: Settings, max_fit: int, download, log: Log) -> tuple[int, int]:
    # COROS allows 50 FIT files a day, so the most telling ones first: runs of the last three months (they drive every
    # analysis), then the older ones from the fastest (that is where records are), then the other sports
    recent = (date.today() - timedelta(days=92)).isoformat()
    runs = sorted((a for a in db.activities() if not a["fit_path"] and a["sport_type"]),
                  key=lambda a: (a["date"] < recent, a.get("avg_pace") or 999 if a["date"] < recent else 0))
    todo = (runs + [a for a in db.activities(sports="other") if not a["fit_path"] and a["sport_type"]])[:max_fit]
    ok = err = 0
    for a in todo:
        dest = s.fit_dir / f"{a['label_id']}.fit"
        try:
            await download(a["label_id"], a["sport_type"], dest)
            db.set_fit_path(a["label_id"], str(dest))
            ok += 1
        except (CorosError, OSError, ValueError) as e:
            if "limit" in str(e).lower() and s.coros_email and s.coros_password:
                # the official server's 50 FIT/day quota: the Training Hub web API still serves the files
                log("Quota COROS de fichiers FIT atteint : suite par l'API web.")
                web = CorosWeb(s.coros_email, s.coros_password, s.coros_region)

                async def download(label, sport, dest, _w=web):
                    return _w.download_fit(label, sport, dest)
                try:
                    await download(a["label_id"], a["sport_type"], dest)
                    db.set_fit_path(a["label_id"], str(dest))
                    ok += 1
                    continue
                except (CorosError, OSError, ValueError) as e2:
                    e = e2
            err += 1
            log(f"FIT {a['date']} ({a['label_id']}) non téléchargé : {e}")
            if "limit" in str(e).lower():
                break
    return ok, err


ANALYSIS = 6  # 6: a run gets a mark only when it looks like the planned session, and only while its plan counts


def _profile_key(a) -> str:
    return hashlib.sha1(json.dumps(a.__dict__, sort_keys=True, default=str).encode()).hexdigest()


def estimate_heart_rates(db: DB, days: int = 120) -> dict:
    """HR max: second highest per-activity 99.5th percentile (ignores a single sensor spike).
    LTHR: best 20-minute average HR while running, the classic field-test proxy for threshold HR (second best session too:
    a wrist sensor locked on the cadence reads 10 beats too high for a whole run).
    Threshold pace, for athletes without a watch that gives one: effort speed of each run brought to LTHR along the
    heart-rate reserve (median of the runs), never slower than 95 % of the best 20-minute speed."""
    since = (date.today() - timedelta(days=days)).isoformat()
    peaks, best20, steady, fast20 = [], [], [], []
    for a in db.activities(since):
        if not a["fit_path"]:
            continue
        try:
            rec = read_fit(a["fit_path"]).records
        except Exception:  # noqa: BLE001 - one corrupt file must not stop the estimate
            continue
        hr = rec["hr"].where(rec["speed"] > 1.2)
        gap = pd.Series(rec["speed"].fillna(0).to_numpy() * effort_factor(grade_series(rec)), index=rec.index)
        if len(gap) >= 1200 and a.get("sport_type") != 102:
            fast20.append(float(gap.rolling(1200).mean().max()))
            if hr.notna().sum() > 900:
                steady.append((float(gap[hr.notna()].iloc[600:].mean()), float(hr.dropna().iloc[600:].mean())))
        if hr.notna().sum() > 300:
            peaks.append(float(np.nanpercentile(hr, 99.5)))
        if hr.notna().sum() > 1200:
            best20.append(float(hr.rolling(1200, min_periods=1000).mean().max()))
    out = {}
    if peaks:
        peaks.sort(reverse=True)
        out["hr_max"] = round(peaks[1] if len(peaks) > 2 else peaks[0])
    if best20:
        best20.sort(reverse=True)
        out["lthr"] = round(best20[1] if len(best20) > 2 else best20[0])
        out["hr_max"] = max(out.get("hr_max", 0), round(out["lthr"] / 0.95))
    if fast20:
        rhr = [d["rhr"] for d in db.daily(since) if d.get("rhr")]
        rest, lthr = float(np.median(rhr)) if rhr else 55.0, out.get("lthr")
        at_lthr = sorted((v * (lthr - rest) / (h - rest) for v, h in steady if h > rest + 40)) if lthr else []
        speed = max(float(np.median(at_lthr)) if at_lthr else 0.0, 0.95 * max(fast20))
        if speed > 1.2:
            out["threshold_pace"] = round(1000 / speed)
    return out


def other_sport_verdict(act: dict, m: dict) -> dict:
    """Hiking, cycling…: no running judgement, just what was done."""
    km = (m.get("distance_m") or 0) / 1000
    bits = [f"{km:.1f} km".replace(".", ",")] if km >= 0.5 else []
    if m.get("ascent_m"):
        bits.append(f"D+ {m['ascent_m']:.0f} m")
    return {"type": "autre", "type_fr": act.get("type") or "Autre sport", "structure": " · ".join(bits),
            "headline": " · ".join([act.get("type") or "Autre sport", *bits]), "score": None, "findings": [], "flags": [],
            "planned": None, "reps": None, "segments": []}


def plan_rates(db: DB) -> list[tuple[str, str]]:
    """How much of each plan was run as written (share of its past sessions with a run that looks like them). Returns the
    spans of the plans whose rate changes whether they count, to be analysed again."""
    an, today, out = db.analyses(), date.today().isoformat(), []
    by_day: dict[str, list] = {}
    for x in db.activities():
        by_day.setdefault(x["date"], []).append(((an.get(x["label_id"]) or {}).get("verdict") or {}).get("match"))
    rows = {d["date"]: d for d in db.plan_days()}
    for p in plans.history(db):
        last = min(p["end"], p.get("abandoned") or p["end"])
        due = [d for d, r in rows.items() if p["start"] <= d <= last and d < today
               and any(c.get("json") and c["json"].get("sportType") in (1, 5) for c in r["courses"])]
        rate = round(sum(any(by_day.get(d, [])) for d in due) / len(due), 2) if len(due) >= 4 else None
        before = plans.followed(p, p["end"], today)
        plans.set_rate(db, p["key"], rate)
        if plans.followed({**p, "rate": rate}, p["end"], today) != before:
            out.append((p["start"], p["end"]))
    return out


def analyze(s: Settings, db: DB, force: bool = False, log: Log = print, only: tuple[str, str] | None = None,
            rates: bool = True) -> int:
    """Analyses the runs not analysed yet (all of them with `force`, or those between the two dates of `only`)."""
    done = db.analyses()
    redo = {x["label_id"] for x in db.activities(only[0], only[1], sports="all")} if only else set()
    pending = [x for x in db.activities() if x["fit_path"] and x["label_id"] not in done]
    if db.get_meta("analysis") != str(ANALYSIS):
        force = True
    if force or pending or db.get_meta("hr_est") is None:
        est = estimate_heart_rates(db)
        if est:
            db.set_meta("hr_est", json.dumps(est))
    a = athlete(db, s)
    key = _profile_key(a)
    if db.get_meta("profile_key") != key:
        force = True
        db.set_meta("profile_key", key)
    plan = {d["date"]: d for d in db.plan_days()}
    days = plans.Days(db)
    n = 0
    for act in db.activities(sports="all"):
        if not act["fit_path"] or (act["label_id"] in done and not force and act["label_id"] not in redo):
            continue
        try:
            fit = read_fit(act["fit_path"])
            m = compute_session_metrics(fit.records, a, fit.session, fit.laps)
        except Exception as e:  # noqa: BLE001
            log(f"Lecture impossible de {act['fit_path']} : {e}")
            continue
        if act.get("sport_type") not in (100, 101, 102, 103, None):
            db.save_analysis(act["label_id"], m, other_sport_verdict(act, m))
            n += 1
            continue
        day = plan.get(act["date"])
        course = next((c["json"] for c in (day or {}).get("courses", []) if c.get("json") and c["json"].get("sportType") in (1, 5)), None)
        owner = days.plan(act["date"])
        v = judge(m, a, course, fit.records, fit.laps, act.get("sport_type"), "" if days(act["date"]) else plans.why_not(owner, act["date"]))
        db.save_analysis(act["label_id"], m, v)
        n += 1
    db.set_meta("analysis", str(ANALYSIS))
    if rates:  # a finished plan barely followed stops counting (or counts again): its runs are judged again
        for span in plan_rates(db):
            n += analyze(s, db, log=lambda *_: None, only=span, rates=False)
    if n:  # last week's report quotes these analyses
        from coach import report
        report.forget_last_week(db)
    log(f"{n} séance{'s' if n > 1 else ''} analysée{'s' if n > 1 else ''}.")
    return n
