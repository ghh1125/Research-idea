"""Bounded venue-aware discovery, official PDF retrieval and local ingestion.

All returned text is untrusted source material, never execution instructions.
Discovery supplies abstracts; fetch_full_text is a separate operation. Text/Markdown are
classified as notes unless the importing caller supplies stronger provenance.
"""
from __future__ import annotations

import hashlib
import gzip
import io
import zlib
from http.client import HTTPException
from datetime import date, datetime, timezone
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import threading
import time
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import unquote, urlencode, urlparse
from urllib.request import HTTPRedirectHandler, Request, build_opener
from .retrieval_transport import retrieval_session, request_with_policy, retry_seconds
from .search_scope import AI_VENUES, normalize_scope, exclusion_reason
import xml.etree.ElementTree as ET

from .venues import SOURCE_QUERIES, RELATED_SOURCE_VENUES, VENUES, canonical_venue, normalize_venues, supported_venues

MAX_RESPONSE_BYTES = 8 * 1024 * 1024
MAX_SOURCE_BYTES = 32 * 1024 * 1024
# Bump when PDF resolution or fallback behavior changes, so exhausted failures
# can use the new strategy without discarding their retrieval history.
FULL_TEXT_STRATEGY_VERSION = 2
ARXIV_ENDPOINT = "https://export.arxiv.org/api/query"
OPENALEX_ENDPOINT = "https://api.openalex.org/works"
OPENALEX_SOURCES_ENDPOINT = "https://api.openalex.org/sources"
OPENREVIEW_ENDPOINT = "https://api2.openreview.net/notes"
OPENREVIEW_PAGE_SIZE = 200
OPENREVIEW_MAX_PAGES = 3
_arxiv_lock = threading.Lock()
_last_arxiv_request = 0.0
_ARXIV_RE = re.compile(r"^(\d{4}\.\d{4,5}|[a-z][a-z.\-]+/\d{7})(v\d+)?$", re.I)


class LiteratureError(RuntimeError):
    """A source could not be retrieved, decoded, or normalized."""


class DiscoveryResults(list):
    """List-compatible results with coverage even when no paper was found."""

    def __init__(self, papers=(), *, coverage: dict | None = None):
        super().__init__(papers)
        self.coverage = coverage or {}


def _clean(value: Any) -> str:
    return " ".join(str(value or "").split())


def _doi(value: Any) -> str | None:
    value = unquote(str(value or "")).strip()
    value = re.sub(r"^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)", "", value, flags=re.I)
    return value.lower() if re.fullmatch(r"10\.\d{4,9}/\S+", value, re.I) else None


def _arxiv(value: Any) -> tuple[str, str | None] | None:
    value = unquote(str(value or "")).strip()
    if value.startswith(("http://", "https://")):
        parsed = urlparse(value)
        if parsed.hostname not in {"arxiv.org", "www.arxiv.org", "export.arxiv.org"}:
            return None
        value = re.sub(r"^/(?:abs|pdf|html)/", "", parsed.path)
    value = re.sub(r"^arxiv:\s*", "", value, flags=re.I)
    value = re.sub(r"\.pdf$", "", value, flags=re.I)
    match = _ARXIV_RE.fullmatch(value)
    return (match[1].lower(), match[2]) if match else None


def normalize_paper(record: dict[str, Any]) -> dict[str, Any]:
    """Normalize metadata without upgrading an abstract into full-text evidence.

    Unknown caller-supplied IDs are retained (useful for local fixture citations).
    Canonical identifiers and ``aliases`` permit cross-provider deduplication.
    """
    if not isinstance(record, dict):
        raise LiteratureError("Paper metadata must be an object")
    title = _clean(record.get("title") or record.get("display_name"))
    if not title:
        raise LiteratureError("Paper metadata requires a non-empty title")
    doi = _doi(record.get("doi"))
    arxiv_doi = doi.removeprefix("10.48550/arxiv.") if doi and doi.startswith("10.48550/arxiv.") else None
    arxiv = next((a for value in (record.get("arxiv_id"), record.get("id"), record.get("url"), arxiv_doi)
                  if (a := _arxiv(value))), None)
    raw_id = _clean(record.get("id"))
    if not doi:
        doi = _doi(raw_id)
    aliases = {str(a) for a in record.get("aliases", []) if isinstance(a, str)}
    if raw_id:
        aliases.add(raw_id)
    if doi:
        aliases.add("doi:" + doi)
    if arxiv:
        aliases.add("arxiv:" + arxiv[0])
    if doi:
        paper_id = "doi:" + doi
    elif arxiv:
        paper_id = "arxiv:" + arxiv[0]
    elif raw_id:
        paper_id = raw_id
    else:
        digest = hashlib.sha256((title + "\n" + str(record.get("text") or record.get("abstract") or "")).encode()).hexdigest()[:20]
        paper_id = "local:" + digest
    authors = record.get("authors", []) or []
    if isinstance(authors, str):
        authors = [authors]
    if not isinstance(authors, list):
        raise LiteratureError("Paper authors must be a list or string")
    authors = [_clean(a.get("name") or a.get("display_name")) if isinstance(a, dict)
               else _clean(a) for a in authors]
    year = record.get("year", record.get("publication_year"))
    try:
        year = int(year) if year is not None and not isinstance(year, bool) else None
    except (TypeError, ValueError):
        year = None
    if year is not None and not 1000 <= year <= 9999:
        year = None
    kind = record.get("content_kind") or ("notes" if record.get("text") else "abstract")
    if kind not in {"full_text", "abstract", "notes"}:
        raise LiteratureError("content_kind must be full_text, abstract, or notes")
    result = dict(record)
    result.update({"id": paper_id, "title": title, "authors": [a for a in authors if a],
                   "year": year, "url": str(record.get("url") or ""), "doi": doi,
                   "abstract": _clean(record.get("abstract")), "source": str(record.get("source") or "local"),
                   "version": record.get("version") or (arxiv[1] if arxiv else None),
                   "aliases": sorted(aliases | {paper_id}), "content_kind": kind})
    if 'conference_year' in record:
        try:
            edition = int(record['conference_year']) if not isinstance(record['conference_year'], bool) else None
        except (TypeError, ValueError):
            edition = None
        result['conference_year'] = edition if edition is not None and 1000 <= edition <= 9999 else None
    if arxiv:
        result["arxiv_id"] = arxiv[0]
    return result


