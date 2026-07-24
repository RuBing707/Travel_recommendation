"""DeepSeek-backed Step 2 extraction into the validated turn model."""

from __future__ import annotations

import json
import re
from typing import Any

from pydantic import ValidationError

from travel_recommender.models import (
    ItineraryAdjustment,
    PreferenceObservation,
    TravelState,
    TurnExtraction,
    UpdateOperation,
)
from travel_recommender.services.emotion_mapping import normalize_emotion_state
from travel_recommender.services.llm_client import LLMClientError, call_llm


EXTRACTION_SYSTEM_PROMPT = """你是一个旅游对话状态抽取器。你的任务不是推荐景点，也不是生成旅游攻略，而是把用户当前这一轮话语抽取成严格 JSON。

项目范围：
- 当前第一版只支持大连单城市一日游。
- 如果用户提到其他城市或多日游，不要强行改成大连或一天；应将相关字段留空，并降低 confidence。
- 你只输出 TurnExtraction JSON，不输出解释、Markdown 或多余文本。

抽取原则：
1. 只抽取用户明确表达或上下文强支持的信息。
2. 区分明确拒绝和不确定询问。
   - “我不想暴晒排队”是明确负向偏好。
   - “星海广场会不会太晒？”是不确定询问，不能当成拒绝星海广场。
3. interests/dislikes 是当前轮明确正负快捷标签。
4. preference_observations 是实体级历史观察，必须保留 target、sentiment、strength 和 source_text。
5. missing_slots 和 conflicts 不进入 TurnExtraction，它们由后续 Python Step 4 计算。
6. 情绪/决策状态标签只能使用以下集合：
   excited, energetic, hopeful, tired, unwell, anxious, apprehensive, relaxed, curious, bored, disappointed, overwhelmed, indecisive, impatient, grateful, content, nostalgic, sentimental
7. 浪漫氛围、生日/纪念日、照顾老人小孩、预算敏感、人少/独处、小众、热门跟风等表达不写入 emotion，而是写入 interests、dislikes、hard_constraints 或 preference_observations。
8. 如果不能确定情绪，emotions 输出空数组。
9. update_operation 默认使用 "add"，只有用户明确说“改成”“取消”“清空”“确认”“不要”时才使用其他操作。
10. 用户明确说“不想、不要、必须避免”时，同时保留 dislikes 和相应 preference_observations；若属于不可妥协条件，还要写入 hard_constraints。
11. 强约束尽量使用现有标准词：不想排队、不想走太多路、不想高强度、不想室外、不想室内、不想购物、怕晒、怕拥挤、预算紧张。
12. “不想一直在室外走路”至少标准化为 dislikes=["走太多路"]、hard_constraints=["不想走太多路"]，不要误写为完全拒绝所有室外地点。
13. “别安排太满、两个大景点中间要休息”标准化为 dislikes=["安排太满"]、hard_constraints 包含“慢节奏”和“多休息点”。
14. 明确拒绝具体 POI 时，为每个 POI 生成 operation="reject"、sentiment="negative"、strength>=0.8 的 observation。
15. 只有“可以、好的”等确认词而没有新数值时，不得猜测新的预算、日期或人数。
16. “我自己一个人、我一个人去、独自出行”表示 companions=["独自"]，不能继续把同行人列为缺失槽位。
17. “希望人少、不想人太多、避开人群”是偏好或约束，不是情绪；应记录“人少”“拥挤”和 hard_constraints=["怕拥挤"]。“避开旅游/网红打卡点”记录为 dislikes=["网红打卡"]。
18. 区分当前身体状态和对方案的强度反馈：“我现在很累”可以输出 tired；“这些景点玩下来会不会太累”“这个行程有些太累”描述的是方案，不表示当前已经 tired，应记录“安排太满”、慢节奏和多休息点，不要输出 tired。
19. “自然景观有点太多、景点类型太重复”表示希望行程类型多样；保留原有“自然景观”兴趣，新增 hard_constraints=["景点类型多样"] 和对“自然景观占比过高”的负向观察，不能把“自然景观”整体标为 dislike。
20. “换一个室内放松项目、想要室内可以休息的地方”至少记录 interests=["室内", "休息友好"] 和 hard_constraints=["至少一个室内休息点"]；“室内”必须是 POI 属性，不是情绪。
21. 用户在看过草案后要求“把 A 换成 B”时，输出 action="replace"、target_poi="A"、replacement_poi="B"；只说“换一个室内放松项目”时 target_poi=null、replacement_requirements=["室内", "休息友好"]。不要用全局 SET 代替局部行程调整。
22. explicit_needs 只保存用户本轮明确说出的体验条件，例如“少走路、慢节奏、多休息点、低拥挤、休息友好”；不要把仅由 emotion 映射得到的需求复制进来。

输出必须符合用户消息中给定的 JSON Schema。"""

