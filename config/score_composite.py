"""Programmatic AI score from 1–5 dimension ratings + this-week action cap."""
from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any

from config.rating_config import clamp_score, rating_from_score

LEVEL_TO_SCORE = {1: -100, 2: -50, 3: 0, 4: 50, 5: 100}

DIMENSION_WEIGHTS: dict[str, float] = {
    "fundamental_health": 0.25,
    "valuation": 0.25,
    "this_week_setup": 0.20,
    "technical_momentum": 0.15,
    "sentiment_and_news": 0.15,
}

DIMENSION_LABELS = {
    "fundamental_health": "fund",
    "valuation": "val",
    "this_week_setup": "setup",
    "technical_momentum": "mom",
    "sentiment_and_news": "sent",
}

WEEK_ACTIONS = frozenset(
    {
        "strong_sell",
        "sell",
        "reduce",
        "hold",
        "accumulate",
        "buy",
        "strong_buy",
    }
)

_ACTION_ALIASES = {
    "strongsell": "strong_sell",
    "strongbuy": "strong_buy",
}


def normalize_week_action(action: str | None) -> str:
    raw = str(action or "hold").strip().lower().replace(" ", "_").replace("-", "_")
    raw = _ACTION_ALIASES.get(raw, raw)
    return raw if raw in WEEK_ACTIONS else "hold"


def map_level(level: int | float | None, default: int = 3) -> int:
    try:
        value = int(level)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        value = default
    if value not in LEVEL_TO_SCORE:
        value = default
    return LEVEL_TO_SCORE[value]


def apply_action_cap(score: int, action: str | None) -> int:
    """Clip how bullish a composite may print. Never inflates a mild score.

    `hold` does not clip: the 1–5 mix is the desk score so names are not pinned
    to the HOLD band edges (±15).
    """
    tagged = normalize_week_action(action)
    value = clamp_score(score)
    if tagged == "strong_sell":
        return min(value, -70)
    if tagged == "sell":
        return min(value, -40)
    if tagged == "reduce":
        return min(value, -16)
    if tagged == "accumulate":
        return min(value, 39)
    if tagged == "buy":
        return min(value, 69)
    return value


def _level_from_dim(dim: Any, default: int = 3) -> int:
    if dim is None:
        return default
    raw = dim.get("score_1_to_5") if isinstance(dim, Mapping) else getattr(
        dim, "score_1_to_5", None
    )
    try:
        value = int(raw)
    except (TypeError, ValueError):
        return default
    return value if value in LEVEL_TO_SCORE else default


def levels_from_decision(decision: Any) -> dict[str, int]:
    getter = decision.get if isinstance(decision, Mapping) else None
    levels: dict[str, int] = {}
    for key in DIMENSION_WEIGHTS:
        dim = getter(key) if getter else getattr(decision, key, None)
        levels[key] = _level_from_dim(dim)
    return levels


def action_from_decision(decision: Any) -> str:
    raw = (
        decision.get("this_week_action")
        if isinstance(decision, Mapping)
        else getattr(decision, "this_week_action", None)
    )
    return normalize_week_action(raw)


def weighted_raw_score(levels: Mapping[str, int]) -> float:
    total = 0.0
    for key, weight in DIMENSION_WEIGHTS.items():
        total += weight * map_level(levels.get(key))
    return total


_CONSTRUCTION_LEVELS = re.compile(
    r"fund\s+([1-5])\s*·\s*val\s+([1-5])\s*·\s*setup\s+([1-5])"
    r"\s*·\s*mom\s+([1-5])\s*·\s*sent\s+([1-5])"
)

# A same-day deep may amend the morning score. A wider gap is called out
# in the construction note and does not change the deep score.
SAME_DAY_JUMP_THRESHOLD = 15

_LABEL_TO_DIMENSION = {label: key for key, label in DIMENSION_LABELS.items()}


def parse_construction_levels(text: str | None) -> dict[str, int] | None:
    """Read fund/val/setup/mom/sent from a stored score-construction line."""
    if not text:
        return None
    match = _CONSTRUCTION_LEVELS.search(text)
    if match is None:
        return None
    labels = ("fund", "val", "setup", "mom", "sent")
    return {
        _LABEL_TO_DIMENSION[label]: int(match.group(index))
        for index, label in enumerate(labels, start=1)
    }


def same_day_jump_note(
    core_score: int | None,
    deep_score: int | None,
    core_levels: Mapping[str, int] | None,
    deep_levels: Mapping[str, int] | None,
) -> str | None:
    """Describe a same-day core→deep gap larger than 15 points.

    Returns None when the gap is 15 or smaller. The caller keeps the deep score.
    """
    if core_score is None or deep_score is None:
        return None
    try:
        core = int(core_score)
        deep = int(deep_score)
    except (TypeError, ValueError):
        return None
    if abs(deep - core) <= SAME_DAY_JUMP_THRESHOLD:
        return None
    note = f"Same-day jump: core {core:+d} → deep {deep:+d}."
    moved: list[str] = []
    before = core_levels or {}
    after = deep_levels or {}
    for key, label in DIMENSION_LABELS.items():
        old = before.get(key)
        new = after.get(key)
        if old is None or new is None or int(old) == int(new):
            continue
        moved.append(f"{label} {int(old)}→{int(new)}")
    if moved:
        return note + " Marks moved: " + ", ".join(moved) + "."
    return note + " Morning component marks were not available."


def composite_score(
    decision: Any,
) -> tuple[int, str]:
    """Return clamped desk score and a short construction note."""
    levels = levels_from_decision(decision)
    action = action_from_decision(decision)
    raw = weighted_raw_score(levels)
    uncapped = clamp_score(round(raw))
    score = apply_action_cap(uncapped, action)
    rating = rating_from_score(score)
    bits = [
        f"{DIMENSION_LABELS[key]} {levels[key]}"
        for key in DIMENSION_WEIGHTS
    ]
    note = (
        "Score construction: "
        + " · ".join(bits)
        + f" · {action} → {score:+d} {rating}"
    )
    return score, note
