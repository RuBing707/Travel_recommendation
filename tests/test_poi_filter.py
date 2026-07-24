from travel_recommender.models import PreferenceObservation, TravelState, UpdateOperation
from travel_recommender.services.poi_filter import _match_token, filter_candidates
from travel_recommender.services.poi_loader import load_pois


def test_default_dalian_state_keeps_all_pois() -> None:
    pois = load_pois()

    candidates, filtered_reasons = filter_candidates(TravelState(), pois)

    assert len(candidates) == 20
    assert filtered_reasons == {}


def test_no_outdoor_constraint_filters_outdoor_pois() -> None:
    pois = load_pois()
    state = TravelState(hard_constraints=["不想室外"])

    candidates, filtered_reasons = filter_candidates(state, pois)

    assert all(poi["indoor_outdoor"] != "室外" for poi in candidates)
    assert all("硬约束：不想室外" in reasons for reasons in filtered_reasons.values())


def test_no_shopping_constraint_filters_shopping_pois() -> None:
    pois = load_pois()
    state = TravelState(hard_constraints=["不想购物"])

    candidates, filtered_reasons = filter_candidates(state, pois)

    assert all(
        poi["activity_type"] != "购物逛街" and "购物" not in poi["tags"]
        for poi in candidates
    )
    assert "dl_007" in filtered_reasons
    assert "dl_016" in filtered_reasons
    assert "dl_017" in filtered_reasons


def test_strong_reject_filters_matching_poi() -> None:
    pois = load_pois()
    state = TravelState(
        soft_preferences=[
            PreferenceObservation(
                target="星海广场",
                operation=UpdateOperation.REJECT,
                sentiment="negative",
                strength=0.9,
            )
        ]
    )

    candidates, filtered_reasons = filter_candidates(state, pois)

    assert all(poi["id"] != "dl_001" for poi in candidates)
    assert filtered_reasons["dl_001"] == ["强拒绝：星海广场"]


def test_weak_reject_does_not_filter_poi() -> None:
    pois = load_pois()
    state = TravelState(
        soft_preferences=[
            PreferenceObservation(
                target="星海广场",
                operation=UpdateOperation.REJECT,
                sentiment="negative",
                strength=0.5,
            )
        ]
    )

    candidates, filtered_reasons = filter_candidates(state, pois)

    assert len(candidates) == 20
    assert filtered_reasons == {}


def test_unknown_observation_does_not_filter_poi() -> None:
    pois = load_pois()
    state = TravelState(
        soft_preferences=[
            PreferenceObservation(
                target="星海广场",
                operation=UpdateOperation.REJECT,
                sentiment="unknown",
                strength=1.0,
            )
        ]
    )

    candidates, filtered_reasons = filter_candidates(state, pois)

    assert len(candidates) == 20
    assert filtered_reasons == {}


def test_sun_avoidance_constraint_filters_matching_pois() -> None:
    pois = load_pois()
    state = TravelState(hard_constraints=["怕晒"])

    candidates, filtered_reasons = filter_candidates(state, pois)

    expected_ids = {poi["id"] for poi in pois if "怕晒" in poi["avoid_when"]}
    filtered_ids = set(filtered_reasons)

    assert filtered_ids == expected_ids
    assert not expected_ids.intersection({poi["id"] for poi in candidates})


def test_seaside_synonym_matches_seaside_walk_activity() -> None:
    poi = next(poi for poi in load_pois() if poi["id"] == "dl_002")

    assert _match_token("海边", poi)


def test_unsupported_city_filters_all_dalian_pois() -> None:
    pois = load_pois()
    state = TravelState.model_construct(city="北京")

    candidates, filtered_reasons = filter_candidates(state, pois)

    assert candidates == []
    assert set(filtered_reasons) == {poi["id"] for poi in pois}
    assert all(
        any("城市不匹配" in reason for reason in reasons)
        for reasons in filtered_reasons.values()
    )
