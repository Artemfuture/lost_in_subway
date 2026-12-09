"""Build deterministic synthetic episodes; station snapshot is external, items are fictional."""

import argparse
import json
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser()
parser.add_argument(
    "--stations-source",
    type=Path,
    help="Optional HH API response JSON; otherwise reuse committed snapshot",
)
args = parser.parse_args()
source = (
    json.loads(args.stations_source.read_text(encoding="utf-8-sig"))
    if args.stations_source
    else None
)
stations = []
for line in source["lines"] if source else []:
    ordered = sorted(line["stations"], key=lambda x: x["order"])
    ring = "кольц" in line["name"].lower() or line["name"] == "МЦК"
    for i, s in enumerate(ordered):
        stations.append(
            {
                "id": s["id"],
                "name": s["name"],
                "line_id": line["id"],
                "line_name": line["name"],
                "line_color": s["line"]["hex_color"],
                "order": s["order"],
                "terminal": not ring and i in {0, len(ordered) - 1},
            }
        )
if not source:
    stations = json.loads((ROOT / "data/stations.json").read_text(encoding="utf-8"))["stations"]
assert len({s["id"] for s in stations}) == len(stations)


def sid(name, line="1"):
    return next(s["id"] for s in stations if s["name"] == name and s["line_id"] == line)


terminal = next(s["id"] for s in stations if s["line_id"] == "1" and s["order"] == 0)
origin = sid("Сокольники")
items = []


def add(code, title, description, station, control, status="available", found="2026-12-02"):
    items.append(
        {
            "code": code,
            "title": title,
            "description": description,
            "station_id": station,
            "found_date": found,
            "storage_location": "Демонстрационное хранилище №1",
            "control_details": control,
            "status": status,
        }
    )


add(
    "M-001",
    "Рюкзак с лисой",
    "Рюкзак чёрного цвета. На переднем кармане оранжевая нашивка в форме лисы. Серые молнии, один боковой карман.",
    terminal,
    "Внутри вымышленная бирка DEMO-FOX-614. Проверяется только сотрудником.",
)
add(
    "M-002",
    "Термос с горами",
    "Жёлтый металлический термос с рисунком гор и чёрной завинчивающейся крышкой.",
    sid("Комсомольская"),
    "Под крышкой вымышленная гравировка DEMO-ALP-275.",
)
add(
    "M-003",
    "Кошелёк с ласточкой",
    "Зелёный небольшой кошелёк на молнии. Снаружи вышита ласточка, внутри отделение для монет.",
    sid("Парк культуры"),
    "Внутри бумажная синтетическая карточка DEMO-SWALLOW-83.",
)
add(
    "M-004",
    "Ключи с красной лентой",
    "Связка из трёх ключей. На кольце красная тканевая лента и маленький брелок в форме маяка.",
    sid("Лубянка"),
    "На обратной стороне брелока вымышленный номер DEMO-LIGHT-19.",
)
add(
    "M-005",
    "Наушники с карпом",
    "Белые беспроводные наушники в синем чехле. На чехле рисунок рыбы кои.",
    sid("Университет"),
    "Внутренний вымышленный серийный номер DEMO-KOI-926.",
)
add(
    "M-006",
    "Зонт в полоску",
    "Складной зонт с фиолетовыми и белыми полосами, деревянная ручка с ремешком.",
    sid("Сокольники"),
    "Внутри ручки вымышленная метка DEMO-RAIN-57.",
)
add(
    "M-007",
    "Выданный рюкзак",
    "Чёрный рюкзак с нашивкой лисы, серые молнии.",
    origin,
    "Вымышленная метка DEMO-ISSUED.",
    status="issued",
)
add(
    "M-008",
    "Рюкзак, найденный раньше",
    "Чёрный рюкзак с рисунком лисы на переднем кармане.",
    origin,
    "Вымышленная метка DEMO-EARLY.",
    found="2026-11-15",
)
add(
    "M-009",
    "Рюкзак с неизвестной датой находки",
    "Синий рюкзак с белой полосой и жёлтой пуговицей.",
    terminal,
    "Вымышленная метка DEMO-UNKNOWN.",
    found=None,
)
templates = [
    ("Рюкзак", "рюкзак с квадратным передним карманом"),
    ("Зонт", "складной зонт с пластиковой ручкой"),
    ("Термос", "термос с однотонной крышкой"),
    ("Сумка", "спортивная сумка с двумя ручками"),
    ("Шарф", "вязаный шарф с бахромой"),
    ("Перчатки", "пара шерстяных перчаток"),
    ("Книга", "книга в мягкой обложке о путешествиях"),
    ("Бутылка", "бутылка для воды с петлёй на крышке"),
    ("Очки", "очки в твёрдом футляре"),
    ("Кошелёк", "кошелёк с кнопкой"),
    ("Телефон", "телефон в прозрачном чехле"),
    ("Наушники", "проводные наушники с тканевым мешочком"),
]
colors = ["Красный", "Синий", "Серый", "Зелёный", "Белый", "Бежевый", "Чёрный"]
for i in range(10, 161):
    title, desc = templates[(i - 10) % len(templates)]
    color = colors[(i * 3) % len(colors)]
    s = stations[(i * 13) % len(stations)]["id"]
    add(
        f"M-{i:03}",
        f"{title}, пример {i}",
        f"{color} {desc}. Синтетический предмет из серии {i % 17 + 1}.",
        s,
        f"Контрольная вымышленная метка DEMO-{i:04}.",
        found=f"2026-12-{i % 5 + 1:02}",
    )
