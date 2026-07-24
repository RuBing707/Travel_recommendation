"""Deterministic emotion-to-need mapping shared by the recommendation pipeline."""

from __future__ import annotations

from travel_recommender.models import EmotionState, TravelState


EMOTION_NEED_WEIGHTS: dict[str, dict[str, float]] = {
    "excited": {"丰富体验": 0.8, "新鲜感": 0.8, "可多安排": 0.6},
    "energetic": {
        "可多安排": 0.9,
        "高活动量可接受": 0.8,
        "丰富体验": 0.7,
    },
    "hopeful": {"稳妥安排": 0.7, "体验质量": 0.9, "少踩坑": 0.6},
    "tired": {"少走路": 0.9, "慢节奏": 0.8, "多休息点": 0.7},
    "unwell": {"避免高强度": 1.0, "低步行": 0.9, "方便休息": 0.8},
    "anxious": {"确定性高": 1.0, "信息充分": 0.8, "低拥挤": 0.7},
    "apprehensive": {"确认风险": 0.9, "信息充分": 0.8, "规避触发点": 0.8},
    "relaxed": {"慢节奏": 0.9, "低压力": 0.8, "安静": 0.7},
    "curious": {"新鲜感": 0.9, "探索性": 0.8, "文化信息": 0.7},
    "bored": {"趣味性": 0.9, "新鲜感": 0.8, "避免平淡": 0.8},
    "disappointed": {"少踩坑": 0.9, "确定性高": 0.8, "体验质量": 0.7},
    "overwhelmed": {"少选项": 0.9, "简化决策": 0.9, "慢节奏": 0.6},
    "indecisive": {"对比差异": 0.8, "明确推荐": 0.8, "减少反复": 0.7},
    "impatient": {"快速收敛": 0.9, "替我做主": 0.8, "少追问": 0.7},
    "grateful": {"保持当前方向": 0.7, "解释充分": 0.6, "低打扰": 0.5},
    "content": {"保持当前方向": 0.8, "不折腾": 0.7, "低压力": 0.6},
    "nostalgic": {"城市记忆": 0.9, "历史文化": 0.8, "慢节奏": 0.5},
    "sentimental": {"纪念意义": 0.9, "适合拍照": 0.8, "氛围感": 0.6},
}

_SLOW_OR_REST_SIGNALS = {
    "少走路",
    "慢节奏",
    "多休息点",
    "不想走太多路",
    "不想高强度",
    "至少一个室内休息点",
}
_INCOMPATIBLE_ACTIVITY_NEEDS = {"可多安排", "高活动量可接受"}


def canonical_emotion_needs(label: str) -> list[str]:
    """Return documented needs in stable order for one emotion label."""

    return list(EMOTION_NEED_WEIGHTS.get(label.strip().lower(), {}))


def normalize_emotion_state(emotion: EmotionState) -> EmotionState:
    """Merge canonical needs with any additional needs supplied by the LLM."""

    inferred_needs = _unique_ordered(
        [*canonical_emotion_needs(emotion.label), *emotion.inferred_needs]
    )
    return emotion.model_copy(update={"inferred_needs": inferred_needs})


def apply_explicit_need_overrides(
    emotion: EmotionState,
    explicit_signals: list[str],
) -> EmotionState:
    """Suppress emotion needs contradicted by the user's explicit constraints."""

    normalized = (
        emotion
        if emotion.inferred_needs
        else emotion.model_copy(
            update={"inferred_needs": canonical_emotion_needs(emotion.label)}
        )
    )
    signals = {value.strip() for value in explicit_signals if value.strip()}
    if not signals & _SLOW_OR_REST_SIGNALS:
        return normalized
    inferred_needs = [
        need
        for need in normalized.inferred_needs
        if need not in _INCOMPATIBLE_ACTIVITY_NEEDS
    ]
    return normalized.model_copy(update={"inferred_needs": inferred_needs})


def effective_state_needs(state: TravelState) -> list[str]:
    """Return explicit needs plus needs from only the current emotion."""

    if state.emotion is None:
        return _unique_ordered(state.explicit_needs)
    emotion = apply_explicit_need_overrides(state.emotion, state.hard_constraints)
    return _unique_ordered([*state.explicit_needs, *emotion.inferred_needs])


def _unique_ordered(values: list[str]) -> list[str]:
    result: list[str] = []
    seen: set[str] = set()
    for raw_value in values:
        value = raw_value.strip()
        if value and value not in seen:
            seen.add(value)
            result.append(value)
    return result
