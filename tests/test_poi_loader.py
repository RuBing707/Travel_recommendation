import json
from pathlib import Path
from typing import Any

import pytest

from travel_recommender.services import poi_loader


def test_load_pois_returns_20_records() -> None:
    pois = poi_loader.load_pois()

    assert len(pois) == 20
    assert all(isinstance(poi, dict) for poi in pois)


def test_loaded_pois_contain_all_required_fields() -> None:
    for poi in poi_loader.load_pois():
        assert poi_loader.REQUIRED_POI_FIELDS <= poi.keys()


def test_loaded_poi_categories_use_closed_values() -> None:
    allowed_categories = poi_loader.ALLOWED_SCALAR_VALUES["category"]

    assert all(poi["category"] in allowed_categories for poi in poi_loader.load_pois())


def test_loaded_poi_scores_are_normalized() -> None:
    for poi in poi_loader.load_pois():
        for field in poi_loader.SCORE_FIELDS:
            assert 0.0 <= poi[field] <= 1.0


def test_load_pois_reports_missing_file(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    missing_path = tmp_path / "missing.json"
    monkeypatch.setattr(poi_loader, "POI_DATA_PATH", missing_path)

    with pytest.raises(FileNotFoundError, match="POI data file not found"):
        poi_loader.load_pois()


def test_load_pois_reports_invalid_category(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    dataset_path = _write_modified_dataset(
        monkeypatch,
        tmp_path,
        lambda pois: pois[0].__setitem__("category", "其他"),
    )

    assert dataset_path.exists()
    with pytest.raises(ValueError, match="POI dl_001: invalid value for field 'category'"):
        poi_loader.load_pois()


def test_load_pois_reports_out_of_range_score(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _write_modified_dataset(
        monkeypatch,
        tmp_path,
        lambda pois: pois[0].__setitem__("rest_score", 1.1),
    )

    with pytest.raises(ValueError, match="POI dl_001: field 'rest_score' must be within"):
        poi_loader.load_pois()


def test_load_pois_reports_empty_required_field(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _write_modified_dataset(
        monkeypatch,
        tmp_path,
        lambda pois: pois[0].__setitem__("name", ""),
    )

    with pytest.raises(ValueError, match="POI dl_001: required field 'name' is empty"):
        poi_loader.load_pois()


def _write_modified_dataset(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    mutate: Any,
) -> Path:
    pois = json.loads(poi_loader.POI_DATA_PATH.read_text(encoding="utf-8"))
    mutate(pois)

    dataset_path = tmp_path / "pois.json"
    dataset_path.write_text(json.dumps(pois, ensure_ascii=False), encoding="utf-8")
    monkeypatch.setattr(poi_loader, "POI_DATA_PATH", dataset_path)
    return dataset_path
