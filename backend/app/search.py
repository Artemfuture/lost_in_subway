import hashlib
import logging
import time
from functools import lru_cache

from opensearchpy import OpenSearch

from .config import settings

log = logging.getLogger(__name__)


class Search:
    def __init__(self):
        s = settings()
        self.client = OpenSearch(s.opensearch_url, timeout=15, max_retries=2, retry_on_timeout=True)
        self.engine_version = f"e5-small@{s.model_revision[:12]}+rrf-v2"
        self.index = (
            "metro-v2-"
            + hashlib.sha256((s.model_name + "@" + s.model_revision).encode()).hexdigest()[:12]
        )
        self._model = None
        self._vectors = {}
        self._index_ready = False
        self._projection_ready = False
        self.load_seconds = None

    def ensure_index(self):
        if self._index_ready:
            return
        if not self.client.indices.exists(index=self.index):
            self.client.indices.create(
                index=self.index,
                body={
                    "settings": {"index.knn": True, "number_of_shards": 1, "number_of_replicas": 0},
                    "mappings": {
                        "dynamic": "strict",
                        "properties": {
                            "entity_id": {"type": "keyword"},
                            "kind": {"type": "keyword"},
                            "department": {"type": "keyword"},
                            "description": {"type": "text", "analyzer": "russian"},
                            "active": {"type": "boolean"},
                            "version": {"type": "integer"},
                            "found_date": {"type": "date"},
                            "lost_from": {"type": "date"},
                            "embedding": {
                                "type": "knn_vector",
                                "dimension": 384,
                                "method": {
                                    "name": "hnsw",
                                    "engine": "lucene",
                                    "space_type": "cosinesimil",
                                    "parameters": {"ef_construction": 100, "m": 16},
                                },
                            },
                        },
                    },
                },
            )
        self._index_ready = True

    def mark_ready(self):
        self.ensure_index()
        self.client.index(
            index=self.index,
            id="meta:ready",
            body={
                "entity_id": "ready",
                "kind": "meta",
                "department": "system",
                "description": "",
                "active": False,
                "version": 1,
            },
            refresh=True,
        )
        self._projection_ready = True

    def encode(self, texts, role):
        if self._model is None:
            import torch
            from sentence_transformers import SentenceTransformer

            s = settings()
            start = time.perf_counter()
            torch.set_num_threads(2)
            self._model = SentenceTransformer(
                s.model_name,
                revision=s.model_revision,
                cache_folder=s.model_cache,
                device="cpu",
                trust_remote_code=False,
            )
            self._model.max_seq_length = 384
            self.load_seconds = round(time.perf_counter() - start, 3)
            log.info(
                "Embedding model loaded: %s revision=%s seconds=%s",
                s.model_name,
                s.model_revision,
                self.load_seconds,
            )
        keys = [role + ": " + t for t in texts]
        missing = list(dict.fromkeys(k for k in keys if k not in self._vectors))
        if missing:
            vectors = self._model.encode(
                missing, batch_size=12, normalize_embeddings=True, show_progress_bar=False
            )
            self._vectors.update({key: v.tolist() for key, v in zip(missing, vectors, strict=True)})
        result = [self._vectors[key] for key in keys]
        if len(self._vectors) > 2048:
            self._vectors.clear()
        return result

    def index_records(self, kind, records):
        if not records:
            return
        self.ensure_index()
        try:
            vectors = self.encode(
                [r["description"] for r in records], "passage" if kind == "item" else "query"
            )
        except Exception:
            log.exception("Embeddings unavailable; indexing lexical projection only")
            vectors = [None] * len(records)
        body = []
        for r, vector in zip(records, vectors, strict=True):
            doc = {
                "entity_id": str(r["id"]),
                "kind": kind,
                "department": r["department"],
                "description": r["description"],
                "active": r["active"],
                "version": r["version"],
            }
            if vector is not None:
                doc["embedding"] = vector
            for name in ["found_date", "lost_from"]:
                if r.get(name) is not None:
                    doc[name] = r[name].isoformat()
            body.extend(
                [
                    {
                        "index": {
                            "_index": self.index,
                            "_id": kind + ":" + str(r["id"]),
                            "version": r["version"],
                            "version_type": "external_gte",
                        }
                    },
                    doc,
                ]
            )
        response = self.client.bulk(body=body, refresh="wait_for")
        errors = [
            entry
            for entry in response["items"]
            if entry["index"].get("status", 200) >= 300 and entry["index"].get("status") != 409
        ]
        if errors:
            raise RuntimeError(f"Search projection bulk failed: {len(errors)} documents")

    def lookup(
        self, kind, description, department, role="query", min_found_date=None, max_lost_from=None
    ):
        self.ensure_index()
        if not self._projection_ready:
            self._projection_ready = self.client.exists(index=self.index, id="meta:ready")
            if not self._projection_ready:
                raise RuntimeError(
                    "Search projection is not ready; initial reconciliation is required"
                )
        filters = [
            {"term": {"kind": kind}},
            {"term": {"department": department}},
            {"term": {"active": True}},
        ]
        if kind == "item" and min_found_date is not None:
            filters.append(
                {
                    "bool": {
                        "should": [
                            {"range": {"found_date": {"gte": min_found_date.isoformat()}}},
                            {"bool": {"must_not": [{"exists": {"field": "found_date"}}]}},
                        ],
                        "minimum_should_match": 1,
                    }
                }
            )
        if kind == "request" and max_lost_from is not None:
            filters.append({"range": {"lost_from": {"lte": max_lost_from.isoformat()}}})
        lexical = self.client.search(
            index=self.index,
            body={
                "size": 40,
                "_source": ["entity_id"],
                "query": {
                    "bool": {"filter": filters, "must": [{"match": {"description": description}}]}
                },
            },
        )["hits"]["hits"]
        dense = []
        cosines = {}
        mode = "hybrid"
        try:
            vector = self.encode([description], role)[0]
        except Exception:
            log.exception("Embeddings unavailable; lexical degradation is explicit")
            mode = "lexical-degraded"
        else:
            dense = self.client.search(
                index=self.index,
                body={
                    "size": 40,
                    "_source": ["entity_id", "embedding"],
                    "query": {
                        "knn": {
                            "embedding": {
                                "vector": vector,
                                "k": 40,
                                "filter": {"bool": {"filter": filters}},
                            }
                        }
                    },
                },
            )["hits"]["hits"]
            for hit in dense:
                source = hit["_source"]
                cosines[source["entity_id"]] = sum(
                    a * b for a, b in zip(vector, source["embedding"], strict=True)
                )
        return {
            "lexical_ids": [h["_source"]["entity_id"] for h in lexical],
            "dense_ids": [h["_source"]["entity_id"] for h in dense],
            "cosines": cosines,
            "mode": mode,
        }


@lru_cache
def get_search():
    return Search()
