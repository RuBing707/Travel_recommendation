from typing import Any

import pytest

from travel_recommender.models import TravelState
from travel_recommender.services import llm_extractor
from travel_recommender.services.llm_client import LLMClientError
from travel_recommender.services.slot_checker import check_slots
from travel_recommender.state_update import update_state


def test_extract_turn_extraction_validates_result_and_preserves_utterance(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: dict[str, Any] = {}

    def fake_call(
        system_prompt: str,
        user_message: str,
        response_format: dict[str, Any],
    ) -> dict[str, Any]:
        captured["system_prompt"] = system_prompt
        captured["user_message"] = user_message
        captured["response_format"] = response_format
        return {
            "utterance": "被模型改写的原话",
            "travel_date": "周六",
            "interests": ["海边"],
            "confidence": 0.9,
        }

    monkeypatch.setattr(llm_extractor, "call_llm", fake_call)

    extraction = llm_extractor.extract_turn_extraction(
        "周六想去看海",
        TravelState(companions=["朋友"]),
    )

    assert extraction.utterance == "周六想去看海"
    assert extraction.travel_date == "周六"
    assert extraction.interests == ["海边"]
    assert "朋友" in captured["user_message"]
    assert captured["response_format"] is llm_extractor.EXTRACTION_JSON_SCHEMA
    assert "不想一直在室外走路" in captured["system_prompt"]
    assert "不得猜测新的预算" in captured["system_prompt"]
    assert "我自己一个人" in captured["system_prompt"]
    assert "会不会太累" in captured["system_prompt"]
    assert "自然景观有点太多" in captured["system_prompt"]
    assert "explicit_needs" in captured["system_prompt"]


def test_extract_turn_extraction_falls_back_on_validation_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        llm_extractor,
        "call_llm",
        lambda *_args, **_kwargs: {"utterance": "原话", "city": "北京"},
    )

    extraction = llm_extractor.extract_turn_extraction("想去北京", TravelState())

    assert extraction.utterance == "想去北京"
    assert extraction.city is None
    assert extraction.confidence == 0.0


def test_extract_turn_extraction_falls_back_on_client_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fail(*_args: Any, **_kwargs: Any) -> dict[str, Any]:
        raise LLMClientError("network unavailable")

    monkeypatch.setattr(llm_extractor, "call_llm", fail)

    extraction = llm_extractor.extract_turn_extraction("你好", TravelState())

    assert extraction.utterance == "你好"
    assert extraction.confidence == 0.0
    assert extraction.interests == []


def test_extraction_schema_contains_current_18_emotion_labels() -> None:
    properties = llm_extractor.EXTRACTION_JSON_SCHEMA["properties"]
    labels = llm_extractor.EXTRACTION_JSON_SCHEMA["$defs"]["EmotionState"][
        "properties"
    ]["label"]["enum"]

    assert {"explicit_needs", "itinerary_adjustments"} <= set(properties)
    assert len(labels) == 18
    assert {"tired", "excited", "anxious", "apprehensive"} <= set(labels)


def test_live_case_constraints_are_normalized_locally(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        llm_extractor,
        "call_llm",
        lambda *_args, **_kwargs: {
            "utterance": "模型原话",
            "confidence": 1.0,
        },
    )

    extraction = llm_extractor.extract_turn_extraction(
        "不想一直在室外走路，也别安排太满，中间要休息，不想去网红打卡点",
        TravelState(),
    )

    assert extraction.dislikes == ["走太多路", "安排太满", "网红打卡"]
    assert extraction.hard_constraints == ["不想走太多路", "慢节奏", "多休息点"]
    assert extraction.explicit_needs == ["少走路", "慢节奏", "多休息点"]
    assert [item.target for item in extraction.preference_observations] == [
        "走太多路",
        "安排太满",
        "网红打卡",
    ]
    assert extraction.update_operation.value == "add"


def test_bare_confirmation_cannot_invent_new_budget(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        llm_extractor,
        "call_llm",
        lambda *_args, **_kwargs: {
            "utterance": "模型原话",
            "budget_yuan": 500,
            "interests": ["老虎滩"],
            "confidence": 1.0,
        },
    )

    extraction = llm_extractor.extract_turn_extraction(
        "可以",
        TravelState(budget_yuan=300),
    )

    assert extraction.budget_yuan is None
    assert extraction.interests == []
    assert extraction.update_operation.value == "confirm"
    assert extraction.confidence == 0.9


def test_extractor_fills_canonical_needs_for_excited_emotion(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        llm_extractor,
        "call_llm",
        lambda *_args, **_kwargs: {
            "utterance": "模型原话",
            "emotions": [
                {
                    "label": "excited",
                    "confidence": 1.0,
                    "intensity": 0.8,
                    "evidence": "心情很激动",
                    "inferred_needs": [],
                }
            ],
            "confidence": 1.0,
        },
    )

    extraction = llm_extractor.extract_turn_extraction(
        "心情很激动",
        TravelState(),
    )

    assert extraction.emotions[0].inferred_needs == [
        "丰富体验",
        "新鲜感",
        "可多安排",
    ]