cases = [
    (
        "terminal",
        "Потеряла чёрный рюкзак с оранжевой лисой на кармане, молнии серые.",
        "M-001",
        origin,
        "heldout",
    ),
    (
        "semantic",
        "Жёлтая ёмкость, чтобы чай оставался горячим, с изображением гор и чёрной крышкой.",
        "M-002",
        origin,
        "heldout",
    ),
    (
        "wallet",
        "Маленький зелёный кошелёк, вышита птица ласточка, есть карман для монет.",
        "M-003",
        origin,
        "heldout",
    ),
    (
        "keys",
        "Три ключа на кольце, красная ленточка и маяк на брелоке.",
        "M-004",
        origin,
        "heldout",
    ),
    (
        "headphones",
        "Белые беспроводные наушники, синий чехол с рыбкой кои.",
        "M-005",
        origin,
        "heldout",
    ),
    (
        "umbrella",
        "Фиолетово-белый полосатый складной зонт, деревянная ручка.",
        "M-006",
        origin,
        "heldout",
    ),
    (
        "unknown_date",
        "Синий рюкзак с белой полосой и жёлтой пуговицей.",
        "M-009",
        origin,
        "heldout",
    ),
    ("no_match", "Футляр от скрипки с наклейкой созвездия Ориона.", None, origin, "heldout"),
    (
        "no_match_2",
        "Красный чемодан на четырёх колёсах с наклейкой вулкана.",
        None,
        origin,
        "heldout",
    ),
    ("dev_lexical", items[9]["description"], "M-010", items[9]["station_id"], "dev"),
]
data = ROOT / "data"
data.mkdir(exist_ok=True)
if source:
    (data / "stations.json").write_text(
        json.dumps(
            {
                "source": "https://api.hh.ru/metro/1",
                "retrieved_at": datetime.now(UTC).isoformat(),
                "coverage": "Снимок справочника HH API для Москвы, включая метро/МЦК/МЦД. Не оперативный реестр перевозчика; возможны пропуски и исторические записи. Число записей не является числом действующих станций метро.",
                "stations": stations,
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
(data / "items.json").write_text(
    json.dumps({"synthetic": True, "items": items}, ensure_ascii=False, indent=2) + "\n",
    encoding="utf-8",
)
(data / "evaluation.json").write_text(
    json.dumps(
        {
            "synthetic": True,
            "note": "Авторские сценарии, не независимая оценка реальных данных. Эпизоды heldout не используются для настройки; изменения после просмотра фиксируются.",
            "cases": [
                {
                    "id": k,
                    "description": d,
                    "expected_code": e,
                    "station_id": s,
                    "lost_from": "2026-12-01",
                    "lost_to": "2026-12-01",
                    "split": split,
                }
                for k, d, e, s, split in cases
            ],
        },
        ensure_ascii=False,
        indent=2,
    )
    + "\n",
    encoding="utf-8",
)
print(
    f"Generated {len(stations)} station entries, {len(items)} synthetic items, {len(cases)} control cases"
)