EXTRACTION_JSON_SCHEMA: dict[str, Any] = TurnExtraction.model_json_schema()


def extract_turn_extraction(
    utterance: str,
    current_state: TravelState,
) -> TurnExtraction:
    """Use DeepSeek to turn one utterance into a validated extraction."""

    user_message = _build_user_message(utterance, current_state)
    try:
        response_data = call_llm(
            EXTRACTION_SYSTEM_PROMPT,
            user_message,
            EXTRACTION_JSON_SCHEMA,
        )
        if not isinstance(response_data, dict):
            raise TypeError("DeepSeek 抽取结果不是 JSON 对象")

        # Evidence must always preserve the exact local user input.
        validated_data = {**response_data, "utterance": utterance}
        extraction = TurnExtraction.model_validate(validated_data)
        extraction = _normalize_extracted_emotions(extraction)
        return _apply_known_utterance_rules(extraction)
    except (LLMClientError, ValidationError, TypeError, ValueError) as exc:
        print(f"Step 2 抽取失败，已降级为最小结果：{exc}")
        return TurnExtraction(utterance=utterance, confidence=0.0)


def _build_user_message(utterance: str, current_state: TravelState) -> str:
    state_json = json.dumps(
        current_state.model_dump(mode="json"),
        ensure_ascii=False,
        indent=2,
    )
    schema_json = json.dumps(EXTRACTION_JSON_SCHEMA, ensure_ascii=False, indent=2)
    return (
        "当前 TravelState 上下文（JSON）：\n"
        f"{state_json}\n\n"
        "用户当前话语：\n"
        f"{utterance}\n\n"
        "请只返回一个符合以下 JSON Schema 的 JSON 对象：\n"
        f"{schema_json}"
    )


def _apply_known_utterance_rules(extraction: TurnExtraction) -> TurnExtraction:
    """Apply narrow deterministic guards learned from the live demo case."""

    normalized = "".join(extraction.utterance.split())
    if normalized in {"可以", "好的", "好", "行", "没问题"}:
        return TurnExtraction(
            utterance=extraction.utterance,
            update_operation=UpdateOperation.CONFIRM,
            confidence=min(extraction.confidence, 0.9),
        )

    companions = list(extraction.companions)
    interests = list(extraction.interests)
    dislikes = list(extraction.dislikes)
    hard_constraints = list(extraction.hard_constraints)
    explicit_needs = list(extraction.explicit_needs)
    observations = list(extraction.preference_observations)
    emotions = list(extraction.emotions)
    adjustments = list(extraction.itinerary_adjustments)
    guarded = False

    if _expresses_solo_travel(normalized):
        companions = ["独自"]
        guarded = True

    if (
        "不想一直在室外走路" in normalized
        or "不想走太多路" in normalized
    ):
        _append_unique(dislikes, "走太多路")
        _append_unique(hard_constraints, "不想走太多路")
        _append_unique(explicit_needs, "少走路")
        _append_negative_observation(
            observations,
            target="走太多路",
            source_text=extraction.utterance,
        )
        guarded = True

    if (
        "安排太满" in normalized
        or ("中间" in normalized and "休息" in normalized)
    ):
        _append_unique(dislikes, "安排太满")
        _append_unique(hard_constraints, "慢节奏")
        _append_unique(hard_constraints, "多休息点")
        _append_unique(explicit_needs, "慢节奏")
        _append_unique(explicit_needs, "多休息点")
        _append_negative_observation(
            observations,
            target="安排太满",
            source_text=extraction.utterance,
        )
        guarded = True

    if _expresses_low_crowd_preference(normalized):
        _append_unique(interests, "人少")
        _append_unique(dislikes, "拥挤")
        _append_unique(hard_constraints, "怕拥挤")
        _append_unique(explicit_needs, "低拥挤")
        _append_positive_observation(
            observations,
            target="人少",
            source_text=extraction.utterance,
        )
        _append_negative_observation(
            observations,
            target="拥挤",
            source_text=extraction.utterance,
        )
        guarded = True

    if _avoids_tourist_hotspots(normalized):
        _append_unique(dislikes, "网红打卡")
        _append_negative_observation(
            observations,
            target="网红打卡",
            source_text=extraction.utterance,
        )
        guarded = True

    if _is_itinerary_fatigue_feedback(normalized):
        _append_unique(dislikes, "安排太满")
        _append_unique(interests, "休息友好")
        _append_unique(hard_constraints, "慢节奏")
        _append_unique(hard_constraints, "多休息点")
        _append_unique(explicit_needs, "慢节奏")
        _append_unique(explicit_needs, "多休息点")
        _append_unique(explicit_needs, "休息友好")
        _append_negative_observation(
            observations,
            target="安排太满",
            source_text=extraction.utterance,
            operation=UpdateOperation.ADD,
            strength=0.7,
        )
        emotions = [emotion for emotion in emotions if emotion.label != "tired"]
        guarded = True

    if _requests_indoor_relaxation(normalized):
        _append_unique(interests, "室内")
        _append_unique(interests, "休息友好")
        _append_unique(hard_constraints, "至少一个室内休息点")
        _append_unique(explicit_needs, "休息友好")
        _append_positive_observation(
            observations,
            target="室内",
            source_text=extraction.utterance,
        )
        _append_positive_observation(
            observations,
            target="休息友好",
            source_text=extraction.utterance,
        )
        guarded = True

    parsed_adjustments = _parse_itinerary_adjustments(
        normalized,
        source_text=extraction.utterance,
    )
    for adjustment in parsed_adjustments:
        _append_adjustment(adjustments, adjustment)
        if adjustment.target_poi is not None and adjustment.action == "remove":
            _append_unique(dislikes, adjustment.target_poi)
            _append_negative_observation(
                observations,
                target=adjustment.target_poi,
                source_text=extraction.utterance,
            )
        if adjustment.replacement_poi is not None:
            _append_unique(interests, adjustment.replacement_poi)
            _append_positive_observation(
                observations,
                target=adjustment.replacement_poi,
                source_text=extraction.utterance,
            )
        guarded = True

    if _requests_itinerary_variety(normalized):
        _append_unique(dislikes, "自然景观占比过高")
        _append_unique(hard_constraints, "景点类型多样")
        _append_negative_observation(
            observations,
            target="自然景观占比过高",
            source_text=extraction.utterance,
            operation=UpdateOperation.ADD,
            strength=0.7,
        )
        guarded = True

    if not guarded:
        return extraction

    data = extraction.model_dump(mode="python")
    data.update(
        {
            "companions": companions,
            "interests": interests,
            "dislikes": dislikes,
            "hard_constraints": hard_constraints,
            "explicit_needs": explicit_needs,
            "preference_observations": observations,
            "emotions": emotions,
            "itinerary_adjustments": adjustments,
            # Observation-level REJECT carries the negative direction. The
            # turn itself must ADD these new constraints instead of removing them.
            "update_operation": UpdateOperation.ADD,
        }
    )
    return TurnExtraction.model_validate(data)


