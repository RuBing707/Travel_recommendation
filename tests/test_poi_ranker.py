import pytest

from travel_recommender.models import (
    EmotionState,
    PreferenceObservation,
    TravelState,
)
from travel_recommender.services.poi_loader import load_pois
from travel_recommender.services.poi_ranker import rank_candidates


RANKING_FIELDS = {
    "score_total",
    "score_interest",
    "score_penalty",
    "score_need",
    "score_history",
    "matched_reasons",
    "penalty_reasons",
}


def test_default_state_scores_all_pois_without_error() -> None:
    pois = load_pois()

    ranked = rank_candidates(TravelState(), pois)

    assert len(ranked) == 20
    assert [poi["id"] for poi in ranked] == [poi["id"] for poi in pois]
    assert all(isinstance(poi["_ranking"]["score_total"], float) for poi in ranked)


def test_seaside_interest_moves_matching_pois_up() -> None:
    ranked = rank_candidates(TravelState(interests=["海边"]), load_pois())

    seaside = _ranked_poi(ranked, "dl_001")
    museum = _ranked_poi(ranked, "dl_009")

    assert seaside["_ranking"]["score_interest"] == pytest.approx(1.0)
    assert museum["_ranking"]["score_interest"] == pytest.approx(0.0)
    assert _position(ranked, "dl_001") < _position(ranked, "dl_009")


def test_indoor_interest_matches_indoor_outdoor_field() -> None:
    ranked = rank_candidates(TravelState(interests=["室内"]), load_pois())

    museum = _ranked_poi(ranked, "dl_009")
    outdoor_square = _ranked_poi(ranked, "dl_001")

    assert museum["_ranking"]["score_interest"] == pytest.approx(1.0)
    assert outdoor_square["_ranking"]["score_interest"] == pytest.approx(0.0)
    assert any(
        "室内外属性" in reason
        for reason in museum["_ranking"]["matched_reasons"]
    )


def test_outdoor_dislike_matches_indoor_outdoor_field() -> None:
    ranked = rank_candidates(TravelState(dislikes=["室外"]), load_pois())

    outdoor_square = _ranked_poi(ranked, "dl_001")
    museum = _ranked_poi(ranked, "dl_009")

    assert outdoor_square["_ranking"]["score_penalty"] < 0
    assert museum["_ranking"]["score_penalty"] == pytest.approx(0.0)


def test_queue_dislike_moves_queue_risk_pois_down() -> None:
    ranked = rank_candidates(TravelState(dislikes=["排队"]), load_pois())

    queue_risk = _ranked_poi(ranked, "dl_001")
    quiet_cafe = _ranked_poi(ranked, "dl_019")

    assert queue_risk["_ranking"]["score_penalty"] == pytest.approx(-1.0)
    assert quiet_cafe["_ranking"]["score_penalty"] == pytest.approx(0.0)
    assert _position(ranked, "dl_001") > _position(ranked, "dl_019")


def test_tired_needs_prioritize_low_demand_high_rest_poi() -> None:
    state = _tired_state()

    ranked = rank_candidates(state, load_pois())

    assert ranked[0]["id"] == "dl_019"
    assert ranked[0]["name"] == "民主广场咖啡街"
    assert ranked[0]["_ranking"]["score_need"] > 0.9


def test_relax_interest_uses_physical_demand_and_rest_scores() -> None:
    ranked = rank_candidates(TravelState(interests=["休息友好"]), load_pois())

    cafe = _ranked_poi(ranked, "dl_019")
    lookout = _ranked_poi(ranked, "dl_005")

    assert cafe["_ranking"]["score_interest"] > lookout["_ranking"][
        "score_interest"
    ]
    assert _position(ranked, "dl_019") < _position(ranked, "dl_005")
    assert any(
        "数值属性" in reason for reason in cafe["_ranking"]["matched_reasons"]
    )


def test_explicit_slow_constraints_affect_need_score_with_excited_emotion() -> None:
    state = TravelState(
        emotion=EmotionState(label="excited"),
        hard_constraints=["慢节奏", "多休息点"],
    )

    ranked = rank_candidates(state, load_pois())
    cafe = _ranked_poi(ranked, "dl_019")
    lookout = _ranked_poi(ranked, "dl_005")

    assert cafe["_ranking"]["score_need"] > lookout["_ranking"]["score_need"]


def test_tired_needs_change_ranking_compared_with_no_implicit_needs() -> None:
    tired_state = _tired_state()
    no_need_state = tired_state.model_copy(
        update={"emotion": None, "implicit_needs": []}
    )

    tired_ranked = rank_candidates(tired_state, load_pois())
    no_need_ranked = rank_candidates(no_need_state, load_pois())

    assert [poi["id"] for poi in tired_ranked[:5]] != [
        poi["id"] for poi in no_need_ranked[:5]
    ]
    assert _position(tired_ranked, "dl_019") < _position(no_need_ranked, "dl_019")


def test_excited_label_without_llm_needs_still_produces_positive_ranking() -> None:
    state = TravelState(
        emotion=EmotionState(label="excited", inferred_needs=[]),
    )

    ranked = rank_candidates(state, load_pois())

    assert ranked[0]["_ranking"]["score_total"] > 0
    assert ranked[0]["_ranking"]["score_need"] > 0
    assert any(
        "丰富体验" in reason or "新鲜感" in reason or "可多安排" in reason
        for reason in ranked[0]["_ranking"]["matched_reasons"]
    )


def test_interest_and_dislike_both_affect_same_poi() -> None:
    state = TravelState(interests=["海边"], dislikes=["排队"])

    ranked = rank_candidates(state, load_pois())
    xinghai_square = _ranked_poi(ranked, "dl_001")

    assert xinghai_square["_ranking"]["score_interest"] > 0
    assert xinghai_square["_ranking"]["score_penalty"] < 0
    assert xinghai_square["_ranking"]["matched_reasons"]
    assert xinghai_square["_ranking"]["penalty_reasons"]


def test_history_preference_changes_matching_poi_score() -> None:
    state = TravelState(
        soft_preferences=[
            PreferenceObservation(
                target="咖啡休息", sentiment="positive", strength=0.8
            )
        ]
    )

    ranked = rank_candidates(state, load_pois())
    cafe = _ranked_poi(ranked, "dl_019")
    square = _ranked_poi(ranked, "dl_001")

    assert cafe["_ranking"]["score_history"] == pytest.approx(0.192)
    assert square["_ranking"]["score_history"] == pytest.approx(0.0)


def test_empty_candidates_returns_empty_list() -> None:
    assert rank_candidates(TravelState(), []) == []


def test_each_result_contains_complete_ranking_metadata() -> None:
    pois = load_pois()

    ranked = rank_candidates(_tired_state(), pois)

    assert all(set(poi["_ranking"]) == RANKING_FIELDS for poi in ranked)
    assert all(isinstance(poi["_ranking"]["matched_reasons"], list) for poi in ranked)
    assert all(isinstance(poi["_ranking"]["penalty_reasons"], list) for poi in ranked)
    assert all("_ranking" not in poi for poi in pois)


def _tired_state() -> TravelState:
    emotion = EmotionState(
        label="tired",
        inferred_needs=["少走路", "慢节奏", "多休息点"],
    )
    return TravelState(emotion=emotion)


def _ranked_poi(ranked: list[dict], poi_id: str) -> dict:
    return next(poi for poi in ranked if poi["id"] == poi_id)


def _position(ranked: list[dict], poi_id: str) -> int:
    return next(index for index, poi in enumerate(ranked) if poi["id"] == poi_id)
