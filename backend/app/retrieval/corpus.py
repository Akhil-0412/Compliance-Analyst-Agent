"""In-memory model of a regulation corpus built by scripts/build_corpus.py."""
from __future__ import annotations

import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from app.config import settings
from app.schemas import Domain


@dataclass(frozen=True)
class Clause:
    id: str          # "17(3)" | "4(1)" | "1798.105(d)" | "10"
    article_id: str  # "17" | "1798.105"
    text: str


@dataclass(frozen=True)
class Article:
    id: str
    title: str
    chapter: str
    url: str
    clauses: tuple[Clause, ...]

    def full_text(self) -> str:
        return "\n".join(_format_clause(c) for c in self.clauses)


def _format_clause(clause: Clause) -> str:
    suffix = clause.id[len(clause.article_id):]
    return f"{suffix} {clause.text}" if suffix else clause.text


@dataclass(frozen=True)
class Corpus:
    domain: Domain
    title: str
    source_url: str
    retrieved_at: str
    articles: dict[str, Article]

    @property
    def clauses(self) -> list[Clause]:
        return [c for a in self.articles.values() for c in a.clauses]

    def article(self, article_id: str) -> Article | None:
        return self.articles.get(article_id)

    def has_clause(self, clause_id: str) -> bool:
        article_id = clause_id.split("(", 1)[0]
        article = self.articles.get(article_id)
        return bool(article) and any(c.id == clause_id for c in article.clauses)

    def label(self, article_id: str) -> str:
        return f"Art. {article_id}" if self.domain == Domain.GDPR else f"§{article_id}"


def format_clause(clause: Clause) -> str:
    return _format_clause(clause)


def load_corpus(path: Path, domain: Domain) -> Corpus:
    data = json.loads(path.read_text(encoding="utf-8"))
    articles = {}
    for a in data["articles"]:
        clauses = tuple(Clause(id=c["id"], article_id=a["id"], text=c["text"]) for c in a["clauses"])
        articles[a["id"]] = Article(
            id=a["id"], title=a.get("title", ""), chapter=a.get("chapter", ""), url=a.get("url", ""), clauses=clauses
        )
    return Corpus(
        domain=domain,
        title=data.get("title", domain.value),
        source_url=data.get("source_url", ""),
        retrieved_at=data.get("retrieved_at", ""),
        articles=articles,
    )


@lru_cache(maxsize=None)
def get_corpus(domain: Domain) -> Corpus | None:
    """Statute corpora exist for GDPR and CCPA; FDA analysis is grounded in web search."""
    path = settings.corpus_dir / f"{domain.value.lower()}.json"
    return load_corpus(path, domain) if path.exists() else None
