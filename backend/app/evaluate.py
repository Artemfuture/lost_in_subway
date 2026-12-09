import json
import resource
import time
from datetime import date
from pathlib import Path
from statistics import median

from sqlalchemy import select

from .config import settings
from .db import SessionLocal
from .matching import rank_candidates
from .models import FoundItem, Station
from .search import get_search
from .tasks import item_record


def evaluate():
    cases = json.loads((Path(settings().data_dir) / "evaluation.json").read_text(encoding="utf-8"))[
        "cases"
    ]
    with SessionLocal() as db:
        records = [item_record(i) for i in db.scalars(select(FoundItem))]
        codes = {str(i.id): i.code for i in db.scalars(select(FoundItem))}
        stations = {
            s.id: {"line_id": s.line_id, "order": s.order} for s in db.scalars(select(Station))
        }
    search = get_search()
    search.index_records("item", records)
    search.mark_ready()
    results = []
    latencies = []
    for raw in cases:
        query = {**raw, "lost_from": date.fromisoformat(raw["lost_from"])}
        start = time.perf_counter()
        retrieved = search.lookup(
            "item", raw["description"], "demo", min_found_date=query["lost_from"]
        )
        elapsed = round((time.perf_counter() - start) * 1000, 2)
        latencies.append(elapsed)
        hybrid = rank_candidates(
            query,
            records,
            retrieved["lexical_ids"],
            retrieved["dense_ids"],
            retrieved["cosines"],
            stations,
        )
        lexical = rank_candidates(query, records, retrieved["lexical_ids"], [], {}, stations)
        results.append(
            {
                "id": raw["id"],
                "split": raw["split"],
                "expected": raw["expected_code"],
                "hybrid_top5": [codes[x["id"]] for x in hybrid[:5]],
                "lexical_top5": [codes[x["id"]] for x in lexical[:5]],
                "candidates": len(hybrid),
                "mode": retrieved["mode"],
                "lookup_ms": elapsed,
            }
        )
    heldout = [r for r in results if r["split"] == "heldout"]
    positive = [r for r in heldout if r["expected"]]
    negative = [r for r in heldout if not r["expected"]]
    report = {
        "synthetic": True,
        "scope": "Авторские сценарии; не оценка реальных обращений и не нагрузочное испытание. Retrieval timing includes two OpenSearch requests and query embedding, excludes browser/API/queue.",
        "model": settings().model_name,
        "revision": settings().model_revision,
        "load_seconds": search.load_seconds,
        "peak_process_rss_mb": round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1),
        "heldout_positive": len(positive),
        "heldout_negative": len(negative),
        "hybrid_recall_at_5": sum(r["expected"] in r["hybrid_top5"] for r in positive)
        / len(positive),
        "lexical_recall_at_5": sum(r["expected"] in r["lexical_top5"] for r in positive)
        / len(positive),
        "negative_empty": sum(not r["hybrid_top5"] for r in negative),
        "median_lookup_ms": round(median(latencies), 2),
        "results": results,
    }
    return report


if __name__ == "__main__":
    print(json.dumps(evaluate(), ensure_ascii=False, indent=2))