def _normalize_extracted_emotions(extraction: TurnExtraction) -> TurnExtraction:
    emotions = [normalize_emotion_state(emotion) for emotion in extraction.emotions]
    observations = [
        observation.model_copy(
            update={"emotion": normalize_emotion_state(observation.emotion)}
        )
        if observation.emotion is not None
        else observation
        for observation in extraction.preference_observations
    ]
    data = extraction.model_dump(mode="python")
    data.update({"emotions": emotions, "preference_observations": observations})
    return TurnExtraction.model_validate(data)


def _append_unique(values: list[str], value: str) -> None:
    if value not in values:
        values.append(value)


def _append_negative_observation(
    observations: list[PreferenceObservation],
    *,
    target: str,
    source_text: str,
    operation: UpdateOperation = UpdateOperation.REJECT,
    strength: float = 0.9,
) -> None:
    if any(
        observation.target == target and observation.sentiment == "negative"
        for observation in observations
    ):
        return
    observations.append(
        PreferenceObservation(
            target=target,
            operation=operation,
            sentiment="negative",
            strength=strength,
            source_text=source_text,
        )
    )


def _append_positive_observation(
    observations: list[PreferenceObservation],
    *,
    target: str,
    source_text: str,
) -> None:
    if any(
        observation.target == target and observation.sentiment == "positive"
        for observation in observations
    ):
        return
    observations.append(
        PreferenceObservation(
            target=target,
            operation=UpdateOperation.ADD,
            sentiment="positive",
            strength=0.8,
            source_text=source_text,
        )
    )


def _expresses_solo_travel(normalized: str) -> bool:
    solo_markers = (
        "我自己一个人",
        "我一个人去",
        "我一个人玩",
        "自己一个人去",
        "独自出行",
        "独自旅行",
    )
    negated_markers = (
        "不是我自己一个人",
        "不是我一个人",
        "不能一个人",
        "不想一个人",
        "不要一个人",
    )
    return any(marker in normalized for marker in solo_markers) and not any(
        marker in normalized for marker in negated_markers
    )


