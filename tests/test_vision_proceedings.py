"""Offline facsimiles of official metadata. No model, API key or internet needed."""
import gzip
from http.client import IncompleteRead
import io
import json
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlparse

from research_idea import acm_mm as mm, cvf, literature as lit, paper_metadata as meta
from research_idea.proceedings import discover_proceedings
from research_idea.search_scope import normalize_scope


MENU = b'''<ul><li><a href="/CVPR2026">Main Conference</a>
<span>Published: June 3, 2026</span><a href="/CVPR2026W">Workshops</a></li>
<li><a href="/CVPR2025">Main Conference</a><span>Published: June 10, 2025</span></li>
<li><a href="/ICCV2025">Main Conference</a><span>Published: October 7, 2025</span></li>
<li><a href="//not-cvf.example/ICCV2026">Main Conference</a></li></ul>'''
SERIES = 'Proceedings of the 34th ACM International Conference on Multimedia'
DOI = '10.1145/3456701'


def volume(title=SERIES, doi=DOI):
    return {'title': [title], 'DOI': doi, 'published': {'date-parts': [[2026, 10, 9]]}}


def article(number=1, volume_id=DOI, title='Video news detection'):
    return {'title': [title], 'DOI': f'{volume_id}.{number}'}


def page(*entries, **fields):
    return json.dumps({'message': {'items': list(entries), **fields}}).encode()


def cv_page(venue='CVPR', year=2026, article='Video news detection', stem='Smith_Test', arxiv='2606.10000v2'):
    base = f'/content/{venue}{year}'
    return f"""<title>{venue} {year} Open Access Repository</title><dl>
<dt class="ptitle"><a href="{base}/html/{stem}.html">{article}</a></dt>
<dd><input value="Jo Smith" name="query_author"></dd>
<dd><a href="{base}/papers/{stem}.pdf">pdf</a>
<a href="{base}/papers/Other.pdf">other</a>
<a href="https://arxiv.org/abs/{arxiv}">arxiv</a></dd>
<dt class="ptitle"><a href="{base}W/html/Workshop.html">Video news detection</a></dt>
<dd><a href="https://arxiv.org/abs/1234.56789">arxiv</a></dd>
<dt class="ptitle"><a href="https://example.org{base}/html/Other.html">Other title</a></dt>
</dl>""".encode()


def program():
    item = {'track': 'Main Track', 'paper_id': 'mm42', 'title': 'Video news detection',
            'authors': ['A. Writer'], 'abstract': 'Detecting misleading videos.',
            'email': 'unused@example.org'}
    return json.dumps({'generated_at': '2026-09-18T12:00:00Z', 'entries': [
        {'papers': [item, dict(item, track='Workshop', paper_id='other')]},
        {'papers': [item]}, {'session': 'Lunch'}]}).encode()


def scope(**settings):
    return normalize_scope(**({'since': '2026-08-01', 'until': '2026-11-01', 'cs_only': True,
                              'conference_policy': 'latest'} | settings))


def search(venues, fetch, settings=None, query='video news'):
    coverage = {'gaps': []}
    with patch.object(lit, '_request_bytes_once', side_effect=fetch) as request:
        records = discover_proceedings(query, venues, 10, time.monotonic() + 25, settings or scope(), coverage)
    return records, coverage, [call.args[0] for call in request.call_args_list]