def test_live_case_solo_crowd_and_hotspot_language_is_normalized(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        llm_extractor,
        "call_llm",
        lambda *_args, **_kwargs: {
            "utterance": "模型原话",
            "city": "大连",
            "travel_date": "放假第二天",
            "duration_days": 1,
            "budget_yuan": 200,
            "confidence": 1.0,
        },
    )

    extraction = llm_extractor.extract_turn_extraction(
        "我放假第二天在大连玩一天，希望人少，不想要人太多，也希望避开旅游打卡点，一天的预算我自己一个人200块。",
        TravelState(),
    )

    assert extraction.companions == ["独自"]
    assert extraction.interests == ["人少"]
    assert extraction.dislikes == ["拥挤", "网红打卡"]
    assert extraction.hard_constraints == ["怕拥挤"]
    assert extraction.explicit_needs == ["低拥挤"]
    assert [item.target for item in extraction.preference_observations] == [
        "人少",
        "拥挤",
        "网红打卡",
    ]
    state = check_slots(update_state(TravelState(), extraction))
    assert state.missing_slots == []


def test_hypothetical_fatigue_is_not_current_tired_emotion(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        llm_extractor,
        "call_llm",
        lambda *_args, **_kwargs: {
            "utterance": "模型原话",
            "interests": ["自然景观"],
            "emotions": [
                {
                    "label": "tired",
                    "confidence": 0.9,
                    "intensity": 0.6,
                    "evidence": "会不会有点太累",
                    "inferred_needs": ["少走路"],
                }
            ],
            "confidence": 0.9,
        },
    )

    extraction = llm_extractor.extract_turn_extraction(
        "自然景观有点太多了，这三个景点玩下来会不会有点太累了？",
        TravelState(),
    )

    assert extraction.emotions == []
    assert extraction.interests == ["自然景观", "休息友好"]
    assert extraction.dislikes == ["安排太满", "自然景观占比过高"]
    assert extraction.hard_constraints == [
        "慢节奏",
        "多休息点",
        "景点类型多样",
    ]
    assert extraction.explicit_needs == ["慢节奏", "多休息点", "休息友好"]
    assert [item.target for item in extraction.preference_observations] == [
        "安排太满",
        "自然景观占比过高",
    ]
    assert all(item.strength == 0.7 for item in extraction.preference_observations)


def test_explicit_current_fatigue_keeps_tired_emotion(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        llm_extractor,
        "call_llm",
        lambda *_args, **_kwargs: {
            "utterance": "模型原话",
            "emotions": [
                {
                    "label": "tired",
                    "confidence": 0.9,
                    "intensity": 0.7,
                    "evidence": "我现在很累",
                    "inferred_needs": [],
                }
            ],
            "confidence": 0.9,
        },
    )

    extraction = llm_extractor.extract_turn_extraction(
        "我现在很累，会不会走不动？",
        TravelState(),
    )

    assert [emotion.label for emotion in extraction.emotions] == ["tired"]
    assert extraction.emotions[0].inferred_needs == [
        "少走路",
        "慢节奏",
        "多休息点",
    ]


def test_crowd_question_without_preference_is_not_forced_to_constraint(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        llm_extractor,
        "call_llm",
        lambda *_args, **_kwargs: {
            "utterance": "模型原话",
            "confidence": 0.8,
        },
    )

    extraction = llm_extractor.extract_turn_extraction(
        "那里人会不会太多？",
        TravelState(),
    )

    assert extraction.interests == []
    assert extraction.dislikes == []
    assert extraction.hard_constraints == []


def test_itinerary_fatigue_and_indoor_relaxation_are_normalized(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        llm_extractor,
        "call_llm",
        lambda *_args, **_kwargs: {
            "utterance": "模型原话",
            "emotions": [
                {
                    "label": "tired",
                    "confidence": 0.8,
                    "intensity": 0.5,
                    "evidence": "行程有些太累",
                    "inferred_needs": [],
                }
            ],
            "confidence": 1.0,
        },
    )

    extraction = llm_extractor.extract_turn_extraction(
        "这个行程有些太累了，更换其中一个景点为放松休闲的室内项目。",
        TravelState(),
    )

    assert extraction.emotions == []
    assert extraction.interests == ["休息友好", "室内"]
    assert extraction.dislikes == ["安排太满"]
    assert extraction.hard_constraints == [
        "慢节奏",
        "多休息点",
        "至少一个室内休息点",
    ]
    assert extraction.explicit_needs == ["慢节奏", "多休息点", "休息友好"]
    assert {item.target for item in extraction.preference_observations} == {
        "安排太满",
        "室内",
        "休息友好",
    }
    assert len(extraction.itinerary_adjustments) == 1
    assert extraction.itinerary_adjustments[0].action == "replace"
    assert extraction.itinerary_adjustments[0].target_poi is None
    assert extraction.itinerary_adjustments[0].replacement_requirements == [
        "室内",
        "休息友好",
    ]


def test_named_itinerary_replacements_are_extracted_locally(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        llm_extractor,
        "call_llm",
        lambda *_args, **_kwargs: {
            "utterance": "模型原话",
            "confidence": 1.0,
        },
    )

    extraction = llm_extractor.extract_turn_extraction(
        "我不想去星海公园，替换成莲花山观景台吧，另外中山广场是室外的，我想要一个室内可以放松的地方",
        TravelState(),
    )

    assert [(item.action, item.target_poi, item.replacement_poi) for item in extraction.itinerary_adjustments] == [
        ("replace", "星海公园", "莲花山观景台"),
        ("replace", "中山广场", None),
    ]
    assert extraction.itinerary_adjustments[1].replacement_requirements == [
        "室内",
        "休息友好",
    ]
    assert "星海公园" not in extraction.interests
    assert "莲花山观景台" in extraction.interests
