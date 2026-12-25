"""
Downloads the embedding model and pre-computes corpus vectors into data/cache/.
Run at Docker build time so containers start with retrieval fully warm:

    python -m scripts.warmup
"""
import logging

from app.retrieval.corpus import get_corpus
from app.retrieval.index import get_index
from app.schemas import Domain

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

for domain in (Domain.GDPR, Domain.CCPA):
    index = get_index(get_corpus(domain))
    print(f"{domain.value}: {len(index.clauses)} clauses, dense={index.dense}")
