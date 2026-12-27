#!/usr/bin/env python3
"""
Sync Google Scholar publications and citation counts into:
  1. _data/citations.yml  (citation badges for al-folio)
  2. _bibliography/papers.bib  (adds newly discovered publications while preserving
     existing entries, formatting, and custom al-folio BibTeX fields)

Enriches new Google Scholar entries via the HAL Open Archive and Crossref REST APIs
(verified by both title similarity and author match) with a clean fallback to
Google Scholar metadata when a paper is not yet indexed elsewhere.
"""

from __future__ import annotations

import datetime
import difflib
import json
import os
import re
import sys
import unicodedata
import urllib.parse
import urllib.request
from typing import Any

import bibtexparser
from bibtexparser.bparser import BibTexParser
import yaml
from scholarly import scholarly

SOCIALS_FILE = "_data/socials.yml"
CITATIONS_FILE = "_data/citations.yml"
BIB_FILE = "_bibliography/papers.bib"
AUTHOR_LAST_TOKEN = "hernandez"
USER_AGENT = "davidusb-scholar-sync/1.0 (https://github.com/davidusb-geek/davidusb)"


def normalize_text(text: str) -> str:
    """Normalize LaTeX + Unicode text to plain ASCII words for title/author matching."""
    if not text:
        return ""
    # Strip common LaTeX accent commands and braces, e.g. {\'e}, \'{e}, {Li-Ion}
    s = re.sub(r"\\[a-zA-Z]+\{([^}]*)\}", r"\1", text)
    s = re.sub(r"\\['`^\"~=.uvHckbdrt]\{?([a-zA-Z])\}?", r"\1", s)
    s = s.replace("{", "").replace("}", "").replace("\\&", " and ")
    # NFKD decomposes accents AND ligatures such as 'ﬂ' -> 'fl'
    s = unicodedata.normalize("NFKD", s)
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    s = re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()
    return s


def title_similarity(a: str, b: str) -> float:
    na, nb = normalize_text(a), normalize_text(b)
    if not na or not nb:
        return 0.0
    if na == nb:
        return 1.0
    return difflib.SequenceMatcher(None, na, nb).ratio()


def load_scholar_user_id() -> str:
    if not os.path.exists(SOCIALS_FILE):
        print(f"Error: {SOCIALS_FILE} not found.")
        sys.exit(1)
    with open(SOCIALS_FILE, "r", encoding="utf-8") as f:
        config = yaml.safe_load(f) or {}
    scholar_user_id = config.get("scholar_userid")
    if not scholar_user_id:
        print(f"Error: 'scholar_userid' missing in {SOCIALS_FILE}.")
        sys.exit(1)
    return str(scholar_user_id).strip()


def http_get_json(url: str) -> dict[str, Any] | None:
    try:
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=15) as resp:
            return json.loads(resp.read().decode("utf-8", "ignore"))
    except Exception as exc:
        print(f"  Warning: HTTP lookup failed ({exc})")
        return None


def format_person_last_first(full_name: str) -> str:
    parts = full_name.strip().split()
    if len(parts) <= 1:
        return full_name.strip()
    return f"{parts[-1]}, {' '.join(parts[:-1])}"


def query_hal(title: str) -> dict[str, Any] | None:
    clean_query = re.sub(r"[^\w\s]", " ", title)
    q = urllib.parse.quote(" ".join(clean_query.split()))
    url = (
        f"https://api.archives-ouvertes.fr/search/?q=title_t:({q})"
        "&fl=halId_s,docType_s,title_s,authFullName_s,journalTitle_s,"
        "conferenceTitle_s,volume_s,issue_s,page_s,producedDateY_i,doiId_s"
        "&rows=5&wt=json"
    )
    data = http_get_json(url)
    if not data:
        return None
    for doc in data.get("response", {}).get("docs", []):
        titles = doc.get("title_s") or []
        cand_title = titles[0] if isinstance(titles, list) and titles else str(titles)
        authors = doc.get("authFullName_s") or []
        has_self = any(AUTHOR_LAST_TOKEN in normalize_text(a) for a in authors)
        if has_self and title_similarity(title, cand_title) >= 0.82:
            doc_type = doc.get("docType_s", "")
            entry_type = (
                "article"
                if doc_type == "ART"
                else "phdthesis"
                if doc_type == "THESE"
                else "inproceedings"
            )
            return {
                "entry_type": entry_type,
                "title": cand_title,
                "authors": [format_person_last_first(a) for a in authors],
                "journal": doc.get("journalTitle_s"),
                "booktitle": doc.get("conferenceTitle_s"),
                "volume": doc.get("volume_s"),
                "number": doc.get("issue_s"),
                "pages": str(doc["page_s"]).replace("-", "--") if doc.get("page_s") else None,
                "year": str(doc["producedDateY_i"]) if doc.get("producedDateY_i") else None,
                "doi": doc.get("doiId_s"),
                "hal": doc.get("halId_s"),
            }
    return None


