"""Deterministic state update rules for the week-one prototype."""

from __future__ import annotations

from typing import TypeVar

from travel_recommender.models import (
    EmotionState,
    PreferenceObservation,
    TravelState,
    TurnExtraction,
    UpdateOperation,
)
from travel_recommender.services.emotion_mapping import apply_explicit_need_overrides

T = TypeVar("T")


def update_state(state: TravelState, extraction: TurnExtraction) -> TravelState:
    """Merge one structured turn extraction into the persistent travel state."""

    operation = extraction.update_operation
    next_emotion = _latest_emotion(extraction.emotions)
    active_emotion = _apply_emotion_operation(
        state.emotion,
        next_emotion,
        operation,
    )
    next_hard_constraints = _apply_list_operation(
        state.hard_constraints,
        extraction.hard_constraints,
        operation,
    )
    explicit_needs = _apply_list_operation(
        state.explicit_needs,
        extraction.explicit_needs,
        operation,
    )
    if active_emotion is not None:
        active_emotion = apply_explicit_need_overrides(
            active_emotion,
            [*explicit_needs, *next_hard_constraints],
        )

    updated = TravelState(
        city=_apply_required_single_value_operation(
            state.city, extraction.city, operation
        ),
        travel_date=_apply_single_value_operation(
            state.travel_date, extraction.travel_date, operation
        ),
        duration_days=_apply_required_single_value_operation(
            state.duration_days, extraction.duration_days, operation
        ),
        budget_yuan=_apply_single_value_operation(
            state.budget_yuan, extraction.budget_yuan, operation
        ),
        companions=_apply_list_operation(
            state.companions, extraction.companions, operation
        ),
        interests=_apply_list_operation(state.interests, extraction.interests, operation),
        dislikes=_apply_list_operation(state.dislikes, extraction.dislikes, operation),
        hard_constraints=next_hard_constraints,
        soft_preferences=_apply_preference_log_operation(
            state.soft_preferences, extraction.preference_observations, operation
        ),
        emotion=active_emotion,
        implicit_needs=explicit_needs,
        explicit_needs=explicit_needs,
        emotion_inferred_needs=(
            active_emotion.inferred_needs if active_emotion is not None else []
        ),
        missing_slots=state.missing_slots,
        conflicts=state.conflicts,
        turn_count=state.turn_count + 1,
    )

    interests, dislikes = _apply_preference_shortcuts(
        updated.interests,
        updated.dislikes,
        extraction.preference_observations,
        operation,
    )
    return updated.model_copy(update={"interests": interests, "dislikes": dislikes})


def preference_score(observation: PreferenceObservation) -> float:
    """Convert sentiment and strength to the documented [-1, 1] score."""

    if observation.sentiment == "positive":
        return observation.strength
    if observation.sentiment == "negative":
        return -observation.strength
    return 0.0


def _latest_emotion(emotions: list[EmotionState]) -> EmotionState | None:
    return emotions[-1] if emotions else None


def _apply_single_value_operation(
    old_value: T | None, new_value: T | None, operation: UpdateOperation
) -> T | None:
    if operation is UpdateOperation.CLEAR:
        return None
    if operation is UpdateOperation.REMOVE:
        return None if new_value is not None and old_value == new_value else old_value
    if operation in {UpdateOperation.SET, UpdateOperation.ADD, UpdateOperation.CONFIRM}:
        return new_value if new_value is not None else old_value
    if operation is UpdateOperation.REJECT:
        return old_value
    return old_value


def _apply_required_single_value_operation(
    old_value: T, new_value: T | None, operation: UpdateOperation
) -> T:
    if operation is UpdateOperation.REMOVE:
        return old_value
    if operation in {UpdateOperation.SET, UpdateOperation.ADD, UpdateOperation.CONFIRM}:
        return new_value if new_value is not None else old_value
    return old_value


def _apply_emotion_operation(
    old_value: EmotionState | None,
    new_value: EmotionState | None,
    operation: UpdateOperation,
) -> EmotionState | None:
    if operation is UpdateOperation.CLEAR:
        return None
    if operation is UpdateOperation.REMOVE:
        return None if new_value is not None and old_value == new_value else old_value
    if operation in {UpdateOperation.SET, UpdateOperation.ADD, UpdateOperation.CONFIRM}:
        return new_value if new_value is not None else old_value
    if operation is UpdateOperation.REJECT:
        return old_value
    return old_value


def _apply_list_operation(
    old_values: list[str], new_values: list[str], operation: UpdateOperation
) -> list[str]:
    if operation is UpdateOperation.CLEAR:
        return []
    if operation in {UpdateOperation.REMOVE, UpdateOperation.REJECT}:
        return _remove_all(old_values, new_values)
    if operation in {UpdateOperation.SET, UpdateOperation.ADD, UpdateOperation.CONFIRM}:
        return _unique_ordered([*old_values, *new_values])
    return _unique_ordered(old_values)


def _apply_preference_log_operation(
    old_values: list[PreferenceObservation],
    new_values: list[PreferenceObservation],
    operation: UpdateOperation,
) -> list[PreferenceObservation]:
    if operation is UpdateOperation.CLEAR:
        return []
    if operation is UpdateOperation.REMOVE:
        remove_targets = {item.target for item in new_values}
        return [item for item in old_values if item.target not in remove_targets]
    if operation in {
        UpdateOperation.SET,
        UpdateOperation.ADD,
        UpdateOperation.CONFIRM,
        UpdateOperation.REJECT,
    }:
        return [*old_values, *new_values]
    return old_values


def _apply_preference_shortcuts(
    interests: list[str],
    dislikes: list[str],
    observations: list[PreferenceObservation],
    operation: UpdateOperation,
) -> tuple[list[str], list[str]]:
    if operation is UpdateOperation.CLEAR:
        return interests, dislikes

    next_interests = list(interests)
    next_dislikes = list(dislikes)
    for observation in observations:
        score = preference_score(observation)
        target = observation.target
        if operation is UpdateOperation.REMOVE:
            next_interests = _remove_all(next_interests, [target])
            next_dislikes = _remove_all(next_dislikes, [target])
            continue
        if score > 0:
            next_dislikes = _remove_all(next_dislikes, [target])
            next_interests = _unique_ordered([*next_interests, target])
        elif score < 0:
            next_interests = _remove_all(next_interests, [target])
            next_dislikes = _unique_ordered([*next_dislikes, target])

    return next_interests, next_dislikes


def _remove_all(values: list[str], targets: list[str]) -> list[str]:
    target_set = {target.strip() for target in targets if target.strip()}
    return [value for value in values if value not in target_set]


def _unique_ordered(values: list[str]) -> list[str]:
    result: list[str] = []
    seen: set[str] = set()
    for raw_value in values:
        value = raw_value.strip()
        if not value or value in seen:
            continue
        seen.add(value)
        result.append(value)
    return result
