from copy import deepcopy

from travel_recommender.models import EmotionState, ItineraryAdjustment, TravelState
from travel_recommender.services.itinerary_builder import build_itinerary


def _ranked_poi(
    index: int,
    *,
    score: float = 0.5,
    duration: int = 90,
    reasons: list[str] | None = None,
    indoor_outdoor: str = "室外",
    physical: float = 0.5,
    rest: float = 0.5,
) -> dict:
    return {
        "id": f"dl_{index:03d}",
        "name": f"测试 POI {index}",
        "duration_minutes": duration,
        "indoor_outdoor": indoor_outdoor,
        "physical_demand_score": physical,
        "rest_score": rest,
        "crowd_level_score": 0.5,
        "_ranking": {
            "score_total": score,
            "matched_reasons": reasons
            if reasons is not None
            else [f"理由 {index}-1", f"理由 {index}-2", f"理由 {index}-3"],
        },
    }


def test_default_state_returns_three_items_with_standard_pace() -> None:
    ranked_pois = [_ranked_poi(index) for index in range(1, 5)]

    itinerary = build_itinerary(ranked_pois, TravelState())

    assert len(itinerary["items"]) == 3
    assert itinerary["pace"] == "标准"


def test_tired_needs_use_slow_pace_and_rest_note() -> None:
    state = TravelState(
        emotion=EmotionState(
            label="tired",
            inferred_needs=["少走路", "慢节奏"],
        )
    )

    itinerary = build_itinerary([_ranked_poi(1)], state)

    assert itinerary["pace"] == "慢节奏"
    assert "已根据您的状态减少步行量、增加休息点" in itinerary["notes"]


def test_excited_needs_use_compact_pace() -> None:
    state = TravelState(
        emotion=EmotionState(
            label="excited",
            inferred_needs=["丰富体验", "可多安排"],
        )
    )

    itinerary = build_itinerary([_ranked_poi(1)], state)

    assert itinerary["pace"] == "紧凑"
    assert "行程安排较满，注意保持体力" in itinerary["notes"]


def test_excited_label_without_llm_needs_still_uses_compact_pace() -> None:
    state = TravelState(
        emotion=EmotionState(label="excited", inferred_needs=[]),
    )

    itinerary = build_itinerary([_ranked_poi(1)], state)

    assert itinerary["pace"] == "紧凑"


def test_explicit_rest_constraint_uses_slow_pace_without_emotion() -> None:
    state = TravelState(
        dislikes=["安排太满"],
        hard_constraints=["多休息点"],
    )

    itinerary = build_itinerary([_ranked_poi(1)], state)

    assert itinerary["pace"] == "慢节奏"
    assert "已根据您的状态减少步行量、增加休息点" in itinerary["notes"]


def test_top_k_one_returns_one_item() -> None:
    ranked_pois = [_ranked_poi(index) for index in range(1, 4)]

    itinerary = build_itinerary(ranked_pois, TravelState(), top_k=1)

    assert len(itinerary["items"]) == 1
    assert itinerary["items"][0]["poi_id"] == "dl_001"


def test_empty_ranked_pois_returns_empty_items() -> None:
    itinerary = build_itinerary([], TravelState())

    assert itinerary["items"] == []


def test_non_positive_score_is_not_selected() -> None:
    ranked_pois = [
        _ranked_poi(1, score=0.5),
        _ranked_poi(2, score=0.0),
        _ranked_poi(3, score=-0.1),
    ]

    itinerary = build_itinerary(ranked_pois, TravelState())

    assert [item["poi_id"] for item in itinerary["items"]] == ["dl_001"]


def test_missing_travel_date_uses_pending_label() -> None:
    itinerary = build_itinerary([_ranked_poi(1)], TravelState())

    assert itinerary["date"] == "日期待定"


def test_each_item_has_complete_fields_and_two_reasons() -> None:
    itinerary = build_itinerary([_ranked_poi(1)], TravelState(travel_date="周六"))

    item = itinerary["items"][0]
    assert set(item) == {
        "poi_id",
        "name",
        "suggested_duration_minutes",
        "reason",
    }
    assert item["reason"] == "理由 1-1；理由 1-2"
    assert itinerary["date"] == "周六"


