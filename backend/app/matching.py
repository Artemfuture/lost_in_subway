"""Conservative relevance gate, RRF and bounded soft date/location signals."""

import re
from datetime import date

CATEGORIES = {
    "backpack": ("рюкзак", "ранец"),
    "umbrella": ("зонт",),
    "thermos": ("термос", "термокруж"),
    "phone": ("телефон", "смартфон", "айфон", "iphone"),
    "wallet": ("кошел", "портмоне"),
    "keys": ("ключ",),
    "headphones": ("наушник", "airpods"),
    "bag": ("сумк", "шоппер"),
    "glasses": ("очк",),
    "violin_case": ("скрип",),
    "scarf": ("шарф",),
    "gloves": ("перчат", "вареж"),
    "book": ("книг", "учебник"),
    "laptop": ("ноутбук", "макбук", "macbook"),
    "bottle": ("бутыл",),
    "suitcase": ("чемодан",),
}
COLORS = {
    "black": "черн",
    "blue": "син",
    "red": "красн",
    "green": "зелен",
    "white": "бел",
    "yellow": "желт",
    "gray": "сер",
    "pink": "розов",
    "orange": "оранж",
    "purple": "фиолет",
    "beige": "беж",
}
STOP = {
    "с",
    "со",
    "в",
    "на",
    "у",
    "и",
    "а",
    "не",
    "но",
    "для",
    "от",
    "из",
    "он",
    "она",
    "был",
    "была",
    "потерял",
    "потеряла",
    "нашел",
    "найден",
    "найдена",
    "метро",
    "станции",
    "цвета",
    "цвет",
    "мой",
    "моя",
}


def words(text):
    return re.findall(r"[a-zа-я0-9]+", text.lower().replace("ё", "е"))


def features(text):
    tokens = words(text)
    positive = []
    negative = []
    for i, token in enumerate(tokens):
        (negative if i and tokens[i - 1] in {"не", "без"} else positive).append(token)
    categories = {
        key
        for key, stems in CATEGORIES.items()
        if any(t.startswith(s) for t in positive for s in stems)
    }
    excluded = {
        key
        for key, stems in CATEGORIES.items()
        if any(t.startswith(s) for t in negative for s in stems)
    }
    colors = {key for key, stem in COLORS.items() if any(t.startswith(stem) for t in positive)}
    neg_colors = {key for key, stem in COLORS.items() if any(t.startswith(stem) for t in negative)}
    return {
        "categories": categories,
        "excluded_categories": excluded,
        "colors": colors,
        "excluded_colors": neg_colors,
        "tokens": {t for t in positive if t not in STOP and len(t) > 2},
    }


def compatible_date(lost_from: date, found_date: date | None):
    return found_date is None or found_date >= lost_from


def geo_bonus(source, target, stations=None):
    if not source or not target:
        return 0.0
    if source == target:
        return 0.03
    a, b = (stations or {}).get(source), (stations or {}).get(target)
    if a and b and a["line_id"] == b["line_id"]:
        return 0.015 / (1 + abs(a["order"] - b["order"]) / 5)
    return 0.0


def lexical_similarity(left, right):
    a, b = features(left), features(right)
    overlap = sum(any(x[:5] == y[:5] for y in b["tokens"]) for x in a["tokens"])
    return overlap / max(1, len(a["tokens"]))


def rank_candidates(query, items, lexical_ids, dense_ids, cosines, stations=None):
    qf = features(query["description"])
    lr = {key: i + 1 for i, key in enumerate(lexical_ids)}
    dr = {key: i + 1 for i, key in enumerate(dense_ids)}
    result = []
    for item in items:
        key = str(item["id"])
        if key not in lr and key not in dr:
            continue
        if item["status"] != "available" or not compatible_date(
            query["lost_from"], item["found_date"]
        ):
            continue
        f = features(item["description"])
        if qf["excluded_colors"] & f["colors"] or qf["excluded_categories"] & f["categories"]:
            continue
        if (
            len(qf["categories"]) == 1
            and len(f["categories"]) == 1
            and not qf["categories"] & f["categories"]
        ):
            continue
        lexical = lexical_similarity(query["description"], item["description"])
        cosine = cosines.get(key)
        if lexical < 0.18 and (cosine is None or cosine < 0.82):
            continue
        rrf = (
            (1 / (60 + lr[key]) if key in lr else 0) + (1 / (60 + dr[key]) if key in dr else 0)
        ) * 30.5
        reasons = []
        differences = []
        if lexical >= 0.18:
            reasons.append("Совпадают слова или признаки описания")
        if cosine is not None:
            reasons.append("Учтена смысловая близость описаний")
        if qf["colors"] and f["colors"] and not qf["colors"] & f["colors"]:
            rrf -= 0.12
            differences.append("Различается указанный цвет")
        if query.get("station_id") and item.get("station_id"):
            if query["station_id"] == item["station_id"]:
                reasons.append("Совпадает станция потери и обнаружения")
            else:
                reasons.append("Обнаружена на другой станции: это не исключает совпадение")
        else:
            reasons.append("Место известно не полностью")
        location = geo_bonus(query.get("station_id"), item.get("station_id"), stations)
        days = (item["found_date"] - query["lost_from"]).days if item["found_date"] else None
        time_bonus = 0.025 / (1 + days / 7) if days is not None else 0
        result.append(
            {
                "id": key,
                "rank_score": round(max(0, rrf + location + time_bonus), 6),
                "lexical_score": round(lexical, 4),
                "cosine": round(cosine, 5) if cosine is not None else None,
                "reasons": reasons,
                "differences": differences,
            }
        )
    return sorted(result, key=lambda x: (-x["rank_score"], x["id"]))[:10]
