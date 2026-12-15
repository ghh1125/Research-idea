"""ACM Multimedia proceedings and the organisers' public main-track catalogues."""
from __future__ import annotations

from datetime import date
import json
import re
import time
from urllib.parse import urlencode

from .literature import LiteratureError, _remaining
from .proceedings import Document, official_records
from .retrieval_transport import request_with_policy
from .search_scope import exclusion_reason
from .selection import rank_metadata

CROSSREF = 'https://api.crossref.org/works?'
HEADERS = {'Accept': 'application/json', 'Accept-Encoding': 'gzip'}
SERIES = 'ACM International Conference on Multimedia'
REGULAR_2025 = 'https://acmmm2025.org/accepted-regular-papers/'
PAGE_SIZE = 1000
MAX_PAGES = 3


def _works(params, deadline):
    from .literature import _request_bytes
    data = _request_bytes(CROSSREF + urlencode(params), min(12, _remaining(deadline)), HEADERS)
    try:
        result = json.loads(data)['message']
        if isinstance(result.get('items'), list):
            return result
    except (TypeError, ValueError, AttributeError, KeyError, RecursionError):
        pass
    raise LiteratureError('Invalid ACM proceedings metadata from Crossref')


def _title(item):
    titles = item.get('title') if isinstance(item, dict) else None
    if isinstance(titles, list) and titles and isinstance(titles[0], str):
        return ' '.join(titles[0].split())
    return ''


def volumes(start, until, deadline):
    """Only ACM's exact proceedings series. MM Asia, workshops etc. also match the API query."""
    result = _works({'filter': f'prefix:10.1145,type:proceedings,from-pub-date:{start}-01-01,until-pub-date:{until}',
                     'query.title': SERIES, 'select': 'title,DOI,published', 'rows': 20}, deadline)
    editions = {}
    for v in result['items']:
        title = _title(v)
        if not re.fullmatch(r'Proceedings of the \d+(?:st|nd|rd|th) ' + SERIES, title, re.I):
            continue
        doi = v.get('DOI')
        if not isinstance(doi, str) or not re.fullmatch(r'10\.1145/\d+', doi):
            continue
        try:
            published = date(*v['published']['date-parts'][0])
        except (ValueError, TypeError, IndexError, KeyError, OverflowError):
            continue
        if start <= published.year and published.isoformat() <= until:
            editions[published.year] = (title, doi, published.isoformat())
    return editions


def _volume_papers(volume, year, deadline, coverage):
    title, doi, published = volume
    proceedings = 'https://dl.acm.org/doi/proceedings/' + doi
    entry = {'venue': 'ACMMM', 'year': year, 'url': proceedings, 'mode': 'acm_crossref', 'pages': 0}
    coverage['official_proceedings'].append(entry)
    # Cache a small index of actual title/DOI pairs across all research queries.
    # Do not download references, PDFs or every author's full metadata.
    records, total, cursor = {}, None, '*'
    for page in range(MAX_PAGES):
        try:
            data = _works({'filter': 'prefix:10.1145,type:proceedings-article,container-title:' + title,
                           'rows': PAGE_SIZE, 'cursor': cursor, 'select': 'title,DOI'}, deadline)
        except LiteratureError as exc:
            entry.update(status='partial' if records else 'failed', error=str(exc))
            if not records:
                raise
            coverage['gaps'].append(f'ACM MM {year}: partial publisher index: {exc}')
            break
        entry['pages'] += 1
        total = data.get('total-results')
        for item in data['items']:
            name = _title(item)
            article = item.get('DOI') if name else None
            if not isinstance(article, str) or not re.fullmatch(re.escape(doi) + r'\.\d+', article):
                continue
            records[article] = {'title': name, 'doi': article,
                'url': 'https://dl.acm.org/doi/' + article,
                'pdf_url': 'https://dl.acm.org/doi/pdf/' + article,
                'venue_note': 'ACM proceedings volume verified by DOI. Individual track not specified.',
                'metadata_source': 'crossref'}
        # Offsets can repeat a DOI at a page boundary and silently drop another.
        cursor = data.get('next-cursor')
        if (len(data['items']) < PAGE_SIZE or not isinstance(cursor, str) or not cursor
                or (isinstance(total, int) and len(records) >= total)):
            break
    entry['indexed'] = len(records)
    entry.setdefault('status', 'completed' if records else 'empty')
    if isinstance(total, int) and len(records) < total:
        entry['status'] = 'partial'
        coverage['gaps'].append(f'ACM MM {year}: verified {len(records)} of {total} publisher records')
    elif entry['pages'] == MAX_PAGES and not isinstance(total, int) and cursor:
        entry['status'] = 'partial'
        coverage['gaps'].append(f'ACM MM {year}: publisher index reached its page limit')
    return official_records(records.values(), proceedings, 'ACMMM', year, published)


