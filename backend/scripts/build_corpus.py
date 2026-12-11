"""
Builds the structured regulation corpora in data/corpus/ from official sources.

    python -m scripts.build_corpus                 # fetch both from the web
    python -m scripts.build_corpus --gdpr-file x   # parse a saved copy instead

Sources
  GDPR  Regulation (EU) 2016/679, official XHTML from the EU Publications Office
        (reuse authorised under Commission Decision 2011/833/EU).
  CCPA  Cal. Civ. Code Title 1.81.5 (§1798.100 – §1798.199.100), California
        Legislative Information (public domain).

Output schema (shared by every corpus):
  {regulation, title, jurisdiction, source_url, retrieved_at,
   articles: [{id, title, chapter, url, clauses: [{id, text}]}]}
"""
from __future__ import annotations

import argparse
import json
import re
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path

OUT_DIR = Path(__file__).resolve().parent.parent / "data" / "corpus"

GDPR_SOURCE = "https://publications.europa.eu/resource/celex/32016R0679"
GDPR_ARTICLE_URL = "https://eur-lex.europa.eu/eli/reg/2016/679/oj#art_{id}"
CCPA_SOURCE = (
    "https://leginfo.legislature.ca.gov/faces/codes_displayText.xhtml"
    "?lawCode=CIV&division=3.&title=1.81.5.&part=4.&chapter=&article="
)
CCPA_SECTION_URL = (
    "https://leginfo.legislature.ca.gov/faces/codes_displaySection.xhtml"
    "?lawCode=CIV&sectionNum={id}."
)
USER_AGENT = "Mozilla/5.0 (compatible; ComplianceAnalystCorpusBuilder/2.0)"


