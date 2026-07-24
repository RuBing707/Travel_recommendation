import json
import re
from pathlib import Path
from typing import Any


ROOT_DIR = Path(__file__).resolve().parents[1]
POI_DATA_PATH = ROOT_DIR / "data" / "pois" / "dalian_pois.json"
POI_SCHEMA_PATH = ROOT_DIR / "docs" / "design" / "poi_schema.md"
EMOTION_LABEL_PATH = ROOT_DIR / "docs" / "design" / "emotion_label_system.md"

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

SCALAR_ENUM_FIELDS = [
    "category",
    "activity_type",
    "indoor_outdoor",
    "physical_demand",
    "crowd_level",
    "budget_level",
]

SCORE_FIELDS = [
    "physical_demand_score",
    "crowd_level_score",
    "budget_score",
    "time_cost_score",
    "rest_score",
]


def load_pois() -> list[dict[str, Any]]:
    return json.loads(POI_DATA_PATH.read_text(encoding="utf-8"))


def extract_markdown_section(text: str, heading: str) -> str:
    pattern = rf"^### {re.escape(heading)}\s*$([\s\S]*?)(?=^### |\Z)"
    match = re.search(pattern, text, flags=re.MULTILINE)
    assert match is not None, f"missing section: {heading}"
    return match.group(1)


def extract_backtick_values_from_poi_schema(heading: str) -> set[str]:
    schema_text = POI_SCHEMA_PATH.read_text(encoding="utf-8")
    section = extract_markdown_section(schema_text, heading)
    return set(re.findall(r"- `([^`]+)`", section))


def extract_retained_emotion_labels() -> set[str]:
    emotion_text = EMOTION_LABEL_PATH.read_text(encoding="utf-8")
    match = re.search(
        r"^## 2\. 保留的情绪/状态标签集合\s*$([\s\S]*?)(?=^## 3\. )",
        emotion_text,
        flags=re.MULTILINE,
    )
    assert match is not None, "missing retained emotion label section"
    return set(re.findall(r"^\| `([^`]+)` \|", match.group(1), flags=re.MULTILINE))


def assert_no_empty_or_placeholder(value: Any, path: str) -> None:
    if isinstance(value, str):
        assert value.strip(), f"{path} is empty"
        assert value.strip() != "其他", f"{path} uses placeholder value"
        return

    if isinstance(value, list):
        assert value, f"{path} is an empty list"
        for index, item in enumerate(value):
            assert_no_empty_or_placeholder(item, f"{path}[{index}]")
        return

    if isinstance(value, dict):
        for key, item in value.items():
            assert_no_empty_or_placeholder(item, f"{path}.{key}")
        return

    assert value is not None, f"{path} is null"


def test_poi_file_contains_20_unique_dalian_pois() -> None:
    pois = load_pois()
    ids = [poi["id"] for poi in pois]

    assert len(pois) == 20
    assert len(ids) == len(set(ids))
    assert all(poi["city"] == "大连" for poi in pois)


def test_poi_records_match_required_schema_fields() -> None:
    for poi in load_pois():
        assert set(poi) == REQUIRED_POI_FIELDS, poi["id"]
        assert poi["duration_minutes"] > 0, poi["id"]
        assert re.fullmatch(r"dl_\d{3}", poi["id"]), poi["id"]
        assert_no_empty_or_placeholder(poi, poi["id"])


def test_poi_scalar_enums_match_poi_schema_document() -> None:
    allowed_values = {
        field: extract_backtick_values_from_poi_schema(field)
        for field in SCALAR_ENUM_FIELDS
    }

    for poi in load_pois():
        for field, allowed in allowed_values.items():
            assert poi[field] in allowed, (poi["id"], field, poi[field])


def test_poi_list_enums_match_design_documents() -> None:
    allowed_tags = extract_backtick_values_from_poi_schema("tags")
    allowed_avoid_when = extract_backtick_values_from_poi_schema("avoid_when")
    allowed_emotions = extract_retained_emotion_labels()

    for poi in load_pois():
        assert set(poi["tags"]) <= allowed_tags, (poi["id"], poi["tags"])
        assert set(poi["avoid_when"]) <= allowed_avoid_when, (
            poi["id"],
            poi["avoid_when"],
        )
        assert set(poi["suitable_emotions"]) <= allowed_emotions, (
            poi["id"],
            poi["suitable_emotions"],
        )


def test_poi_scores_are_complete_and_normalized() -> None:
    for poi in load_pois():
        for field in SCORE_FIELDS:
            value = poi[field]
            assert isinstance(value, (int, float)), (poi["id"], field, value)
            assert 0.0 <= value <= 1.0, (poi["id"], field, value)