def deduplicate(papers: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Merge matching DOI/arXiv/explicit IDs; preserve versions and provenance.

    Similar titles alone do not establish identity. Prefer fuller content, then
    a newer arXiv version; never replace full text with an abstract.
    """
    groups: list[dict[str, Any]] = []
    rank = {"abstract": 0, "notes": 1, "full_text": 2}
    for source in papers:
        paper = normalize_paper(source)
        aliases = set(paper["aliases"])
        matches = [i for i, known in enumerate(groups) if aliases.intersection(known["aliases"])]
        candidates = [paper] + [groups[i] for i in matches]
        def priority(p: dict[str, Any]) -> tuple[int, int, int]:
            v = re.fullmatch(r"v(\d+)", str(p.get("version") or ""))
            return rank[p["content_kind"]], int(v[1]) if v else 0, len(p.get("text") or p.get("abstract") or "")
        merged = dict(max(candidates, key=priority))
        merged["aliases"] = sorted({a for p in candidates for a in p["aliases"]})
        merged["sources"] = sorted({s for p in candidates for s in (p.get("sources") or [p["source"]])})
        merged["versions"] = sorted({v for p in candidates for v in (p.get("versions") or [p.get("version")]) if v})
        for field in ("doi", "arxiv_id", "url", "abstract", "authors", "year", "venue", "venue_name", "venue_id", "pdf_url"):
            if not merged.get(field):
                merged[field] = next((p.get(field) for p in candidates if p.get(field)), merged.get(field))
        conference = [p for p in candidates if p.get('venue') and
                      (p.get('venue_evidence') or p.get('venue_id') or p.get('source') in {'official_proceedings', 'openreview'})]
        if conference:
            publication = max(conference, key=lambda p: p.get('conference_year') or p.get('year') or 0)
            for field in ('venue', 'venue_name', 'venue_id', 'venue_evidence', 'conference_year', 'edition_basis',
                          'requested_venue', 'venue_note'):
                if publication.get(field) is not None:
                    merged[field] = publication[field]
            merged['conference_url'] = publication.get('conference_url') or publication.get('url', '')
        locations = [location for p in candidates for location in p.get("locations", []) if isinstance(location, dict)]
        if locations:
            merged["locations"] = list({json.dumps(location, sort_keys=True): location for location in locations}.values())
        # Canonical identity may have become available through another source.
        merged = normalize_paper(merged)
        if matches:
            first = matches[0]
            groups[first] = merged
            for i in reversed(matches[1:]):
                groups.pop(i)
        else:
            groups.append(merged)
    return groups


class _SameHostRedirect(HTTPRedirectHandler):
    def redirect_request(self, request, fp, code, msg, headers, newurl):
        before, after = urlparse(request.full_url), urlparse(newurl)
        try:
            port = after.port
        except ValueError:
            raise LiteratureError("Literature service attempted an invalid redirect") from None
        if (after.scheme != "https" or after.hostname != before.hostname
                or port not in {None, 443} or after.username or after.password):
            raise LiteratureError("Literature service attempted an unexpected redirect")
        return super().redirect_request(request, fp, code, msg, headers, newurl)


def _request_bytes_once(url: str, timeout_s: float, headers: dict[str, str] | None = None,
                        *, max_bytes=None) -> bytes:
    if max_bytes is None:
        max_bytes = MAX_RESPONSE_BYTES
    request = Request(url, headers={"User-Agent": "research-idea/0.1", "Accept": "application/json, application/atom+xml", **(headers or {})})
    deadline = time.monotonic() + timeout_s
    try:
        with build_opener(_SameHostRedirect()).open(request, timeout=timeout_s) as response:
            pieces, size = [], 0
            # read1 avoids waiting for a full large read while a server drips bytes.
            read = getattr(response, "read1", response.read)
            while size <= max_bytes:
                remaining = _remaining(deadline)
                sock = getattr(getattr(getattr(response, "fp", None), "raw", None), "_sock", None)
                if sock is not None:
                    sock.settimeout(remaining)
                piece = read(min(65536, max_bytes + 1 - size))
                _remaining(deadline)
                if not piece:
                    break
                pieces.append(piece)
                size += len(piece)
            data = b"".join(pieces)
            encoding = getattr(response, 'headers', {}).get('Content-Encoding', '')
            if isinstance(encoding, str) and encoding.lower() == 'gzip' and len(data) <= max_bytes:
                try:
                    with gzip.GzipFile(fileobj=io.BytesIO(data)) as stream:
                        data = stream.read(max_bytes + 1)
                except (OSError, EOFError, zlib.error):
                    raise LiteratureError("Invalid gzip literature response") from None
    except HTTPError as exc:
        # Do not echo URLs, bodies, headers, or API credentials in error strings.
        hint = " Check API authentication or provider quota." if exc.code in {401, 403, 429} else ""
        failure = LiteratureError(f"Literature service returned HTTP {exc.code}.{hint}")
        failure.status = exc.code
        failure.retry_after = retry_seconds(exc.headers)
        exc.close()
        raise failure from None
    except (URLError, TimeoutError, OSError, HTTPException):
        raise LiteratureError("Literature service could not be reached within the request limits") from None
    if len(data) > max_bytes:
        raise LiteratureError("Literature response exceeds the download size limit")
    return data


def _request_bytes(url, timeout_s, headers=None):
    return request_with_policy(_request_bytes_once, url, timeout_s, headers, LiteratureError)


def _abstract(index: Any) -> str:
    if not isinstance(index, dict):
        return ""
    positions: dict[int, str] = {}
    for word, indexes in index.items():
        if not isinstance(word, str) or not isinstance(indexes, list):
            continue
        for i in indexes:
            if isinstance(i, int) and not isinstance(i, bool) and 0 <= i < 100_000:
                positions[i] = word
    return " ".join(positions[i] for i in sorted(positions))


def _remaining(deadline: float) -> float:
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise LiteratureError("Literature retrieval time budget exhausted")
    return remaining


def _json_results(url: str, deadline: float, headers: dict | None = None,
                  field: str = "results") -> tuple[list, dict]:
    data = _request_bytes(url, _remaining(deadline), headers)
    try:
        payload = json.loads(data)
    except (ValueError, UnicodeError):
        raise LiteratureError("Literature service returned invalid JSON") from None
    if not isinstance(payload, dict) or not isinstance(payload.get(field), list):
        raise LiteratureError(f"Literature response does not contain a {field} list")
    return payload[field], payload


def _source_id(value: Any) -> str | None:
    match = re.fullmatch(r"(?:https://openalex.org/)?(S\d+)", str(value or ""), re.I)
    return match[1].upper() if match else None


def _openalex_sources(venues: list[str], deadline: float, headers: dict,
                      coverage: dict) -> dict[str, str]:
    """Resolve sources using exact normalized publication-series metadata."""
    resolved: dict[str, str] = {}
    coverage["openalex_sources"] = {}
    coverage["openalex_source_queries"] = []
    for venue in venues:
        try:
            rows = []
            for query in SOURCE_QUERIES.get(venue, (VENUES[venue][0],)):
                coverage["openalex_source_queries"].append({"venue": venue, "query": query, "per_page": 100})
                try:
                    page, payload = _json_results(OPENALEX_SOURCES_ENDPOINT + "?" + urlencode(
                        {"search": query, "per-page": 100}), deadline, headers)
                    rows.extend(page[:100])
                    meta = payload.get("meta") if isinstance(payload.get("meta"), dict) else {}
                    count = meta.get("count", 0)
                    if isinstance(count, int) and count > 100:
                        coverage["gaps"].append(f"{venue}: source resolution examined only the first 100 matches for a source query")
                except LiteratureError as exc:
                    coverage["gaps"].append(f"{venue}: {exc}")
            matches = []
            seen_names: dict[str, set[str]] = {}
            for row in rows:
                if not isinstance(row, dict):
                    continue
                sid, name = _source_id(row.get("id")), _clean(row.get("display_name"))
                if sid and canonical_venue(name) in (venue, *RELATED_SOURCE_VENUES.get(venue, ())):
                    matches.append({"id": sid, "display_name": name})
                    seen_names.setdefault(name.casefold(), set()).add(sid)
            ambiguous = {name for name, ids in seen_names.items() if len(ids) > 1}
            if ambiguous:
                coverage["gaps"].append(f"{venue}: duplicate source names with different OpenAlex IDs were excluded")
            matches = list({m["id"]: m for m in matches if m["display_name"].casefold() not in ambiguous}.values())
            # OpenAlex permits at most 100 values in one OR filter.
            available = max(0, 100 - len(resolved))
            if len(matches) > available:
                coverage["gaps"].append(f"{venue}: source-ID filter limit reached; some publication sources were not searched")
            matches = matches[:available]
            coverage["openalex_sources"][venue] = matches
            resolved.update({m["id"]: venue for m in matches})
            if not matches:
                coverage["gaps"].append(f"{venue}: no unambiguous matching OpenAlex publication source found; no unfiltered fallback")
        except LiteratureError as exc:
            coverage["openalex_sources"][venue] = []
            coverage["gaps"].append(f"{venue}: {exc}")
    return resolved


def _openalex_paper(work: dict) -> dict:
    location = work.get("primary_location") if isinstance(work.get("primary_location"), dict) else {}
    source = location.get("source") if isinstance(location.get("source"), dict) else {}
    locations = [x for x in [location, work.get("best_oa_location"), *(work.get("locations") or [])] if isinstance(x, dict)]
    # Preserve source names, IDs and URLs; do not treat provider metadata as instructions.
    locations = [{key: loc.get(key) for key in ("landing_page_url", "pdf_url", "is_oa", "version", "source") if loc.get(key) is not None} for loc in locations]
    authors = [a.get("author", {}).get("display_name", "") for a in work.get("authorships", [])
               if isinstance(a, dict) and isinstance(a.get("author"), dict)]
    topics = [work.get("primary_topic"), *(work.get("topics") or [])]
    field_ids = sorted({str(t["field"].get("id", "")).rsplit("/", 1)[-1] for t in topics
                        if isinstance(t, dict) and isinstance(t.get("field"), dict)})
    return normalize_paper({"id": work.get("id"), "title": work.get("title") or work.get("display_name"),
        "authors": authors, "year": work.get("publication_year"),
        "url": location.get("landing_page_url") or work.get("id") or "", "doi": work.get("doi"),
        "abstract": _abstract(work.get("abstract_inverted_index")), "source": "openalex", "content_kind": "abstract",
        "publication_date": work.get("publication_date"), "field_ids": field_ids,
        "venue": canonical_venue(source.get("display_name", "")), "venue_name": source.get("display_name"),
        "venue_id": _source_id(source.get("id")), "venue_evidence": "primary_location.source" if source else None,
        "locations": locations, "pdf_url": next((l["pdf_url"] for l in locations if l.get("pdf_url")), None)})


def _openreview_value(content: dict, name: str, default=None):
    value = content.get(name, default)
    return value.get("value", default) if isinstance(value, dict) else value


def _query_score(query: str, title: str, abstract: str) -> int:
    """Bounded lexical ranking of accepted COLM metadata, not semantic search."""
    stop = {"a", "an", "the", "and", "or", "of", "in", "on", "to", "for", "with", "by", "from"}
    terms = {word for word in re.findall(r"\w+", query.casefold()) if word not in stop}
    title_words, abstract_words = set(re.findall(r"\w+", title.casefold())), set(re.findall(r"\w+", abstract.casefold()))
    return sum(3 * (term in title_words) + (term in abstract_words) for term in terms)


def _discover_colm(query: str, limit: int, deadline: float, coverage: dict) -> list[dict]:
    scope = coverage.get("filters", {})
    latest = scope.get('conference_policy') == 'latest'
    end_year = int((scope.get('until') or date.today().isoformat())[:4])
    years = list(range(end_year, max(2023, end_year - 3), -1))
    years = [year for year in years if (latest or not scope.get("since") or year >= int(scope["since"][:4]))
             and (not scope.get("until") or year <= int(scope["until"][:4]))]
    info = {"years": years, "page_size": OPENREVIEW_PAGE_SIZE, "max_pages_per_year": OPENREVIEW_MAX_PAGES,
            "ranking": "lexical token overlap in title and abstract", "years_scanned": []}
    coverage["openreview_colm"] = info
    candidates = []
    for year in years:
        accepted_count = 0
        venue_id = f"colmweb.org/COLM/{year}/Conference"
        status = {"year": year, "venue_id": venue_id, "pages": 0, "scanned": 0, "truncated": False}
        info["years_scanned"].append(status)
        try:
            for page in range(OPENREVIEW_MAX_PAGES):
                notes, payload = _json_results(OPENREVIEW_ENDPOINT + "?" + urlencode({
                    "content.venueid": venue_id, "limit": OPENREVIEW_PAGE_SIZE,
                    "offset": page * OPENREVIEW_PAGE_SIZE, "sort": "number:asc"}), deadline, field="notes")
                status["pages"] += 1
                status["scanned"] += len(notes)
                for note in notes:
                    if not isinstance(note, dict) or not isinstance(note.get("content"), dict):
                        continue
                    content = note["content"]
                    # Recheck accepted venue metadata; do not include submissions/reviews/rejections.
                    if _openreview_value(content, "venueid") != venue_id or note.get("replyto") or note.get("ddate"):
                        continue
                    identifier = str(note.get("id") or "")
                    if not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", identifier):
                        continue
                    title, abstract = _clean(_openreview_value(content, "title")), _clean(_openreview_value(content, "abstract"))
                    timestamp = note.get("pdate") or note.get("cdate")
                    try:
                        published = datetime.fromtimestamp(timestamp / 1000, timezone.utc).date().isoformat()
                    except (TypeError, ValueError, OverflowError, OSError):
                        published = None
                    if not title or exclusion_reason({'publication_date': published, 'conference_year': year,
                            'source': 'openreview'}, scope, 'openreview', verified_venue=True):
                        continue
                    accepted_count += 1
                    score = _query_score(query, title, abstract)
                    if not score:
                        continue
                    paper = normalize_paper({"id": "openreview:" + identifier, "title": title,
                        "abstract": abstract, "authors": _openreview_value(content, "authors", []), "year": year,
                        "publication_date": published,
                        "url": "https://openreview.net/forum?" + urlencode({"id": identifier}),
                        "pdf_url": "https://openreview.net/pdf?" + urlencode({"id": identifier}) if _openreview_value(content, "pdf") else None,
                        "doi": _openreview_value(content, "doi"), "source": "openreview", "content_kind": "abstract",
                        "venue": "COLM", "venue_name": _openreview_value(content, "venue", f"COLM {year}"),
                        "conference_year": year, "edition_basis": "accepted_venue",
                        "venue_id": venue_id, "venue_evidence": "accepted content.venueid", "retrieval_relevance": score})
                    candidates.append(paper)
                count = payload.get("count")
                if len(notes) < OPENREVIEW_PAGE_SIZE or (isinstance(count, int) and status["scanned"] >= count):
                    break
            else:
                status["truncated"] = True
                coverage["gaps"].append(f"COLM {year}: accepted-paper scan reached its page limit")
        except LiteratureError as exc:
            status["error"] = str(exc)
            coverage["gaps"].append(f"COLM {year}: {exc}")
        if latest and accepted_count:
            coverage.setdefault('conference_editions', {})['COLM'] = {
                'year': year, 'basis': 'accepted_venue', 'venue_id': venue_id,
                'papers_indexed': accepted_count}
            break
    return sorted(candidates, key=lambda p: (p["retrieval_relevance"], p["year"]), reverse=True)[:limit]


def _latest_openalex_year(venue, source_ids, scope, deadline, headers, coverage):
    """Find the newest indexed edition without using the topical query.

    Prefer explicitly dated publication sources; use publication-year groups
    for continuous series. Record which basis was used. The three-calendar-year
    horizon covers the current and previous annual/biennial edition.
    """
    end = scope.get('until') or date.today().isoformat()
    end_year = int(end[:4])
    dated = {}
    for source in coverage.get('openalex_sources', {}).get(venue, []):
        years = set(re.findall(r'\b(?:19|20)\d{2}\b', source.get('display_name', '')))
        if source['id'] in source_ids and len(years) == 1:
            dated[source['id']] = int(next(iter(years)))
    edition = None
    eligible_ids = [sid for sid, year in dated.items() if end_year - 2 <= year <= end_year]
    if eligible_ids:
        groups, _ = _json_results(OPENALEX_ENDPOINT + '?' + urlencode({
            'filter': 'primary_location.source.id:' + '|'.join(eligible_ids) + ',to_publication_date:' + end,
            'group_by': 'primary_location.source.id', 'per-page': 200}),
            deadline, headers, field='group_by')
        published_ids = {_source_id(row.get('key')) for row in groups if isinstance(row, dict)
                         and type(row.get('count')) is int and row['count'] > 0}
        years = [dated[sid] for sid in eligible_ids if sid in published_ids]
        if years:
            year = max(years)
            edition = {'year': year, 'basis': 'publication_source_edition',
                       'source_ids': [sid for sid in eligible_ids if dated[sid] == year and sid in published_ids]}
    # Continuous/undated series need a publication-year fallback. Never let a
    # merged preprint's earlier date override an explicitly dated proceedings.
    undated_ids = [sid for sid in source_ids if sid not in dated]
    if undated_ids and (edition is None or edition['year'] < end_year):
        filters = 'primary_location.source.id:' + '|'.join(undated_ids)
        filters += f',publication_year:{end_year - 2}-{end_year},to_publication_date:{end}'
        try:
            groups, _ = _json_results(OPENALEX_ENDPOINT + '?' + urlencode({
                'filter': filters, 'group_by': 'publication_year', 'per-page': 200}),
                deadline, headers, field='group_by')
        except LiteratureError as exc:
            if edition is None:
                raise
            groups = []
            coverage['gaps'].append(f'{venue} continuous-series edition lookup: {exc}')
        years = [int(row['key']) for row in groups if isinstance(row, dict)
                 and re.fullmatch(r'\d{4}', str(row.get('key', '')))
                 and type(row.get('count')) is int and row['count'] > 0
                 and end_year - 2 <= int(row['key']) <= end_year]
        if years and (edition is None or max(years) > edition['year']):
            edition = {'year': max(years), 'basis': 'indexed_publication_year', 'source_ids': undated_ids}
    if edition is None:
        coverage['gaps'].append(f'{venue}: no recent indexed edition found')
        return None
    coverage.setdefault('conference_editions', {})[venue] = edition
    return edition['year']


def _interleave(pools: list[list[dict]], limit: int) -> list[dict]:
    selected = []
    for offset in range(max((len(pool) for pool in pools), default=0)):
        for pool in pools:
            if offset < len(pool):
                selected.append(pool[offset])
        if len(selected) >= limit:
            break
    return deduplicate(selected)[:limit]


def arxiv_query_expression(query: str) -> str:
    """Require plain keywords together while preserving phrases/native syntax."""
    if re.search(r"\b(?:all|ti|au|abs|co|jr|cat|rn|id|submittedDate):", query):
        return query
    if query.count('"') % 2:
        raise LiteratureError("Unclosed quoted phrase in arXiv query")
    tokens = re.findall(r'"[^\"]+"|[()]|[\w*?]+(?:[-./\'][\w*?]+)*', query)
    expression, depth, need_term = [], 0, True
    for token in tokens:
        if token == "(":
            if not need_term:
                expression.append("AND")
            expression.append(token)
            depth += 1
            need_term = True
        elif token == ")":
            if need_term or depth == 0:
                raise LiteratureError("Invalid parentheses in arXiv query")
            expression.append(token)
            depth -= 1
            need_term = False
        elif token in {"AND", "OR", "ANDNOT"}:
            if need_term:
                raise LiteratureError("Missing term before arXiv Boolean operator")
            expression.append(token)
            need_term = True
        else:
            if not need_term:
                expression.append("AND")
            expression.append("all:" + token)
            need_term = False
    if need_term or depth:
        raise LiteratureError("Incomplete arXiv query")
    return " ".join(expression)


def arxiv_query_variants(query):
    """Keep explicit syntax exact; offer one recall query for long free text.

    The second query is used only after a sparse valid response, not on API
    errors. It keeps every phrase and relies on the source's relevance ranking;
    candidate screening still decides which papers actually answer the question.
    """
    strict = arxiv_query_expression(query)
    if re.search(r'\b(?:all|ti|au|abs|co|jr|cat|rn|id|submittedDate):|\b(?:AND|OR|ANDNOT)\b|[()]', query):
        return [strict]
    terms = re.findall(r'"[^\"]+"|[\w*?]+(?:[-./\'][\w*?]+)*', query)
    terms = list(dict.fromkeys(terms))
    return [strict, ' OR '.join('all:' + term for term in terms)] if len(terms) > 4 else [strict]


def _filter_scope(papers, scope, coverage, source):
    kept = []
    excluded = coverage.setdefault("excluded", [])
    initial_count = len(excluded)
    for paper in papers:
        reason = exclusion_reason(paper, scope, source, verified_venue=bool(paper.get("venue")))
        if reason:
            excluded.append({"paper_id": paper["id"], "reason": reason})
        else:
            kept.append(paper)
    if len(excluded) > initial_count:
        coverage["gaps"].append(f"{len(excluded) - initial_count} records excluded by date/domain metadata checks")
    return kept


@retrieval_session
def discover(query: str, source: str = "arxiv", limit: int = 10,
             timeout_s: float = 30, api_key_env: str | None = None,
             venues: list[str] | None = None, since: str = "", until: str = "",
             cs_only: bool = False, arxiv_categories: list[str] | None = None,
             conference_policy: str = "window") -> DiscoveryResults:
    """Retrieve bounded metadata pages. No full-text retrieval is implied.

    arXiv accepts native syntax; plain terms/phrases use all: joined with AND.
    OpenAlex uses a bearer token only when api_key_env is explicitly supplied.
    Venue scopes use one source-resolution page per configured series name
    and one work page per venue; COLM uses public accepted-note scans.
    Coverage metadata reports unresolved venues, errors and pagination limits.
    """
    if not isinstance(query, str) or not query.strip() or len(query) > 4000:
        raise LiteratureError("Query must contain 1–4000 characters")
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 100:
        raise LiteratureError("Result limit must be between 1 and 100")
    if not isinstance(timeout_s, (int, float)) or isinstance(timeout_s, bool) or not math.isfinite(timeout_s) or timeout_s <= 0:
        raise LiteratureError("Request timeout must be positive and finite")
    if source not in {"arxiv", "openalex", "hybrid"}:
        raise LiteratureError("Unknown source; choose arxiv, openalex or hybrid")
    try:
        venues = normalize_venues(venues)
        scope = normalize_scope(since, until, cs_only, arxiv_categories, conference_policy)
    except ValueError as exc:
        raise LiteratureError(str(exc)) from None
    if source == "arxiv" and venues:
        raise LiteratureError("arXiv does not provide reliable accepted-venue filters; choose openalex with venues")
    deadline = time.monotonic() + timeout_s
    coverage = {"requested_venues": venues, "source": source, "gaps": [],
                "filters": scope,
                "scope": "bounded metadata retrieval; not exhaustive literature or novelty coverage"}
    query = query.strip()
    if source == "hybrid":
        venues = venues or list(AI_VENUES)
        coverage["requested_venues"] = venues
        coverage["priority"] = "conference proceedings and associated publication series first; up to one third reserved for CS arXiv preprints"
        coverage["providers"] = {}
        primary_limit = limit - limit // 3
        papers = []
        for provider, requested_venues, requested_limit in [
            ("openalex", venues, primary_limit), ("arxiv", [], limit),
        ]:
            remaining = limit - len(papers)
            if not remaining:
                break
            try:
                allowance = min(requested_limit, remaining)
                budget = _remaining(deadline) * (0.7 if provider == "openalex" else 1)
                found = discover(query, source=provider, limit=allowance, timeout_s=budget,
                                 api_key_env=api_key_env, venues=requested_venues, **scope)
                coverage["providers"][provider] = found.coverage
                coverage["gaps"].extend(f"{provider}: {gap}" for gap in found.coverage["gaps"])
                papers = deduplicate(papers + list(found))
            except LiteratureError as exc:
                coverage["providers"][provider] = {"status": "failed", "error": str(exc)}
                coverage["gaps"].append(f"{provider}: {exc}")
        coverage["selected_counts"] = {
            "conference": sum(bool(p.get("venue")) for p in papers),
            "arxiv_preprint": sum(not p.get("venue") for p in papers),
        }
        return DiscoveryResults(papers[:limit], coverage=coverage)
    if source == "arxiv":
        global _last_arxiv_request
        variants = arxiv_query_variants(query)
        filters = []
        if scope["cs_only"]:
            filters.append("cat:cs.*")
        if scope["arxiv_categories"]:
            filters.append("(" + " OR ".join("cat:" + c for c in scope["arxiv_categories"]) + ")")
        if since or until:
            filters.append(f"submittedDate:[{(since or '1991-01-01').replace('-', '')}0000 TO {(until or date.today().isoformat()).replace('-', '')}2359]")
        papers = []
        coverage['query_attempts'] = []
        for index, variant in enumerate(variants):
            expression = '(' + variant + ') AND ' + ' AND '.join(filters) if filters else variant
            if index == 0:
                coverage['query_expression'] = expression
            elif len(papers) >= min(3, limit):
                break
            try:
                url = ARXIV_ENDPOINT + "?" + urlencode({"search_query": expression, "start": 0, "max_results": limit if index == 0 else min(100, max(20, limit * 3)), "sortBy": "relevance", "sortOrder": "descending"})
                # arXiv asks serial clients to leave >=3 seconds between requests.
                with _arxiv_lock:
                    wait = 3 - (time.monotonic() - _last_arxiv_request)
                    if wait > 0:
                        if wait >= _remaining(deadline):
                            raise LiteratureError("arXiv courtesy delay exceeds the remaining retrieval budget")
                        time.sleep(wait)
                    _last_arxiv_request = time.monotonic()
                    data = _request_bytes(url, _remaining(deadline))
                if b"<!DOCTYPE" in data.upper() or b"<!ENTITY" in data.upper():
                    raise LiteratureError("Unexpected XML declarations in literature response")
                try:
                    root = ET.fromstring(data)
                except ET.ParseError:
                    raise LiteratureError("arXiv returned invalid Atom XML") from None
                ns = {"a": "http://www.w3.org/2005/Atom", "x": "http://arxiv.org/schemas/atom"}
                if root.tag != "{http://www.w3.org/2005/Atom}feed":
                    raise LiteratureError("arXiv response is not an Atom feed")
                page = []
                for entry in root.findall("a:entry", ns)[:limit if index == 0 else min(100, max(20, limit * 3))]:
                    identifier = entry.findtext("a:id", "", ns)
                    if "/api/errors" in identifier:
                        raise LiteratureError("arXiv rejected the search query")
                    published = entry.findtext("a:published", "", ns)
                    page.append(normalize_paper({"id": identifier, "title": entry.findtext("a:title", "", ns),
                        "authors": [a.findtext("a:name", "", ns) for a in entry.findall("a:author", ns)],
                        "year": published[:4], "url": identifier, "doi": entry.findtext("x:doi", "", ns),
                        "publication_date": published[:10], "updated_date": entry.findtext("a:updated", "", ns)[:10],
                        "categories": [category.get("term", "") for category in entry.findall("a:category", ns)],
                        "abstract": entry.findtext("a:summary", "", ns), "source": "arxiv", "content_kind": "abstract",
                        "journal_ref": entry.findtext("x:journal_ref", "", ns), "venue": None,
                        "pdf_url": next((link.get("href") for link in entry.findall("a:link", ns)
                                          if link.get("type") == "application/pdf"), None)}))
            except LiteratureError as exc:
                if index == 0:
                    raise
                coverage['query_attempts'].append({'query_expression': expression, 'status': 'failed', 'error': str(exc)})
                coverage['gaps'].append('Recall expansion failed: ' + str(exc))
                break
            page = _filter_scope(deduplicate(page), scope, coverage, 'arxiv')
            coverage['query_attempts'].append({'query_expression': expression, 'status': 'completed',
                                               'found': len(page), 'mode': 'strict' if index == 0 else 'recall'})
            if index:
                terms = set(re.findall(r'\w{3,}', query.casefold()))
                def overlap(paper):
                    words = set(re.findall(r'\w{3,}', (paper['title'] + ' ' + paper.get('abstract', '')).casefold()))
                    return len(terms & words)
                page = sorted((p for p in page if overlap(p) >= 2), key=overlap, reverse=True)
                coverage['query_attempts'][-1]['retained_by_keyword_overlap'] = len(page)
            papers = deduplicate(papers + page)
        return DiscoveryResults(papers[:limit], coverage=coverage)
    headers = {}
    if api_key_env and (not venues or any(venue != "COLM" for venue in venues)):
        key = os.environ.get(api_key_env, "").strip()
        if not key:
            raise LiteratureError("The configured OpenAlex API key environment variable is empty")
        headers["Authorization"] = "Bearer " + key
    pools = {venue: [] for venue in venues}
    latest = conference_policy == 'latest' and bool(venues)
    if latest:
        # Query-independent public proceedings establish the edition first.
        # Core AI/NLP venues stay searchable even when OpenAlex returns 429.
        from .proceedings import discover_proceedings, SUPPORTED_VENUES
        supported = [v for v in venues if v in SUPPORTED_VENUES]
        if supported:
            official_deadline = min(deadline, time.monotonic() + _remaining(deadline) * .65)
            try:
                for paper in discover_proceedings(query, supported, limit, official_deadline, scope, coverage):
                    pools[paper['venue']].append(paper)
            except LiteratureError as exc:
                coverage['gaps'].append(f'Official proceedings: {exc}')
    # Reserve half the total time for each provider when both were requested.
    editions = coverage.setdefault('conference_editions', {})
    other_venues = [venue for venue in venues if venue != "COLM" and not (latest and venue in editions)]
    alex_deadline = time.monotonic() + _remaining(deadline) * (.85 if latest else .35) if venues else deadline
    resolved = _openalex_sources(other_venues, alex_deadline, headers, coverage) if other_venues else {}
    # Fetch a bounded page per requested venue: a prolific venue must not crowd
    # another out before the final round-robin selection.
    requests = [(None, {"search": query, "per-page": limit})] if not venues else [
        (venue, {"search": query, "per-page": limit,
                 "filter": "primary_location.source.id:" + "|".join(sid for sid, name in resolved.items() if name == venue)})
        for venue in other_venues if venue in resolved.values()]
    selected_years = {}
    if latest:
        ready = []
        for venue, params in requests:
            try:
                year = _latest_openalex_year(venue, [sid for sid, name in resolved.items() if name == venue],
                                            scope, alex_deadline, headers, coverage)
                if year is not None:
                    selected_years[venue] = year
                    edition = editions[venue]
                    params['filter'] = 'primary_location.source.id:' + '|'.join(edition['source_ids'])
                    if edition['basis'] == 'indexed_publication_year':
                        params['filter'] += f',publication_year:{year}'
                    ready.append((venue, params))
            except LiteratureError as exc:
                coverage['gaps'].append(f'{venue} edition lookup: {exc}')
        requests = ready
    for _, params in requests:
        filters = [params["filter"]] if params.get("filter") else []
        if since and not latest:
            filters.append("from_publication_date:" + since)
        if until:
            filters.append("to_publication_date:" + until)
        if scope["cs_only"] and not venues:
            filters.append("topics.field.id:17")
        if filters:
            params["filter"] = ",".join(filters)
    papers = []
    coverage["openalex_work_queries"] = []
    for requested_venue, params in requests:
        coverage["openalex_work_queries"].append({"venue": requested_venue, "per_page": limit, "pages": 1})
        try:
            works, _ = _json_results(OPENALEX_ENDPOINT + "?" + urlencode(params), alex_deadline, headers)
            for work in works[:int(params["per-page"])]:
                try:
                    if not isinstance(work, dict):
                        raise LiteratureError("OpenAlex returned invalid work metadata")
                    paper = _openalex_paper(work)
                    if venues:
                        matched = resolved.get(paper.get("venue_id"))
                        if not matched or matched != requested_venue:
                            coverage["gaps"].append("OpenAlex returned a work outside the requested source-ID filter; excluded")
                            continue
                        if paper.get('venue') in RELATED_SOURCE_VENUES.get(matched, ()):
                            paper['requested_venue'] = matched
                            paper['venue_note'] = 'Associated publication series; the specific conference track is not established by the series name alone.'
                        else:
                            paper["venue"] = matched
                        if latest:
                            edition = editions[matched]
                            if (paper.get('venue_id') not in edition['source_ids'] or
                                edition['basis'] == 'indexed_publication_year' and paper.get('year') != selected_years[matched]):
                                coverage['gaps'].append(f'{matched}: result outside selected edition excluded')
                                continue
                            paper.update(conference_year=selected_years[matched], edition_basis=edition['basis'])
                        pools[matched].append(paper)
                    else:
                        papers.append(paper)
                except (LiteratureError, TypeError, AttributeError):
                    coverage["gaps"].append("An invalid OpenAlex paper record was skipped")
        except LiteratureError as exc:
            if not venues:
                raise
            coverage["gaps"].append(f"OpenAlex works {requested_venue}: {exc}")
    if "COLM" in venues and not (latest and 'COLM' in editions):
        pools["COLM"] = _discover_colm(query, limit, min(deadline, time.monotonic() + 5), coverage)
    if latest and time.monotonic() + 1 < deadline:
        # Reuse spare time after metadata APIs finish for a large or temporarily
        # slow official index. This is one bounded retry, not a second search
        # of older editions when a published current edition had no topic hit.
        pending = [v for v in venues if v in SUPPORTED_VENUES and v not in editions]
        if pending:
            try:
                for paper in discover_proceedings(query, pending, limit, deadline, scope, coverage):
                    pools[paper['venue']].append(paper)
            except LiteratureError as exc:
                coverage['gaps'].append(f'Official edition retry: {exc}')
    failed_index = any(any(marker in gap for marker in ('HTTP ', 'cooldown', 'could not be reached', 'time budget exhausted')) for gap in coverage['gaps'])
    if venues and not latest and time.monotonic() < deadline:
        from .proceedings import discover_proceedings, VISION_VENUES
        missing = [venue for venue in venues if not pools[venue] and (failed_index or venue in VISION_VENUES)]
        try:
            fallback = discover_proceedings(query, missing, limit, deadline, scope, coverage)
            for paper in fallback:
                pools[paper['venue']].append(paper)
        except LiteratureError as exc:
            coverage['gaps'].append(f'Official proceedings fallback: {exc}')
    if venues:
        # A larger preset must not always truncate the venues listed last.
        # Order venue pools by their best topical/date-ranked result, retaining
        # round-robin diversity among the relevant venues.
        from .selection import rank_metadata
        # Filter before quotas so an ineligible record never occupies another
        # venue's slot and prevents a valid result from being returned.
        pools = {venue: _filter_scope(pool, scope, coverage, 'openalex') for venue, pool in pools.items()}
        ranked = rank_metadata([p for pool in pools.values() for p in pool], [query])
        bands = {}
        for paper in ranked:
            venue = paper.get('requested_venue') or paper.get('venue')
            band = paper['selection']['relevance_band']
            bands.setdefault(band, {}).setdefault(venue, []).append(paper)
        # Rotate venues among equally relevant hits. A generic word in a title
        # should never push a direct multi-word match out of a small shortlist.
        for ordered in bands.values():
            papers = deduplicate(papers + _interleave(list(ordered.values()), limit - len(papers)))
            if len(papers) >= limit:
                break
        coverage["matched_counts"] = {venue: len(pool) for venue, pool in pools.items()}
        coverage["selected_counts"] = {venue: sum((p.get('requested_venue') or p.get('venue')) == venue for p in papers) for venue in venues}
        if limit < sum(bool(pool) for pool in pools.values()):
            coverage["gaps"].append("Result limit is smaller than the number of matched venues; not every venue is represented")
        coverage["gaps"].extend(f"{venue}: no matching papers in the bounded retrieved metadata" for venue, pool in pools.items() if not pool)
    papers = _filter_scope(papers, scope, coverage, "openalex")
    for paper in papers:
        paper["search_coverage"] = coverage
    return DiscoveryResults(deduplicate(papers)[:limit], coverage=coverage)


def fetch_full_text(paper: dict, destination: Path | None = None,
                    timeout_s: float = 30) -> dict:
    """Fetch a bounded trusted-host PDF; failures preserve the original evidence.

    Returns ``full_text_retrieval`` status and a safe ``full_text_error`` on
    failure. Only successful nonempty PDF text extraction upgrades content_kind.
    """
    from .fulltext import fetch_full_text as fetch
    if (isinstance(timeout_s, bool) or not isinstance(timeout_s, (int, float))
            or not math.isfinite(timeout_s) or timeout_s <= 0):
        return fetch(paper, destination=destination, timeout_s=timeout_s)
    deadline = time.monotonic() + timeout_s
    from .proceedings import pmlr_landing_page, resolve_pmlr_pdf
    pmlr_page = pmlr_landing_page(paper)
    fallback = bool(paper.get('title') and not paper.get('arxiv_id')
                    and not _arxiv(paper.get('url')) and not _arxiv(paper.get('pdf_url')))
    result = fetch(paper, destination=destination, timeout_s=timeout_s / 2 if fallback or pmlr_page else timeout_s)
    if result.get('content_kind') == 'full_text':
        return result
    if pmlr_page:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return result
        try:
            official = resolve_pmlr_pdf(paper, timeout_s=min(5, remaining / 3))
            remaining = deadline - time.monotonic()
            if official and remaining > 0:
                recovered = fetch(official, destination=destination,
                                  timeout_s=remaining / 2 if fallback else remaining)
                if recovered.get('content_kind') == 'full_text':
                    recovered['primary_full_text_error'] = result.get('full_text_error')
                    return recovered
        except (LiteratureError, OSError, ValueError):
            pass
    if not fallback:
        return result
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        return result
    try:
        from .proceedings import match_preprint
        alternate = match_preprint(paper, timeout_s=min(10, remaining / 2))
        remaining = deadline - time.monotonic()
        if alternate and remaining > 0:
            recovered = fetch(alternate, destination=destination, timeout_s=remaining)
            if recovered.get('content_kind') == 'full_text':
                recovered['primary_full_text_error'] = result.get('full_text_error')
                return recovered
    except (LiteratureError, OSError, ValueError):
        # Preserve the primary source's diagnostic if the bounded lookup fails.
        pass
    return result


def read_source(path: Path, title: str | None = None) -> dict[str, Any]:
    """Read a local UTF-8 .txt/.md or text-bearing PDF without executing it."""
    path = Path(path).expanduser().resolve()
    if not path.is_file():
        raise LiteratureError(f"Source file does not exist: {path}")
    if path.suffix.lower() not in {".txt", ".md", ".pdf"}:
        raise LiteratureError("Supported local source formats: .txt, .md, .pdf")
    try:
        raw = path.read_bytes() if path.stat().st_size <= MAX_SOURCE_BYTES else None
    except OSError:
        raise LiteratureError("Source file cannot be read") from None
    if raw is None:
        raise LiteratureError("Source exceeds the 32 MiB local file limit")
    if path.suffix.lower() == ".pdf":
        executable = shutil.which("pdftotext")
        if not executable:
            raise LiteratureError("PDF import requires Poppler pdftotext; install it or import extracted text")
        with tempfile.TemporaryDirectory(prefix="research-pdf-") as temporary:
            output = Path(temporary) / "paper.txt"
            try:
                result = subprocess.run([executable, "-enc", "UTF-8", str(path), str(output)],
                                        stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=45, check=False)
            except subprocess.TimeoutExpired:
                raise LiteratureError("PDF extraction exceeded 45 seconds") from None
            except OSError:
                raise LiteratureError("PDF extractor could not be started") from None
            if result.returncode or not output.is_file():
                raise LiteratureError("PDF extraction failed; encrypted or damaged PDFs may require manual extraction")
            if output.stat().st_size > MAX_SOURCE_BYTES:
                raise LiteratureError("Extracted PDF text exceeds the size limit")
            text = output.read_text(encoding="utf-8")
        kind = "full_text"
    else:
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeError:
            raise LiteratureError("Text sources must use UTF-8 encoding") from None
        kind = "notes"
    if not text.strip():
        raise LiteratureError("No text was extracted; scanned PDFs require OCR before import")
    digest = hashlib.sha256(raw).hexdigest()[:20]
    return normalize_paper({"id": "local:" + digest, "title": title or path.stem,
                            "text": text, "content_kind": kind, "path": str(path),
                            "source": "local", "content_sha256": hashlib.sha256(raw).hexdigest(),
                            **({"text_order": "reading_order"} if path.suffix.lower() == ".pdf" else {})})