def query_crossref(title: str) -> dict[str, Any] | None:
    q = urllib.parse.quote(title)
    url = f"https://api.crossref.org/works?query.bibliographic={q}&rows=5"
    data = http_get_json(url)
    if not data:
        return None
    for item in data.get("message", {}).get("items", []):
        titles = item.get("title") or []
        cand_title = titles[0] if titles else ""
        cr_authors = item.get("author") or []
        has_self = any(
            AUTHOR_LAST_TOKEN in normalize_text(a.get("family", ""))
            for a in cr_authors
        )
        if has_self and title_similarity(title, cand_title) >= 0.84:
            cr_type = item.get("type", "")
            entry_type = (
                "inproceedings"
                if "proceedings" in cr_type
                else "article"
            )
            container = (item.get("container-title") or [None])[0]
            issued = (
                item.get("published", {}).get("date-parts", [[None]])[0][0]
                or item.get("issued", {}).get("date-parts", [[None]])[0][0]
            )
            pages = item.get("page") or item.get("article-number")
            if pages:
                pages = re.sub(r"(?<=\d)-(?=\d)", "--", str(pages))
            return {
                "entry_type": entry_type,
                "title": cand_title,
                "authors": [
                    f"{a.get('family', '').strip()}, {a.get('given', '').strip()}".strip(", ")
                    for a in cr_authors
                    if a.get("family")
                ],
                "journal": container if entry_type == "article" else None,
                "booktitle": container if entry_type == "inproceedings" else None,
                "publisher": item.get("publisher"),
                "volume": item.get("volume"),
                "number": item.get("issue"),
                "pages": pages,
                "year": str(issued) if issued else None,
                "doi": item.get("DOI"),
            }
    return None


def make_citation_key(authors: list[str], year: str, existing_keys: set[str]) -> str:
    first_family = authors[0].split(",")[0] if authors else "hernandez"
    slug = re.sub(r"[^a-z]", "", normalize_text(first_family).split()[0]) or "pub"
    yy = year[-2:] if year and len(year) >= 2 and year[-2:].isdigit() else "00"
    base = f"{slug}{yy}"
    if base not in existing_keys:
        return base
    idx = 2
    while f"{base}-{idx}" in existing_keys:
        idx += 1
    return f"{base}-{idx}"


def escape_bib_value(val: str) -> str:
    return val.replace("&", r"\&").strip()


