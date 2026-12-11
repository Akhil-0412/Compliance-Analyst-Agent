"""
Retrieval entry point: turns a scenario into a ranked list of *sources* — the exact
text the analyst model is allowed to cite, and that the UI shows to the reader.
"""
from __future__ import annotations

from app.retrieval import web
from app.retrieval.corpus import Article, Corpus, format_clause, get_corpus
from app.retrieval.index import get_index
from app.retrieval.topics import topic_articles
from app.schemas import Domain

FULL_ARTICLE_CHARS = 3200   # shorter articles are always included whole
CLAUSES_PER_ARTICLE = 3     # otherwise, the best-matching clauses
CONTEXT_BUDGET_CHARS = 20000  # ~5k tokens: fits free-tier per-minute token limits


def _is_complex(query: str) -> bool:
    q = query.lower()
    return len(q.split()) > 40 or any(w in q for w in ("fine", "penalt", "breach", "transfer", "and also", "multiple"))


def article_source(corpus: Corpus, article: Article, chosen: list[str] | None = None, reason: str = "retrieved") -> dict:
    """A source block for one article: whole if short, else the chosen clauses (in statute order)."""
    full = article.full_text()
    if len(full) <= FULL_ARTICLE_CHARS or not chosen:
        excerpt, matched = (full if len(full) <= FULL_ARTICLE_CHARS * 2 else full[: FULL_ARTICLE_CHARS * 2] + " […]"), []
    else:
        kept = [c for c in article.clauses if c.id in set(chosen)]
        excerpt = "\n[…]\n".join(format_clause(c) for c in kept)
        matched = [c.id for c in kept]
    return {
        "id": article.id,
        "label": corpus.label(article.id),
        "title": article.title,
        "chapter": article.chapter,
        "url": article.url,
        "excerpt": excerpt,
        "matched": matched,
        "kind": "statute",
        "reason": reason,
    }


def retrieve(domain: Domain, query: str, context: str = "") -> list[dict]:
    """
    `query` is the user's scenario; `context` is extra text such as clarification
    answers. Expert rules fire on the scenario first so follow-up details can add
    provisions but never crowd out the ones the scenario itself calls for.
    """
    corpus = get_corpus(domain)
    full_text = f"{query}\n{context}".strip()
    if corpus is None:
        return [
            {
                "id": f"W{i}",
                "label": r["site"],
                "title": r["title"],
                "chapter": "",
                "url": r["url"],
                "excerpt": r["content"][:1500],
                "matched": [],
                "kind": "web",
                "reason": "web search",
            }
            for i, r in enumerate(web.search(full_text), start=1)
        ]

    index = get_index(corpus)
    rules = list(dict.fromkeys(topic_articles(domain, query) + topic_articles(domain, full_text)))[:6]
    ranked = index.search(full_text, rules, top_articles=8 if _is_complex(full_text) else 6)

    sources, used = [], 0
    for article_id, hits in ranked:
        chosen = [h.clause.id for h in hits[:CLAUSES_PER_ARTICLE]]
        source = article_source(corpus, corpus.articles[article_id], chosen,
                                reason="expert rule" if article_id in rules else "retrieved")
        if sources and used + len(source["excerpt"]) > CONTEXT_BUDGET_CHARS:
            continue
        used += len(source["excerpt"])
        sources.append(source)
    return sources


def expand(domain: Domain, wanted: dict[str, list[str]], existing: list[dict]) -> list[dict]:
    """
    Agentic look-up: adds articles the analyst cited but had not been given.
    `wanted` maps article id -> specific clause ids cited (may be empty).
    """
    corpus = get_corpus(domain)
    out = list(existing)
    position = {s["id"]: i for i, s in enumerate(out)}
    for article_id, clause_ids in wanted.items():
        article = corpus.article(article_id) if corpus else None
        if not article:
            continue
        cited = [c for c in clause_ids if corpus.has_clause(c)]
        if article_id in position:  # excerpt is missing the cited clause: widen it
            current = out[position[article_id]]
            if current["matched"] and cited:
                chosen = list(dict.fromkeys(current["matched"] + cited))
                out[position[article_id]] = article_source(corpus, article, chosen, reason=current["reason"])
        else:
            chosen = cited or [c.id for c in article.clauses[:CLAUSES_PER_ARTICLE]]
            out.append(article_source(corpus, article, chosen, reason="looked up"))
            position[article_id] = len(out) - 1
    return out


def format_sources(sources: list[dict]) -> str:
    blocks = []
    for s in sources:
        header = f"[{s['label']} — {s['title']}]" if s["title"] else f"[{s['label']}]"
        if s["kind"] == "web":
            header = f"[{s['id']}: {s['title']} — {s['url']}]"
        blocks.append(f"{header}\n{s['excerpt']}")
    return "\n\n".join(blocks) if blocks else "(no sources were retrieved)"


__all__ = ["retrieve", "expand", "format_sources", "get_corpus", "get_index"]
