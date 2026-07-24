from collections.abc import Iterator
from typing import Any

import pytest

from scripts import demo_interactive
from travel_recommender.models import (
    EmotionState,
    PreferenceObservation,
    TravelState,
    TurnExtraction,
    UpdateOperation,
)


def test_main_requires_api_key(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)

    demo_interactive.main()

    assert "请设置 DEEPSEEK_API_KEY 环境变量" in capsys.readouterr().out


def test_main_processes_multiple_turns_until_exit(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    inputs: Iterator[str] = iter(["周六去大连玩一天", "还想看海", "退出"])
    extractions = {
        "周六去大连玩一天": TurnExtraction(
            utterance="周六去大连玩一天",
            city="大连",
            travel_date="周六",
            duration_days=1,
            budget_yuan=500,
            companions=["朋友"],
        ),
        "还想看海": TurnExtraction(
            utterance="还想看海",
            interests=["海边"],
        ),
    }
    seen_states: list[TravelState] = []

    monkeypatch.setenv("DEEPSEEK_API_KEY", "test-key")
    monkeypatch.setattr("builtins.input", lambda _prompt: next(inputs))
    monkeypatch.setattr(demo_interactive, "load_pois", lambda: [{"id": "poi"}])
    monkeypatch.setattr(
        demo_interactive,
        "extract_turn_extraction",
        lambda utterance, _state: extractions[utterance],
    )
    monkeypatch.setattr(
        demo_interactive,
        "filter_candidates",
        lambda _state, pois: (pois, {}),
    )
    monkeypatch.setattr(
        demo_interactive,
        "rank_candidates",
        lambda _state, _pois: [],
    )
    monkeypatch.setattr(
        demo_interactive,
        "build_itinerary",
        lambda _ranked, state, top_k=3, **_kwargs: {
            "date": state.travel_date or "日期待定",
            "items": [],
            "pace": "标准",
            "notes": [],
        },
    )

    def fake_response(
        state: TravelState,
        _itinerary: dict[str, Any],
        _ranked: list[dict[str, Any]],
    ) -> str:
        seen_states.append(state.model_copy(deep=True))
        return f"已处理第 {state.turn_count} 轮"

    monkeypatch.setattr(demo_interactive, "generate_response", fake_response)

    demo_interactive.main()

    output = capsys.readouterr().out
    assert "系统: 已处理第 1 轮" in output
    assert "系统: 已处理第 2 轮" in output
    assert "系统: 对话已结束" in output
    assert seen_states[-1].travel_date == "周六"
    assert seen_states[-1].interests == ["海边"]
    assert seen_states[-1].turn_count == 2


def test_missing_slots_skip_ranking_and_llm_response(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    inputs: Iterator[str] = iter(["明天去大连玩一天", "退出"])

    monkeypatch.setenv("DEEPSEEK_API_KEY", "test-key")
    monkeypatch.setattr("builtins.input", lambda _prompt: next(inputs))
    monkeypatch.setattr(demo_interactive, "load_pois", lambda: [{"id": "poi"}])
    monkeypatch.setattr(
        demo_interactive,
        "extract_turn_extraction",
        lambda utterance, _state: TurnExtraction(
            utterance=utterance,
            city="大连",
            travel_date="明天",
            duration_days=1,
        ),
    )
    monkeypatch.setattr(
        demo_interactive,
        "rank_candidates",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(
            AssertionError("缺少槽位时不应排序")
        ),
    )
    monkeypatch.setattr(
        demo_interactive,
        "generate_response",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(
            AssertionError("缺少槽位时不应调用 LLM 回复")
        ),
    )

    demo_interactive.main()

    output = capsys.readouterr().out
    assert "还需要补充预算、同行人" in output
    assert "【当前确定性行程草案】" not in output


def test_summary_prints_canonical_implicit_needs(
    capsys: pytest.CaptureFixture[str],
) -> None:
    state = TravelState(
        emotion=EmotionState(label="excited", inferred_needs=[])
    )

    demo_interactive._print_extraction_summary(1.0, state)

    assert "丰富体验、新鲜感、可多安排" in capsys.readouterr().out


def test_extraction_details_prints_current_turn_signals(
    capsys: pytest.CaptureFixture[str],
) -> None:
    extraction = TurnExtraction(
        utterance="想要室内休息，不想拥挤",
        interests=["室内", "休息友好"],
        dislikes=["拥挤"],
        hard_constraints=["至少一个室内休息点"],
        explicit_needs=["休息友好"],
        preference_observations=[
            PreferenceObservation(
                target="拥挤",
                sentiment="negative",
                operation=UpdateOperation.REJECT,
                strength=0.9,
            )
        ],
    )

    demo_interactive._print_extraction_details(extraction)

    output = capsys.readouterr().out
    assert "本轮兴趣 室内、休息友好" in output
    assert "本轮禁忌 拥挤" in output
    assert "本轮硬约束 至少一个室内休息点" in output
    assert "本轮明确需求 休息友好" in output
    assert "拥挤(negative, reject, 0.90)" in output


def test_final_itinerary_command_skips_extraction_prints_draft_and_exits(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    inputs: Iterator[str] = iter(
        ["明天和朋友去大连玩一天，预算500", "生成最终行程"]
    )
    extraction_calls: list[str] = []
    response_modes: list[bool] = []

    monkeypatch.setenv("DEEPSEEK_API_KEY", "test-key")
    monkeypatch.setattr("builtins.input", lambda _prompt: next(inputs))
    monkeypatch.setattr(
        demo_interactive,
        "load_pois",
        lambda: [{"id": "dl_001", "name": "测试地点"}],
    )

    def fake_extract(utterance: str, _state: TravelState) -> TurnExtraction:
        extraction_calls.append(utterance)
        return TurnExtraction(
            utterance=utterance,
            city="大连",
            travel_date="明天",
            duration_days=1,
            budget_yuan=500,
            companions=["朋友"],
        )

    monkeypatch.setattr(demo_interactive, "extract_turn_extraction", fake_extract)
    monkeypatch.setattr(
        demo_interactive,
        "filter_candidates",
        lambda _state, pois: (pois, {}),
    )
    monkeypatch.setattr(
        demo_interactive,
        "rank_candidates",
        lambda _state, pois: pois,
    )
    monkeypatch.setattr(
        demo_interactive,
        "build_itinerary",
        lambda _ranked, state, top_k=3, **_kwargs: {
            "date": state.travel_date or "日期待定",
            "items": [
                {
                    "poi_id": "dl_001",
                    "name": "测试地点",
                    "suggested_duration_minutes": 90,
                    "reason": "符合当前偏好",
                }
            ],
            "pace": "慢节奏",
            "notes": ["增加休息点"],
        },
    )

    def fake_response(
        _state: TravelState,
        _itinerary: dict[str, Any],
        _ranked: list[dict[str, Any]],
        *,
        final: bool = False,
    ) -> str:
        response_modes.append(final)
        return "最终说明" if final else "普通说明"

    monkeypatch.setattr(demo_interactive, "generate_response", fake_response)

    demo_interactive.main()

    output = capsys.readouterr().out
    assert extraction_calls == ["明天和朋友去大连玩一天，预算500"]
    assert response_modes == [False, True]
    assert "【当前确定性行程草案】" in output
    assert "【最终确定性行程草案】" in output
    assert "测试地点（建议停留 90 分钟）" in output
    assert "该草案不包含交通时间、精确票价和实时开放信息" in output
    assert "最终行程已生成，本次对话结束" in output


@pytest.mark.parametrize(
    "utterance",
    [
        "生成最终行程",
        "生成最终章程",
        "生成最终安排",
        "确认这个方案",
        "按这个方案来",
        "可以结束了",
    ],
)
def test_finalize_request_accepts_common_phrases(utterance: str) -> None:
    assert demo_interactive._is_finalize_request(utterance)
