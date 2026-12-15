"""Official, public conference indexes when a metadata API is unavailable.

No PDF downloads here. Venue provenance comes from a main-proceedings index;
titles select reading targets and never establish contribution overlap.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from contextvars import copy_context
from datetime import date, datetime
from html.parser import HTMLParser
from urllib.parse import urljoin, urlparse
import re
import time

from .selection import rank_metadata

VISION_VENUES = {'CVPR', 'ICCV', 'ACMMM'}
SUPPORTED_VENUES = {'ACL', 'EMNLP', 'NAACL', 'ICML', 'NeurIPS', 'ICLR', 'COLM'} | VISION_VENUES


class Node:
    def __init__(self, tag='', attrs=()):
        self.tag, self.attrs, self.children = tag, dict(attrs), []

    def text(self):
        return ''.join(child.text() if isinstance(child, Node) else child for child in self.children)

    def walk(self):
        yield self
        for child in self.children:
            if isinstance(child, Node):
                yield from child.walk()


class Document(HTMLParser):
    def __init__(self, html):
        super().__init__(convert_charrefs=True)
        self.root = Node()
        self.stack = [self.root]
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        node = Node(tag, attrs)
        self.stack[-1].children.append(node)
        if tag not in {'area', 'base', 'br', 'col', 'embed', 'hr', 'img', 'input', 'link', 'meta', 'param', 'source', 'track', 'wbr'}:
            if len(self.stack) < 100:
                self.stack.append(node)

    def handle_startendtag(self, tag, attrs):
        self.stack[-1].children.append(Node(tag, attrs))

    def handle_endtag(self, tag):
        for index in range(len(self.stack) - 1, 0, -1):
            if self.stack[index].tag == tag:
                del self.stack[index:]
                break

    def handle_data(self, data):
        self.stack[-1].children.append(data)


def parse_index(html, url, venue, year):
    if venue in {'CVPR', 'ICCV'}:
        from .cvf import parse_cvf
        return parse_cvf(html, url, venue, year)
    if venue == 'ACMMM':
        from .acm_mm import parse_accepted
        return parse_accepted(html, url, year)
    nodes = list(Document(html).root.walk())
    title = next((n.text() for n in nodes if n.tag == 'title'), '')
    month = ''
    records = []
    if venue in {'ACL', 'EMNLP', 'NAACL'}:
        series = {'ACL': 'acl-long', 'EMNLP': 'emnlp-main', 'NAACL': 'naacl-long'}[venue]
        if f'{year}.{series}' not in html:
            return []
        for i, node in enumerate(nodes[:-1]):
            if node.tag == 'dt' and node.text().strip() == 'Month:' and nodes[i + 1].tag == 'dd':
                try:
                    month = datetime.strptime(nodes[i + 1].text().strip(), '%B').strftime('%m')
                except ValueError:
                    pass
        abstracts = {n.attrs.get('id'): n.text().strip() for n in nodes if n.tag == 'div' and n.attrs.get('id', '').startswith('abstract-')}
        for node in nodes:
            if node.tag != 'a':
                continue
            href = urljoin(url, node.attrs.get('href', ''))
            match = re.fullmatch(rf'/{year}\.{series}\.(\d+)/', urlparse(href).path)
            if urlparse(href).hostname != 'aclanthology.org' or not match or node.text().strip() in {'pdf', 'bib', 'abs'}:
                continue
            number = match[1]
            if number == '0':
                continue
            records.append({'id': href, 'url': href, 'title': node.text(),
                'abstract': abstracts.get(f'abstract-{year}--{series}--{number}', ''), 'pdf_url': href.rstrip('/') + '.pdf'})
    elif venue == 'ICML':
        if 'International Conference on Machine Learning' not in title:
            return []
        for node in nodes:
            if node.tag != 'div' or 'paper' not in node.attrs.get('class', '').split():
                continue
            contents = list(node.walk())
            name = next((n.text() for n in contents if 'title' in n.attrs.get('class', '').split()), '')
            href = next((urljoin(url, n.attrs['href']) for n in contents if n.tag == 'a' and n.text().strip() == 'abs'), '')
            pdf = next((urljoin(url, n.attrs['href']) for n in contents if n.tag == 'a' and n.text().strip() == 'Download PDF'), '')
            if name and href and urlparse(href).hostname == 'proceedings.mlr.press':
                # Keep the publisher's actual download link. Recent volumes
                # host PDFs in mlresearch repositories, not at a mirrored path
                # under proceedings.mlr.press.
                records.append({'id': href, 'url': href, 'title': name, 'pdf_url': pdf})
    elif venue == 'NeurIPS':
        if 'Main Conference' not in html and ('Creative AI' in html or 'Datasets and Benchmarks' in title):
            return []
        for node in nodes:
            href = urljoin(url, node.attrs.get('href', ''))
            if (node.tag == 'a' and node.attrs.get('title') == 'paper title'
                    and urlparse(href).hostname == 'papers.nips.cc'
                    and re.search(r'/hash/[a-f0-9]+-Abstract(?:-Conference)?\.html$', urlparse(href).path)):
                records.append({'id': href, 'url': href, 'title': node.text(),
                    'pdf_url': href.replace('/hash/', '/file/').replace('-Abstract', '-Paper').replace('.html', '.pdf')})
    elif venue == 'ICLR':
        if f'ICLR {year}' not in html and 'ICLR Papers' not in html:
            return []
        for node in nodes:
            href = urljoin(url, node.attrs.get('href', ''))
            if node.tag == 'a' and urlparse(href).hostname == 'iclr.cc' and re.fullmatch(rf'/virtual/{year}/poster/\d+', urlparse(href).path):
                name = node.text().strip()
                if name:
                    records.append({'id': href, 'url': href, 'title': name})
    elif venue == 'COLM':
        if f'COLM {year} Accepted Papers' not in html:
            return []
        for node in nodes:
            if node.tag != 'tr':
                continue
            name = next((n.text().strip() for n in node.walk() if n.tag == 'strong'), '')
            if name:
                # This official list has no per-paper links. Keep its provenance
                # and title without inventing an OpenReview ID or a PDF address.
                records.append({'title': name, 'url': url, 'abstract': ''})
    precise = re.search(r'on (\d{2} [A-Z][a-z]+ \d{4})\.', title) if venue == 'ICML' else None
    published = datetime.strptime(precise[1], '%d %B %Y').date().isoformat() if precise else ''
    return official_records(records, url, venue, year, published, month=month)


def official_records(records, url, venue, year, published='', *, month=''):
    from .literature import normalize_paper
    result = []
    for record in records:
        record.update(year=year, venue=venue, source='official_proceedings', content_kind='abstract',
                      conference_year=year, edition_basis='official_proceedings',
                      venue_evidence=url, venue_name=venue, publication_date_precision='month' if month else 'year',
                      publication_period=f'{year}-{month}' if month else str(year))
        if published:
            record['publication_date'] = published
            record['publication_date_precision'] = 'day'
        result.append(normalize_paper(record))
    return result


def discover_proceedings(query, venues, limit, deadline, scope, coverage):
    """Let independent sites use the same wall-clock window, one worker per family."""
    from .cvf import discover_cvf
    from .acm_mm import discover_acm_mm
    from .literature import LiteratureError, deduplicate
    if scope['conference_policy'] != 'latest' and venues and scope.get('since'):
        end = int((scope.get('until') or date.today().isoformat())[:4])
        if int(scope['since'][:4]) < end - 1:
            coverage.setdefault('gaps', []).append(
                f'Bounded official fallback covers {end - 1}–{end} only for ' + ', '.join(venues))
    families = [(_discover_indexes, [v for v in venues if v not in VISION_VENUES]),
                (discover_cvf, [v for v in venues if v in {'CVPR', 'ICCV'}]),
                (discover_acm_mm, [v for v in venues if v == 'ACMMM'])]
    families = [(fn, group) for fn, group in families if group]

    def run(fn, group):
        local = {'gaps': [], 'official_proceedings': [], 'conference_editions': {}}
        try:
            papers = fn(query, group, limit, deadline, scope, local)
        except (LiteratureError, ValueError, OSError) as exc:
            local['gaps'].append('/'.join(group) + ' official index: ' + str(exc))
            papers = []
        return papers, local

    if len(families) <= 1:
        results = [run(fn, group) for fn, group in families]
    else:
        with ThreadPoolExecutor(max_workers=len(families)) as pool:
            jobs = [pool.submit(copy_context().run, run, fn, group) for fn, group in families]
            results = [job.result() for job in jobs]
    papers = []
    for records, local in results:
        coverage.setdefault('gaps', []).extend(local['gaps'])
        coverage.setdefault('official_proceedings', []).extend(local['official_proceedings'])
        coverage.setdefault('conference_editions', {}).update(local['conference_editions'])
        papers.extend(records)
    return deduplicate(papers)


def _discover_indexes(query, venues, limit, deadline, scope, coverage):
    from .literature import _request_bytes, _remaining, LiteratureError, deduplicate
    from .search_scope import exclusion_reason
    records, attempts = [], coverage.setdefault('official_proceedings', [])
    latest = scope.get('conference_policy') == 'latest'
    end_year = int((scope['until'] or date.today().isoformat())[:4])
    start_year = int((scope['since'] or str(end_year - 1))[:4])
    # A fallback is bounded too: recent two editions per venue, not an archive crawl.
    years = list(range(end_year, end_year - 3, -1)) if latest else list(range(end_year, max(start_year, end_year - 1) - 1, -1))
    requested = [v for v in venues if v in SUPPORTED_VENUES]
    editions = coverage.setdefault('conference_editions', {})
    for venue in requested:
        if time.monotonic() >= deadline:
            coverage['gaps'].append('Official proceedings lookup reached its time budget')
            break
        remaining_venues = requested[requested.index(venue):]
        # NeurIPS' yearly index is particularly large; reserve proportionate
        # download time while all venues still share the same deadline.
        weight = lambda name: 2 if name == 'NeurIPS' else 1
        allowance = _remaining(deadline) * weight(venue) / sum(weight(v) for v in remaining_venues)
        venue_deadline = min(deadline, time.monotonic() + allowance)
        newer_errors = []
        for year in years:
            if time.monotonic() >= venue_deadline:
                break
            if venue in {'ACL', 'EMNLP', 'NAACL'}:
                series = {'ACL': 'acl-long', 'EMNLP': 'emnlp-main', 'NAACL': 'naacl-long'}[venue]
                urls = [f'https://aclanthology.org/{year}.{series}/']
            elif venue == 'ICLR':
                urls = [f'https://iclr.cc/virtual/{year}/papers.html']
            elif venue == 'COLM':
                urls = [f'https://colm.cc/Conferences/{year}/AcceptedPapers']
            elif venue == 'NeurIPS':
                urls = [f'https://papers.nips.cc/paper_files/paper/{year}/vol{year - 1987}-main-conference']
            else:
                try:
                    index = _request_bytes('https://proceedings.mlr.press/', min(10, _remaining(venue_deadline))).decode('utf-8')
                    urls = []
                    for node in Document(index).root.walk():
                        if node.tag != 'li' or not re.search(rf'Proceedings of ICML {year}\b', node.text()):
                            continue
                        for link in node.walk():
                            href = urljoin('https://proceedings.mlr.press/', link.attrs.get('href', ''))
                            if link.tag == 'a' and re.fullmatch(r'/v\d+/?', urlparse(href).path) and urlparse(href).hostname == 'proceedings.mlr.press':
                                urls.append(href.rstrip('/') + '/')
                    urls = list(dict.fromkeys(urls))[:2]
                except LiteratureError as exc:
                    coverage['gaps'].append(f'ICML official index: {exc}')
                    break
            edition_papers = []
            for url in urls:
                entry = {'venue': venue, 'year': year, 'url': url}
                attempts.append(entry)
                try:
                    html = _request_bytes(url, min(15, _remaining(venue_deadline))).decode('utf-8')
                    papers = parse_index(html, url, venue, year)
                    entry.update(status='completed', indexed=len(papers))
                    eligible = [p for p in papers if exclusion_reason(p, scope, 'official_proceedings', verified_venue=True) is None]
                    edition_papers.extend(eligible)
                except (LiteratureError, UnicodeError) as exc:
                    entry.update(status='failed', error=str(exc))
                    if getattr(exc, 'status', None) != 404 and 'HTTP 404' not in str(exc):
                        newer_errors.append({'year': year, 'url': url, 'error': str(exc)})
            if latest and edition_papers:
                # An edition exists even if this particular query has no
                # relevant titles. Do not substitute an older topical hit.
                editions[venue] = {'year': year, 'basis': 'official_proceedings',
                    'url': edition_papers[0]['venue_evidence'], 'papers_indexed': len(edition_papers),
                    'newer_unresolved': [e for e in newer_errors if e['year'] > year]}
                records.extend(rank_metadata(edition_papers, [query])[:limit * 2])
                break
            records.extend(rank_metadata(edition_papers, [query])[:limit * 2])
    for venue in venues:
        if venue not in SUPPORTED_VENUES:
            coverage['gaps'].append(f'{venue}: no official-index fallback adapter; index coverage remains incomplete')
    # Some official volumes publish a month/year only. Preserve that precision.
    from .search_scope import exclusion_reason
    records = [p for p in records if exclusion_reason(p, scope, 'official_proceedings', verified_venue=True) is None]
    ranked = rank_metadata(deduplicate(records), [query])
    return [p for venue in requested for p in [r for r in ranked if r['venue'] == venue and r['selection']['relevance'] > 0][:limit]]


def pmlr_landing_page(paper):
    """Find a supplied single-paper PMLR page without inventing a URL."""
    urls = [paper.get('url'), paper.get('conference_url')]
    urls.extend(location.get('landing_page_url') for location in paper.get('locations') or []
                if isinstance(location, dict))
    for url in urls:
        if not isinstance(url, str):
            continue
        try:
            parsed = urlparse(url)
        except ValueError:
            continue
        if (parsed.scheme == 'https' and parsed.netloc == 'proceedings.mlr.press'
                and not parsed.query and not parsed.fragment
                and re.fullmatch(r'/v\d+/[A-Za-z0-9_-]+\.html', parsed.path)):
            return url
    return None


def resolve_pmlr_pdf(paper, timeout_s=5):
    """Recover stale metadata from the official page, without changing identity."""
    from .fulltext import validate_pdf_url
    from .literature import _request_bytes
    page = pmlr_landing_page(paper)
    if not page:
        return None
    html = _request_bytes(page, timeout_s).decode('utf-8')
    nodes = list(Document(html).root.walk())
    links = [node.attrs.get('content', '') for node in nodes
             if node.tag == 'meta' and node.attrs.get('name', '').lower() == 'citation_pdf_url']
    links.extend(node.attrs.get('href', '') for node in nodes if node.tag == 'a'
                 and node.text().strip().lower() == 'download pdf')
    for link in links:
        try:
            pdf = validate_pdf_url(urljoin(page, link))
        except ValueError:
            continue
        if pdf.lower().endswith('.pdf') and pdf != paper.get('pdf_url'):
            return dict(paper, pdf_url=pdf, pdf_url_source=page)
    return None


def enrich_selected(paper, timeout_s=15):
    """Resolve body links only for selected records, never for the entire index."""
    from .literature import _request_bytes, discover, deduplicate, LiteratureError
    if paper.get('source') != 'official_proceedings' or paper.get('pdf_url'):
        return paper
    if paper.get('venue') == 'ICLR':
        html = _request_bytes(paper['url'], timeout_s).decode('utf-8')
        nodes = list(Document(html).root.walk())
        abstract = next((n.text().strip() for n in nodes if n.attrs.get('id') == 'abstractText'), '')
        link = next((n.attrs.get('href', '') for n in nodes if n.tag == 'a' and n.attrs.get('href', '').startswith('https://openreview.net/forum?id=')), '')
        if link:
            return dict(paper, abstract=abstract, pdf_url=link.replace('/forum?', '/pdf?'),
                        locations=[{'landing_page_url': link}])
    if paper.get('venue') == 'COLM':
        matched = match_preprint(paper, timeout_s)
        if matched:
            return matched
        raise LiteratureError('COLM accepted title has no exact-title preprint match in the bounded lookup')
    return paper


def match_preprint(paper, timeout_s=15):
    """Attach a public preprint only after exact normalized title matching.

    Conference metadata stays intact; the body can be an earlier arXiv version.
    Its identity and version are recorded separately for downstream comparison.
    """
    from .literature import discover
    clean = lambda value: re.sub(r'[^\w]', '', value.casefold())
    title = paper['title'].replace('"', '')
    found = discover('ti:"' + title + '"', source='arxiv', limit=3, timeout_s=timeout_s)
    for match in found:
        if clean(match['title']) != clean(paper['title']):
            continue
        authors = {clean(a) for a in paper.get('authors', [])}
        matched_authors = {clean(a) for a in match.get('authors', [])}
        if authors and matched_authors and not authors.intersection(matched_authors):
            continue
        return dict(paper, abstract=paper.get('abstract') or match.get('abstract', ''),
            pdf_url=match.get('pdf_url'), arxiv_id=match.get('arxiv_id'),
            version=match.get('version'),
            aliases=sorted(set(paper.get('aliases', [paper['id']]) + match.get('aliases', [match['id']]))),
            locations=paper.get('locations', []) + [{'landing_page_url': match['url']}],
            full_text_origin={'kind': 'arxiv_preprint', 'url': match['url'],
                'version': match.get('version'), 'publication_date': match.get('publication_date'),
                'match': 'normalized_exact_title'})
    return None