class CVFTests(unittest.TestCase):
    def test_menu_main_only_and_previous_biennial_volume_is_eligible(self):
        def fetch(url, *_):
            if url == cvf.MENU:
                return MENU
            if '/ICCV2025?' in url:
                return cv_page('ICCV', 2025, 'Video news systems', arxiv='2501.10234')
            self.assertIn('/CVPR2026?', url)
            return cv_page()
        records, coverage, urls = search(['CVPR', 'ICCV'], fetch)
        self.assertEqual(len(urls), 3)
        self.assertEqual({p['conference_year'] for p in records}, {2026, 2025})
        self.assertEqual(coverage['conference_editions']['ICCV']['published'], '2025-10-07')
        paper = next(p for p in records if p['venue'] == 'CVPR')
        self.assertEqual(paper['authors'], ['Jo Smith'])
        self.assertEqual(paper['publication_date'], '2026-06-03')
        self.assertEqual(paper['arxiv_id'], '2606.10000')
        self.assertEqual(paper['version'], 'v2')
        self.assertEqual(paper['pdf_url'], cvf.SITE + '/content/CVPR2026/papers/Smith_Test.pdf')
        self.assertEqual(meta._landing_page(paper), paper['url'])
        self.assertIn(paper['url'], paper['aliases'])
        self.assertEqual(len(lit.deduplicate([paper, {'id': 'arxiv:2606.10000', 'title': 'Preprint'}])), 1)
        self.assertEqual(len(lit.deduplicate([paper, {'id': 'other', 'title': paper['title']}])), 2)

    def test_negative_query_result_is_an_edition_not_permission_to_search_older_work(self):
        empty = b'<title>CVPR 2026 Open Access Repository</title>No matching papers found'
        papers, coverage, urls = search(['CVPR'], lambda url, *_: MENU if url == cvf.MENU else empty)
        self.assertFalse(papers)
        self.assertEqual(coverage['conference_editions']['CVPR']['matched_records'], 0)
        self.assertEqual(len(urls), 2)

    def test_malformed_or_blocked_response_is_not_a_negative_result(self):
        for body in (b'<h1>Blocked</h1>', cv_page('ICCV', 2025), b'\xb1'):
            with self.subTest(body=body[:20]):
                records, coverage, urls = search(['CVPR'], lambda url, *_: MENU if url == cvf.MENU else body)
                self.assertEqual(len(urls), 2)
                self.assertTrue(coverage['gaps'])
                self.assertFalse(records)
                self.assertNotIn('CVPR', coverage['conference_editions'])

    def test_fixed_cutoff_and_explaining_a_bounded_fallback(self):
        records, coverage, urls = search(['CVPR'], lambda url, *_: MENU if url == cvf.MENU else cv_page(year=2025),
            scope(since='2023-01-01', until='2026-03-15', conference_policy='window'))
        self.assertEqual(len(urls), 2)
        self.assertIn('/CVPR2025?', urls[-1])
        self.assertEqual([p['year'] for p in records], [2025])
        self.assertTrue(any('2025' in g for g in coverage['gaps']))
        records, _, urls = search(['CVPR'], lambda *_: MENU, scope(conference_policy='window'))
        self.assertEqual(urls, [cvf.MENU])
        self.assertFalse(records)


