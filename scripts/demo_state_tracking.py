"""Manual demo for the week-one multi-turn state tracking flow."""

from __future__ import annotations

import json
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
from travel_recommender.state_update import update_state  # noqa: E402


def main() -> None:
    state = TravelState()
    turns = [
        TurnExtraction(
            utterance="我周六想在大连玩一天。",
            city="大连",
            travel_date="周六",
            duration_days=1,
        ),
        TurnExtraction(
            utterance="和朋友一起，预算500。",
            companions=["朋友"],
            budget_yuan=500,
        ),
        TurnExtraction(
            utterance="最近有点累，不想走太多路。",
            dislikes=["走太多路"],
            emotions=[
                EmotionState(
                    label="tired",
                    evidence="最近有点累",
                    inferred_needs=["少走路", "慢节奏"],
                )
            ],
            preference_observations=[
                PreferenceObservation(
                    target="走太多路",
                    sentiment="negative",
                    strength=0.9,
                    source_text="不想走太多路",
                )
            ],
        ),
        TurnExtraction(
            utterance="想看看海，也想找个咖啡馆坐坐。",
            interests=["海边", "咖啡馆"],
            preference_observations=[
                PreferenceObservation(
                    target="海边",
                    sentiment="positive",
                    strength=0.8,
                    source_text="想看看海",
                ),
                PreferenceObservation(
                    target="咖啡馆",
                    sentiment="positive",
                    strength=0.8,
                    source_text="想找个咖啡馆坐坐",
                ),
            ],
        ),
        TurnExtraction(
            utterance="星海广场会不会太晒？我不太想暴晒排队。",
            dislikes=["暴晒", "排队"],
            preference_observations=[
                PreferenceObservation(
                    target="暴晒",
                    sentiment="negative",
                    strength=0.9,
                    source_text="我不太想暴晒",
                ),
                PreferenceObservation(
                    target="排队",
                    sentiment="negative",
                    strength=0.9,
                    source_text="我不太想排队",
                ),
                PreferenceObservation(
                    target="星海广场",
                    sentiment="unknown",
                    strength=0.0,
                    source_text="星海广场会不会太晒？",
                ),
            ],
        ),
    ]

    for index, extraction in enumerate(turns, start=1):
        before = state
        after = update_state(before, extraction)
        print(f"\n=== Turn {index} ===")
        print(f"utterance: {extraction.utterance}")
        print("diff:")
        print_json(diff_states(before, after))
        print("tracked fields:")
        print_json(tracked_fields(after))
        print("full TravelState:")
        print_json(after.model_dump(mode="json"))
        state = after


def diff_states(before: TravelState, after: TravelState) -> dict[str, Any]:
    before_data = before.model_dump(mode="json")
    after_data = after.model_dump(mode="json")
    return {
        key: {"before": before_data.get(key), "after": after_data.get(key)}
        for key in after_data
        if before_data.get(key) != after_data.get(key)
    }


def tracked_fields(state: TravelState) -> dict[str, Any]:
    return {
        "interests": state.interests,
        "dislikes": state.dislikes,
        "soft_preferences": [
            observation.model_dump(mode="json")
            for observation in state.soft_preferences
        ],
        "emotion": state.emotion.model_dump(mode="json") if state.emotion else None,
        "implicit_needs": state.implicit_needs,
    }


def print_json(data: Any) -> None:
    print(json.dumps(data, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
