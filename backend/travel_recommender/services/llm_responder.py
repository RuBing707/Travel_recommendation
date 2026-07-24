"""DeepSeek-backed Step 8 empathetic response generation."""

from __future__ import annotations

import json
import re
from typing import Any

from travel_recommender.models import TravelState
from travel_recommender.services.llm_client import LLMClientError, call_llm


RESPONSE_SYSTEM_PROMPT = """你是一个共情式旅游推荐助手。你的任务是根据系统给出的推荐结果，生成面向用户的中文回复。

要求：
1. 回复语气要体现对用户当前情绪的共情。如果用户疲惫，先安抚再推荐。如果用户兴奋，语气也跟着轻快。
2. 只解释 itinerary.items 中的地点和系统提供的理由，不得自行增加、替换或重新排序 POI。
3. 只能追问 missing_slots 中明确列出的字段；missing_slots 为空时不得继续追问。
4. 如果有冲突，礼貌说明并优先请求澄清。
5. 只能使用输入 JSON 中明确提供的事实。不得根据常识补充票价、门票、设施、观光车、休息座椅、咖啡馆、开放时间、交通、天气或表演信息。
6. 不得把“室外、高体力”等属性改写成“室内、轻松、少走路”。
7. conversation 模式控制在 400 个中文字符以内；final_itinerary 模式控制在 600 个中文字符以内。
8. final_itinerary 模式必须概括 itinerary 中的日期、节奏、地点顺序、建议时长和备注，不得追问新信息。
9. 输出纯文本，结构清晰但不生硬。
10. 拥挤程度只能依据 crowd_assessment：较低可以写“相对更符合人少偏好”，中等或较高不得写“人少、不拥挤”。
11. 不得使用“保证、绝对、肯定、一定不会”等词承诺人少、不拥挤或不排队；实际客流可能变化。
"""

_DEFAULT_MAX_RESPONSE_CHARS = 400
_FINAL_MAX_RESPONSE_CHARS = 600
_UNVERIFIED_FACT_TERMS = (
    "门票",
    "票价",
    "观光车",
    "长椅",
    "咖啡馆",
    "开放时间",
    "营业时间",
    "交通",
    "天气",
    "晴天",
    "下雨",
    "阳光正",
)
_YUAN_AMOUNT_PATTERN = re.compile(r"(\d+)\s*元")

_EMPATHY_PREFIXES = {
    "tired": "听起来你最近有些累，我会优先照顾体力和休息需求。",
    "unwell": "听起来你身体有些不舒服，我会把轻松和方便休息放在前面。",
    "anxious": "能理解你希望行程更稳妥，我会优先选择压力较小的安排。",
    "apprehensive": "你的这些具体顾虑很重要，我会避免把不确定风险轻描淡写。",
    "excited": "听得出来你很期待这次出行，我会优先保留更有体验感的选择。",
    "relaxed": "既然你想放松一些，我会把节奏和舒适度放在前面。",
}


def generate_response(
    state: TravelState,
    itinerary: dict[str, Any],
    ranked_pois: list[dict[str, Any]],
    *,
    final: bool = False,
) -> str:
    """Generate a bounded Chinese reply, falling back to a local template."""

    if state.travel_date is not None and not itinerary.get("items"):
        return build_fallback_response(state, itinerary, final=final)

    user_message = _build_user_message(state, itinerary, ranked_pois, final=final)
    try:
        response_text = call_llm(RESPONSE_SYSTEM_PROMPT, user_message)
        if not isinstance(response_text, str) or not response_text.strip():
            raise TypeError("DeepSeek 回复不是有效文本")
        response_text = response_text.strip()
        response_text = _sanitize_response(
            response_text,
            state,
            ranked_pois,
        )
        if not response_text:
            raise ValueError("回复清理后没有可用内容")
        _ensure_supported_response(response_text, state, itinerary, ranked_pois)
        maximum = (
            _FINAL_MAX_RESPONSE_CHARS
            if final
            else _DEFAULT_MAX_RESPONSE_CHARS
        )
        return _limit_length(response_text, maximum=maximum)
    except (LLMClientError, TypeError, ValueError) as exc:
        print(f"Step 8 回复生成失败，已降级为模板：{exc}")
        return build_fallback_response(state, itinerary, final=final)


def build_fallback_response(
    state: TravelState,
    itinerary: dict[str, Any],
    *,
    final: bool = False,
) -> str:
    """Build a deterministic response without inventing external facts."""

    parts: list[str] = []
    if state.emotion is not None:
        parts.append(
            _EMPATHY_PREFIXES.get(
                state.emotion.label,
                "我会结合你现在的状态调整推荐和行程节奏。",
            )
        )

    if state.conflicts:
        parts.append(f"不过需要先确认：{'；'.join(state.conflicts)}。")
        return _limit_length("".join(parts))

    if state.travel_date is None:
        parts.append("请先告诉我准备哪天出行，我再继续为你筛选大连的一日游安排。")
        return _limit_length("".join(parts))

    optional_missing = [
        slot for slot in state.missing_slots if slot != "出行日期"
    ]
    if optional_missing:
        parts.append(f"还需要补充{'、'.join(optional_missing)}，我再开始筛选行程。")
        return _limit_length("".join(parts))

    items = itinerary.get("items", [])
    if items:
        names = "、".join(str(item.get("name", "")) for item in items if item.get("name"))
        pace = str(itinerary.get("pace", "标准"))
        lead = "最终行程草案为" if final else "可以先考虑"
        parts.append(f"{lead}{names}，整体按{pace}安排。")
        first_reason = str(items[0].get("reason", "")).strip()
        if first_reason:
            parts.append(f"主要依据是：{first_reason}。")
    else:
        parts.append("当前没有足够合适的正分候选，可以再补充一些兴趣或限制。")

    maximum = _FINAL_MAX_RESPONSE_CHARS if final else _DEFAULT_MAX_RESPONSE_CHARS
    return _limit_length("".join(parts), maximum=maximum)


