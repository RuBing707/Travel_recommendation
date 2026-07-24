from typing import Any

import pytest

from travel_recommender.models import EmotionState, TravelState
from travel_recommender.services import llm_responder
from travel_recommender.services.llm_client import LLMClientError


def _itinerary() -> dict[str, Any]:
    return {
        "date": "周六",
        "pace": "慢节奏",
        "notes": [],
        "items": [
            {
                "poi_id": "dl_001",
                "name": "星海公园",
                "suggested_duration_minutes": 60,
                "reason": "海边兴趣匹配；休息友好",
            }
        ],
    }


def test_generate_response_includes_emotion_and_ranked_context(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: dict[str, str] = {}

    def fake_call(system_prompt: str, user_message: str) -> str:
        captured["system_prompt"] = system_prompt
        captured["user_message"] = user_message
        return "听起来你有些累，星海公园更符合慢节奏需求。"

    monkeypatch.setattr(llm_responder, "call_llm", fake_call)
    state = TravelState(
        travel_date="周六",
        emotion=EmotionState(label="tired", inferred_needs=["少走路"]),
    )
    ranked = [
        {
            "name": "星海公园",
            "indoor_outdoor": "室外",
            "physical_demand": "中",
            "physical_demand_score": 0.6,
            "budget_level": "免费",
            "duration_minutes": 60,
            "description": "适合海滨散步。",
            "_ranking": {
                "score_total": 0.7,
                "matched_reasons": ["海边兴趣匹配"],
                "penalty_reasons": [],
            },
        }
    ]

    response = llm_responder.generate_response(state, _itinerary(), ranked)

    assert "星海公园" in response
    assert "用户当前情绪: tired" in captured["user_message"]
    assert "海边兴趣匹配" in captured["user_message"]
    assert '"indoor_outdoor": "室外"' in captured["user_message"]
    assert "missing_slots 为空时不得继续追问" in captured["system_prompt"]


def test_generate_response_falls_back_and_asks_for_date(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fail(*_args: Any, **_kwargs: Any) -> str:
        raise LLMClientError("offline")

    monkeypatch.setattr(llm_responder, "call_llm", fail)
    state = TravelState(missing_slots=["出行日期", "预算", "同行人"])

    response = llm_responder.generate_response(
        state,
        {"date": "日期待定", "items": [], "pace": "标准", "notes": []},
        [],
    )

    assert "哪天出行" in response


def test_fallback_response_uses_empathy_and_waits_for_missing_slot() -> None:
    state = TravelState(
        travel_date="周六",
        emotion=EmotionState(label="tired", inferred_needs=["少走路"]),
        missing_slots=["预算"],
    )

    response = llm_responder.build_fallback_response(state, _itinerary())

    assert "有些累" in response
    assert "预算" in response
    assert "星海公园" not in response


def test_generate_response_limits_normal_text_to_400_characters(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        llm_responder,
        "call_llm",
        lambda *_args, **_kwargs: "长" * 450,
    )

    response = llm_responder.generate_response(TravelState(), _itinerary(), [])

    assert len(response) == 400
    assert response.endswith("…")


def test_generate_response_truncates_at_complete_sentence(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        llm_responder,
        "call_llm",
        lambda *_args, **_kwargs: "这是一句完整说明。" * 60,
    )

    response = llm_responder.generate_response(TravelState(), _itinerary(), [])

    assert len(response) <= 400
    assert response.endswith("。")


def test_unverified_ticket_amount_falls_back_to_structured_content(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        llm_responder,
        "call_llm",
        lambda *_args, **_kwargs: "星海公园门票大约400元。",
    )
    state = TravelState(travel_date="周六", budget_yuan=300)

    response = llm_responder.generate_response(state, _itinerary(), [])

    assert "400元" not in response
    assert "星海公园" in response


def test_response_cannot_ask_new_question_when_slots_are_complete(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        llm_responder,
        "call_llm",
        lambda *_args, **_kwargs: "推荐星海公园。明天几点出发？",
    )
    state = TravelState(
        travel_date="周六",
        budget_yuan=300,
        companions=["朋友"],
        missing_slots=[],
    )

    response = llm_responder.generate_response(state, _itinerary(), [])

    assert "几点出发" not in response
    assert response == "推荐星海公园。"


def test_supported_coffee_context_does_not_trigger_false_fallback(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        llm_responder,
        "call_llm",
        lambda *_args, **_kwargs: "可以在民主广场咖啡街找咖啡馆休息。",
    )
    itinerary = {
        "date": "周六",
        "pace": "慢节奏",
        "notes": [],
        "items": [
            {
                "poi_id": "dl_019",
                "name": "民主广场咖啡街",
                "suggested_duration_minutes": 70,
                "reason": "休息友好",
            }
        ],
    }
    ranked = [
        {
            "name": "民主广场咖啡街",
            "crowd_level_score": 0.2,
            "_ranking": {"score_total": 0.8},
        }
    ]

    response = llm_responder.generate_response(
        TravelState(travel_date="周六"),
        itinerary,
        ranked,
    )

    assert "咖啡馆" in response


def test_absolute_or_unsupported_crowd_claims_are_removed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        llm_responder,
        "call_llm",
        lambda *_args, **_kwargs: (
            "保证星海公园人少不拥挤！"
            "星海公园正好符合你人少的期待。"
            "可以按照慢节奏游览。"
        ),
    )
    ranked = [
        {
            "name": "星海公园",
            "crowd_level_score": 0.55,
            "_ranking": {"score_total": 0.7},
        }
    ]

    response = llm_responder.generate_response(
        TravelState(travel_date="周六"),
        _itinerary(),
        ranked,
    )

    assert "保证" not in response
    assert "人少" not in response
    assert response == "可以按照慢节奏游览。"


def test_response_payload_includes_crowd_assessment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: dict[str, str] = {}

    def fake_call(_system_prompt: str, user_message: str) -> str:
        captured["user_message"] = user_message
        return "推荐星海公园。"

    monkeypatch.setattr(llm_responder, "call_llm", fake_call)
    ranked = [
        {
            "name": "星海公园",
            "crowd_level_score": 0.55,
            "_ranking": {"score_total": 0.7},
        }
    ]

    llm_responder.generate_response(
        TravelState(travel_date="周六"),
        _itinerary(),
        ranked,
    )

    assert '"crowd_assessment": "中等"' in captured["user_message"]


def test_final_response_uses_final_mode_and_larger_limit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: dict[str, str] = {}

    def fake_call(_system_prompt: str, user_message: str) -> str:
        captured["user_message"] = user_message
        return "完整行程说明。" * 50

    monkeypatch.setattr(llm_responder, "call_llm", fake_call)

    response = llm_responder.generate_response(
        TravelState(travel_date="周六"),
        _itinerary(),
        [],
        final=True,
    )

    assert '"response_mode": "final_itinerary"' in captured["user_message"]
    assert len(response) <= 600
    assert response.endswith("。")


def test_empty_itinerary_skips_llm_and_hides_zero_score_pois(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def should_not_call(*_args: Any, **_kwargs: Any) -> str:
        raise AssertionError("空行程不应调用 LLM 回复")

    monkeypatch.setattr(llm_responder, "call_llm", should_not_call)
    state = TravelState(
        travel_date="周六",
        budget_yuan=500,
        companions=["朋友"],
    )
    ranked = [{"name": "零分景点", "_ranking": {"score_total": 0.0}}]

    response = llm_responder.generate_response(
        state,
        {"date": "周六", "items": [], "pace": "标准", "notes": []},
        ranked,
    )

    assert "零分景点" not in response
    assert "没有足够合适的正分候选" in response