def parse_accepted(html, url, year):
    """The 2025 organiser has a dedicated accepted regular papers page."""
    if year != 2025 or url != REGULAR_2025:
        return []
    root = Document(html).root
    if not any(n.tag == 'title' and 'Accepted Regular Papers' in n.text() and '2025 ACM Multimedia' in n.text()
               for n in root.walk()):
        return []
    records = []
    for n in root.walk():
        if n.tag != 'p':
            continue
        title = next((b.text().strip() for b in n.walk() if b.tag in {'b', 'strong'}), '')
        match = re.fullmatch(r'(\d+)\s*' + re.escape(title) + '(.*)', n.text().strip(), re.S) if title else None
        if match:
            records.append({'id': 'acmmm:2025:' + match[1], 'title': title, 'url': url,
                            'authors': match[2].split(','), 'track': 'Regular Papers'})
    return official_records(records, url, 'ACMMM', year)


def _program_index(url, timeout_s, headers):
    """Keep only public paper fields in cache. The programme includes unrelated contact details."""
    from .literature import _request_bytes_once
    raw = _request_bytes_once(url, timeout_s, headers, max_bytes=16 * 1024 * 1024)
    try:
        program = json.loads(raw)
        generated = date.fromisoformat(program['generated_at'][:10]).isoformat()
        records = {}
        for session in program['entries']:
            if not isinstance(session, dict) or not isinstance(session.get('papers'), list):
                continue
            for paper in session['papers']:
                if not isinstance(paper, dict) or paper.get('track') != 'Main Track':
                    continue
                key, title = paper.get('paper_id'), paper.get('title')
                if not isinstance(title, str) or not title.strip() or not isinstance(key, str) or not key:
                    continue
                authors = paper.get('authors')
                records[key] = {'id': f'acmmm:{generated[:4]}:{key}', 'title': title,
                    'abstract': paper.get('abstract') or '', 'track': 'Main Track',
                    'authors': [a for a in authors if isinstance(a, str)] if isinstance(authors, list) else []}
        return json.dumps({'generated': generated, 'papers': list(records.values())}, ensure_ascii=False).encode()
    except (ValueError, TypeError, KeyError, RecursionError):
        raise LiteratureError('Invalid ACM MM technical programme') from None


def _organiser(year, cutoff, deadline, coverage):
    from .literature import _request_bytes
    if year < 2025:
        return []
    base = f'https://{year}.acmmm.org/site/'
    url = REGULAR_2025 if year == 2025 else base + 'technical-programme.html'
    entry = {'venue': 'ACMMM', 'year': year, 'url': url, 'mode': 'organiser'}
    coverage['official_proceedings'].append(entry)
    try:
        if year == 2025:
            data = _request_bytes(url, _remaining(deadline), {'Accept-Encoding': 'gzip'})
            papers = parse_accepted(data.decode('utf-8'), url, year)
        else:
            data = request_with_policy(_program_index, base + 'program-data.json',
                                       _remaining(deadline), HEADERS, LiteratureError)
            program = json.loads(data)
            if program['generated'][:4] != str(year) or program['generated'] > cutoff:
                entry.update(status='outside_cutoff', indexed=0)
                return []
            papers = official_records([dict(p, url=url) for p in program['papers']], url, 'ACMMM', year)
    except (LiteratureError, ValueError) as exc:
        entry.update(status='failed', error=str(exc))
        raise
    entry.update(status='completed' if papers else 'empty', indexed=len(papers))
    return papers


def discover_acm_mm(query, venues, limit, deadline, scope, coverage):
    latest = scope['conference_policy'] == 'latest'
    cutoff = scope['until'] or date.today().isoformat()
    end = int(cutoff[:4])
    start = end-2 if latest else max(end-1, int((scope['since'] or str(end-1))[:4]))
    try:
        known = volumes(start, cutoff, deadline)
    except LiteratureError as exc:
        coverage['gaps'].append(f'ACM MM publisher lookup: {exc}')
        known = {}
    result, newer_errors = [], []
    for year in range(end, start-1, -1):
        if time.monotonic() >= deadline:
            coverage['gaps'].append('ACM MM official lookup reached its time budget')
            break
        papers = []
        if year in known:
            try:
                papers = _volume_papers(known[year], year, deadline, coverage)
            except LiteratureError as exc:
                coverage['gaps'].append(f'ACM MM {year} publisher index: {exc}')
        if not papers:
            try:
                remaining = _remaining(deadline)
                budget = remaining/2 if year > start and any(y < year for y in known) else remaining
                papers = _organiser(year, cutoff, time.monotonic()+budget, coverage)
            except (ValueError, LiteratureError) as exc:
                if getattr(exc, 'status', None) != 404:
                    newer_errors.append({'year': year, 'error': str(exc)})
                    coverage['gaps'].append(f'ACM MM {year} organiser index: {exc}')
        if not papers:
            if latest and year in known:  # A volume is published even if its list is unavailable.
                break
            continue
        eligible = [p for p in papers if exclusion_reason(p, scope, 'official_proceedings', verified_venue=True) is None]
        ranked = rank_metadata(eligible, [query])
        result.extend([p for p in ranked if p['selection']['relevance'] > 0][:limit])
        if latest:
            coverage['conference_editions']['ACMMM'] = {'year': year, 'basis': 'official_proceedings',
                'url': papers[0]['venue_evidence'], 'papers_indexed': len(papers),
                'newer_unresolved': newer_errors, 'published': papers[0].get('publication_date', '')}
            break
    return rank_metadata(result, [query])[:limit]
