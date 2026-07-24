"""Run the attachment-defined A-E offline emotion-ranking comparison."""

from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
BACKEND_ROOT = PROJECT_ROOT / "backend"
sys.path.insert(0, str(BACKEND_ROOT))

from travel_recommender.models import EmotionState, TravelState  # noqa: E402
from travel_recommender.services.poi_filter import filter_candidates  # noqa: E402
from travel_recommender.services.poi_loader import load_pois  # noqa: E402
from travel_recommender.services.poi_ranker import rank_candidates  # noqa: E402


@dataclass(frozen=True)
class ExperimentCase:
    case_id: str
    label: str
    state: TravelState


def main() -> None:
    print("=" * 72)
    print("附件版 A-E 离线排序对照实验")
    print("=" * 72)
    print("说明：本实验使用手工 TravelState，不评估 LLM 抽取能力。")
    print("H1 的正式判定仍需要项目成员人工评分，本脚本只给出规则化代理评分。")

    pois = load_pois()
    print(f"数据：已加载并校验 {len(pois)} 个大连 POI。")

    results = [_run_case(case, pois) for case in _build_cases()]
    for result in results:
        _print_case(result)

    _print_summary_table_one(results)
    _print_summary_table_two(results)
    _print_hypothesis_decisions(results)


def _build_cases() -> list[ExperimentCase]:
    return [
        ExperimentCase(
            case_id="A",
            label="tired",
            state=TravelState(
                interests=["海边"],
                dislikes=["排队"],
                emotion=EmotionState(
                    label="tired",
                    inferred_needs=["少走路", "慢节奏", "多休息点"],
                ),
            ),
        ),
        ExperimentCase(
            case_id="B",
            label="excited",
            state=TravelState(
                interests=["地标"],
                emotion=EmotionState(
                    label="excited",
                    inferred_needs=["丰富体验", "新鲜感", "可多安排"],
                ),
            ),
        ),
        ExperimentCase(
            case_id="C",
            label="anxious",
            state=TravelState(
                interests=["安静"],
                dislikes=["拥挤"],
                emotion=EmotionState(
                    label="anxious",
                    inferred_needs=["确定性高", "信息充分", "低拥挤"],
                ),
            ),
        ),
        ExperimentCase(
            case_id="D",
            label="relaxed",
            state=TravelState(
                interests=["咖啡"],
                dislikes=["高强度"],
                emotion=EmotionState(
                    label="relaxed",
                    inferred_needs=["慢节奏", "低压力", "安静"],
                ),
            ),
        ),
        ExperimentCase(
            case_id="E",
            label="default",
            state=TravelState(interests=["海边"]),
        ),
    ]


def _run_case(
    case: ExperimentCase,
    pois: list[dict[str, Any]],
) -> dict[str, Any]:
    emotion_candidates, emotion_filtered = filter_candidates(case.state, pois)
    emotion_ranked = rank_candidates(case.state, emotion_candidates)

    baseline_state = case.state.model_copy(
        deep=True,
        update={"emotion": None, "implicit_needs": []},
    )
    baseline_candidates, baseline_filtered = filter_candidates(baseline_state, pois)
    baseline_ranked = rank_candidates(baseline_state, baseline_candidates)

    emotion_top = emotion_ranked[:5]
    baseline_top = baseline_ranked[:5]
    emotion_ids = {poi["id"] for poi in emotion_top}
    baseline_ids = {poi["id"] for poi in baseline_top}
    replacement_count = 5 - len(emotion_ids & baseline_ids)
    position_changes = sum(
        emotion_top[index]["id"] != baseline_top[index]["id"]
        for index in range(5)
    )

    emotion_metrics = _metrics(emotion_top)
    baseline_metrics = _metrics(baseline_top)
    direction = _evaluate_direction(
        case.case_id,
        emotion_top,
        baseline_top,
        emotion_metrics,
        baseline_metrics,
    )
    proxy_score = _proxy_reasonableness_score(
        case.case_id,
        replacement_count,
        position_changes,
        direction,
    )

    return {
        "case": case,
        "emotion_top": emotion_top,
        "baseline_top": baseline_top,
        "emotion_filtered": emotion_filtered,
        "baseline_filtered": baseline_filtered,
        "replacement_count": replacement_count,
        "position_changes": position_changes,
        "emotion_metrics": emotion_metrics,
        "baseline_metrics": baseline_metrics,
        "direction": direction,
        "proxy_score": proxy_score,
    }


