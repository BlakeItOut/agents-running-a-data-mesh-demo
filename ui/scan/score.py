"""What-if score. The number is this expression, not a probability."""

from __future__ import annotations

from dataclasses import dataclass

RADII_M = (250, 400, 800)
DEFAULT_RADIUS_M = 400


@dataclass(frozen=True)
class Levers:
    radius_m: int = DEFAULT_RADIUS_M
    land_bank_weight: float = 1.0
    vacant_weight: float = 0.15
    transit_weight: float = 2.0
    transit_mode: str = "served"


def clamp_levers(levers: Levers) -> Levers:
    radius = levers.radius_m if levers.radius_m in RADII_M else DEFAULT_RADIUS_M
    mode = levers.transit_mode if levers.transit_mode in {"served", "gap"} else "served"

    def weight(value: float) -> float:
        try:
            number = float(value)
        except (TypeError, ValueError):
            number = 0.0
        if number < 0:
            return 0.0
        if number > 5:
            return 5.0
        return number

    return Levers(
        radius_m=radius,
        land_bank_weight=weight(levers.land_bank_weight),
        vacant_weight=weight(levers.vacant_weight),
        transit_weight=weight(levers.transit_weight),
        transit_mode=mode,
    )


def transit_term(stop_count: int, vehicle_count: int, mode: str) -> float:
    access = stop_count + 3 * vehicle_count
    if mode == "gap":
        return 20.0 / (1.0 + access)
    return float(access)


def opportunity_score(
    *,
    land_bank_count: int,
    vacant_count: int,
    stop_count: int,
    vehicle_count: int,
    levers: Levers,
) -> tuple[float, float, str]:
    """Return score, transit term, and the arithmetic the UI shows."""
    term = transit_term(stop_count, vehicle_count, levers.transit_mode)
    score = (
        levers.land_bank_weight * land_bank_count
        + levers.vacant_weight * vacant_count
        + levers.transit_weight * term
    )
    rounded = round(score, 2)
    term_rounded = round(term, 2)
    breakdown = (
        f"{_fmt(levers.land_bank_weight)}*{land_bank_count}"
        f" + {_fmt(levers.vacant_weight)}*{vacant_count}"
        f" + {_fmt(levers.transit_weight)}*{term_rounded}"
        f" = {rounded}"
    )
    return rounded, term_rounded, breakdown


def _fmt(value: float) -> str:
    text = f"{value:.2f}".rstrip("0").rstrip(".")
    return text or "0"


def scoring_document(levers: Levers) -> dict:
    return {
        "radius_m": levers.radius_m,
        "land_bank_weight": levers.land_bank_weight,
        "vacant_weight": levers.vacant_weight,
        "transit_weight": levers.transit_weight,
        "transit_mode": levers.transit_mode,
        "expression": (
            "land_bank_weight * land_bank_count"
            " + vacant_weight * vacant_count"
            " + transit_weight * transit_term"
        ),
        "transit_term_served": "stop_count + 3 * vehicle_count",
        "transit_term_gap": "20 / (1 + stop_count + 3 * vehicle_count)",
        "radii_m": list(RADII_M),
        "note": (
            "Counts are records inside radius_m. "
            "A land-bank parcel is not also counted as vacant. "
            "served mode adds transit access. gap mode adds a larger term when access is small. "
            "The score is that sum. It is not a probability and it is not a maturity level."
        ),
    }
