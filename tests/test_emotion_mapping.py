from travel_recommender.models import EmotionState, TravelState
from travel_recommender.services.emotion_mapping import (
    EMOTION_NEED_WEIGHTS,
    apply_explicit_need_overrides,
    canonical_emotion_needs,
    effective_state_needs,
    normalize_emotion_state,
)


def test_mapping_covers_all_18_supported_emotions() -> None:
    assert len(EMOTION_NEED_WEIGHTS) == 18
    assert all(len(needs) == 3 for needs in EMOTION_NEED_WEIGHTS.values())


def test_excited_uses_documented_canonical_needs() -> None:
    assert canonical_emotion_needs("excited") == [
        "丰富体验",
        "新鲜感",
        "可多安排",
    ]


def test_normalize_emotion_merges_canonical_and_model_needs() -> None:
    emotion = EmotionState(label="excited", inferred_needs=["拍照留念", "新鲜感"])

    normalized = normalize_emotion_state(emotion)

    assert normalized.inferred_needs == [
        "丰富体验",
        "新鲜感",
        "可多安排",
        "拍照留念",
    ]


def test_effective_state_needs_repairs_legacy_empty_emotion_needs() -> None:
    state = TravelState(emotion=EmotionState(label="excited", inferred_needs=[]))

    assert effective_state_needs(state) == ["丰富体验", "新鲜感", "可多安排"]


def test_slow_constraint_suppresses_incompatible_activity_need() -> None:
    emotion = EmotionState(label="excited", inferred_needs=[])

    resolved = apply_explicit_need_overrides(emotion, ["慢节奏", "多休息点"])

    assert resolved.label == "excited"
    assert resolved.inferred_needs == ["丰富体验", "新鲜感"]
