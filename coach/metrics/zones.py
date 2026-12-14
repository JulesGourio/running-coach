from __future__ import annotations

from dataclasses import dataclass

import numpy as np

HR_ZONES = [("Z1 récup", 0.0, 0.85), ("Z2 endurance", 0.85, 0.90), ("Z3 tempo", 0.90, 0.95),
            ("Z4 seuil", 0.95, 1.00), ("Z5 VO2max", 1.00, 9.9)]
# Same five zones from the other usual references: fractions of max HR, or of the heart-rate reserve (Karvonen).
HR_EDGES_MAX = (0.60, 0.70, 0.80, 0.90)
# Fraction of threshold speed.
PACE_ZONES = [("Z1 récup", 0.0, 0.78), ("Z2 endurance", 0.78, 0.88), ("Z3 tempo", 0.88, 0.95),
              ("Z4 seuil", 0.95, 1.02), ("Z5 VO2max", 1.02, 9.9)]


@dataclass
class Athlete:
    hr_max: float = 195.0
    hr_rest: float = 50.0
    lthr: float | None = None
    threshold_pace: float = 270.0  # s/km
    sex: str | None = None
    zone_method: str = "seuil"  # seuil | fcmax | reserve | perso
    zone_edges: tuple[int, ...] = ()
    long_run_min: int = 75

    @property
    def lt_hr(self) -> float:
        return self.lthr or round(0.89 * self.hr_max)

    @property
    def threshold_speed(self) -> float:
        return 1000.0 / self.threshold_pace

    @property
    def long_run_s(self) -> float:
        return self.long_run_min * 60

    @property
    def long_run_m(self) -> float:
        """Distance that also makes a long run: 16 km for the usual 75 minutes."""
        return 16000 * self.long_run_min / 75

    def hr_edges(self) -> list[float]:
        """The four heart rates between the five zones."""
        if self.zone_method == "perso" and len(self.zone_edges) == 4:
            return [float(x) for x in self.zone_edges]
        if self.zone_method == "fcmax":
            return [f * self.hr_max for f in HR_EDGES_MAX]
        if self.zone_method == "reserve":
            return [self.hr_rest + f * (self.hr_max - self.hr_rest) for f in HR_EDGES_MAX]
        return [hi * self.lt_hr for _, _, hi in HR_ZONES[:-1]]

    def hr_zone_bounds(self) -> list[tuple[str, float, float]]:
        edges = [0.0, *self.hr_edges(), 9.9 * self.lt_hr]
        return [(n, edges[i], edges[i + 1]) for i, (n, _, _) in enumerate(HR_ZONES)]

    def pace_zone_bounds(self) -> list[tuple[str, float, float]]:
        """(name, fastest pace s/km, slowest pace s/km)."""
        ts = self.threshold_speed
        return [(n, 1000 / (hi * ts), 1000 / (lo * ts) if lo else float("inf")) for n, lo, hi in PACE_ZONES]


def hr_zone_index(hr: np.ndarray, a: Athlete) -> np.ndarray:
    return np.digitize(hr, np.array(a.hr_edges()))


def speed_zone_index(speed: np.ndarray, a: Athlete) -> np.ndarray:
    edges = np.array([hi for _, _, hi in PACE_ZONES[:-1]]) * a.threshold_speed
    return np.digitize(speed, edges)
