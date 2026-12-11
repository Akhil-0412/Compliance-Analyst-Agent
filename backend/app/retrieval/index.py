"""
Hybrid clause retrieval: BM25 (exact legal vocabulary) + dense embeddings (meaning),
fused with Reciprocal Rank Fusion together with the expert topic rules.

Built once per process and reused for every request. Embeddings come from a small
ONNX model via fastembed (no PyTorch) and are cached on disk keyed by corpus hash,
so a warm start costs milliseconds. If the model cannot be loaded (offline, or
DENSE_RETRIEVAL=false) the index degrades to BM25 + rules rather than failing.
"""
from __future__ import annotations

import hashlib
import logging
import re
import threading
from dataclasses import dataclass

import numpy as np
from rank_bm25 import BM25Okapi

from app.config import settings
from app.retrieval.corpus import Clause, Corpus

log = logging.getLogger(__name__)

# Tuned on tests/test_retrieval.py: a smaller k than the textbook 60 lets a confident
# top hit from one ranker beat mid-rank agreement, which matters because BM25 is noisy
# on boilerplate legal phrasing ("personal data" appears in almost every clause).
RRF_K = 20
RANK_DEPTH = 30

_DEFINED_TERM = re.compile(r"^[‘'\"“]([^’'\"”]{3,60})[’'\"”]\s+(?:means|has the meaning)", re.I)

_STOPWORDS = frozenset(
    "a an and are as at be been but by can could do does for from had has have how i if in into is it its "
    "may might must my no not of on or our shall should so such that the their them then there these they "
    "this those to under was we were what when where which who whom why will with would you your".split()
)


def tokenize(text: str) -> list[str]:
    tokens = re.findall(r"[a-z0-9]+(?:\.[0-9]+)*", text.lower())
    return [_stem(t) for t in tokens if t not in _STOPWORDS and len(t) > 1]


def _stem(token: str) -> str:
    for suffix in ("ations", "ation", "ings", "ing", "ies", "ed", "es", "s"):
        if len(token) > len(suffix) + 3 and token.endswith(suffix):
            return token[: -len(suffix)] + ("y" if suffix == "ies" else "")
    return token


class Embedder:
    """Thin wrapper around fastembed so tests can substitute a fake."""

    def __init__(self, model_name: str):
        from fastembed import TextEmbedding

        self.model_name = model_name
        self._model = TextEmbedding(model_name=model_name, cache_dir=str(settings.cache_dir / "models"))

    def embed(self, texts: list[str]) -> np.ndarray:
        vectors = np.asarray(list(self._model.embed(texts, batch_size=64)), dtype=np.float32)
        return vectors / np.clip(np.linalg.norm(vectors, axis=1, keepdims=True), 1e-9, None)

    def embed_query(self, text: str) -> np.ndarray:
        vector = np.asarray(next(iter(self._model.query_embed(text))), dtype=np.float32)
        return vector / max(float(np.linalg.norm(vector)), 1e-9)


@dataclass(frozen=True)
class ClauseHit:
    clause: Clause
    score: float


