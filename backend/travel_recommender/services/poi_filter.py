"""Hard-constraint filtering for Dalian POI candidates."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from typing import Any

from travel_recommender.models import TravelState, UpdateOperation
from travel_recommender.services.poi_loader import ALLOWED_AVOID_WHEN
from travel_recommender.state_update import preference_score


TOKEN_ALIASES = {
    "海边": {"海景", "海滨散步"},
    "排队": {"排队风险", "不想排队"},
    "走太多路": {"高步行", "不想走太多路"},
    "高强度": {"高步行", "不想高强度"},
}

FilterRule = Callable[[TravelState, dict[str, Any]], str | None]


def filter_candidates(
    state: TravelState, pois: list[dict[str, Any]]
) -> tuple[list[dict[str, Any]], dict[str, list[str]]]:
    """Return candidates that satisfy v0.1 hard constraints and exclusion reasons."""

    candidates: list[dict[str, Any]] = []
    filtered_reasons: dict[str, list[str]] = {}

    for poi in pois:
        reasons = [
            reason
            for rule in _FILTER_RULES
            if (reason := rule(state, poi)) is not None
        ]
        if reasons:
            filtered_reasons[_poi_id(poi)] = reasons
        else:
            candidates.append(poi)

    return candidates, filtered_reasons


def _city_mismatch_reason(state: TravelState, poi: dict[str, Any]) -> str | None:
    if poi.get("city") != state.city:
        return f"城市不匹配：需要{state.city}，POI 为{poi.get('city')}"
    return None


def _strong_reject_reason(state: TravelState, poi: dict[str, Any]) -> str | None:
    for observation in state.soft_preferences:
        if observation.operation is not UpdateOperation.REJECT:
            continue
        if observation.sentiment != "negative" or observation.strength < 0.8:
            continue
        if preference_score(observation) <= -0.8 and _match_token(
            observation.target, poi
        ):
            return f"强拒绝：{observation.target}"
    return None


def _outdoor_constraint_reason(state: TravelState, poi: dict[str, Any]) -> str | None:
    if _has_constraint(state, "不想室外") and poi.get("indoor_outdoor") == "室外":
        return "硬约束：不想室外"
    return None


def _indoor_constraint_reason(state: TravelState, poi: dict[str, Any]) -> str | None:
    if _has_constraint(state, "不想室内") and poi.get("indoor_outdoor") == "室内":
        return "硬约束：不想室内"
    return None


def _shopping_constraint_reason(state: TravelState, poi: dict[str, Any]) -> str | None:
    if not _has_constraint(state, "不想购物"):
        return None

    if (
        poi.get("activity_type") == "购物逛街"
        or "购物" in poi.get("tags", [])
        or "不想购物" in poi.get("avoid_when", [])
    ):
        return "硬约束：不想购物"
    return None


def _avoid_when_constraint_reason(state: TravelState, poi: dict[str, Any]) -> str | None:
    for constraint in state.hard_constraints:
        normalized_constraint = constraint.strip()
        if (
            normalized_constraint in ALLOWED_AVOID_WHEN
            and _match_avoid_when(normalized_constraint, poi)
        ):
            return f"硬约束命中 avoid_when：{normalized_constraint}"
    return None


def _match_token(query: str, poi: dict[str, Any]) -> bool:
    """Match a query against supported POI fields using the fixed v0.1 aliases."""

    values = [
        poi.get("name"),
        poi.get("category"),
        poi.get("activity_type"),
        poi.get("indoor_outdoor"),
        *poi.get("tags", []),
        *poi.get("avoid_when", []),
    ]
    return _matches_values(query, values)


def _match_avoid_when(query: str, poi: dict[str, Any]) -> bool:
    return _matches_values(query, poi.get("avoid_when", []))


def _matches_values(query: str, values: Iterable[Any]) -> bool:
    normalized_query = query.strip()
    if not normalized_query:
        return False

    targets = TOKEN_ALIASES.get(normalized_query, {normalized_query})
    return any(
        isinstance(value, str) and value.strip() in targets for value in values
    )


def _has_constraint(state: TravelState, expected: str) -> bool:
    return any(constraint.strip() == expected for constraint in state.hard_constraints)


def _poi_id(poi: dict[str, Any]) -> str:
    return str(poi.get("id", "unknown_poi"))


_FILTER_RULES: tuple[FilterRule, ...] = (
    _city_mismatch_reason,
    _strong_reject_reason,
    _outdoor_constraint_reason,
    _indoor_constraint_reason,
    _shopping_constraint_reason,
    _avoid_when_constraint_reason,
)