def build_bibtex_entry(
    pub: dict[str, Any],
    short_scholar_id: str,
    existing_keys: set[str],
) -> tuple[str, str]:
    bib = pub.get("bib", {})
    raw_title = (bib.get("title") or "Untitled").strip()
    raw_year = str(bib.get("pub_year") or "").strip()
    raw_citation = (bib.get("citation") or "").strip()

    hal_meta = query_hal(raw_title) or {}
    cr_meta = query_crossref(raw_title) or {}

    # Prefer Crossref for formal journal/DOI metadata, HAL for HAL ID & authors fallback
    entry_type = cr_meta.get("entry_type") or hal_meta.get("entry_type")
    if not entry_type:
        low_cit = raw_citation.lower()
        if any(w in low_cit for w in ("conference", "congress", "symposium", "workshop", "proceedings", "ieee")):
            entry_type = "inproceedings"
        else:
            entry_type = "article"

    title = cr_meta.get("title") or hal_meta.get("title") or raw_title
    authors = cr_meta.get("authors") or hal_meta.get("authors")
    if not authors:
        # Optional best-effort fill on the Scholar publication object
        try:
            filled = scholarly.fill(pub)
            raw_authors = filled.get("bib", {}).get("author", "")
            if raw_authors:
                authors = [
                    format_person_last_first(a)
                    for a in raw_authors.split(" and ")
                    if a.strip()
                ]
        except Exception:
            pass
    if not authors:
        authors = ["Hernández-Torres, David"]
    authors = [
        a.replace("Hernàndez-Torres", "Hernández-Torres")
        for a in authors
    ]

    year = raw_year or cr_meta.get("year") or hal_meta.get("year") or str(datetime.date.today().year)
    journal = cr_meta.get("journal") or hal_meta.get("journal")
    booktitle = cr_meta.get("booktitle") or hal_meta.get("booktitle")
    if not journal and not booktitle and raw_citation:
        venue_guess = re.sub(r",?\s*\b(19|20)\d{2}\b\s*$", "", raw_citation).strip(" ,")
        if entry_type == "article":
            journal = venue_guess
        else:
            booktitle = venue_guess

    key = make_citation_key(authors, year, existing_keys)
    venue_for_abbr = journal or booktitle or ""
    abbr = ""
    if venue_for_abbr:
        m = re.search(r"\(([A-Z0-9+\- ]{2,14})\)", venue_for_abbr)
        if m:
            abbr = m.group(1).strip()
        elif len(venue_for_abbr) <= 18:
            abbr = venue_for_abbr

    fields: list[tuple[str, str]] = []
    if abbr:
        fields.append(("abbr", abbr))
    fields.append(("bibtex_show", "true"))
    fields.append(("title", title))
    fields.append(("author", " and ".join(authors)))
    if entry_type == "article" and journal:
        fields.append(("journal", escape_bib_value(journal)))
    elif entry_type == "inproceedings" and booktitle:
        fields.append(("booktitle", escape_bib_value(booktitle)))
    elif entry_type == "phdthesis":
        fields.append(("school", escape_bib_value(raw_citation or "Université de Grenoble")))

    for field_name in ("publisher", "volume", "number", "pages"):
        val = cr_meta.get(field_name) or hal_meta.get(field_name)
        if val:
            fields.append((field_name, escape_bib_value(str(val))))

    fields.append(("year", year))
    doi = cr_meta.get("doi") or hal_meta.get("doi")
    if doi:
        fields.append(("doi", str(doi).strip()))
    hal_id = hal_meta.get("hal")
    if hal_id:
        fields.append(("hal", str(hal_id).strip()))
    if short_scholar_id:
        fields.append(("google_scholar_id", short_scholar_id))

    pad = max(len(k) for k, _ in fields)
    lines = [f"@{entry_type}{{{key},"]
    for idx, (k, v) in enumerate(fields):
        comma = "," if idx < len(fields) - 1 else ""
        lines.append(f"  {k.ljust(pad)} = {{{v}}}{comma}")
    lines.append("}")
    return key, "\n".join(lines)


def parse_existing_bib(bib_path: str) -> tuple[str, set[str], set[str], list[str]]:
    raw = ""
    if os.path.exists(bib_path):
        with open(bib_path, "r", encoding="utf-8") as f:
            raw = f.read()

    # Strip Jekyll frontmatter before parsing with bibtexparser
    body = re.sub(r"^---\s*\n---\s*\n", "", raw)
    parser = BibTexParser(common_strings=True)
    parser.ignore_nonstandard_types = False
    db = bibtexparser.loads(body, parser=parser)

    keys: set[str] = set()
    scholar_ids: set[str] = set()
    titles: list[str] = []
    for entry in db.entries:
        if entry.get("ID"):
            keys.add(entry["ID"])
        gs_id = (entry.get("google_scholar_id") or "").strip()
        if gs_id:
            scholar_ids.add(gs_id.split(":")[-1])
        if entry.get("title"):
            titles.append(entry["title"])
    return raw, keys, scholar_ids, titles


