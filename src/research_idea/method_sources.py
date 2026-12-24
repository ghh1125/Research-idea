"""Recent published methods. Keep this policy independent of problem discovery."""
from __future__ import annotations

import calendar
import json
import os
import re
import time
from collections import Counter
from datetime import date
from urllib.parse import urlencode

from .literature import (DiscoveryResults, LiteratureError, OPENALEX_ENDPOINT, _json_results,
                         _openalex_paper, _remaining, _request_bytes, deduplicate, normalize_paper)
from .retrieval_transport import retrieval_session
from .search_scope import months_before, normalize_scope
from .selection import rank_metadata
from .venues import CCF_2026_AI, CORE_2026_ASTAR, CORE_2026_RECORDS, canonical_venue

# Named, reproducible shortlist. Conference names use the project's published
# CCF/CORE catalogs. Exact journal titles prevent matches on abbreviations in text.
JOURNALS = {
    'JMLR': 'Journal of Machine Learning Research',
    'TPAMI': 'IEEE Transactions on Pattern Analysis and Machine Intelligence',
    'IJCV': 'International Journal of Computer Vision',
    'AIJ': 'Artificial Intelligence',
    'TKDE': 'IEEE Transactions on Knowledge and Data Engineering',
    'TODS': 'ACM Transactions on Database Systems',
    # Keep joint journal series distinct from conference acceptance.
    'PACMMOD': 'Proceedings of the ACM on Management of Data',
    'PACMSE': 'Proceedings of the ACM on Software Engineering',
    'PACMPL': 'Proceedings of the ACM on Programming Languages',
    'POMACS': 'Proceedings of the ACM on Measurement and Analysis of Computing Systems',
    'TOIS': 'ACM Transactions on Information Systems',
    'VLDBJ': 'The VLDB Journal',
    'TMM': 'IEEE Transactions on Multimedia',
    'TSE': 'IEEE Transactions on Software Engineering',
    'TOSEM': 'ACM Transactions on Software Engineering and Methodology',
}
CONFERENCES = tuple(dict.fromkeys((*CCF_2026_AI, *CORE_2026_ASTAR)))
SOURCES = (*CONFERENCES, *JOURNALS)


def publication_window(day=None):
    end = day or date.today()
    return normalize_scope(months_before(end, 6).isoformat(), end.isoformat(),
                           cs_only=True, conference_policy='window')


def _series(name):
    if not name or not isinstance(name, str):
        return None
    if re.search(r'\b(short|workshops?|companion|findings|demos?|industry|tutorials?|abstracts?|posters?)\b', name, re.I):
        return None
    normalized = ' '.join(name.casefold().split())
    for code, title in JOURNALS.items():
        if normalized in {title.casefold(), code.casefold()}:
            return code
    conference = canonical_venue(name)
    if conference in CONFERENCES:
        return conference
    for item in CORE_2026_RECORDS:
        if normalized in {item['title'].casefold(), item['code'].casefold()}:
            return item['code']
    return None


def eligible(paper, window):
    """Count the formal publication date, never the arXiv submission or crawl date."""
    if not paper.get('venue_evidence') and paper.get('source') != 'official_proceedings':
        return False
    if paper.get('source') == 'arxiv' and not paper.get('venue_publication_date'):
        return False
    code = _series(paper.get('venue_name') or paper.get('venue'))
    if not code or (paper.get('venue') and _series(paper['venue']) != code):
        return False
    stamp = paper.get('venue_publication_date') or paper.get('publication_date') or paper.get('publication_period')
    if not isinstance(stamp, str):
        return False
    try:
        if re.fullmatch(r'\d{4}-\d{2}', stamp):
            first = date.fromisoformat(stamp + '-01')
            last = first.replace(day=calendar.monthrange(first.year, first.month)[1])
        else:
            first = last = date.fromisoformat(stamp)
    except ValueError:
        return False
    return window['since'] <= first.isoformat() and last.isoformat() <= window['until']


