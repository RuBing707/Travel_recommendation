import pytest
from pydantic import ValidationError

from travel_recommender.models import (
    EmotionState,
    ItineraryAdjustment,
    PreferenceObservation,
    TravelState,
    TurnExtraction,
    UpdateOperation,
)


def test_travel_state_defaults_to_dalian_one_day_trip() -> None:
    state = TravelState()

    assert state.city == "大连"
    assert state.duration_days == 1
    assert state.turn_count == 0


def test_travel_state_rejects_unsupported_city() -> None:
    with pytest.raises(ValidationError):
        TravelState(city="北京")


def test_turn_extraction_rejects_multi_day_duration() -> None:
    with pytest.raises(ValidationError):
        TurnExtraction(utterance="想在大连玩两天", city="大连", duration_days=2)


def test_emotion_state_validates_scores_and_normalizes_label() -> None:
    emotion = EmotionState(
        label=" Tired ",
        confidence=0.8,
        intensity=0.7,
        inferred_needs=["少走路", " 少走路 ", "慢节奏"],
    )

    assert emotion.label == "tired"
    assert emotion.inferred_needs == ["少走路", "慢节奏"]
    assert EmotionState(label=" Apprehensive ").label == "apprehensive"
    assert EmotionState(label="indecisive").label == "indecisive"
    assert EmotionState(label="unwell").label == "unwell"

    with pytest.raises(ValidationError):
        EmotionState(label="tired", confidence=1.2)

    with pytest.raises(ValidationError):
        EmotionState(label="furious")

    with pytest.raises(ValidationError):
        EmotionState(label="concerned")

    with pytest.raises(ValidationError):
        EmotionState(label="independent")

    with pytest.raises(ValidationError):
        EmotionState(label="romantic")


def test_preference_observation_keeps_entity_level_feedback() -> None:
    observation = PreferenceObservation(
        target=" 星海广场 ",
        operation=UpdateOperation.REJECT,
        sentiment="negative",
        strength=0.9,
        source_text="星海广场会不会太晒",
    )

    assert observation.target == "星海广场"
    assert observation.operation is UpdateOperation.REJECT
    assert observation.sentiment == "negative"


def test_turn_extraction_normalizes_lists_and_forbids_unknown_fields() -> None:
    extraction = TurnExtraction(
        utterance="想在大连轻松逛逛，别太累",
        city="大连",
        companions=["朋友", " 朋友 ", ""],
        interests=["海边", " 海边 ", "咖啡"],
        dislikes=["排队", " "],
        explicit_needs=["慢节奏", " 慢节奏 ", ""],
        confidence=0.85,
    )

    assert extraction.companions == ["朋友"]
    assert extraction.interests == ["海边", "咖啡"]
    assert extraction.dislikes == ["排队"]
    assert extraction.explicit_needs == ["慢节奏"]

    with pytest.raises(ValidationError):
        TurnExtraction(utterance="你好", unknown_field=True)


def test_travel_state_lifts_emotion_inferred_needs() -> None:
    state = TravelState(
        emotion=EmotionState(label="tired", inferred_needs=["少走路", "慢节奏"]),
        explicit_needs=["低拥挤"],
    )

    assert state.explicit_needs == ["低拥挤"]
    assert state.emotion_inferred_needs == ["少走路", "慢节奏"]
    assert state.implicit_needs == ["低拥挤", "少走路", "慢节奏"]


def test_legacy_implicit_needs_are_split_from_current_emotion() -> None:
    state = TravelState(
        emotion=EmotionState(label="tired", inferred_needs=["少走路", "慢节奏"]),
        implicit_needs=["慢节奏", "低拥挤", "少走路"],
    )

    assert state.explicit_needs == ["低拥挤"]
    assert state.emotion_inferred_needs == ["少走路", "慢节奏"]
    assert state.implicit_needs == ["低拥挤", "少走路", "慢节奏"]


def test_itinerary_adjustment_normalizes_replacement_requirements() -> None:
    adjustment = ItineraryAdjustment(
        action="replace",
        target_poi=" 中山广场 ",
        replacement_requirements=["室内", " 室内 ", "休息友好"],
    )

    assert adjustment.target_poi == "中山广场"
    assert adjustment.replacement_requirements == ["室内", "休息友好"]


def test_turn_extraction_accepts_itinerary_adjustments() -> None:
    extraction = TurnExtraction(
        utterance="把中山广场换成室内休息项目",
        itinerary_adjustments=[
            ItineraryAdjustment(
                action="replace",
                target_poi="中山广场",
                replacement_requirements=["室内", "休息友好"],
            )
        ],
    )

    assert extraction.itinerary_adjustments[0].action == "replace"
