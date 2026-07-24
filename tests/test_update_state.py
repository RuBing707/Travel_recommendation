import pytest
from pydantic import ValidationError

from travel_recommender.models import (
    EmotionState,
    PreferenceObservation,
    TravelState,
    TurnExtraction,
    UpdateOperation,
)
from travel_recommender.state_update import preference_score, update_state


def test_unmentioned_fields_are_preserved() -> None:
    state = TravelState(travel_date="周六", budget_yuan=500, companions=["朋友"])

    updated = update_state(state, TurnExtraction(utterance="还有别的吗？"))

    assert updated.travel_date == "周六"
    assert updated.budget_yuan == 500
    assert updated.companions == ["朋友"]


def test_date_budget_and_emotion_are_overwritten_by_new_values() -> None:
    state = TravelState(
        travel_date="周六",
        budget_yuan=500,
        emotion=EmotionState(label="tired"),
    )
    extraction = TurnExtraction(
        utterance="改成周日，预算800，现在挺兴奋",
        travel_date="周日",
        budget_yuan=800,
        emotions=[EmotionState(label="excited", inferred_needs=["高活力"])],
    )

    updated = update_state(state, extraction)

    assert updated.travel_date == "周日"
    assert updated.budget_yuan == 800
    assert updated.emotion is not None
    assert updated.emotion.label == "excited"
    assert "高活力" in updated.implicit_needs


def test_emotion_change_replaces_only_emotion_inferred_needs() -> None:
    state = TravelState(
        emotion=EmotionState(
            label="excited",
            inferred_needs=["丰富体验", "新鲜感", "可多安排"],
        ),
        explicit_needs=["低拥挤"],
    )
    extraction = TurnExtraction(
        utterance="这个行程让我觉得累，想慢一点",
        emotions=[
            EmotionState(
                label="tired",
                inferred_needs=["少走路", "慢节奏", "多休息点"],
            )
        ],
    )

    updated = update_state(state, extraction)

    assert updated.explicit_needs == ["低拥挤"]
    assert updated.emotion_inferred_needs == ["少走路", "慢节奏", "多休息点"]
    assert updated.implicit_needs == ["低拥挤", "少走路", "慢节奏", "多休息点"]
    assert "丰富体验" not in updated.implicit_needs
    assert "可多安排" not in updated.implicit_needs


def test_unmentioned_emotion_keeps_current_emotion_needs() -> None:
    state = TravelState(
        emotion=EmotionState(label="tired", inferred_needs=["少走路"]),
        explicit_needs=["低拥挤"],
    )

    updated = update_state(state, TurnExtraction(utterance="还想看看海"))

    assert updated.emotion is not None
    assert updated.emotion.label == "tired"
    assert updated.implicit_needs == ["低拥挤", "少走路"]


def test_explicit_slow_constraint_overrides_conflicting_emotion_need() -> None:
    state = TravelState(
        emotion=EmotionState(
            label="excited",
            inferred_needs=["丰富体验", "新鲜感", "可多安排"],
        ),
        explicit_needs=["低拥挤"],
    )
    extraction = TurnExtraction(
        utterance="这个行程太累了，别安排太满",
        hard_constraints=["慢节奏", "多休息点"],
        explicit_needs=["慢节奏", "多休息点"],
    )

    updated = update_state(state, extraction)

    assert updated.emotion is not None
    assert updated.emotion.label == "excited"
    assert updated.emotion_inferred_needs == ["丰富体验", "新鲜感"]
    assert updated.implicit_needs == [
        "低拥挤",
        "慢节奏",
        "多休息点",
        "丰富体验",
        "新鲜感",
    ]


def test_list_fields_merge_deduplicate_and_preserve_order() -> None:
    state = TravelState(
        companions=["朋友"],
        interests=["海边"],
        dislikes=["排队"],
        hard_constraints=["预算500以内"],
        explicit_needs=["慢节奏"],
    )
    extraction = TurnExtraction(
        utterance="朋友还想喝咖啡，也别太晒",
        companions=["朋友", "同学"],
        interests=["海边", "咖啡"],
        dislikes=["排队", "太晒"],
        hard_constraints=["预算500以内", "一日游"],
    )

    updated = update_state(state, extraction)

    assert updated.companions == ["朋友", "同学"]
    assert updated.interests == ["海边", "咖啡"]
    assert updated.dislikes == ["排队", "太晒"]
    assert updated.hard_constraints == ["预算500以内", "一日游"]


def test_soft_preferences_append_history() -> None:
    old_observation = PreferenceObservation(target="海边", sentiment="positive")
    new_observation = PreferenceObservation(target="咖啡馆", sentiment="positive")
    state = TravelState(soft_preferences=[old_observation])

    updated = update_state(
        state,
        TurnExtraction(
            utterance="也想找咖啡馆",
            preference_observations=[new_observation],
        ),
    )

    assert updated.soft_preferences == [old_observation, new_observation]


