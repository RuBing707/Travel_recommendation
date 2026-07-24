"""Explainable mixed ranking for filtered Dalian POI candidates."""

from __future__ import annotations

from typing import Any

from travel_recommender.models import TravelState
from travel_recommender.services.emotion_mapping import (
    EMOTION_NEED_WEIGHTS,
    effective_state_needs,
)
from travel_recommender.services.poi_filter import TOKEN_ALIASES, _match_token
from travel_recommender.state_update import preference_score


INTEREST_WEIGHT = 0.30
PENALTY_WEIGHT = 0.30
NEED_WEIGHT = 0.30
HISTORY_WEIGHT = 0.10

_COMMON_INFORMATION_CATEGORIES = {"自然景观", "人文历史", "博物馆展馆"}
_POSITIVE_HISTORY_PREFIX = "历史正向偏好"
_NEGATIVE_HISTORY_PREFIX = "历史负向偏好"

def rank_candidates(
    state: TravelState, candidates: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """Attach factor scores and return candidates ordered by total score."""

    scored_candidates: list[tuple[float, int, dict[str, Any]]] = []
    for index, poi in enumerate(candidates):
        score_interest, interest_reasons = _score_interest(state, poi)
        score_penalty, penalty_reasons = _score_penalty(state, poi)
        score_need, need_reasons = _score_needs(state, poi)
        score_history, history_reasons = _score_history(state, poi)

        score_total = (
            INTEREST_WEIGHT * score_interest
            + PENALTY_WEIGHT * score_penalty
            + NEED_WEIGHT * score_need
            + HISTORY_WEIGHT * score_history
        )

        positive_history = [
            reason
            for reason in history_reasons
            if reason.startswith(_POSITIVE_HISTORY_PREFIX)
        ]
        negative_history = [
            reason
            for reason in history_reasons
            if reason.startswith(_NEGATIVE_HISTORY_PREFIX)
        ]

        ranked_poi = dict(poi)
        ranked_poi["_ranking"] = {
            "score_total": _rounded(score_total),
            "score_interest": _rounded(score_interest),
            "score_penalty": _rounded(score_penalty),
            "score_need": _rounded(score_need),
            "score_history": _rounded(score_history),
            "matched_reasons": [
                *interest_reasons,
                *need_reasons,
                *positive_history,
            ],
            "penalty_reasons": [*penalty_reasons, *negative_history],
        }
        scored_candidates.append((score_total, index, ranked_poi))

    scored_candidates.sort(key=lambda item: (-item[0], item[1]))
    return [item[2] for item in scored_candidates]


def _score_interest(
    state: TravelState, poi: dict[str, Any]
) -> tuple[float, list[str]]:
    if not state.interests:
        return 0.0, []

    score = 0.0
    reasons: list[str] = []
    poi_name = _poi_name(poi)
    for query in state.interests:
        field = _first_interest_match_field(query, poi)
        if field is not None:
            score += 1.0
            reasons.append(f"兴趣「{query}」匹配 {poi_name} 的{field}")
        else:
            feature_score = _preference_feature_score(query, poi)
            if feature_score is not None:
                score += feature_score
                reasons.append(
                    f"兴趣「{query}」匹配 {poi_name} 的数值属性"
                    f"（得分 {feature_score:.2f}）"
                )

        if _matches_values(query, poi.get("suitable_emotions", [])):
            score += 0.5
            reasons.append(f"兴趣「{query}」匹配 {poi_name} 的适合情绪")

    return _clamp(score / len(state.interests), 0.0, 1.0), reasons


def _score_penalty(
    state: TravelState, poi: dict[str, Any]
) -> tuple[float, list[str]]:
    if not state.dislikes:
        return 0.0, []

    score = 0.0
    reasons: list[str] = []
    poi_name = _poi_name(poi)
    for query in state.dislikes:
        if _match_token(query, poi):
            score -= 0.8
            reasons.append(f"禁忌「{query}」与 {poi_name} 冲突")

        if _matches_values(query, poi.get("avoid_when", [])):
            score -= 1.0
            reasons.append(f"禁忌「{query}」命中 {poi_name} 的回避条件")

    normalized = score / len(state.dislikes)
    return _clamp(normalized, -1.0, 0.0), reasons


def _score_needs(
    state: TravelState, poi: dict[str, Any]
) -> tuple[float, list[str]]:
    weighted_score = 0.0
    total_weight = 0.0
    reasons: list[str] = []

    for need in _effective_ranking_needs(state):
        need_score = _need_score(need, poi)
        if need_score is None:
            continue

        weight = _need_weight(state, need)
        weighted_score += need_score * weight
        total_weight += weight
        if need_score > 0:
            reasons.append(
                f"隐性需求「{need}」匹配 {_poi_name(poi)}"
                f"（得分 {need_score:.2f}，权重 {weight:.2f}）"
            )

    if total_weight == 0:
        return 0.0, []
    return _clamp(weighted_score / total_weight, 0.0, 1.0), reasons


def _score_history(
    state: TravelState, poi: dict[str, Any]
) -> tuple[float, list[str]]:
    if not state.soft_preferences:
        return 0.0, []

    score = 0.0
    reasons: list[str] = []
    for observation in state.soft_preferences:
        if not _match_token(observation.target, poi):
            continue

        contribution = (
            preference_score(observation) * observation.strength * 0.3
        )
        score += contribution
        if contribution > 0:
            reasons.append(
                f"{_POSITIVE_HISTORY_PREFIX}「{observation.target}」匹配 {_poi_name(poi)}"
            )
        elif contribution < 0:
            reasons.append(
                f"{_NEGATIVE_HISTORY_PREFIX}「{observation.target}」匹配 {_poi_name(poi)}"
            )

    return score / len(state.soft_preferences), reasons


def _need_score(need: str, poi: dict[str, Any]) -> float | None:
    normalized_need = need.strip()
    physical = _poi_score(poi, "physical_demand_score")
    crowd = _poi_score(poi, "crowd_level_score")
    budget = _poi_score(poi, "budget_score")
    time_cost = _poi_score(poi, "time_cost_score")
    rest = _poi_score(poi, "rest_score")

    if normalized_need in {
        "少走路",
        "低步行",
        "避免高强度",
        "不想高强度",
        "低强度",
        "少累",
    }:
        return 1.0 - physical
    if normalized_need in {"慢节奏", "方便休息"}:
        return rest
    if normalized_need == "多休息点":
        return min(rest * 1.2, 1.0)
    if normalized_need in {"休息友好", "放松", "放松休闲"}:
        return 0.55 * (1.0 - physical) + 0.45 * rest
    if normalized_need == "至少一个室内休息点":
        if poi.get("indoor_outdoor") != "室内":
            return 0.0
        return 0.55 * (1.0 - physical) + 0.45 * rest
    if normalized_need == "丰富体验":
        return 0.8 if _match_any(("地标", "经典"), poi) else 0.0
    if normalized_need in {"新鲜感", "探索性"}:
        return 0.7 if _match_any(("新鲜感", "探索性"), poi) else 0.3
    if normalized_need in {"确定", "稳妥", "确定性高", "稳妥安排"}:
        return 0.6 * rest + 0.4 * (1.0 - crowd)
    if normalized_need == "低拥挤":
        return 1.0 - crowd
    if normalized_need == "信息充分":
        return _information_score(poi)
    if normalized_need == "少踩坑":
        return 0.5 * rest + 0.5 * (1.0 - crowd)
    if normalized_need == "简化决策":
        return 0.0
    if normalized_need == "低压力":
        return 0.5 * rest + 0.5 * (1.0 - budget)
    if normalized_need == "安静":
        return 0.8 if _match_token("安静", poi) else (1.0 - crowd) * 0.5
    if normalized_need in {"历史文化", "文化信息"}:
        return 0.8 if poi.get("category") in {"人文历史", "博物馆展馆"} else 0.1
    if normalized_need == "城市记忆":
        return (
            0.8
            if poi.get("category") == "人文历史" or _match_token("怀旧", poi)
            else 0.2
        )
    if normalized_need == "适合拍照":
        return 0.8 if _match_token("适合拍照", poi) else 0.2
    if normalized_need == "纪念意义":
        return (
            0.8
            if poi.get("category") == "人文历史" or _match_token("纪念", poi)
            else 0.2
        )
    if normalized_need in {"保持方向", "保持当前方向"}:
        return 0.5
    if normalized_need == "确认风险":
        return 0.5 * (1.0 - crowd) + 0.5 * _information_score(poi)
    if normalized_need == "预算可控":
        return 1.0 - budget
    if normalized_need in {"可多安排", "不折腾"}:
        return 1.0 - time_cost
    if normalized_need == "高活动量可接受":
        return physical
    return None


def _need_weight(state: TravelState, need: str) -> float:
    if state.emotion is None:
        return 1.0
    emotion_weights = EMOTION_NEED_WEIGHTS.get(state.emotion.label, {})
    return emotion_weights.get(need.strip(), 1.0)


def _effective_ranking_needs(state: TravelState) -> list[str]:
    values = [*effective_state_needs(state), *state.hard_constraints]
    return list(dict.fromkeys(value.strip() for value in values if value.strip()))


def _preference_feature_score(
    query: str,
    poi: dict[str, Any],
) -> float | None:
    normalized = query.strip()
    if normalized in {"放松", "放松休闲", "休息友好", "少累", "低体力"}:
        physical = _poi_score(poi, "physical_demand_score")
        rest = _poi_score(poi, "rest_score")
        return 0.55 * (1.0 - physical) + 0.45 * rest
    if normalized in {"人少", "低拥挤"}:
        return 1.0 - _poi_score(poi, "crowd_level_score")
    return None


def _first_interest_match_field(
    query: str, poi: dict[str, Any]
) -> str | None:
    scalar_fields = (
        ("name", "名称"),
        ("category", "类别"),
        ("activity_type", "活动类型"),
        ("indoor_outdoor", "室内外属性"),
    )
    for field_name, display_name in scalar_fields:
        if _matches_values(query, [poi.get(field_name)]):
            return display_name
    if _matches_values(query, poi.get("tags", [])):
        return "标签"
    return None


def _information_score(poi: dict[str, Any]) -> float:
    return 0.7 if poi.get("category") in _COMMON_INFORMATION_CATEGORIES else 0.3


def _match_any(queries: tuple[str, ...], poi: dict[str, Any]) -> bool:
    return any(_match_token(query, poi) for query in queries)


def _matches_values(query: str, values: list[Any]) -> bool:
    normalized_query = query.strip()
    if not normalized_query:
        return False
    targets = TOKEN_ALIASES.get(normalized_query, {normalized_query})
    return any(
        isinstance(value, str) and value.strip() in targets for value in values
    )


def _poi_score(poi: dict[str, Any], field: str) -> float:
    return _clamp(float(poi[field]), 0.0, 1.0)


def _poi_name(poi: dict[str, Any]) -> str:
    return str(poi.get("name", poi.get("id", "未知 POI")))


def _clamp(value: float, minimum: float, maximum: float) -> float:
    return max(minimum, min(value, maximum))


def _rounded(value: float) -> float:
    return round(value, 6)
