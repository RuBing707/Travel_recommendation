from travel_recommender.models import EmotionState, TravelState
from travel_recommender.services.slot_checker import check_slots


def test_default_state_reports_all_missing_slots() -> None:
    state = TravelState()

    result = check_slots(state)

    assert result.missing_slots == ["出行日期", "预算", "同行人"]


def test_provided_date_and_budget_are_not_missing() -> None:
    state = TravelState(travel_date="周六", budget_yuan=500)

    result = check_slots(state)

    assert "出行日期" not in result.missing_slots
    assert "预算" not in result.missing_slots
    assert result.missing_slots == ["同行人"]


def test_unsupported_city_records_conflict_without_correction() -> None:
    state = TravelState.model_construct(city="北京")

    result = check_slots(state)

    assert any("仅支持大连" in conflict for conflict in result.conflicts)
    assert result.city == "北京"


def test_multi_day_duration_records_conflict_without_correction() -> None:
    state = TravelState.model_construct(duration_days=3)

    result = check_slots(state)

    assert any("仅支持一日游" in conflict for conflict in result.conflicts)
    assert result.duration_days == 3


def test_tired_hiking_interest_records_activity_conflict() -> None:
    state = TravelState(
        interests=["徒步"],
        emotion=EmotionState(label="tired"),
    )

    result = check_slots(state)

    assert "疲惫状态下高强度活动可能不合适" in result.conflicts


def test_anxious_adventure_interest_records_risk_conflict() -> None:
    state = TravelState(
        interests=["探险"],
        emotion=EmotionState(label="anxious"),
    )

    result = check_slots(state)

    assert "焦虑状态下高风险活动可能不合适" in result.conflicts


def test_complete_normal_state_has_no_missing_slots_or_conflicts() -> None:
    state = TravelState(
        travel_date="周六",
        budget_yuan=500,
        companions=["朋友"],
        interests=["海边"],
        emotion=EmotionState(label="relaxed"),
    )

    result = check_slots(state)

    assert result.missing_slots == []
    assert result.conflicts == []


def test_check_slots_returns_same_state_instance() -> None:
    state = TravelState()

    result = check_slots(state)

    assert result is state


def test_check_slots_recomputes_and_clears_stale_results() -> None:
    state = TravelState(
        travel_date="周六",
        budget_yuan=500,
        companions=["朋友"],
        missing_slots=["旧缺失项"],
        conflicts=["旧冲突"],
    )

    result = check_slots(state)

    assert result.missing_slots == []
    assert result.conflicts == []