class MultimediaTests(unittest.TestCase):
    def test_volume_and_article_doi_exact_cursor_pagination_and_no_track_claim(self):
        def fetch(url, *_):
            query = parse_qs(urlparse(url).query)
            if 'query.title' in query:
                return page(volume(), volume(SERIES+' Asia', '10.1145/90'),
                            volume(SERIES+' Workshops', '10.1145/91'), volume(doi='10.9999/91'))
            self.assertIn('container-title:' + SERIES, query['filter'][0])
            if query['cursor'] == ['*']:
                return page(article(), article(9, '10.1145/90'), **{'total-results': 3, 'next-cursor': '+a b&n'})
            self.assertEqual(query['cursor'], ['+a b&n'])
            return page(article(2, title='Learning from video news'), article(3, title='Piano'),
                        **{'total-results': 3})
        with patch.object(mm, 'PAGE_SIZE', 2):
            records, coverage, urls = search(['ACMMM'], fetch)
        self.assertEqual(len(urls), 3)
        self.assertEqual({r['doi'] for r in records}, {DOI+'.1', DOI+'.2'})
        self.assertEqual(coverage['conference_editions']['ACMMM']['papers_indexed'], 3)
        self.assertEqual(records[0]['metadata_source'], 'crossref')
        self.assertNotIn('track', records[0])
        self.assertEqual(meta._landing_page(records[0]), records[0]['url'])
        self.assertIn('dl.acm.org/doi/pdf/', records[0]['pdf_url'])

    def test_publisher_partial_index_is_not_silently_complete(self):
        def fetch(url, *_):
            if 'query.title' in url:
                return page(volume())
            if 'more' in url:
                raise lit.LiteratureError('HTTP 403')
            return page(article(), **{'total-results': 3, 'next-cursor': 'more'})
        with patch.object(mm, 'PAGE_SIZE', 1):
            records, coverage, _ = search(['ACMMM'], fetch)
        self.assertEqual(len(records), 1)
        self.assertEqual(coverage['official_proceedings'][0]['status'], 'partial')
        self.assertTrue(any('1 of 3' in g for g in coverage['gaps']))

    def test_organiser_program_when_publisher_unavailable_cache_contains_papers_only(self):
        def fetch(url, *_, **kwargs):
            if url.startswith(mm.CROSSREF):
                raise lit.LiteratureError('HTTP 403')
            self.assertIn('2026.acmmm.org/site/program-data.json', url)
            return program()

        with tempfile.TemporaryDirectory() as directory, patch.object(lit, '_request_bytes_once', side_effect=fetch) as request:
            for _ in range(2):
                result = lit.discover('video news', venues=['ACMMM'], source='openalex',
                                      cache_dir=directory, **scope())
                self.assertEqual(len(result), 1)
                self.assertEqual(result[0]['id'], 'acmmm:2026:mm42')
                self.assertEqual(result[0]['track'], 'Main Track')
                self.assertEqual(result[0]['abstract'], 'Detecting misleading videos.')
            self.assertEqual(sum('program-data' in c.args[0] for c in request.call_args_list), 1)
            cached = b''.join(p.read_bytes() for p in Path(directory).glob('*.bin'))
            self.assertIn(b'Writer', cached)
            self.assertNotIn(b'example.org', cached)
            self.assertNotIn(b'Workshop', cached)

    def test_programme_after_cutoff_falls_back_to_regular_papers_of_previous_edition(self):
        def fetch(url, *_, **kwargs):
            if url.startswith(mm.CROSSREF):
                return page()
            if url == mm.REGULAR_2025:
                return (b'<title>Accepted Regular Papers | 2025 ACM Multimedia</title>'
                        b'<p>53 <strong>Video news detection</strong> A. Student, B. Teacher</p>')
            return program()
        records, coverage, _ = search(['ACMMM'], fetch, scope(until='2026-09-01'))
        self.assertEqual([p['year'] for p in records], [2025])
        self.assertEqual(records[0]['track'], 'Regular Papers')
        self.assertEqual(coverage['official_proceedings'][0]['status'], 'outside_cutoff')

    def test_cv_and_acm_are_interleaved_and_survive_a_rate_limited_index(self):
        def fetch(url, *args):
            if url.startswith(mm.CROSSREF):
                return page(volume()) if 'query.title' in url else page(article())
            if url == cvf.MENU:
                return MENU
            if '/CVPR2026?' in url:
                return cv_page()
            error = lit.LiteratureError('HTTP 429')
            error.status, error.retry_after = 429, 120
            raise error
        with patch.object(lit, '_request_bytes_once', side_effect=fetch):
            result = lit.discover('video news', source='openalex', venues=['CVPR', 'ACMMM', 'KDD'],
                                  timeout_s=10, limit=3, **scope())
        self.assertEqual({p['venue'] for p in result}, {'CVPR', 'ACMMM'})
        self.assertTrue(any('429' in gap for gap in result.coverage['gaps']))


class IndexDownloadTests(unittest.TestCase):
    def _download(self, body, max_bytes=1000):
        buf = io.BytesIO(body)
        buf.headers = {'Content-Encoding': 'gzip'}
        with patch.object(lit, 'build_opener') as opener:
            opener.return_value.open.return_value = buf
            return lit._request_bytes_once(cvf.MENU, 5, cvf.HEADERS, max_bytes=max_bytes)

    def test_compressed_responses_bound_download_and_decompressed_size(self):
        self.assertEqual(self._download(gzip.compress(MENU)), MENU)
        for body in (b'bad encoding', gzip.compress(MENU)[:-5], gzip.compress(b'0'*1001), b'0'*1001):
            with self.assertRaises(lit.LiteratureError):
                self._download(body)

    def test_truncated_transfer_is_a_recoverable_literature_error(self):
        with patch.object(lit, 'build_opener') as opener:
            opener.return_value.open.return_value.__enter__.return_value.read1.side_effect = IncompleteRead(b'')
            with self.assertRaises(lit.LiteratureError):
                lit._request_bytes_once(cvf.MENU, 5, cvf.HEADERS)