def _expresses_low_crowd_preference(normalized: str) -> bool:
    markers = (
        "希望人少",
        "希望能在人少",
        "想去人少",
        "找个人少",
        "最好人少",
        "人少的地方",
        "不想人太多",
        "不想要人太多",
        "不要人太多",
        "不喜欢人多",
        "不想太拥挤",
        "不想拥挤",
        "怕拥挤",
        "避开人群",
        "避开拥挤",
    )
    return any(marker in normalized for marker in markers)


def _avoids_tourist_hotspots(normalized: str) -> bool:
    hotspot_markers = ("网红", "旅游打卡点", "热门打卡点", "热门景点")
    avoid_markers = ("不想", "不要", "不去", "不喜欢", "避开")
    return any(marker in normalized for marker in hotspot_markers) and any(
        marker in normalized for marker in avoid_markers
    )


def _is_itinerary_fatigue_feedback(normalized: str) -> bool:
    if "累" not in normalized:
        return False
    explicit_fatigue_markers = (
        "我现在很累",
        "我已经很累",
        "我很累",
        "我有点累",
        "最近很累",
        "最近有点累",
        "最近工作有点累",
        "感觉很累",
    )
    if any(marker in normalized for marker in explicit_fatigue_markers):
        return False
    is_question = "会不会" in normalized
    describes_plan = any(
        marker in normalized for marker in ("行程", "景点", "安排", "玩下来")
    )
    return is_question or describes_plan


def _requests_indoor_relaxation(normalized: str) -> bool:
    return "室内" in normalized and any(
        marker in normalized
        for marker in ("放松", "休闲", "休息", "歇", "轻松", "少累")
    )


def _requests_itinerary_variety(normalized: str) -> bool:
    natural_overload = "自然景观" in normalized and any(
        marker in normalized for marker in ("太多", "有点多", "都是")
    )
    repetition_markers = (
        "景点类型太重复",
        "景点有点重复",
        "类型太单一",
        "类型有点单一",
        "不要全是同一类",
        "不想全是同一类",
    )
    return natural_overload or any(
        marker in normalized for marker in repetition_markers
    )


def _parse_itinerary_adjustments(
    normalized: str,
    *,
    source_text: str,
) -> list[ItineraryAdjustment]:
    adjustments: list[ItineraryAdjustment] = []
    rejected_match = re.search(
        r"(?:不想去|不要去|去掉)([^，。！？?,.]+)",
        normalized,
    )
    replacement_match = re.search(
        r"(?:替换成|换成)([^，。！？?,.]+)",
        normalized,
    )

    rejected_poi = _clean_poi_phrase(
        rejected_match.group(1) if rejected_match is not None else None
    )
    replacement_poi = _clean_poi_phrase(
        replacement_match.group(1) if replacement_match is not None else None
    )
    if rejected_poi is not None:
        adjustments.append(
            ItineraryAdjustment(
                action="replace" if replacement_poi is not None else "remove",
                target_poi=rejected_poi,
                replacement_poi=replacement_poi,
                source_text=source_text,
            )
        )

    outdoor_target_match = re.search(
        r"(?:另外)?([^，。！？?,.]+?)是室外(?:的)?",
        normalized,
    )
    outdoor_target = _clean_poi_phrase(
        outdoor_target_match.group(1)
        if outdoor_target_match is not None
        else None
    )
    if outdoor_target is not None and _requests_indoor_relaxation(normalized):
        adjustments.append(
            ItineraryAdjustment(
                action="replace",
                target_poi=outdoor_target,
                replacement_requirements=["室内", "休息友好"],
                source_text=source_text,
            )
        )
    elif (
        _requests_indoor_relaxation(normalized)
        and any(marker in normalized for marker in ("更换", "替换", "换一个"))
    ):
        adjustments.append(
            ItineraryAdjustment(
                action="replace",
                replacement_requirements=["室内", "休息友好"],
                source_text=source_text,
            )
        )

    return adjustments


def _clean_poi_phrase(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = value.strip().removesuffix("吧").strip()
    if cleaned in {
        "网红打卡点",
        "旅游打卡点",
        "热门打卡点",
        "热门景点",
        "人多的地方",
        "室外项目",
        "室内项目",
    }:
        return None
    return cleaned or None


def _append_adjustment(
    adjustments: list[ItineraryAdjustment],
    adjustment: ItineraryAdjustment,
) -> None:
    signature = (
        adjustment.action,
        adjustment.target_poi,
        adjustment.replacement_poi,
        tuple(adjustment.replacement_requirements),
    )
    if any(
        (
            current.action,
            current.target_poi,
            current.replacement_poi,
            tuple(current.replacement_requirements),
        )
        == signature
        for current in adjustments
    ):
        return
    adjustments.append(adjustment)
