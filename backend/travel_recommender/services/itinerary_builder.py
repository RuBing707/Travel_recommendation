"""Build a lightweight one-day itinerary draft from ranked POIs."""

from __future__ import annotations

from typing import Any

from travel_recommender.models import ItineraryAdjustment, TravelState
from travel_recommender.services.emotion_mapping import effective_state_needs


_SLOW_PACE_NEEDS = {
    "少走路",
    "慢节奏",
    "多休息点",
    "不想走太多路",
    "走太多路",
    "不想安排太满",
    "安排太满",
    "别安排太满",
    "需要休息",
    "中间休息",
}
_COMPACT_PACE_NEEDS = {"丰富体验", "可多安排"}
_MAX_ITINERARY_ITEMS = 3


def build_itinerary(
    ranked_pois: list[dict],
    state: TravelState,
    top_k: int = 3,
    *,
    previous_itinerary: dict[str, Any] | None = None,
    adjustments: list[ItineraryAdjustment] | None = None,
) -> dict:
    """Return a simple itinerary draft without route or transport planning."""

    limit = max(0, min(top_k, _MAX_ITINERARY_ITEMS))
    eligible_pois = [
        poi
        for poi in ranked_pois
        if _score_total(poi) > 0
    ]
    if previous_itinerary is None:
        selected_pois = eligible_pois[:limit]
    else:
        selected_pois = _restore_previous_selection(
            previous_itinerary,
            eligible_pois,
            limit,
            adjustments or [],
        )

    if adjustments:
        selected_pois = _apply_adjustments(
            selected_pois,
            eligible_pois,
            adjustments,
            limit,
        )
    selected_pois = [
        poi for poi in selected_pois if not poi.get("_edit_placeholder")
    ]
    selected_pois = _ensure_required_composition(
        selected_pois,
        eligible_pois,
        state,
        limit,
    )
    selected_pois = _fill_selection(selected_pois, eligible_pois, limit)

    pace = _determine_pace(state)
    items = [_build_item(poi) for poi in selected_pois]
    notes = _build_notes(pace, items)
    if _requires_indoor_rest(state) and any(
        _is_indoor_rest_poi(poi) for poi in selected_pois
    ):
        notes.append("已保留至少一个室内休息点")

    return {
        "date": state.travel_date or "日期待定",
        "items": items,
        "pace": pace,
        "notes": notes,
    }


def _determine_pace(state: TravelState) -> str:
    pace_signals = {
        value.strip()
        for value in [
            *effective_state_needs(state),
            *state.hard_constraints,
        ]
    }
    if pace_signals & _SLOW_PACE_NEEDS:
        return "慢节奏"
    if pace_signals & _COMPACT_PACE_NEEDS:
        return "紧凑"
    return "标准"


def _build_item(poi: dict[str, Any]) -> dict[str, Any]:
    matched_reasons = poi.get("_ranking", {}).get("matched_reasons", [])
    reason = "；".join(str(value) for value in matched_reasons[:2])
    return {
        "poi_id": poi["id"],
        "name": poi["name"],
        "suggested_duration_minutes": poi["duration_minutes"],
        "reason": reason,
    }


def _restore_previous_selection(
    previous_itinerary: dict[str, Any],
    candidates: list[dict[str, Any]],
    limit: int,
    adjustments: list[ItineraryAdjustment],
) -> list[dict[str, Any]]:
    candidate_by_id = {str(poi.get("id")): poi for poi in candidates}
    targeted_names = {
        adjustment.target_poi
        for adjustment in adjustments
        if adjustment.target_poi is not None
    }
    restored: list[dict[str, Any]] = []
    for item in previous_itinerary.get("items", []):
        poi = candidate_by_id.get(str(item.get("poi_id")))
        if poi is not None:
            restored.append(poi)
        elif item.get("name") in targeted_names:
            restored.append(
                {
                    "id": item.get("poi_id"),
                    "name": item.get("name"),
                    "_edit_placeholder": True,
                }
            )
        if len(restored) >= limit:
            break
    return restored


def _apply_adjustments(
    selected: list[dict[str, Any]],
    candidates: list[dict[str, Any]],
    adjustments: list[ItineraryAdjustment],
    limit: int,
) -> list[dict[str, Any]]:
    result = list(selected)
    for adjustment in adjustments:
        for _ in range(adjustment.count):
            target_index = _target_index(result, adjustment.target_poi)
            if adjustment.action == "remove":
                if target_index is not None:
                    result.pop(target_index)
                continue

            replacement = _find_replacement(
                candidates,
                result,
                replacement_poi=adjustment.replacement_poi,
                requirements=adjustment.replacement_requirements,
            )
            if replacement is None:
                continue

            if adjustment.action == "add":
                if len(result) < limit:
                    result.append(replacement)
                continue

            if adjustment.target_poi is not None and target_index is None:
                continue
            if target_index is None:
                target_index = _replacement_index(
                    result,
                    adjustment.replacement_requirements,
                )
            if target_index is None:
                if len(result) < limit:
                    result.append(replacement)
            else:
                result[target_index] = replacement
    return _unique_pois(result)[:limit]


