from datetime import date

from app.matching import compatible_date, features, geo_bonus, rank_candidates


def test_other_station_and_terminal_are_never_filtered():
    query = {
        "description": "Чёрный рюкзак с нашивкой лисы",
        "lost_from": date(2026, 12, 1),
        "station_id": "a",
    }
    items = [
        {
            "id": "terminal",
            "description": "Чёрный рюкзак, оранжевая лиса на кармане",
            "found_date": date(2026, 12, 2),
            "station_id": "z",
            "status": "available",
        },
        {
            "id": "near",
            "description": "Красный зонт",
            "found_date": date(2026, 12, 2),
            "station_id": "a",
            "status": "available",
        },
    ]
    result = rank_candidates(
        query, items, ["terminal", "near"], ["terminal", "near"], {"terminal": 0.88, "near": 0.71}
    )
    assert [r["id"] for r in result] == ["terminal"]
    assert "другой станции" in " ".join(result[0]["reasons"])


def test_geo_bonus_is_small_and_unknown_is_neutral():
    stations = {"a": {"line_id": "1", "order": 1}, "z": {"line_id": "1", "order": 20}}
    assert 0 <= geo_bonus("a", "z", stations) <= 0.03
    assert geo_bonus(None, "z", stations) == 0
    assert geo_bonus("a", "a", stations) <= 0.03


def test_negated_color_is_not_positive_feature():
    f = features("Рюкзак не чёрный, а синий")
    assert "black" not in f["colors"]
    assert "blue" in f["colors"]
    assert "black" in f["excluded_colors"]


def test_unknown_found_date_uses_no_registration_date_cutoff():
    assert compatible_date(date(2026, 12, 1), None)
    assert not compatible_date(date(2026, 12, 1), date(2026, 11, 30))


def test_issued_item_and_negated_feature_are_excluded():
    q = {
        "description": "Синий рюкзак, не чёрный",
        "lost_from": date(2026, 12, 1),
        "station_id": None,
    }
    items = [
        {
            "id": "old",
            "description": "Синий рюкзак",
            "found_date": None,
            "station_id": None,
            "status": "issued",
        },
        {
            "id": "black",
            "description": "Чёрный рюкзак",
            "found_date": None,
            "station_id": None,
            "status": "available",
        },
    ]
    assert rank_candidates(q, items, ["old", "black"], [], {}) == []


def test_location_does_not_make_unrelated_item_relevant():
    q = {"description": "Футляр для скрипки", "lost_from": date(2026, 12, 1), "station_id": "a"}
    item = {
        "id": "x",
        "description": "Жёлтый термос с рисунком гор",
        "found_date": None,
        "station_id": "a",
        "status": "available",
    }
    assert rank_candidates(q, [item], ["x"], ["x"], {"x": 0.70}) == []
