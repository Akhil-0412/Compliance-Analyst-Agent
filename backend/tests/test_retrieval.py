"""Retrieval quality and corpus integrity. Runs with or without the dense model."""
import pytest

from app.retrieval import expand, retrieve
from app.retrieval.corpus import get_corpus
from app.schemas import Domain

# (domain, scenario, articles a practitioner would expect to be consulted)
LABELLED = [
    (Domain.GDPR, "Is an email address personal data?", {"4"}),
    (Domain.GDPR, "We accidentally emailed a spreadsheet of 2,300 customers' home addresses to the wrong supplier", {"33", "34"}),
    (Domain.GDPR, "We lost an unencrypted laptop with 5,000 patient records. What do we need to do?", {"33", "34", "9"}),
    (Domain.GDPR, "A customer asked us to delete their data but we must keep invoices for tax law. Can we refuse?", {"17"}),
    (Domain.GDPR, "What is the maximum fine for failing to appoint a DPO?", {"83", "37"}),
    (Domain.GDPR, "Can we send our EU customer data to servers in India?", {"44", "46"}),
    (Domain.GDPR, "Our ML model automatically rejects loan applications", {"22"}),
    (Domain.GDPR, "Do we need consent to send marketing newsletters to existing customers?", {"6", "21"}),
    (Domain.GDPR, "A hospital wants to share patient health data with a research partner", {"9"}),
    (Domain.GDPR, "Our cloud vendor processes HR data on our behalf; what contract terms are required?", {"28"}),
    (Domain.GDPR, "Must we carry out a DPIA before deploying CCTV with facial recognition?", {"35"}),
    (Domain.GDPR, "How quickly must we respond to a subject access request?", {"12", "15"}),
    (Domain.GDPR, "Can a 14 year old consent to our app processing their data?", {"8"}),
    (Domain.CCPA, "We share browsing data with an ad network for retargeting. Is that a sale?", {"1798.140", "1798.120"}),
    (Domain.CCPA, "Does the CCPA apply to a company with $10M revenue that buys data on 150,000 consumers?", {"1798.140"}),
    (Domain.CCPA, "A consumer asked us to delete data we need for fraud prevention", {"1798.105"}),
    (Domain.CCPA, "Is precise geolocation sensitive personal information?", {"1798.140", "1798.121"}),
    (Domain.CCPA, "Can we charge customers who opt out a higher price?", {"1798.125"}),
    (Domain.CCPA, "Hackers stole unencrypted customer names and SSNs; can customers sue us?", {"1798.150"}),
]


@pytest.mark.parametrize("domain,query,expected", LABELLED, ids=[q[:40] for _, q, _ in LABELLED])
def test_expected_articles_are_retrieved(domain, query, expected):
    got = {s["id"] for s in retrieve(domain, query)}
    assert expected <= got, f"missing {sorted(expected - got)}; got {sorted(got)}"


def test_clarification_answers_add_but_never_crowd_out_scenario_provisions():
    query = "We emailed a spreadsheet with 2,300 customers' names and home addresses to the wrong supplier. What are our obligations?"
    answers = ("Was the spreadsheet encrypted? — No\nIs your organization established in the European Union? — Yes\n"
               "Have you appointed a Data Protection Officer (DPO) under Article 37? — Not sure\n"
               "Do you have a data-processing agreement with the supplier? — No")
    got = {s["id"] for s in retrieve(Domain.GDPR, query, answers)}
    assert {"33", "34"} <= got, sorted(got)


def test_definition_clause_is_selected_for_defined_term():
    sources = {s["id"]: s for s in retrieve(Domain.GDPR, "Is an IP address personal data?")}
    art4 = sources["4"]
    assert "4(1)" in art4["matched"], art4["matched"]
    assert "identifiable natural person" in art4["excerpt"]


def test_exception_paragraph_reaches_the_model():
    sources = {s["id"]: s for s in retrieve(Domain.GDPR, "Customer wants erasure but we must keep invoices for tax law")}
    assert "legal obligation" in sources["17"]["excerpt"]  # Art. 17(3)(b)


def test_context_stays_within_budget():
    sources = retrieve(Domain.GDPR, "breach fines transfers consent children health data processors DPIA " * 3)
    assert sum(len(s["excerpt"]) for s in sources) <= 20000 + 3200 * 2


def test_expand_adds_cited_article_with_cited_clause():
    base = retrieve(Domain.CCPA, "Is that a sale?")
    have = {s["id"] for s in base}
    assert "1798.150" not in have
    expanded = expand(Domain.CCPA, {"1798.150": ["1798.150(a)"]}, base)
    added = [s for s in expanded if s["id"] == "1798.150"][0]
    assert added["reason"] == "looked up" and added["label"] == "§1798.150"


@pytest.mark.parametrize("domain,n_articles", [(Domain.GDPR, 99), (Domain.CCPA, 46)])
def test_corpus_is_complete(domain, n_articles):
    corpus = get_corpus(domain)
    assert len(corpus.articles) == n_articles
    empty = [a.id for a in corpus.articles.values() if not a.clauses or not all(c.text.strip() for c in a.clauses)]
    assert not empty, f"articles without text: {empty}"


def test_gdpr_definitions_are_individually_addressable():
    corpus = get_corpus(Domain.GDPR)
    assert corpus.has_clause("4(1)") and corpus.has_clause("4(26)") and not corpus.has_clause("4(27)")
    assert corpus.articles["4"].clauses[0].text.startswith("‘personal data’ means")