def _crossref(item):
    if item.get('type') not in ('journal-article', 'proceedings-article'):
        return None
    title = (item.get('title') or [''])[0]
    series = (item.get('container-title') or [''])[0]
    venue = _series(series)
    doi = item.get('DOI')
    if not venue or not title or not doi:
        return None
    # Online first publication can precede a later issue. Do not use indexed,
    # deposited or created timestamps as publication dates.
    published = item.get('published-online') or item.get('published') or item.get('published-print') or {}
    parts = (published.get('date-parts') or [[]])[0]
    if len(parts) not in {2, 3} or not all(type(x) == int for x in parts):
        return None
    stamp = '-'.join(f'{v:02d}' for v in parts)
    link = next((m.get('URL') for m in item.get('link', []) if isinstance(m, dict)
                 and m.get('content-type') == 'application/pdf'), None)
    return normalize_paper({
        'title': title, 'doi': doi, 'year': parts[0], 'source': 'crossref',
        'url': 'https://doi.org/' + doi, 'venue': venue, 'venue_name': series,
        'venue_evidence': 'Crossref container-title', 'pdf_url': link,
        'abstract': re.sub(r'<[^>]+>', ' ', item.get('abstract') or ''),
        'publication_date' if len(parts) == 3 else 'publication_period': stamp,
    })


def _metadata(query, window, deadline, coverage, api_key_env):
    dates = 'from-pub-date:' + window['since'] + ',until-pub-date:' + window['until']
    params = {'query.bibliographic': query, 'filter': dates, 'rows': 80}
    try:
        raw = _request_bytes('https://api.crossref.org/works?' + urlencode(params), min(12, _remaining(deadline)))
        for item in json.loads(raw)['message']['items']:
            try:
                paper = _crossref(item)
                if paper:
                    yield paper
            except (TypeError, ValueError, IndexError, AttributeError, LiteratureError):
                continue
    except (LiteratureError, ValueError, TypeError, KeyError) as exc:
        coverage['gaps'].append('Crossref: ' + type(exc).__name__)
    headers = {}
    if api_key_env and (token := os.environ.get(api_key_env, '').strip()):
        headers['Authorization'] = 'Bearer ' + token
    filters = 'from_publication_date:' + window['since'] + ',to_publication_date:' + window['until']
    params = {'search': query, 'filter': filters, 'per-page': 100}
    try:
        works, _ = _json_results(OPENALEX_ENDPOINT + '?' + urlencode(params), deadline, headers)
        for work in works:
            try:
                paper = _openalex_paper(work)
                if code := _series(paper.get('venue_name')):
                    paper['venue'] = code
                    yield paper
            except (AttributeError, ValueError, TypeError, LiteratureError):
                continue
    except LiteratureError as exc:
        coverage['gaps'].append('OpenAlex: ' + str(exc))


@retrieval_session
def discover_methods(query, window, limit, timeout_s, api_key_env=None):
    """Combine official full-paper indexes with independent metadata services."""
    from .proceedings import SUPPORTED_VENUES, discover_proceedings
    start = time.monotonic()
    deadline = start + timeout_s
    coverage = {'source': 'method', 'filters': window, 'gaps': [], 'requested_venues': list(SOURCES)}
    raw = list(_metadata(query, window, start + min(22, timeout_s * .35), coverage, api_key_env))
    try:
        venue_list = [v for v in CONFERENCES if v in SUPPORTED_VENUES]
        raw.extend(discover_proceedings(query, venue_list, limit, deadline, window, coverage))
    except (LiteratureError, OSError, ValueError) as exc:
        coverage['gaps'].append('Official proceedings: ' + str(exc))
    accepted = []
    for p in raw:
        if eligible(p, window):
            stamp = p.get('publication_date') or p.get('publication_period')
            accepted.append(dict(p, venue_publication_date=stamp))
    coverage['checked'] = len(raw)
    coverage['excluded'] = len(raw) - len(accepted)
    ranked = rank_metadata(deduplicate(accepted), [query])
    # Alternate source families when the topical relevance is comparable.
    selected = []
    bands = {}
    for p in ranked:
        score = p['selection']
        if score['relevance'] > 0:
            bands.setdefault(score['relevance_band'], {}).setdefault(p['venue'], []).append(p)
    for pool in bands.values():
        for i in range(max(map(len, pool.values()))):
            selected.extend(group[i] for group in pool.values() if i < len(group))
    selected = selected[:limit]
    coverage['selected_counts'] = dict(Counter(p['venue'] for p in selected))
    return DiscoveryResults(selected, coverage=coverage)
