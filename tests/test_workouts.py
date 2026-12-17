import pytest

from coach import plan_edit as pe
from coach import workouts as wk

VMA = 16.0 / 3.6


@pytest.mark.parametrize("w", wk.CATALOG, ids=lambda w: w.key)
def test_every_catalog_workout_builds_a_valid_coros_course(w):
    c = wk.build(w, VMA, 262, 243, (300, 335))
    assert pe.validate(c) == [], (w.key, pe.validate(c))
    s = wk.summary(w, VMA, 262, 243, (300, 335))
    assert 3000 < s["total_m"] < 22000 and s["total_s"] > 1800


def test_paces_follow_vma_percentages():
    w = wk.by_key("400")  # 98-103 % of 16 km/h: 3:38-3:50/km
    assert wk.pace_range(w, VMA, 262, 243) == (218, 230)
    assert wk.pace_range(wk.by_key("seuil-10"), VMA, 262, 243) == (257, 267)
    assert wk.pace_range(wk.by_key("spe-2k"), VMA, 262, 243) == (240, 246)


def test_customised_workout_names_and_sets():
    w = wk.customise(wk.by_key("30-30"), reps=15, sets=2, set_rec_s=180)
    c = wk.build(w, VMA, 262, 243, (300, 335), walk=True)
    assert c["courseName"] == "VMA courte 2 séries de 15 × 30/30"
    assert sum(1 for s in c["sections"] if s.get("intervalGroup")) == 2
    rec = c["sections"][1]["sets"][1]
    assert rec["intensityValueStart"] >= 700  # walked recovery
    assert wk.name_of(wk.customise(wk.by_key("1000"), reps=5)) == "VMA longue 5 × 1 km"


def test_walked_recovery_covers_less_ground():
    w = wk.by_key("400")
    jog, walk = wk.summary(w, VMA, 262, 243, (300, 335)), wk.summary(w, VMA, 262, 243, (300, 335), walk=True)
    assert walk["total_s"] == jog["total_s"] and walk["total_m"] < jog["total_m"] - 500
    assert "marchée" in walk["rec"] and "trottée" in jog["rec"]
    rec = wk.build(w, VMA, 262, 243, (300, 335), walk=True)["sections"][1]["sets"][1]
    assert rec["pace"][0] >= 700 if "pace" in rec else True


def test_every_line_stays_under_what_a_good_rep_is_run_at():
    """A rep written faster than metrics.progress.REP_VMA_FRACTION is a race, not a workout; the VMA sessions keep their
    fast time near 15-20 minutes."""
    from coach.metrics.progress import rep_vma_fraction
    for w in wk.CATALOG:
        if w.intensity != "vma" or w.ladder:
            continue
        mid = (w.lo + w.hi) / 200
        rep_s = w.value if w.unit == "s" else w.value / (VMA * mid)
        assert w.hi / 100 <= rep_vma_fraction(rep_s) + 0.035, w.key
        assert w.reps * w.sets * rep_s <= 21 * 60 or w.lo < 93, w.key


def test_percent_of_vma_and_difficulty():
    assert wk.vma_pct(wk.by_key("400"), VMA, 262, 243) == (98, 103)
    lo, hi = wk.vma_pct(wk.by_key("seuil-10"), VMA, 262, 243)
    assert 84 < lo < hi < 89  # threshold is about 87 % of VMA
    assert wk.vma_pct(wk.by_key("cote-30"), VMA, 262, 243) is None
    easy, hard = wk.at_level(wk.by_key("1000"), -1), wk.at_level(wk.by_key("1000"), 1)
    assert easy.reps < 5 < hard.reps and easy.hi < 97 < hard.hi
    assert wk.at_level(wk.by_key("seuil-10"), -1).lo == wk.by_key("seuil-10").lo + 5
    assert pe.validate(wk.build(wk.at_level(wk.by_key("pyr"), 1), VMA, 262, 243, (300, 335))) == []
