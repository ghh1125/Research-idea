"""Main-track CVF Open Access search. Never infer acceptance from a poster list."""
from __future__ import annotations

from datetime import date
import re
import time
from urllib.parse import urlencode, urljoin

from .literature import LiteratureError, _remaining
from .proceedings import Document, Node, official_records
from .search_scope import exclusion_reason
from .selection import rank_metadata, terms

SITE = 'https://openaccess.thecvf.com'
MENU = SITE + '/menu'
HEADERS = {'Accept': 'text/html', 'Accept-Encoding': 'gzip'}
_MONTHS = 'January February March April May June July August September October November December'.split()


def editions(html):
    """A main volume and its workshops/findings have separate publication dates."""
    found = {}
    for parent in Document(html).root.walk():
        for i, link in enumerate(parent.children):
            if not isinstance(link, Node) or link.tag != 'a' or link.text().strip() != 'Main Conference':
                continue
            url = urljoin(MENU, link.attrs.get('href') or '')
            match = re.fullmatch(re.escape(SITE) + r'/(CVPR|ICCV)(\d{4})/?', url)
            if not match:
                continue
            key = match[1], int(match[2])
            found[key] = ''
            following = next((c for c in parent.children[i+1:] if isinstance(c, Node)), None)
            if following and following.tag == 'span':
                stamp = re.search(r'Published:\s*(\w+) (\d{1,2}), (\d{4})', following.text())
                if stamp and stamp[1] in _MONTHS:
                    try:
                        found[key] = date(int(stamp[3]), _MONTHS.index(stamp[1])+1, int(stamp[2])).isoformat()
                    except ValueError:
                        pass
    return found


def parse_cvf(html, url, venue, year, published=''):
    root = Document(html).root
    heading = next((n.text() for n in root.walk() if n.tag == 'title'), '')
    if not re.fullmatch(fr'\s*{venue} {year} Open Access Repository\s*', heading):
        return []
    base = f'{SITE}/content/{venue}{year}'
    records, current = [], None
    for n in root.walk():
        if n.tag == 'dt':
            current = None
            if 'ptitle' not in (n.attrs.get('class') or '').split():
                continue
            link = next((a for a in n.walk() if a.tag == 'a' and a.text().strip()), None)
            if not link:
                continue
            page = urljoin(url, link.attrs.get('href') or '')
            if not re.fullmatch(re.escape(base) + r'/html/[^/?#]+\.html', page):
                continue
            current = {'id': page, 'url': page, 'title': link.text(), 'authors': []}
            records.append(current)
        elif current and n.tag == 'input' and n.attrs.get('name') == 'query_author':
            current['authors'].append(n.attrs.get('value', ''))
        elif current and n.tag == 'a' and n.attrs.get('href'):
            href = urljoin(url, n.attrs['href'])
            stem = current['url'].rsplit('/', 1)[-1].removesuffix('.html')
            if href == f'{base}/papers/{stem}.pdf':
                current['pdf_url'] = href
            elif re.fullmatch(r'https://arxiv\.org/abs/\d{4}\.\d{4,5}(?:v\d+)?', href):
                # This identifier comes from the actual CVF record, not title similarity.
                current['arxiv_id'] = href.rsplit('/', 1)[1]
                current['locations'] = [{'landing_page_url': href}]
    return official_records(records, url, venue, year, published)


def discover_cvf(query, venues, limit, deadline, scope, coverage):
    from .literature import _request_bytes
    attempts, gaps = coverage['official_proceedings'], coverage['gaps']
    try:
        index = editions(_request_bytes(MENU, min(5, _remaining(deadline)/4), HEADERS).decode('utf-8', 'replace'))
    except LiteratureError as exc:
        gaps.append(f'CVF main index: {exc}')
        index = {}
    latest = scope['conference_policy'] == 'latest'
    end = int((scope['until'] or date.today().isoformat())[:4])
    start = end-2 if latest else max(end-1, int((scope['since'] or str(end-1))[:4]))
    # CVF joins words with OR. Let our shared ranker score the original query.
    words = list(dict.fromkeys(w for w in re.findall(r'\w+', query.casefold()) if terms(w)))
    params = urlencode({'query': ' '.join(words)[:500] or query[:500]})
    records = []
    for position, venue in enumerate(venues):
        if time.monotonic() >= deadline:
            gaps.append(f'{venue}: official lookup reached its time budget')
            break
        until = time.monotonic() + _remaining(deadline) / (len(venues) - position)
        years = list(range(end, start-1, -1))
        if any(v == venue for v, _ in index):
            years = sorted((y for v, y in index if v == venue and y <= end and
                            (latest or y >= start)), reverse=True)[:3 if latest else 2]
        newer_errors = []
        for year in years:
            published = index.get((venue, year), '')
            if published and ((scope['until'] and published > scope['until']) or
                              (not latest and scope['since'] and published < scope['since'])):
                continue
            base = f'{SITE}/{venue}{year}'
            url = base + '?' + params
            entry = {'venue': venue, 'year': year, 'url': url, 'mode': 'title_search'}
            attempts.append(entry)
            try:
                html = _request_bytes(url, _remaining(until), HEADERS).decode('utf-8')
                papers = parse_cvf(html, url, venue, year, published)
                if not papers and not (f'<title>{venue} {year} Open Access Repository</title>' in html
                                       and 'No matching papers found' in html):
                    raise LiteratureError('Unexpected CVF search response')
                eligible = [p for p in papers if exclusion_reason(p, scope, 'official_proceedings',
                                                                  verified_venue=True) is None]
                entry.update(status='completed', indexed=len(papers))
                ranked = rank_metadata(eligible, [query])
                records.extend([p for p in ranked if p['selection']['relevance'] > 0][:limit])
                if latest:
                    coverage['conference_editions'][venue] = {
                        'year': year, 'basis': 'official_proceedings', 'url': base,
                        'published': published, 'matched_records': len(papers),
                        'newer_unresolved': newer_errors}
                    break  # A genuine zero matches is still a published edition.
            except (LiteratureError, UnicodeError, ValueError) as exc:
                entry.update(status='failed', error=str(exc))
                if (venue, year) in index:
                    gaps.append(f'{venue} {year} main proceedings search: {exc}')
                    if latest:
                        # The menu established this edition even if the query failed.
                        break
                elif getattr(exc, 'status', None) != 404:
                    newer_errors.append({'year': year, 'url': url, 'error': str(exc)})
    return records
