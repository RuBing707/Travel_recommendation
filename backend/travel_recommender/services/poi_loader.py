"""Load and validate the manually curated Dalian POI dataset."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parents[3]
POI_DATA_PATH = PROJECT_ROOT / "data" / "pois" / "dalian_pois.json"

REQUIRED_POI_FIELDS = {
    "id",
    "name",
    "city",
    "category",
    "activity_type",
    "indoor_outdoor",
    "physical_demand",
    "physical_demand_score",
    "crowd_level",
    "crowd_level_score",
    "budget_level",
    "budget_score",
    "duration_minutes",
    "time_cost_score",
    "rest_score",
    "tags",
    "suitable_emotions",
    "avoid_when",
    "description",
}

ALLOWED_SCALAR_VALUES = {
    "category": {
        "自然景观",
        "人文历史",
        "主题乐园",
        "商业街区",
        "博物馆展馆",
        "美食休闲",
    },
    "activity_type": {
        "步行观光",
        "海滨散步",
        "室内参观",
        "动物观赏",
        "游乐体验",
        "购物逛街",
        "餐饮休息",
        "文化参观",
    },
    "indoor_outdoor": {"室内", "室外", "混合"},
    "physical_demand": {"低", "中", "高"},
    "crowd_level": {"低", "中", "高"},
    "budget_level": {"免费", "低", "中", "高"},
}

ALLOWED_TAGS = {
    "地标",
    "适合拍照",
    "海景",
    "亲子",
    "安静",
    "热闹",
    "室内",
    "室外",
    "历史文化",
    "自然风光",
    "咖啡休息",
    "美食",
    "购物",
    "低步行",
    "高步行",
    "慢节奏",
    "新鲜感",
    "浪漫",
    "科普",
    "避晒",
    "雨天友好",
    "免费",
    "夜景",
    "排队风险",
}

ALLOWED_AVOID_WHEN = {
    "怕晒",
    "不想排队",
    "不想走太多路",
    "想安静",
    "怕拥挤",
    "预算紧张",
    "怕无聊",
    "不适合雨天",
    "不想室外",
    "不想室内",
    "不想购物",
    "不想高强度",
}

ALLOWED_EMOTIONS = {
    "excited",
    "energetic",
    "hopeful",
    "tired",
    "unwell",
    "anxious",
    "apprehensive",
    "relaxed",
    "curious",
    "bored",
    "disappointed",
    "overwhelmed",
    "indecisive",
    "impatient",
    "grateful",
    "content",
    "nostalgic",
    "sentimental",
}

SCORE_FIELDS = (
    "physical_demand_score",
    "crowd_level_score",
    "budget_score",
    "time_cost_score",
    "rest_score",
)


def load_pois() -> list[dict[str, Any]]:
    """Load the POI dataset after enforcing the v0.1 schema constraints."""

    try:
        raw_data = POI_DATA_PATH.read_text(encoding="utf-8")
    except FileNotFoundError as exc:
        raise FileNotFoundError(f"POI data file not found: {POI_DATA_PATH}") from exc
    except OSError as exc:
        raise ValueError(f"Unable to read POI data file: {POI_DATA_PATH}") from exc

    try:
        pois = json.loads(raw_data)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid POI JSON in {POI_DATA_PATH}: {exc.msg}") from exc

    if not isinstance(pois, list):
        raise ValueError("POI data must be a JSON list")

    for index, poi in enumerate(pois):
        _validate_poi(poi, index)

    return pois


def _validate_poi(poi: Any, index: int) -> None:
    if not isinstance(poi, dict):
        raise ValueError(f"POI at index {index} must be an object")

    poi_id = str(poi.get("id", f"index {index}"))
    for field in REQUIRED_POI_FIELDS:
        if field not in poi:
            raise ValueError(f"POI {poi_id}: missing required field '{field}'")
        if _is_empty(poi[field]):
            raise ValueError(f"POI {poi_id}: required field '{field}' is empty")

    if not isinstance(poi["id"], str) or not re.fullmatch(r"dl_\d{3}", poi["id"]):
        raise ValueError(f"POI {poi_id}: field 'id' must match dl_XXX")
    if poi["city"] != "大连":
        raise ValueError(f"POI {poi_id}: field 'city' must be '大连'")
    if not isinstance(poi["duration_minutes"], int) or isinstance(
        poi["duration_minutes"], bool
    ) or poi["duration_minutes"] <= 0:
        raise ValueError(f"POI {poi_id}: field 'duration_minutes' must be a positive integer")

    for field, allowed_values in ALLOWED_SCALAR_VALUES.items():
        if poi[field] not in allowed_values:
            raise ValueError(f"POI {poi_id}: invalid value for field '{field}': {poi[field]!r}")

    _validate_string_list(poi_id, "tags", poi["tags"], ALLOWED_TAGS)
    _validate_string_list(
        poi_id,
        "suitable_emotions",
        poi["suitable_emotions"],
        ALLOWED_EMOTIONS,
    )
    _validate_string_list(poi_id, "avoid_when", poi["avoid_when"], ALLOWED_AVOID_WHEN)

    for field in SCORE_FIELDS:
        value = poi[field]
        if not isinstance(value, (int, float)) or isinstance(value, bool):
            raise ValueError(f"POI {poi_id}: field '{field}' must be a number")
        if not 0.0 <= value <= 1.0:
            raise ValueError(f"POI {poi_id}: field '{field}' must be within [0, 1]")


def _validate_string_list(
    poi_id: str,
    field: str,
    values: Any,
    allowed_values: set[str],
) -> None:
    if not isinstance(values, list) or not values:
        raise ValueError(f"POI {poi_id}: field '{field}' must be a non-empty list")

    for value in values:
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"POI {poi_id}: field '{field}' contains an empty value")
        if value not in allowed_values:
            raise ValueError(f"POI {poi_id}: invalid value for field '{field}': {value!r}")


def _is_empty(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, str):
        return not value.strip()
    if isinstance(value, list):
        return not value
    return False
