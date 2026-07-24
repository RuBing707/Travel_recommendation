"""Required-slot and state-conflict checks for the v0.1 pipeline."""

from __future__ import annotations

from travel_recommender.models import TravelState


_TIRED_HIGH_INTENSITY_INTERESTS = {"徒步", "爬山", "高强度"}
_ANXIOUS_HIGH_RISK_INTERESTS = {"探险", "刺激"}


def check_slots(state: TravelState) -> TravelState:
    """Recompute missing slots and conflicts on the existing state instance."""

    missing_slots: list[str] = []
    if state.travel_date is None:
        missing_slots.append("出行日期")
    if state.budget_yuan is None:
        missing_slots.append("预算")
    if not state.companions:
        missing_slots.append("同行人")

    conflicts: list[str] = []
    if state.city and state.city != "大连":
        conflicts.append("当前仅支持大连一日游，已自动调整为大连")
    if state.duration_days > 1:
        conflicts.append("当前仅支持一日游，已调整为 1 天")

    interests = {interest.strip() for interest in state.interests}
    if state.emotion is not None and state.emotion.label == "tired":
        if interests & _TIRED_HIGH_INTENSITY_INTERESTS:
            conflicts.append("疲惫状态下高强度活动可能不合适")
    if state.emotion is not None and state.emotion.label == "anxious":
        if interests & _ANXIOUS_HIGH_RISK_INTERESTS:
            conflicts.append("焦虑状态下高风险活动可能不合适")

    state.missing_slots = missing_slots
    state.conflicts = conflicts
    return state