def _build_user_message(
    state: TravelState,
    itinerary: dict[str, Any],
    ranked_pois: list[dict[str, Any]],
    *,
    final: bool,
) -> str:
    emotion_line = (
        f"用户当前情绪: {state.emotion.label}\n"
        if state.emotion is not None
        else "用户当前情绪: 未识别\n"
    )
    source_pois = ranked_pois[:5] if itinerary.get("items") else []
    top_pois = [
        {
            "name": poi.get("name"),
            "category": poi.get("category"),
            "activity_type": poi.get("activity_type"),
            "indoor_outdoor": poi.get("indoor_outdoor"),
            "physical_demand": poi.get("physical_demand"),
            "physical_demand_score": poi.get("physical_demand_score"),
            "crowd_level": poi.get("crowd_level"),
            "crowd_level_score": poi.get("crowd_level_score"),
            "crowd_assessment": _crowd_assessment(poi.get("crowd_level_score")),
            "budget_level": poi.get("budget_level"),
            "budget_score": poi.get("budget_score"),
            "duration_minutes": poi.get("duration_minutes"),
            "rest_score": poi.get("rest_score"),
            "tags": poi.get("tags", []),
            "description": poi.get("description"),
            "score_total": poi.get("_ranking", {}).get("score_total"),
            "matched_reasons": poi.get("_ranking", {}).get("matched_reasons", []),
            "penalty_reasons": poi.get("_ranking", {}).get("penalty_reasons", []),
        }
        for poi in source_pois
    ]
    payload = {
        "response_mode": "final_itinerary" if final else "conversation",
        "state": state.model_dump(mode="json"),
        "ranked_pois": top_pois,
        "itinerary": itinerary,
        "missing_slots": state.missing_slots,
        "conflicts": state.conflicts,
    }
    return emotion_line + json.dumps(payload, ensure_ascii=False, indent=2)


def _ensure_supported_response(
    text: str,
    state: TravelState,
    itinerary: dict[str, Any],
    ranked_pois: list[dict[str, Any]],
) -> None:
    """Reject obvious facts that are absent from the structured inputs."""

    if not state.missing_slots and ("？" in text or "?" in text):
        raise ValueError("槽位已齐全时回复不得继续追问")

    supported_facts = json.dumps(
        {
            "state": state.model_dump(mode="json"),
            "itinerary": itinerary,
            "ranked_pois": ranked_pois[:5],
        },
        ensure_ascii=False,
    )
    for term in _UNVERIFIED_FACT_TERMS:
        if term in text and not _is_supported_term(term, supported_facts):
            raise ValueError(f"回复包含数据未提供的事实：{term}")

    allowed_yuan_amounts = (
        {str(state.budget_yuan)} if state.budget_yuan is not None else set()
    )
    for amount in _YUAN_AMOUNT_PATTERN.findall(text):
        if amount not in allowed_yuan_amounts:
            raise ValueError(f"回复包含数据未提供的金额：{amount}元")


def _sanitize_response(
    text: str,
    state: TravelState,
    ranked_pois: list[dict[str, Any]],
) -> str:
    segments = re.split(r"(?<=[。！？?])|\n", text)
    kept: list[str] = []
    poi_crowd_scores = {
        str(poi.get("name")): float(poi.get("crowd_level_score", 0.5))
        for poi in ranked_pois[:5]
        if poi.get("name")
    }
    for segment in segments:
        stripped = segment.strip()
        if not stripped:
            continue
        if not state.missing_slots and ("？" in stripped or "?" in stripped):
            continue
        if _contains_absolute_crowd_claim(stripped):
            continue
        if _contains_unsupported_low_crowd_claim(stripped, poi_crowd_scores):
            continue
        kept.append(stripped)
    return "\n".join(kept).strip()


def _contains_absolute_crowd_claim(text: str) -> bool:
    absolute_markers = ("保证", "绝对", "肯定", "一定不会", "绝不会")
    crowd_markers = ("人少", "不拥挤", "没人", "不排队", "人挤人")
    return any(marker in text for marker in absolute_markers) and any(
        marker in text for marker in crowd_markers
    )


def _contains_unsupported_low_crowd_claim(
    text: str,
    poi_crowd_scores: dict[str, float],
) -> bool:
    low_crowd_markers = ("人少", "不拥挤", "避开人群", "很清静")
    if not any(marker in text for marker in low_crowd_markers):
        return False
    return any(
        poi_name in text and score > 0.35
        for poi_name, score in poi_crowd_scores.items()
    )


def _crowd_assessment(value: Any) -> str:
    try:
        score = float(value)
    except (TypeError, ValueError):
        return "未知"
    if score <= 0.35:
        return "较低"
    if score <= 0.65:
        return "中等"
    return "较高"


def _is_supported_term(term: str, supported_facts: str) -> bool:
    aliases = {
        "咖啡馆": ("咖啡馆", "咖啡街", "咖啡"),
    }
    return any(
        candidate in supported_facts
        for candidate in aliases.get(term, (term,))
    )


def _limit_length(text: str, maximum: int = _DEFAULT_MAX_RESPONSE_CHARS) -> str:
    if len(text) <= maximum:
        return text

    candidate = text[:maximum].rstrip()
    sentence_end = max(
        candidate.rfind("。"),
        candidate.rfind("！"),
        candidate.rfind("？"),
        candidate.rfind("\n"),
    )
    if sentence_end >= int(maximum * 0.6):
        return candidate[: sentence_end + 1].rstrip()
    return text[: maximum - 1].rstrip() + "…"