def _metrics(top_five: list[dict[str, Any]]) -> dict[str, float]:
    return {
        "physical": _average(top_five, "physical_demand_score"),
        "rest": _average(top_five, "rest_score"),
        "crowd": _average(top_five, "crowd_level_score"),
        "time": _average(top_five, "time_cost_score"),
        "novelty": float(sum("新鲜感" in poi["tags"] for poi in top_five)),
        "certainty": float(
            sum(
                "地标" in poi["tags"] or poi["category"] == "博物馆展馆"
                for poi in top_five
            )
        ),
    }


def _evaluate_direction(
    case_id: str,
    emotion_top: list[dict[str, Any]],
    baseline_top: list[dict[str, Any]],
    emotion: dict[str, float],
    baseline: dict[str, float],
) -> dict[str, Any]:
    if case_id == "A":
        checks = [
            ("physical 下降", emotion["physical"] < baseline["physical"]),
            ("rest 上升", emotion["rest"] > baseline["rest"]),
        ]
    elif case_id == "B":
        novelty_or_time = (
            emotion["novelty"] > baseline["novelty"]
            or emotion["time"] < baseline["time"]
        )
        checks = [("新鲜感增加或 time 下降", novelty_or_time)]
    elif case_id == "C":
        checks = [
            ("crowd 下降", emotion["crowd"] < baseline["crowd"]),
            ("确定性代理不下降", emotion["certainty"] >= baseline["certainty"]),
        ]
    elif case_id == "D":
        checks = [
            ("rest 上升", emotion["rest"] > baseline["rest"]),
            ("crowd 下降", emotion["crowd"] < baseline["crowd"]),
        ]
    else:
        same_ids = [poi["id"] for poi in emotion_top] == [
            poi["id"] for poi in baseline_top
        ]
        checks = [("默认对照保持不变", same_ids and emotion == baseline)]

    return {
        "checks": checks,
        "all_ok": all(passed for _, passed in checks),
        "any_ok": any(passed for _, passed in checks),
        "description": "；".join(
            f"{name}={'是' if passed else '否'}" for name, passed in checks
        ),
    }


def _proxy_reasonableness_score(
    case_id: str,
    replacement_count: int,
    position_changes: int,
    direction: dict[str, Any],
) -> str:
    if case_id == "E":
        return "对照通过" if direction["all_ok"] else "对照异常"
    if replacement_count >= 1 and direction["all_ok"]:
        return "3（规则代理）"
    if (replacement_count >= 1 or position_changes >= 1) and direction["any_ok"]:
        return "2（规则代理）"
    return "1（规则代理）"


def _print_case(result: dict[str, Any]) -> None:
    case = result["case"]
    emotion_metrics = result["emotion_metrics"]
    baseline_metrics = result["baseline_metrics"]
    print(f"\n【{case.case_id} / {case.label}】")
    print(f"  情绪版 Top 5：{_format_top_five(result['emotion_top'])}")
    print(f"  基线版 Top 5：{_format_top_five(result['baseline_top'])}")
    print(
        f"  差异：替换 {result['replacement_count']}/5，"
        f"名次位置变化 {result['position_changes']}/5，"
        f"过滤 {len(result['emotion_filtered'])}/{len(result['baseline_filtered'])}"
    )
    print(
        "  情绪版均值："
        f"physical={emotion_metrics['physical']:.3f}, "
        f"rest={emotion_metrics['rest']:.3f}, "
        f"crowd={emotion_metrics['crowd']:.3f}, "
        f"time={emotion_metrics['time']:.3f}"
    )
    print(
        "  基线版均值："
        f"physical={baseline_metrics['physical']:.3f}, "
        f"rest={baseline_metrics['rest']:.3f}, "
        f"crowd={baseline_metrics['crowd']:.3f}, "
        f"time={baseline_metrics['time']:.3f}"
    )
    print(
        f"  方向：{result['direction']['description']}；"
        f"合理性={result['proxy_score']}"
    )