class HybridIndex:
    def __init__(self, corpus: Corpus, embedder: Embedder | None = None):
        self.corpus = corpus
        self.clauses = corpus.clauses
        self.documents = [self._document(c) for c in self.clauses]
        self.bm25 = BM25Okapi([tokenize(d) for d in self.documents])
        self.embedder = embedder
        self.vectors = self._load_vectors() if embedder else None

    @property
    def dense(self) -> bool:
        return self.vectors is not None

    def _document(self, clause: Clause) -> str:
        article = self.corpus.articles[clause.article_id]
        return f"{self.corpus.label(article.id)} {article.title}. {clause.text}"

    def _load_vectors(self) -> np.ndarray | None:
        digest = hashlib.sha1(("\n".join(self.documents) + self.embedder.model_name).encode()).hexdigest()[:16]
        path = settings.cache_dir / f"{self.corpus.domain.value.lower()}-{digest}.npy"
        try:
            if path.exists():
                vectors = np.load(path)
                if vectors.shape[0] == len(self.documents):
                    return vectors
            vectors = self.embedder.embed(self.documents)
            path.parent.mkdir(parents=True, exist_ok=True)
            np.save(path, vectors)
            return vectors
        except Exception as exc:  # pragma: no cover - depends on environment
            log.warning("Dense vectors unavailable for %s (%s); using BM25 only", self.corpus.domain.value, exc)
            return None

    def search(self, query: str, rule_articles: list[str], top_articles: int) -> list[tuple[str, list[ClauseHit]]]:
        """
        Returns [(article_id, clause_hits_best_first)] for the top articles.

        Articles are ranked by RRF over three rankers: BM25 and dense similarity (via
        each article's best clause) and the expert topic rules. Within an article,
        clauses are ordered so a definition of a term the user mentioned comes first.
        """
        bm25_scores = self.bm25.get_scores(tokenize(query))
        sims = self.vectors @ self.embedder.embed_query(query) if self.dense else np.zeros(len(self.clauses))

        clause_rrf: dict[int, float] = {}
        rankings = [np.argsort(-bm25_scores)[:RANK_DEPTH]]
        if self.dense:
            rankings.append(np.argsort(-sims)[:RANK_DEPTH])
        for ranking in rankings:
            for rank, idx in enumerate(ranking):
                clause_rrf[int(idx)] = clause_rrf.get(int(idx), 0.0) + 1.0 / (RRF_K + rank + 1)

        article_best: dict[str, float] = {}
        for idx, score in clause_rrf.items():
            article_id = self.clauses[idx].article_id
            article_best[article_id] = max(article_best.get(article_id, 0.0), score)

        fused: dict[str, float] = {}
        for rank, article_id in enumerate(sorted(article_best, key=article_best.get, reverse=True)):
            fused[article_id] = 1.0 / (RRF_K + rank + 1)
        for rank, article_id in enumerate(a for a in rule_articles if a in self.corpus.articles):
            fused[article_id] = fused.get(article_id, 0.0) + 1.0 / (RRF_K + rank + 1)

        q_lower = query.lower()

        def clause_key(i: int) -> tuple:
            term = _DEFINED_TERM.match(self.clauses[i].text)
            defines_query_term = bool(term) and term.group(1).lower() in q_lower
            return (defines_query_term, clause_rrf.get(i, 0.0), float(sims[i]), float(bm25_scores[i]))

        # Expert-rule articles are high precision, so they are guaranteed a slot; the
        # remaining slots go to the best-fused retrieval hits.
        ordered = sorted(fused, key=fused.get, reverse=True)
        rule_set = set(rule_articles)
        chosen = [a for a in ordered if a in rule_set][:top_articles]
        chosen += [a for a in ordered if a not in rule_set][: top_articles - len(chosen)]
        chosen.sort(key=fused.get, reverse=True)

        results = []
        for article_id in chosen:
            members = [i for i, c in enumerate(self.clauses) if c.article_id == article_id]
            members.sort(key=clause_key, reverse=True)
            results.append((article_id, [ClauseHit(self.clauses[i], clause_rrf.get(i, 0.0)) for i in members]))
        return results


_indexes: dict[str, HybridIndex] = {}
_embedder: Embedder | None = None
_embedder_failed = False
_lock = threading.Lock()


def _get_embedder() -> Embedder | None:
    global _embedder, _embedder_failed
    if not settings.dense_retrieval or _embedder_failed:
        return None
    if _embedder is None:
        try:
            _embedder = Embedder(settings.embedding_model)
        except Exception as exc:  # pragma: no cover - depends on environment
            _embedder_failed = True
            log.warning("Embedding model %s unavailable (%s); retrieval will use BM25 + rules", settings.embedding_model, exc)
    return _embedder


def get_index(corpus: Corpus) -> HybridIndex:
    key = corpus.domain.value
    if key not in _indexes:
        with _lock:
            if key not in _indexes:
                _indexes[key] = HybridIndex(corpus, _get_embedder())
                log.info("Built %s index: %d clauses, dense=%s", key, len(_indexes[key].clauses), _indexes[key].dense)
    return _indexes[key]


def index_status() -> dict[str, bool]:
    return {name: idx.dense for name, idx in _indexes.items()}
