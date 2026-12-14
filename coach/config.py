from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

# The official MCP server's hostname is region-specific; unlike the unofficial API's base URLs
# (coach/sources/coros_web.py), COROS does not serve a single global host for it.
MCP_URLS = {
    "eu": "https://mcpeu.coros.com/mcp",
    "us": "https://mcp.coros.com/mcp",
    "asia": "https://mcpcn.coros.com/mcp",
    "cn": "https://mcpcn.coros.com/mcp",
}


def _float(name: str) -> float | None:
    v = os.getenv(name, "").strip()
    return float(v) if v else None


def _pace(name: str) -> float | None:
    v = os.getenv(name, "").strip()
    if not v:
        return None
    total = 0.0
    for part in v.split(":"):  # min:s or h:min:s
        total = total * 60 + float(part)
    return total


def data_root() -> Path:
    return Path(os.getenv("COACH_DATA_DIR") or ROOT / "data")


@dataclass
class Settings:
    """Paths and connection of one athlete. The ATHLETE_* and GOAL_* values of .env are an old way to set the main
    athlete's profile: the app (coach.profile, coach.goals) has priority over them."""
    data_dir: Path = field(default_factory=data_root)
    athlete: str = "principal"
    coros_region: str = field(default_factory=lambda: os.getenv("COROS_REGION") or "eu")
    coros_mcp_url: str = field(default_factory=lambda: os.getenv("COROS_MCP_URL")
                                or MCP_URLS.get(os.getenv("COROS_REGION") or "eu", MCP_URLS["eu"]))
    coros_email: str | None = field(default_factory=lambda: os.getenv("COROS_EMAIL") or None)
    coros_password: str | None = field(default_factory=lambda: os.getenv("COROS_PASSWORD") or None)
    oauth_port: int = field(default_factory=lambda: int(os.getenv("COACH_OAUTH_PORT", "8765")))
    hr_max: float | None = field(default_factory=lambda: _float("ATHLETE_HR_MAX"))
    hr_rest: float | None = field(default_factory=lambda: _float("ATHLETE_HR_REST"))
    lthr: float | None = field(default_factory=lambda: _float("ATHLETE_LTHR"))
    threshold_pace: float | None = field(default_factory=lambda: _pace("ATHLETE_THRESHOLD_PACE"))
    sex: str | None = field(default_factory=lambda: os.getenv("ATHLETE_SEX") or None)
    goal_label: str | None = field(default_factory=lambda: os.getenv("GOAL_LABEL") or None)
    goal_date: str | None = field(default_factory=lambda: os.getenv("GOAL_DATE") or None)
    goal_distance_m: float | None = field(default_factory=lambda: _float("GOAL_DISTANCE_M"))
    goal_a: float | None = field(default_factory=lambda: _pace("GOAL_TIME_A"))
    goal_b: float | None = field(default_factory=lambda: _pace("GOAL_TIME_B"))

    def use_region(self, region: str) -> None:
        self.coros_region = region
        if not os.getenv("COROS_MCP_URL"):
            self.coros_mcp_url = MCP_URLS.get(region, MCP_URLS["eu"])

    @property
    def db_path(self) -> Path:
        return self.data_dir / "coach.sqlite"

    @property
    def fit_dir(self) -> Path:
        return self.data_dir / "fit"

    @property
    def token_path(self) -> Path:
        return self.data_dir / ".coros_oauth.json"


# What .env says about the main athlete must never leak into another one.
PERSONAL = ("coros_email", "coros_password", "hr_max", "hr_rest", "lthr", "threshold_pace", "sex", "goal_label", "goal_date",
            "goal_distance_m", "goal_a", "goal_b")


def get_settings(athlete: str | None = None) -> Settings:
    """Settings of an athlete (the main one by default, or COACH_ATHLETE). Use coach.athletes.open_athlete to check
    that they exist and to open their database."""
    slug = athlete or os.getenv("COACH_ATHLETE") or "principal"
    s = Settings()
    if slug == "principal":
        s.fit_dir.mkdir(parents=True, exist_ok=True)
    else:
        s = Settings(data_dir=data_root() / "athletes" / slug, athlete=slug, **dict.fromkeys(PERSONAL))
    return s