def test_positive_observation_adds_interest() -> None:
    updated = update_state(
        TravelState(),
        TurnExtraction(
            utterance="想看海",
            preference_observations=[
                PreferenceObservation(target="海边", sentiment="positive", strength=0.8)
            ],
        ),
    )

    assert "海边" in updated.interests
    assert "海边" not in updated.dislikes


def test_negative_observation_adds_dislike() -> None:
    updated = update_state(
        TravelState(),
        TurnExtraction(
            utterance="不想排队",
            preference_observations=[
                PreferenceObservation(target="排队", sentiment="negative", strength=0.8)
            ],
        ),
    )

    assert "排队" in updated.dislikes
    assert "排队" not in updated.interests


def test_latest_positive_observation_removes_target_from_dislikes() -> None:
    state = TravelState(dislikes=["海边"])

    updated = update_state(
        state,
        TurnExtraction(
            utterance="其实海边也可以",
            preference_observations=[
                PreferenceObservation(target="海边", sentiment="positive", strength=0.7)
            ],
        ),
    )

    assert "海边" in updated.interests
    assert "海边" not in updated.dislikes


def test_latest_negative_observation_removes_target_from_interests() -> None:
    state = TravelState(interests=["排队"])

    updated = update_state(
        state,
        TurnExtraction(
            utterance="还是不想排队",
            preference_observations=[
                PreferenceObservation(target="排队", sentiment="negative", strength=0.7)
            ],
        ),
    )

    assert "排队" in updated.dislikes
    assert "排队" not in updated.interests


@pytest.mark.parametrize("sentiment", ["neutral", "unknown"])
def test_neutral_or_unknown_observation_does_not_change_shortcuts(
    sentiment: str,
) -> None:
    state = TravelState(interests=["海边"], dislikes=["排队"])

    updated = update_state(
        state,
        TurnExtraction(
            utterance="先看看",
            preference_observations=[
                PreferenceObservation(target="星海广场", sentiment=sentiment, strength=0.0)
            ],
        ),
    )

    assert updated.interests == ["海边"]
    assert updated.dislikes == ["排队"]


def test_xinghai_square_concern_unknown_does_not_add_dislike() -> None:
    updated = update_state(
        TravelState(),
        TurnExtraction(
            utterance="星海广场会不会太晒？",
            preference_observations=[
                PreferenceObservation(
                    target="星海广场",
                    sentiment="unknown",
                    strength=0.0,
                    source_text="星海广场会不会太晒？",
                )
            ],
        ),
    )

    assert "星海广场" not in updated.dislikes
    assert "星海广场" not in updated.interests
    assert updated.soft_preferences[0].target == "星海广场"


def test_turn_count_increments() -> None:
    updated = update_state(TravelState(turn_count=4), TurnExtraction(utterance="继续"))

    assert updated.turn_count == 5


def test_remove_and_clear_work_with_supported_fields() -> None:
    state = TravelState(
        travel_date="周六",
        companions=["朋友", "同学"],
        interests=["海边"],
        dislikes=["排队"],
        hard_constraints=["预算500以内"],
        soft_preferences=[PreferenceObservation(target="海边", sentiment="positive")],
    )

    removed = update_state(
        state,
        TurnExtraction(
            utterance="不和同学去了，也不考虑海边了",
            companions=["同学"],
            preference_observations=[PreferenceObservation(target="海边")],
            update_operation=UpdateOperation.REMOVE,
        ),
    )
    cleared = update_state(
        removed,
        TurnExtraction(utterance="清空这轮", update_operation=UpdateOperation.CLEAR),
    )

    assert removed.companions == ["朋友"]
    assert removed.interests == []
    assert removed.soft_preferences == []
    assert cleared.travel_date is None
    assert cleared.companions == []
    assert cleared.hard_constraints == []
    assert cleared.explicit_needs == []
    assert cleared.implicit_needs == []


def test_invalid_city_or_duration_still_fails_validation() -> None:
    with pytest.raises(ValidationError):
        TurnExtraction(utterance="去北京", city="北京")

    with pytest.raises(ValidationError):
        TurnExtraction(utterance="玩两天", city="大连", duration_days=2)


def test_preference_score_rules() -> None:
    assert preference_score(PreferenceObservation(target="海边", sentiment="positive", strength=0.6)) == 0.6
    assert preference_score(PreferenceObservation(target="排队", sentiment="negative", strength=0.6)) == -0.6
    assert preference_score(PreferenceObservation(target="普通", sentiment="neutral", strength=0.6)) == 0.0
    assert preference_score(PreferenceObservation(target="未知", sentiment="unknown", strength=0.6)) == 0.0