def _ensure_required_composition(
    selected: list[dict[str, Any]],
    candidates: list[dict[str, Any]],
    state: TravelState,
    limit: int,
) -> list[dict[str, Any]]:
    if limit <= 0 or not _requires_indoor_rest(state):
        return selected
    if any(_is_indoor_rest_poi(poi) for poi in selected):
        return selected

    replacement = _find_replacement(
        candidates,
        selected,
        replacement_poi=None,
        requirements=["室内", "休息友好"],
    )
    if replacement is None:
        return selected
    index = _replacement_index(selected, ["室内", "休息友好"])
    if index is None:
        return [replacement] if not selected else selected
    result = list(selected)
    result[index] = replacement
    return _unique_pois(result)[:limit]


def _find_replacement(
    candidates: list[dict[str, Any]],
    selected: list[dict[str, Any]],
    *,
    replacement_poi: str | None,
    requirements: list[str],
) -> dict[str, Any] | None:
    selected_ids = {str(poi.get("id")) for poi in selected}
    available = [
        poi for poi in candidates if str(poi.get("id")) not in selected_ids
    ]
    if replacement_poi is not None:
        return next(
            (poi for poi in available if poi.get("name") == replacement_poi),
            None,
        )
    return next(
        (
            poi
            for poi in available
            if all(_matches_requirement(poi, value) for value in requirements)
        ),
        None,
    )


def _matches_requirement(poi: dict[str, Any], requirement: str) -> bool:
    normalized = requirement.strip()
    if normalized == "室内":
        return poi.get("indoor_outdoor") == "室内"
    if normalized in {"休息友好", "放松", "放松休闲", "少累", "低体力"}:
        return _relax_score(poi) >= 0.6
    if normalized in {"人少", "低拥挤"}:
        return _numeric_score(poi, "crowd_level_score", 0.5) <= 0.5
    values = {
        str(poi.get("name", "")),
        str(poi.get("category", "")),
        str(poi.get("activity_type", "")),
        str(poi.get("indoor_outdoor", "")),
        *(str(value) for value in poi.get("tags", [])),
    }
    return normalized in values


def _target_index(
    selected: list[dict[str, Any]],
    target_poi: str | None,
) -> int | None:
    if target_poi is None:
        return None
    return next(
        (
            index
            for index, poi in enumerate(selected)
            if poi.get("name") == target_poi
        ),
        None,
    )


def _replacement_index(
    selected: list[dict[str, Any]],
    requirements: list[str],
) -> int | None:
    if not selected:
        return None
    wants_indoor_or_rest = any(
        value in {"室内", "休息友好", "放松", "放松休闲", "少累", "低体力"}
        for value in requirements
    )
    if wants_indoor_or_rest:
        return max(
            range(len(selected)),
            key=lambda index: (
                selected[index].get("indoor_outdoor") != "室内",
                _numeric_score(selected[index], "physical_demand_score", 0.5)
                - _numeric_score(selected[index], "rest_score", 0.5),
            ),
        )
    return len(selected) - 1


def _fill_selection(
    selected: list[dict[str, Any]],
    candidates: list[dict[str, Any]],
    limit: int,
) -> list[dict[str, Any]]:
    result = _unique_pois(selected)
    selected_ids = {str(poi.get("id")) for poi in result}
    for poi in candidates:
        poi_id = str(poi.get("id"))
        if poi_id in selected_ids:
            continue
        result.append(poi)
        selected_ids.add(poi_id)
        if len(result) >= limit:
            break
    return result[:limit]


def _unique_pois(values: list[dict[str, Any]]) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    seen: set[str] = set()
    for poi in values:
        poi_id = str(poi.get("id"))
        if poi_id in seen:
            continue
        seen.add(poi_id)
        result.append(poi)
    return result


def _requires_indoor_rest(state: TravelState) -> bool:
    return "至少一个室内休息点" in state.hard_constraints


def _is_indoor_rest_poi(poi: dict[str, Any]) -> bool:
    return poi.get("indoor_outdoor") == "室内" and _relax_score(poi) >= 0.6


def _relax_score(poi: dict[str, Any]) -> float:
    physical = _numeric_score(poi, "physical_demand_score", 0.5)
    rest = _numeric_score(poi, "rest_score", 0.5)
    return 0.55 * (1.0 - physical) + 0.45 * rest


def _numeric_score(poi: dict[str, Any], field: str, default: float) -> float:
    return max(0.0, min(float(poi.get(field, default)), 1.0))


def _build_notes(pace: str, items: list[dict[str, Any]]) -> list[str]:
    notes: list[str] = []
    if pace == "慢节奏":
        notes.append("已根据您的状态减少步行量、增加休息点")
    elif pace == "紧凑":
        notes.append("行程安排较满，注意保持体力")

    total_duration = sum(
        int(item["suggested_duration_minutes"])
        for item in items
    )
    if total_duration > 300:
        hours = total_duration / 60
        notes.append(f"总游览时间约 {hours:g} 小时，请注意节奏")
    return notes


def _score_total(poi: dict[str, Any]) -> float:
    return float(poi.get("_ranking", {}).get("score_total", 0.0))