def test_total_duration_over_five_hours_adds_note() -> None:
    ranked_pois = [
        _ranked_poi(1, duration=120),
        _ranked_poi(2, duration=120),
        _ranked_poi(3, duration=120),
    ]

    itinerary = build_itinerary(ranked_pois, TravelState())

    assert "总游览时间约 6 小时，请注意节奏" in itinerary["notes"]


def test_top_k_is_capped_at_three_and_input_is_not_modified() -> None:
    ranked_pois = [_ranked_poi(index) for index in range(1, 6)]
    original = deepcopy(ranked_pois)

    itinerary = build_itinerary(ranked_pois, TravelState(), top_k=5)

    assert len(itinerary["items"]) == 3
    assert ranked_pois == original


def test_indoor_rest_constraint_replaces_high_demand_outdoor_item() -> None:
    ranked_pois = [
        _ranked_poi(1, physical=0.8, rest=0.2),
        _ranked_poi(2, physical=0.6, rest=0.4),
        _ranked_poi(3, physical=0.7, rest=0.3),
        _ranked_poi(
            4,
            score=0.3,
            indoor_outdoor="室内",
            physical=0.15,
            rest=0.7,
        ),
    ]
    state = TravelState(hard_constraints=["至少一个室内休息点"])

    itinerary = build_itinerary(ranked_pois, state)

    assert "dl_004" in [item["poi_id"] for item in itinerary["items"]]
    assert "dl_001" not in [item["poi_id"] for item in itinerary["items"]]
    assert "已保留至少一个室内休息点" in itinerary["notes"]


def test_unspecified_replace_preserves_two_items_and_adds_indoor_rest() -> None:
    ranked_pois = [
        _ranked_poi(1, physical=0.8, rest=0.2),
        _ranked_poi(2, physical=0.6, rest=0.4),
        _ranked_poi(3, physical=0.7, rest=0.3),
        _ranked_poi(
            4,
            score=0.3,
            indoor_outdoor="室内",
            physical=0.1,
            rest=0.8,
        ),
    ]
    previous = {
        "items": [
            {"poi_id": "dl_001"},
            {"poi_id": "dl_002"},
            {"poi_id": "dl_003"},
        ]
    }

    itinerary = build_itinerary(
        ranked_pois,
        TravelState(),
        previous_itinerary=previous,
        adjustments=[
            ItineraryAdjustment(
                action="replace",
                replacement_requirements=["室内", "休息友好"],
            )
        ],
    )

    ids = [item["poi_id"] for item in itinerary["items"]]
    assert ids == ["dl_004", "dl_002", "dl_003"]


def test_named_replace_keeps_other_positions_stable() -> None:
    ranked_pois = [_ranked_poi(index) for index in range(1, 5)]
    previous = {
        "items": [
            {"poi_id": "dl_001"},
            {"poi_id": "dl_002"},
            {"poi_id": "dl_003"},
        ]
    }

    itinerary = build_itinerary(
        ranked_pois,
        TravelState(),
        previous_itinerary=previous,
        adjustments=[
            ItineraryAdjustment(
                action="replace",
                target_poi="测试 POI 2",
                replacement_poi="测试 POI 4",
            )
        ],
    )

    assert [item["poi_id"] for item in itinerary["items"]] == [
        "dl_001",
        "dl_004",
        "dl_003",
    ]


def test_named_replace_keeps_position_when_target_was_filtered_out() -> None:
    ranked_pois = [
        _ranked_poi(1),
        _ranked_poi(3),
        _ranked_poi(4),
    ]
    previous = {
        "items": [
            {"poi_id": "dl_001", "name": "测试 POI 1"},
            {"poi_id": "dl_002", "name": "测试 POI 2"},
            {"poi_id": "dl_003", "name": "测试 POI 3"},
        ]
    }

    itinerary = build_itinerary(
        ranked_pois,
        TravelState(),
        previous_itinerary=previous,
        adjustments=[
            ItineraryAdjustment(
                action="replace",
                target_poi="测试 POI 2",
                replacement_poi="测试 POI 4",
            )
        ],
    )

    assert [item["poi_id"] for item in itinerary["items"]] == [
        "dl_001",
        "dl_004",
        "dl_003",
    ]
