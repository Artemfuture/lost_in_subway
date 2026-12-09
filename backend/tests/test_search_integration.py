"""Real OpenSearch; deterministic vectors isolate date eligibility from model quality."""

import uuid
from datetime import date

import pytest

from app.search import Search


@pytest.fixture
def search(monkeypatch):
    s = Search()
    s.index = "metro-test-" + uuid.uuid4().hex

    def vectors(texts, role):
        return [
            ([0.9, 0.435889894] + [0.0] * 382) if "поздняя" in t else ([1.0] + [0.0] * 383)
            for t in texts
        ]

    monkeypatch.setattr(s, "encode", vectors)
    yield s
    if s.client.indices.exists(index=s.index):
        assert s.index.startswith("metro-test-")
        s.client.indices.delete(index=s.index)


def record(id, kind="item", **extra):
    return {
        "id": id,
        "description": "Чёрный рюкзак с лисой",
        "department": "demo",
        "active": True,
        "version": 1,
        **extra,
    }


def test_date_filter_applies_before_top_k_and_keeps_unknown(search):
    rows = [record("old-" + str(i), found_date=date(2026, 11, 1)) for i in range(45)]
    rows += [
        record(
            "valid", description="Рюкзак с лисой, поздняя находка", found_date=date(2026, 12, 2)
        ),
        record("unknown", found_date=None),
    ]
    search.index_records("item", rows)
    search.mark_ready()
    result = search.lookup(
        "item", "Чёрный рюкзак с лисой", "demo", min_found_date=date(2026, 12, 1)
    )
    assert set(result["lexical_ids"]) == {"valid", "unknown"}
    assert set(result["dense_ids"]) == {"valid", "unknown"}


def test_reverse_lookup_excludes_requests_after_known_found_date(search):
    rows = [record("future-" + str(i), lost_from=date(2026, 12, 5)) for i in range(45)]
    rows.append(
        record("valid", description="Рюкзак с лисой, поздняя заявка", lost_from=date(2026, 12, 1))
    )
    search.index_records("request", rows)
    search.mark_ready()
    result = search.lookup(
        "request", "Чёрный рюкзак с лисой", "demo", role="passage", max_lost_from=date(2026, 12, 3)
    )
    assert result["lexical_ids"] == ["valid"] and result["dense_ids"] == ["valid"]


def test_uninitialized_projection_is_not_empty_success(search):
    search.ensure_index()
    with pytest.raises(RuntimeError, match="not ready"):
        search.lookup("item", "Рюкзак с лисой", "demo")