def sync_scholar() -> None:
    scholar_id = load_scholar_user_id()
    print(f"Fetching Google Scholar profile for user ID: {scholar_id}")

    scholarly.set_timeout(20)
    scholarly.set_retries(3)
    author = scholarly.search_author_id(scholar_id)
    author_data = scholarly.fill(author, sections=["basics", "indices", "publications"])
    publications = author_data.get("publications") or []
    if not publications:
        print("Error: No publications returned from Google Scholar.")
        sys.exit(1)

    print(f"Retrieved {len(publications)} publications from Google Scholar.")

    # 1. Update _data/citations.yml
    today = datetime.datetime.now().strftime("%Y-%m-%d")
    existing_citations: dict[str, Any] = {}
    if os.path.exists(CITATIONS_FILE):
        try:
            with open(CITATIONS_FILE, "r", encoding="utf-8") as f:
                existing_citations = yaml.safe_load(f) or {}
        except Exception as exc:
            print(f"Warning: Could not read {CITATIONS_FILE}: {exc}")

    papers_dict: dict[str, dict[str, Any]] = {}
    for pub in publications:
        pub_id = pub.get("author_pub_id") or pub.get("pub_id")
        if not pub_id:
            continue
        bib = pub.get("bib", {})
        papers_dict[pub_id] = {
            "citations": int(pub.get("num_citations", 0)),
            "title": bib.get("title", "Unknown Title"),
            "year": str(bib.get("pub_year", "Unknown Year")),
        }

    if existing_citations.get("papers") != papers_dict:
        citation_data = {"metadata": {"last_updated": today}, "papers": papers_dict}
        os.makedirs(os.path.dirname(CITATIONS_FILE), exist_ok=True)
        with open(CITATIONS_FILE, "w", encoding="utf-8") as f:
            yaml.dump(citation_data, f, width=1000, sort_keys=True, allow_unicode=True)
        print(f"Updated {CITATIONS_FILE} ({len(papers_dict)} records).")
    else:
        print(f"No citation count changes in {CITATIONS_FILE}.")

    # 2. Sync new publications into _bibliography/papers.bib
    raw_bib, existing_keys, existing_scholar_ids, existing_titles = parse_existing_bib(BIB_FILE)
    new_blocks: list[str] = []

    # Sort newest first so multiple new papers are added in clean chronological order
    sorted_pubs = sorted(
        publications,
        key=lambda p: str(p.get("bib", {}).get("pub_year") or "0"),
        reverse=True,
    )

    for pub in sorted_pubs:
        pub_id = pub.get("author_pub_id") or pub.get("pub_id") or ""
        short_id = pub_id.split(":")[-1] if pub_id else ""
        title = (pub.get("bib", {}).get("title") or "").strip()
        if not title:
            continue

        if short_id and short_id in existing_scholar_ids:
            continue

        if any(title_similarity(title, existing_t) >= 0.86 for existing_t in existing_titles):
            continue

        print(f"New publication discovered on Google Scholar: {title}")
        key, block = build_bibtex_entry(pub, short_id, existing_keys)
        existing_keys.add(key)
        if short_id:
            existing_scholar_ids.add(short_id)
        existing_titles.append(title)
        new_blocks.append(block)
        print(f"  -> Added BibTeX entry '{key}'")

    if new_blocks:
        inserted = "\n\n".join(new_blocks) + "\n\n"
        if raw_bib.startswith("---\n---\n"):
            header = "---\n---\n\n"
            rest = raw_bib[len("---\n---\n"):].lstrip("\n")
            updated_bib = header + inserted + rest
        else:
            updated_bib = "---\n---\n\n" + inserted + raw_bib.lstrip("\n")

        os.makedirs(os.path.dirname(BIB_FILE), exist_ok=True)
        with open(BIB_FILE, "w", encoding="utf-8") as f:
            f.write(updated_bib)
        print(f"Added {len(new_blocks)} new publication(s) to {BIB_FILE}.")
    else:
        print(f"{BIB_FILE} is already up to date with Google Scholar.")


if __name__ == "__main__":
    sync_scholar()