def fetch(url: str, accept: str = "text/html") -> str:
    req = urllib.request.Request(
        url, headers={"User-Agent": USER_AGENT, "Accept": accept, "Accept-Language": "eng"}
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        return resp.read().decode("utf-8")


def clean(text: str) -> str:
    text = text.replace("\xa0", " ").replace(" ", " ").replace(" ", " ")
    return re.sub(r"[ \t\r\n]+", " ", text).strip()


# ---------------------------------------------------------------- GDPR ----

XHTML = "{http://www.w3.org/1999/xhtml}"
PARAGRAPH_ID = re.compile(r"^\d{3}\.(\d{3})$")
PARAGRAPH_LABEL = re.compile(r"^\d+\.\s*")


def _classes(el: ET.Element) -> set[str]:
    return set((el.get("class") or "").split())


def _inline_text(el: ET.Element) -> str:
    """Text of an element, skipping footnote markers."""
    parts = [el.text or ""]
    for child in el:
        if "oj-note-tag" not in _classes(child):
            parts.append(_inline_text(child))
        parts.append(child.tail or "")
    return "".join(parts)


def _render_block(el: ET.Element, depth: int = 0) -> list[str]:
    """Flattens <p>/<table> blocks into lines; point tables become '(a) text'."""
    tag = el.tag.replace(XHTML, "")
    if tag == "p":
        text = clean(_inline_text(el))
        return [text] if text else []
    if tag == "table":
        lines: list[str] = []
        for row in el.iter(f"{XHTML}tr"):
            cells = [c for c in row if c.tag == f"{XHTML}td"]
            if len(cells) != 2:
                continue
            label = clean(_inline_text(cells[0]))
            body: list[str] = []
            for child in cells[1]:
                body.extend(_render_block(child, depth + 1))
            if body:
                indent = "  " * depth
                lines.append(f"{indent}{label} {body[0]}".strip())
                lines.extend(body[1:])
        return lines
    lines = []
    for child in el:
        lines.extend(_render_block(child, depth))
    return lines


def _top_level_tables(el: ET.Element) -> list[ET.Element]:
    return [c for c in el if c.tag == f"{XHTML}table"]


def parse_gdpr(xhtml: str) -> dict:
    root = ET.fromstring(xhtml.encode("utf-8"))
    parents = {child: parent for parent in root.iter() for child in parent}

    def chapter_of(el: ET.Element) -> str:
        node = el
        while node in parents:
            node = parents[node]
            node_id = node.get("id") or ""
            if re.fullmatch(r"cpt_[IVXL]+", node_id):
                number = "Chapter " + node_id.removeprefix("cpt_")
                title_el = node.find(f"{XHTML}div[@class='eli-title']")
                title = clean("".join(title_el.itertext())) if title_el is not None else ""
                return f"{number} — {title}" if title else number
        return ""

    articles = []
    for div in root.iter(f"{XHTML}div"):
        match = re.fullmatch(r"art_(\d+)", div.get("id") or "")
        if not match or "eli-subdivision" not in _classes(div):
            continue
        art_id = match.group(1)
        title_el = div.find(f"{XHTML}div[@class='eli-title']")
        title = clean("".join(title_el.itertext())) if title_el is not None else ""

        clauses = []
        for child in div:
            para = PARAGRAPH_ID.match(child.get("id") or "")
            if para:
                lines = _render_block(child)
                if lines:
                    lines[0] = PARAGRAPH_LABEL.sub("", lines[0], count=1)
                    clauses.append({"id": f"{art_id}({int(para.group(1))})", "text": "\n".join(lines)})

        if not clauses:
            tables = _top_level_tables(div)
            numbered = [t for t in tables if re.fullmatch(r"\(\d+\)", clean(_inline_text(next(t.iter(f"{XHTML}td")))))]
            if len(numbered) >= 2:
                # Article 4: one clause per numbered definition, e.g. 4(1) 'personal data'.
                for table in numbered:
                    label = clean(_inline_text(next(table.iter(f"{XHTML}td"))))
                    lines = _render_block(table)
                    text = lines[0][len(label):].strip()
                    clauses.append({"id": f"{art_id}{label}", "text": "\n".join([text, *lines[1:]])})
            else:
                body = [line for child in div if child is not title_el and "oj-ti-art" not in _classes(child)
                        for line in _render_block(child)]
                clauses.append({"id": art_id, "text": "\n".join(body)})

        articles.append({
            "id": art_id,
            "title": title,
            "chapter": chapter_of(div),
            "url": GDPR_ARTICLE_URL.format(id=art_id),
            "clauses": clauses,
        })

    articles.sort(key=lambda a: int(a["id"]))
    return {
        "regulation": "GDPR",
        "title": "Regulation (EU) 2016/679 — General Data Protection Regulation",
        "jurisdiction": "European Union",
        "source_url": GDPR_SOURCE,
        "retrieved_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "articles": articles,
    }


# ---------------------------------------------------------------- CCPA ----

SECTION_ANCHOR = re.compile(r"submitCodesValues\('(1798\.[\d.]+?)\.'")
HISTORY_NOTE = re.compile(r"^\(\s*(Amended|Added|Repealed|Renumbered|Enacted)\b.*\)$", re.S)
SUBDIVISION = re.compile(r"^\(([a-z]{1,2})\)\s")


class _ParagraphCollector(HTMLParser):
    """Collects (indent_em, text) for each <p> inside a section chunk."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.paragraphs: list[tuple[float, str]] = []
        self._depth = 0
        self._indent = 0.0
        self._buf: list[str] = []

    def handle_starttag(self, tag, attrs):
        if tag != "p":
            return
        if self._depth:
            self._flush()
        style = dict(attrs).get("style") or ""
        m = re.search(r"margin-left:\s*([\d.]+)em", style)
        self._indent = float(m.group(1)) if m else 0.0
        self._depth = 1

    def handle_endtag(self, tag):
        if tag == "p" and self._depth:
            self._flush()

    def handle_data(self, data):
        if self._depth:
            self._buf.append(data)

    def _flush(self):
        text = clean("".join(self._buf))
        if text:
            self.paragraphs.append((self._indent, text))
        self._buf, self._depth = [], 0


def parse_ccpa(page: str) -> dict:
    matches = list(SECTION_ANCHOR.finditer(page))
    articles = []
    for i, m in enumerate(matches):
        sec_id = m.group(1)
        end = matches[i + 1].start() if i + 1 < len(matches) else len(page)
        chunk = page[m.end():end]
        chunk = chunk[chunk.find("</h6>") + 5:] if "</h6>" in chunk else chunk
        collector = _ParagraphCollector()
        collector.feed(chunk)
        collector.close()
        paragraphs = [(ind, t) for ind, t in collector.paragraphs if not HISTORY_NOTE.match(t)]
        if not paragraphs:
            continue

        title = ""
        first = paragraphs[0][1]
        if not first.startswith("(") and not first.endswith(":") and len(first) < 160 and len(paragraphs) > 1:
            title, paragraphs = first, paragraphs[1:]

        clauses: list[dict] = []
        for indent, text in paragraphs:
            sub = SUBDIVISION.match(text)
            if indent == 0 and sub:
                clauses.append({"id": f"{sec_id}({sub.group(1)})", "text": text[sub.end():].strip()})
            elif clauses:
                clauses[-1]["text"] += "\n" + text
            else:
                clauses.append({"id": sec_id, "text": text})

        articles.append({
            "id": sec_id,
            "title": title,
            "chapter": "California Consumer Privacy Act of 2018 (as amended by the CPRA)",
            "url": CCPA_SECTION_URL.format(id=sec_id),
            "clauses": clauses,
        })

    return {
        "regulation": "CCPA",
        "title": "California Consumer Privacy Act (Cal. Civ. Code §1798.100 – §1798.199.100)",
        "jurisdiction": "California, United States",
        "source_url": CCPA_SOURCE,
        "retrieved_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "articles": articles,
    }


# ----------------------------------------------------------------- CLI ----

def _write(corpus: dict, name: str) -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    path = OUT_DIR / f"{name}.json"
    path.write_text(json.dumps(corpus, ensure_ascii=False, indent=1), encoding="utf-8")
    n_clauses = sum(len(a["clauses"]) for a in corpus["articles"])
    empty = [a["id"] for a in corpus["articles"] if not a["clauses"] or not a["clauses"][0]["text"]]
    print(f"{path.name}: {len(corpus['articles'])} articles, {n_clauses} clauses, empty={empty}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--gdpr-file", help="parse a saved GDPR XHTML file instead of fetching")
    parser.add_argument("--ccpa-file", help="parse a saved CCPA HTML file instead of fetching")
    parser.add_argument("--only", choices=["gdpr", "ccpa"])
    args = parser.parse_args()

    if args.only in (None, "gdpr"):
        src = Path(args.gdpr_file).read_text(encoding="utf-8") if args.gdpr_file else fetch(GDPR_SOURCE, "application/xhtml+xml")
        _write(parse_gdpr(src), "gdpr")
    if args.only in (None, "ccpa"):
        src = Path(args.ccpa_file).read_text(encoding="utf-8") if args.ccpa_file else fetch(CCPA_SOURCE)
        _write(parse_ccpa(src), "ccpa")


if __name__ == "__main__":
    main()
