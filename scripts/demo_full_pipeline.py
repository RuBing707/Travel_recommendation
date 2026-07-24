"""Run the complete v0.1 pipeline with manual extraction and template output."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
BACKEND_ROOT = PROJECT_ROOT / "backend"
sys.path.insert(0, str(BACKEND_ROOT))

from travel_recommender.models import (  # noqa: E402
    EmotionState,
    PreferenceObservation,
    TravelState,
    TurnExtraction,
)
from travel_recommender.services.itinerary_builder import build_itinerary  # noqa: E402
from travel_recommender.services.poi_filter import filter_candidates  # noqa: E402
from travel_recommender.services.poi_loader import load_pois  # noqa: E402
from travel_recommender.services.poi_ranker import rank_candidates  # noqa: E402
from travel_recommender.services.slot_checker import check_slots  # noqa: E402
from travel_recommender.state_update import update_state  # noqa: E402


SEPARATOR = "=" * 60


def main() -> None:
    print(SEPARATOR)
    print("  共情式旅游对话推荐系统 - 全流程 Demo")
    print(SEPARATOR)
    print("说明：Step 2 使用手工 TurnExtraction，Step 8 使用确定性模板。")
    print("本脚本不调用任何 LLM API。\n")

    pois = load_pois()
    print(f"【初始化】已加载并校验 {len(pois)} 个大连 POI。")

    state = TravelState()
    turns = _build_demo_turns()
    for index, extraction in enumerate(turns, start=1):
        print(f"\n【第 {index} 轮】用户：{extraction.utterance}")
        print("  Step 2：使用手工构造的 TurnExtraction 模拟结构化抽取。")
        state = update_state(state, extraction)
        state = check_slots(state)
        _print_state_summary(state)
        _print_slot_status(state)

    if state.travel_date is None:
        print("\n【未触发推荐】出行日期仍缺失。")
        return

    print("\n【触发推荐】出行日期已填写，开始执行 Step 5-8。")
    emotion_result = _run_recommendation(state, pois)

    baseline_state = state.model_copy(
        deep=True,
        update={"emotion": None, "implicit_needs": []},
    )
    baseline_result = _run_recommendation(baseline_state, pois)

    emotion_label = state.emotion.label if state.emotion else "无"
    _print_recommendation(
        f"有情绪感知版（{emotion_label}）",
        emotion_result,
    )
    _print_recommendation(
        "无情绪版（移除 emotion + implicit_needs）",
        baseline_result,
    )
    _print_side_by_side_top_five(
        emotion_result["ranked"],
        baseline_result["ranked"],
    )
    _print_difference_analysis(
        emotion_result["ranked"],
        baseline_result["ranked"],
    )
    _print_template_response(state, emotion_result["itinerary"])


def _build_demo_turns() -> list[TurnExtraction]:
    return [
        TurnExtraction(
            utterance="周六想在大连玩一天。",
            city="大连",
            travel_date="周六",
            duration_days=1,
        ),
        TurnExtraction(
            utterance="最近有点累，不想走太多路，想看海。",
            interests=["海边"],
            dislikes=["走太多路"],
            emotions=[
                EmotionState(
                    label="tired",
                    evidence="最近有点累",
                    inferred_needs=["少走路", "慢节奏", "多休息点"],
                )
            ],
            preference_observations=[
                PreferenceObservation(
                    target="海边",
                    sentiment="positive",
                    strength=0.8,
                    source_text="想看海",
                ),
                PreferenceObservation(
                    target="走太多路",
                    sentiment="negative",
                    strength=0.9,
                    source_text="不想走太多路",
                ),
            ],
        ),
        TurnExtraction(
            utterance="和朋友一起，预算五百元，帮我推荐吧。",
            companions=["朋友"],
            budget_yuan=500,
        ),
    ]


def _run_recommendation(
    state: TravelState,
    pois: list[dict[str, Any]],
) -> dict[str, Any]:
    candidates, filtered_reasons = filter_candidates(state, pois)
    ranked = rank_candidates(state, candidates)
    itinerary = build_itinerary(ranked, state, top_k=3)
    return {
        "candidates": candidates,
        "filtered_reasons": filtered_reasons,
        "ranked": ranked,
        "itinerary": itinerary,
    }


def _print_state_summary(state: TravelState) -> None:
    emotion_label = state.emotion.label if state.emotion else "无"
    print(
        "  已更新状态："
        f"city={state.city}, travel_date={state.travel_date}, "
        f"budget_yuan={state.budget_yuan}, companions={_format_list(state.companions)}"
    )
    print(
        "  偏好与状态："
        f"interests={_format_list(state.interests)}, "
        f"dislikes={_format_list(state.dislikes)}, emotion={emotion_label}"
    )
    print(f"  隐性需求：{_format_list(state.implicit_needs)}")


def _print_slot_status(state: TravelState) -> None:
    missing = _format_list(state.missing_slots) if state.missing_slots else "无"
    conflicts = _format_list(state.conflicts) if state.conflicts else "无"
    print(f"  缺失槽位：{missing}")
    print(f"  冲突提示：{conflicts}")


def _print_recommendation(title: str, result: dict[str, Any]) -> None:
    ranked = result["ranked"]
    itinerary = result["itinerary"]
    print(f"\n--- {title} ---")
    print(
        f"  候选 POI：{len(result['candidates'])} 个，"
        f"硬过滤：{len(result['filtered_reasons'])} 个"
    )
    _print_top_five(ranked)
    print(f"  行程节奏：{itinerary['pace']}")
    if itinerary["items"]:
        print("  行程草案：")
        for item in itinerary["items"]:
            reason = item["reason"] or "当前综合得分较高"
            print(
                f"    - {item['name']} "
                f"({item['suggested_duration_minutes']} 分钟)：{reason}"
            )
    else:
        print("  行程草案：没有正分 POI 可选。")
    for note in itinerary["notes"]:
        print(f"  提示：{note}")


def _print_top_five(ranked: list[dict[str, Any]]) -> None:
    for index, poi in enumerate(ranked[:5], start=1):
        ranking = poi["_ranking"]
        reasons = [
            *ranking["matched_reasons"],
            *ranking["penalty_reasons"],
        ]
        reason_text = "；".join(reasons[:2]) or "当前信息未拉开差异"
        print(
            f"  #{index} {poi['name']}  "
            f"总分 {ranking['score_total']:.6f}  理由：{reason_text}"
        )


def _print_side_by_side_top_five(
    emotion_ranked: list[dict[str, Any]],
    baseline_ranked: list[dict[str, Any]],
) -> None:
    print("\n--- Top 5 并排对照 ---")
    limit = min(5, max(len(emotion_ranked), len(baseline_ranked)))
    for index in range(limit):
        emotion_text = _compact_rank_entry(emotion_ranked, index)
        baseline_text = _compact_rank_entry(baseline_ranked, index)
        print(
            f"  #{index + 1} 有情绪：{emotion_text}"
            f"  |  无情绪：{baseline_text}"
        )


def _compact_rank_entry(ranked: list[dict[str, Any]], index: int) -> str:
    if index >= len(ranked):
        return "无"
    poi = ranked[index]
    return f"{poi['name']} ({poi['_ranking']['score_total']:.6f})"


def _print_difference_analysis(
    emotion_ranked: list[dict[str, Any]],
    baseline_ranked: list[dict[str, Any]],
) -> None:
    emotion_top = emotion_ranked[:5]
    baseline_top = baseline_ranked[:5]
    emotion_ids = {poi["id"] for poi in emotion_top}
    baseline_ids = {poi["id"] for poi in baseline_top}
    comparison_size = min(5, len(emotion_top), len(baseline_top))
    replacements = comparison_size - len(emotion_ids & baseline_ids)
    position_changes = sum(
        emotion_top[index]["id"] != baseline_top[index]["id"]
        for index in range(comparison_size)
    )

    emotion_rest = _average_score(emotion_top, "rest_score")
    baseline_rest = _average_score(baseline_top, "rest_score")
    emotion_physical = _average_score(emotion_top, "physical_demand_score")
    baseline_physical = _average_score(baseline_top, "physical_demand_score")

    print("\n--- 差异分析 ---")
    print(f"  Top 5 集合替换数量：{replacements}")
    print(f"  相同名次上 POI 发生变化的位置：{position_changes}")
    print(
        "  平均休息友好度："
        f"有情绪 {emotion_rest:.3f}，无情绪 {baseline_rest:.3f}"
    )
    print(
        "  平均体力消耗："
        f"有情绪 {emotion_physical:.3f}，无情绪 {baseline_physical:.3f}"
    )

    if emotion_rest > baseline_rest and emotion_physical < baseline_physical:
        direction = "高休息值 POI 上升且高体力 POI 下降，方向符合 tired 映射。"
    elif emotion_rest > baseline_rest or emotion_physical < baseline_physical:
        direction = "只有部分平均属性朝 tired 映射方向变化。"
    else:
        direction = "Top 5 平均属性未朝预设方向变化，需要继续校准权重。"
    print(f"  变化方向：{direction}")


def _average_score(pois: list[dict[str, Any]], field: str) -> float:
    if not pois:
        return 0.0
    return sum(float(poi[field]) for poi in pois) / len(pois)


def _print_template_response(state: TravelState, itinerary: dict[str, Any]) -> None:
    print("\n--- Step 8 确定性模板回复（未调用 LLM）---")
    if state.emotion is not None and state.emotion.label == "tired":
        print("  听起来你最近有些累，我优先保留了体力负担较低、方便休息的选择。")
    if itinerary["items"]:
        names = "、".join(item["name"] for item in itinerary["items"])
        print(f"  建议先考虑：{names}。整体按{itinerary['pace']}安排。")
    else:
        print("  当前没有正分候选，建议补充偏好后再生成草案。")


def _format_list(values: list[str]) -> str:
    return f"[{', '.join(values)}]"


if __name__ == "__main__":
    main()
