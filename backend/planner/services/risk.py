"""Weather risk classification for a single checkpoint.

Implements the assessment's risk table and load rules exactly. Band edges are
interpreted as "lower bound inclusive" (e.g. rain of 0.25 in/hr is High, wind of
35 mph is High) because the table lists shared endpoints. The No Travel edge
follows the table literally: wind is inclusive (>= 55 mph) while rain and snow are
exclusive (> 1.00 in/hr, > 3.0 in/hr).
"""

from dataclasses import dataclass, field
from enum import IntEnum


class RiskLevel(IntEnum):
    LOW = 0
    MODERATE = 1
    HIGH = 2
    SEVERE = 3
    NO_TRAVEL = 4

    @property
    def label(self) -> str:
        return self.name.replace("_", " ").title()

    @property
    def key(self) -> str:
        return self.name.lower()


@dataclass(frozen=True)
class Band:
    """Lower bounds for Moderate, High, Severe and No Travel."""

    unit: str
    moderate: float
    high: float
    severe: float
    no_travel: float
    no_travel_inclusive: bool

    def classify(self, value: float) -> RiskLevel:
        if value > self.no_travel or (self.no_travel_inclusive and value == self.no_travel):
            return RiskLevel.NO_TRAVEL
        if value >= self.severe:
            return RiskLevel.SEVERE
        if value >= self.high:
            return RiskLevel.HIGH
        if value >= self.moderate:
            return RiskLevel.MODERATE
        return RiskLevel.LOW

    def as_dict(self) -> dict:
        return {
            "unit": self.unit,
            "bounds": [self.moderate, self.high, self.severe, self.no_travel],
            "no_travel_inclusive": self.no_travel_inclusive,
        }


WIND = Band("mph", 25, 35, 45, 55, no_travel_inclusive=True)
RAIN = Band("in/hr", 0.10, 0.25, 0.50, 1.00, no_travel_inclusive=False)
SNOW = Band("in/hr", 0.5, 1.0, 2.0, 3.0, no_travel_inclusive=False)

# Load rules (lb). Wind >= 55 mph is already No Travel for any load via WIND.
HEAVY_LOAD_NO_TRAVEL_LB = 30_000  # 45-54 mph with load above this -> No Travel
HEAVY_LOAD_SEVERE_LB = 40_000  # 35-44 mph with load above this -> Severe


def thresholds_payload() -> dict:
    """Thresholds exposed to the frontend so the heatmap legend uses the same numbers."""
    return {
        "wind": WIND.as_dict(),
        "rain": RAIN.as_dict(),
        "snow": SNOW.as_dict(),
        "load_rules": {
            "no_travel_over_lb": HEAVY_LOAD_NO_TRAVEL_LB,
            "severe_over_lb": HEAVY_LOAD_SEVERE_LB,
        },
        "levels": [{"value": int(level), "key": level.key, "label": level.label} for level in RiskLevel],
    }


@dataclass
class Assessment:
    level: RiskLevel
    reasons: list[str] = field(default_factory=list)


def assess(wind_mph: float, rain_in_hr: float, snow_in_hr: float, load_lb: float) -> Assessment:
    """Return the overall level (worst of all factors) and the factors that drove it."""
    factors: list[tuple[RiskLevel, str]] = [
        (WIND.classify(wind_mph), f"Wind {wind_mph:.0f} mph"),
        (RAIN.classify(rain_in_hr), f"Rain {rain_in_hr:.2f} in/hr"),
        (SNOW.classify(snow_in_hr), f"Snow {snow_in_hr:.2f} in/hr"),
    ]

    wind_level = factors[0][0]
    if wind_level == RiskLevel.SEVERE and load_lb > HEAVY_LOAD_NO_TRAVEL_LB:
        factors.append(
            (RiskLevel.NO_TRAVEL, f"Load rule: 45–54 mph wind with load > {HEAVY_LOAD_NO_TRAVEL_LB:,} lb")
        )
    elif wind_level == RiskLevel.HIGH and load_lb > HEAVY_LOAD_SEVERE_LB:
        factors.append((RiskLevel.SEVERE, f"Load rule: 35–44 mph wind with load > {HEAVY_LOAD_SEVERE_LB:,} lb"))

    worst = max(level for level, _ in factors)
    reasons = [f"{text} → {level.label}" for level, text in factors if level == worst and level > RiskLevel.LOW]
    return Assessment(level=worst, reasons=reasons)