def _format_top_five(top_five: list[dict[str, Any]]) -> str:
    return " | ".join(
        f"{index}.{poi['name']}({poi['_ranking']['score_total']:.6f})"
        for index, poi in enumerate(top_five, start=1)
    )


def _print_summary_table_one(results: list[dict[str, Any]]) -> None:
    print("\n表 1：排序差异与规则化合理性")
    print("| ID | 状态 | 替换数 | 差异率 | 位置变化 | 方向符合 | 规则化评分 |")
    print("| --- | --- | ---: | ---: | ---: | --- | --- |")
    for result in results:
        case = result["case"]
        print(
            f"| {case.case_id} | {case.label} | "
            f"{result['replacement_count']} | "
            f"{result['replacement_count'] / 5:.0%} | "
            f"{result['position_changes']} | "
            f"{'是' if result['direction']['all_ok'] else '否'} | "
            f"{result['proxy_score']} |"
        )


def _print_summary_table_two(results: list[dict[str, Any]]) -> None:
    print("\n表 2：属性变化方向（情绪版 - 基线版）")
    print("| ID | Δphysical | Δrest | Δcrowd | Δtime | Δ新鲜感数 | Δ确定性代理 | 符合预期 |")
    print("| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |")
    for result in results:
        emotion = result["emotion_metrics"]
        baseline = result["baseline_metrics"]
        print(
            f"| {result['case'].case_id} | "
            f"{emotion['physical'] - baseline['physical']:+.3f} | "
            f"{emotion['rest'] - baseline['rest']:+.3f} | "
            f"{emotion['crowd'] - baseline['crowd']:+.3f} | "
            f"{emotion['time'] - baseline['time']:+.3f} | "
            f"{emotion['novelty'] - baseline['novelty']:+.0f} | "
            f"{emotion['certainty'] - baseline['certainty']:+.0f} | "
            f"{'是' if result['direction']['all_ok'] else '否'} |"
        )


def _print_hypothesis_decisions(results: list[dict[str, Any]]) -> None:
    emotion_results = [result for result in results if result["case"].case_id != "E"]
    proxy_score_three = sum(
        result["proxy_score"].startswith("3") for result in emotion_results
    )
    h3_passes = sum(result["direction"]["all_ok"] for result in emotion_results)

    print("\n假设判定")
    print(
        f"- H1 自动代理：{'支持' if proxy_score_three >= 3 else '不支持'}；"
        f"4 个情绪案例中 {proxy_score_three} 个同时满足替换>=1且全部方向符合。"
    )
    print("- H1 正式判定：待人工确认；脚本没有伪造项目成员的人工合理性评分。")
    print(
        f"- H3 客观判定：{'支持' if h3_passes >= 3 else '不支持'}；"
        f"4 个可评价情绪案例中 {h3_passes} 个全部方向符合，阈值为 3。"
    )
    print(
        "- 协议说明：本次按附件 A-E 执行，E 为默认对照；"
        "它不能替代 experiment_plan.md 原 O4=unwell 的完整 O1-O5 实验。"
    )


def _average(pois: list[dict[str, Any]], field: str) -> float:
    return sum(float(poi[field]) for poi in pois) / len(pois)


if __name__ == "__main__":
    main()
