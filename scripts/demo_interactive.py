"""Run the v0.1 pipeline as an interactive DeepSeek-backed CLI."""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
BACKEND_ROOT = PROJECT_ROOT / "backend"
sys.path.insert(0, str(BACKEND_ROOT))

from travel_recommender.models import (  # noqa: E402
    ItineraryAdjustment,
    TravelState,
    TurnExtraction,
)
from travel_recommender.services.emotion_mapping import (  # noqa: E402
    effective_state_needs,
)
from travel_recommender.services.itinerary_builder import build_itinerary  # noqa: E402
from travel_recommender.services.llm_extractor import (  # noqa: E402
    extract_turn_extraction,
)
from travel_recommender.services.llm_responder import (  # noqa: E402
    build_fallback_response,
    generate_response,
)
from travel_recommender.services.poi_filter import filter_candidates  # noqa: E402
from travel_recommender.services.poi_loader import load_pois  # noqa: E402
from travel_recommender.services.poi_ranker import rank_candidates  # noqa: E402
from travel_recommender.services.slot_checker import check_slots  # noqa: E402
from travel_recommender.state_update import update_state  # noqa: E402


_FINALIZE_KEYWORDS = (
    "生成最终行程",
    "输出最终行程",
    "生成最终章程",
    "输出最终章程",
    "生成最终安排",
    "输出最终安排",
    "确认行程",
    "确认这个方案",
    "确认当前方案",
    "就这样安排",
    "按这个安排",
    "按这个方案来",
    "可以结束了",
)


def main() -> None:
    if not os.environ.get("DEEPSEEK_API_KEY", "").strip():
        print("请设置 DEEPSEEK_API_KEY 环境变量")
        return

    try:
        pois = load_pois()
    except (FileNotFoundError, ValueError) as exc:
        print(f"POI 数据加载失败：{exc}")
        return

    print("=" * 60)
    print("  共情式旅游对话推荐系统 - DeepSeek 交互 Demo")
    print("  输入“退出”或“quit”结束对话")
    print("  输入“生成最终行程”确认当前草案并结束对话")
    print("=" * 60)

    state = TravelState()
    current_itinerary: dict[str, Any] | None = None
    while True:
        try:
            utterance = input("\n你: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\n系统: 对话已结束。")
            return

        if utterance.lower() in {"退出", "quit"}:
            print("系统: 对话已结束。")
            return
        if not utterance:
            print("系统: 你可以先告诉我准备什么时候去大连玩。")
            continue

        if _is_finalize_request(utterance):
            state = check_slots(state)
            if state.travel_date is None:
                print("系统: 请先告诉我出行日期，再生成最终行程草案。")
                continue
            if state.missing_slots:
                missing = "、".join(state.missing_slots)
                print(f"系统: 还缺少{missing}，补充后再生成最终行程草案。")
                continue
            ranked_pois, itinerary = _run_recommendation(
                state,
                pois,
                previous_itinerary=current_itinerary,
            )
            response = generate_response(
                state,
                itinerary,
                ranked_pois,
                final=True,
            )
            print(f"系统: {response}")
            _print_itinerary(itinerary, title="最终确定性行程草案")
            print("\n系统: 最终行程已生成，本次对话结束。")
            return

        extraction = extract_turn_extraction(utterance, state)
        _print_extraction_details(extraction)
        state = update_state(state, extraction)
        state = check_slots(state)
        _print_extraction_summary(extraction.confidence, state)

        if state.missing_slots:
            ranked_pois = []
            itinerary = build_itinerary([], state, top_k=3)
            response = build_fallback_response(state, itinerary)
        elif state.travel_date is not None:
            ranked_pois, itinerary = _run_recommendation(
                state,
                pois,
                previous_itinerary=(
                    current_itinerary
                    if extraction.itinerary_adjustments
                    else None
                ),
                adjustments=extraction.itinerary_adjustments,
            )
            current_itinerary = itinerary
            response = generate_response(state, itinerary, ranked_pois)
        else:
            ranked_pois = []
            itinerary = build_itinerary([], state, top_k=3)
            response = build_fallback_response(state, itinerary)
        print(f"系统: {response}")
        if state.travel_date is not None and not state.missing_slots:
            _print_itinerary(itinerary, title="当前确定性行程草案")
            print("  输入“生成最终行程”可按当前状态确认并结束对话。")


def _print_extraction_summary(confidence: float, state: TravelState) -> None:
    emotion = state.emotion.label if state.emotion is not None else "未识别"
    missing = "、".join(state.missing_slots) if state.missing_slots else "无"
    print(
        f"  [抽取置信度 {confidence:.2f} | 当前情绪 {emotion} | 缺失槽位 {missing}]"
    )
    needs = "、".join(effective_state_needs(state)) or "无"
    print(f"  [当前隐性需求 {needs}]")


def _print_extraction_details(extraction: TurnExtraction) -> None:
    interests = "、".join(extraction.interests) or "无"
    dislikes = "、".join(extraction.dislikes) or "无"
    constraints = "、".join(extraction.hard_constraints) or "无"
    explicit_needs = "、".join(extraction.explicit_needs) or "无"
    observations = "；".join(
        f"{item.target}({item.sentiment}, {item.operation.value}, {item.strength:.2f})"
        for item in extraction.preference_observations
    ) or "无"
    adjustments = "；".join(
        f"{item.action}(目标={item.target_poi or '未指定'}, "
        f"替代={item.replacement_poi or '、'.join(item.replacement_requirements) or '未指定'})"
        for item in extraction.itinerary_adjustments
    ) or "无"
    print(f"  [本轮兴趣 {interests}]")
    print(f"  [本轮禁忌 {dislikes}]")
    print(f"  [本轮硬约束 {constraints}]")
    print(f"  [本轮明确需求 {explicit_needs}]")
    print(f"  [本轮偏好观察 {observations}]")
    print(f"  [本轮行程调整 {adjustments}]")


def _run_recommendation(
    state: TravelState,
    pois: list[dict[str, Any]],
    *,
    previous_itinerary: dict[str, Any] | None = None,
    adjustments: list[ItineraryAdjustment] | None = None,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    candidates, _filtered_reasons = filter_candidates(state, pois)
    ranked_pois = rank_candidates(state, candidates)
    itinerary = build_itinerary(
        ranked_pois,
        state,
        top_k=3,
        previous_itinerary=previous_itinerary,
        adjustments=adjustments,
    )
    return ranked_pois, itinerary


def _print_itinerary(itinerary: dict[str, Any], *, title: str) -> None:
    print(f"\n【{title}】")
    print(f"  日期：{itinerary.get('date', '日期待定')}")
    print(f"  节奏：{itinerary.get('pace', '标准')}")

    items = itinerary.get("items", [])
    if not items:
        print("  当前没有足够合适的候选地点。")
    for index, item in enumerate(items, start=1):
        name = item.get("name", "未知地点")
        duration = item.get("suggested_duration_minutes", "待定")
        reason = item.get("reason") or "当前综合排序靠前"
        print(f"  {index}. {name}（建议停留 {duration} 分钟）")
        print(f"     依据：{reason}")

    notes = itinerary.get("notes", [])
    if notes:
        print(f"  备注：{'；'.join(str(note) for note in notes)}")
    print("  说明：该草案不包含交通时间、精确票价和实时开放信息。")


def _is_finalize_request(utterance: str) -> bool:
    normalized = "".join(utterance.split())
    return any(keyword in normalized for keyword in _FINALIZE_KEYWORDS)


if __name__ == "__main__":
    main()
