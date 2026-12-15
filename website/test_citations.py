import json
import sys
import tempfile
import unittest
from io import BytesIO
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError

from bs4 import BeautifulSoup

WEBSITE_DIR = str(Path(__file__).resolve().parent)
if WEBSITE_DIR not in sys.path:
    sys.path.insert(0, WEBSITE_DIR)

import update_citations
from update_citations import (
    match_openalex_batch,
    merge_records,
    openalex_record,
    openalex_search_record,
    scholar_record,
    serpapi,
    update,
    update_openalex,
    update_scholar,
    validate_record,
)


class CitationTest(unittest.TestCase):
    def test_scholar_matching_zero_failure_and_cooldown(self):
        identifier, title = 'ARXIV:2209.07753', 'Code as Policies'
        now = '2026-09-13T00:00:00+00:00'
        result = {'title': title, 'link': 'https://arxiv.org/abs/2209.07753',
                  'inline_links': {'serpapi_cite_link': 'https://serpapi.com/search.json',
                                   'cited_by': {'total': 2262, 'cites_id': '123'}}}
        payload = {'search_metadata': {'status': 'Success'}, 'organic_results': [result]}
        record = scholar_record(identifier, title, payload, now)
        self.assertEqual(record['count'], 2262)
        alternative = dict(result, inline_links=dict(result['inline_links'], cited_by={'total': 5, 'cites_id': '456'}))
        self.assertIsNone(scholar_record(identifier, title, dict(payload, organic_results=[result, alternative]), now))
        self.assertEqual(scholar_record(identifier, title, dict(payload, organic_results=[result, alternative]), now, '123')['count'], 2262)
        self.assertIsNone(scholar_record('ARXIV:2609.10522', title, payload, now))
        fragment = dict(result); fragment.pop('link')
        self.assertIsNone(scholar_record(identifier, title, dict(payload, organic_results=[fragment]), now))
        for count in [-1, True, None, '5']:
            result['inline_links']['cited_by']['total'] = count
            with self.assertRaises(ValueError):
                scholar_record(identifier, title, payload, now)
        del result['inline_links']['cited_by']
        self.assertEqual(scholar_record(identifier, title, payload, now)['count'], 0)
        empty = {'search_metadata': {'status': 'Success'}, 'error': "Google hasn't returned any results for this query."}
        with patch('update_citations.urlopen', return_value=BytesIO(json.dumps(empty).encode())):
            self.assertIsNone(scholar_record(identifier, title, serpapi('search.json', 'test-key'), now))
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            output = root / 'citations-out.json'
            output.write_text(json.dumps({'source': 'Google Scholar', 'papers': {identifier: record}}))
            page = BeautifulSoup(f'<article><h4 class="reading-title">{title}</h4><span data-citation-id="{identifier}"></span></article>', 'html.parser')
            with patch('update_citations.HERE', root), patch('update_citations.urlopen', side_effect=OSError('offline')), patch('update_citations.serpapi', side_effect=[{'total_searches_left': 250, 'account_rate_limit_per_hour': 50}, OSError('secret URL')]) as fetch:
                update_scholar(page, output, 'test-key')
                self.assertEqual(json.loads(output.read_text())['papers'][identifier], record)
                update_scholar(page, output, 'test-key')
                self.assertEqual(fetch.call_count, 2, 'Cooldown must prevent repeated paid requests')
            output.write_text(json.dumps({'source': 'Semantic Scholar', 'papers': {}}))
            with patch('update_citations.HERE', root), patch('update_citations.urlopen', side_effect=OSError('offline')), patch('update_citations.serpapi', return_value={'total_searches_left': 0, 'account_rate_limit_per_hour': 50}) as fetch:
                update_scholar(page, output, 'test-key')
                self.assertEqual(fetch.call_count, 1, 'Exhausted quota must prevent queries')
                self.assertEqual(json.loads(output.read_text())['source'], 'Semantic Scholar')

    def test_exact_ids_counts_and_stale_fallback(self):
        old = {'count': 12, 'url': 'https://www.semanticscholar.org/paper/' + 'a' * 40,
               'updated_at': '2026-09-12T00:00:00+00:00'}
        ids = ['ARXIV:2209.07753', 'ARXIV:2609.10522', 'ARXIV:2608.16590']
        result = {'externalIds': {'ArXiv': '2609.10522'}, 'citationCount': 0,
                  'url': old['url'], 'title': 'Example'}
        now = '2026-09-13T00:00:00+00:00'
        merged = merge_records({ids[0]: old}, ids, [None, result, None], now)
        self.assertEqual(merged[ids[0]], old)
        self.assertEqual(merged[ids[1]]['count'], 0)
        self.assertEqual(merged[ids[1]]['updated_at'], now)
        self.assertNotIn(ids[2], merged)
        for bad in (-1, True, None, '12'):
            with self.assertRaises(ValueError):
                merge_records({}, [ids[1]], [dict(result, citationCount=bad)], now)
        with self.assertRaises(ValueError):
            merge_records({}, [ids[0]], [result], now)

    def test_openalex_validation_rejects_invalid_count_url_and_timestamp(self):
        now = '2026-12-16T00:00:00+00:00'
        valid = {'count': 0, 'url': 'https://openalex.org/W4300000001', 'updated_at': now}
        self.assertEqual(validate_record(valid, 'OpenAlex'), valid)
        self.assertEqual(
            validate_record(dict(valid, count=42), 'OpenAlex')['count'],
            42,
        )
        for bad_count in (-1, True, False, None, '5', 2**53):
            with self.assertRaises(ValueError):
                validate_record(dict(valid, count=bad_count), 'OpenAlex')
        for bad_url in (
            '',
            None,
            123,
            'http://openalex.org/W4300000001',
            'https://openalex.org/A4300000001',
            'https://openalex.org/W',
            'https://openalex.org/W123/extra',
            'https://scholar.google.com/scholar?cluster=123&hl=en',
        ):
            with self.assertRaises(ValueError):
                validate_record(dict(valid, url=bad_url), 'OpenAlex')
        for bad_ts in ('2026-12-16T00:00:00', 'not-a-timestamp', None):
            with self.assertRaises(ValueError):
                validate_record(dict(valid, updated_at=bad_ts), 'OpenAlex')
        with self.assertRaises(ValueError):
            openalex_record({'id': 'https://openalex.org/W1', 'cited_by_count': None, 'title': 'Bad'}, now)
        with self.assertRaises(ValueError):
            openalex_record({'id': 'https://openalex.org/bad', 'cited_by_count': 1, 'title': 'Bad'}, now)

    def test_openalex_doi_and_conference_locations_matching(self):
        now = '2026-12-16T00:00:00+00:00'
        titles = {
            'ARXIV:2209.07753': 'Code as Policies: Language Model Programs',
            'ARXIV:2307.05973': 'VoxPoser: Composable 3D Value Maps',
            'ARXIV:2409.01652': 'ReKep: Spatio-Temporal Reasoning',
            'ARXIV:2410.07166': 'Embodied Agent Interface',
            'ARXIV:2502.09560': 'EmbodiedBench: Multimodal Benchmark',
            'ARXIV:2609.10522': 'Show-Harness',
        }
        results = [
            # Direct arXiv DOI
            {
                'id': 'https://openalex.org/W1001',
                'doi': 'https://doi.org/10.48550/arXiv.2209.07753',
                'ids': {'openalex': 'https://openalex.org/W1001'},
                'title': 'Code as Policies',
                'cited_by_count': 2100,
                'locations': [],
                'primary_location': None,
            },
            # Merged under conference DOI with arXiv DOI in ids
            {
                'id': 'https://openalex.org/W1002',
                'doi': 'https://doi.org/10.1109/icra.2024.100',
                'ids': {'openalex': 'https://openalex.org/W1002', 'doi': 'https://doi.org/10.48550/arxiv.2307.05973'},
                'title': 'VoxPoser',
                'cited_by_count': 750,
                'locations': [],
            },
            # Merged under conference DOI with arXiv landing_page_url in locations
            {
                'id': 'https://openalex.org/W1003',
                'doi': 'https://doi.org/10.1109/icra.2025.200',
                'ids': {'openalex': 'https://openalex.org/W1003'},
                'title': 'ReKep',
                'cited_by_count': 320,
                'locations': [{'landing_page_url': 'https://arxiv.org/abs/2409.01652', 'pdf_url': None}],
            },
            # Merged under conference DOI with arXiv pdf_url (versioned .pdf) and zero citations
            {
                'id': 'https://openalex.org/W1004',
                'doi': 'https://doi.org/10.52202/079017-3188',
                'ids': {'openalex': 'https://openalex.org/W1004'},
                'title': 'Embodied Agent Interface',
                'cited_by_count': 0,
                'locations': [{'landing_page_url': 'https://proceedings.neurips.cc/1', 'pdf_url': 'https://arxiv.org/pdf/2410.07166v2.pdf'}],
            },
            # Conference work with no arXiv ID anywhere, matched by exact normalized title
            {
                'id': 'https://openalex.org/W1005',
                'doi': 'https://doi.org/10.1109/cvpr.2025.300',
                'ids': {'openalex': 'https://openalex.org/W1005'},
                'title': 'embodiedbench multimodal benchmark!',
                'cited_by_count': 88,
                'locations': [{'landing_page_url': 'https://openaccess.thecvf.com/paper', 'pdf_url': None}],
            },
            # Conflicting arXiv ID must block title matching
            {
                'id': 'https://openalex.org/W1006',
                'doi': 'https://doi.org/10.1109/cvpr.2026.400',
                'ids': {'openalex': 'https://openalex.org/W1006', 'arxiv': 'https://arxiv.org/abs/9999.99999'},
                'title': 'Show-Harness',
                'cited_by_count': 99,
                'locations': [],
            },
        ]
        matched = match_openalex_batch(list(titles), titles, results, now)
        self.assertEqual(matched['ARXIV:2209.07753']['count'], 2100)
        self.assertEqual(matched['ARXIV:2209.07753']['url'], 'https://openalex.org/W1001')
        self.assertEqual(matched['ARXIV:2307.05973']['count'], 750)
        self.assertEqual(matched['ARXIV:2409.01652']['count'], 320)
        self.assertEqual(matched['ARXIV:2410.07166']['count'], 0)
        self.assertEqual(matched['ARXIV:2502.09560']['count'], 88)
        self.assertNotIn('ARXIV:2609.10522', matched)

        with self.assertRaises(ValueError):
            match_openalex_batch(
                ['ARXIV:2209.07753'],
                titles,
                [dict(results[0], cited_by_count=-5)],
                now,
            )

    def test_openalex_unambiguous_title_fallback(self):
        now = '2026-12-16T00:00:00+00:00'
        identifier = 'ARXIV:2505.23450'
        title = 'Agentic Robot: A Brain-Inspired Framework'

        # Unambiguous exact normalized title match with zero citations and no conflicting arXiv ID
        payload = {
            'results': [
                {'id': 'https://openalex.org/W2001', 'title': 'Agentic Robot — A Brain Inspired Framework', 'cited_by_count': 0, 'locations': []},
                {'id': 'https://openalex.org/W2002', 'title': 'Agentic Robot: Something Else', 'cited_by_count': 12, 'locations': []},
            ]
        }
        record = openalex_search_record(identifier, title, payload, now)
        self.assertEqual(record, {
            'count': 0,
            'url': 'https://openalex.org/W2001',
            'title': 'Agentic Robot — A Brain Inspired Framework',
            'updated_at': now,
        })

        # Ambiguous: two distinct OpenAlex works share the exact normalized title
        ambiguous = {
            'results': [
                {'id': 'https://openalex.org/W2001', 'title': title, 'cited_by_count': 3, 'locations': []},
                {'id': 'https://openalex.org/W2003', 'title': title.lower(), 'cited_by_count': 5, 'locations': []},
            ]
        }
        self.assertIsNone(openalex_search_record(identifier, title, ambiguous, now))

        # Conflicting arXiv ID in locations/ids must reject the match
        conflicting = {
            'results': [
                {
                    'id': 'https://openalex.org/W2004',
                    'title': title,
                    'cited_by_count': 10,
                    'locations': [{'landing_page_url': 'https://arxiv.org/abs/2505.99999'}],
                }
            ]
        }
        self.assertIsNone(openalex_search_record(identifier, title, conflicting, now))

        # Matching arXiv ID on exact title match is accepted
        matching_id = {
            'results': [
                {
                    'id': 'https://openalex.org/W2005',
                    'title': title,
                    'cited_by_count': 14,
                    'ids': {'arxiv': 'https://arxiv.org/abs/2505.23450'},
                }
            ]
        }
        self.assertEqual(openalex_search_record(identifier, title, matching_id, now)['count'], 14)

        # Invalid count or URL on unambiguous match raises ValueError
        for bad_work in (
            {'id': 'https://openalex.org/W2001', 'title': title, 'cited_by_count': 'bad'},
            {'id': 'https://openalex.org/bad', 'title': title, 'cited_by_count': 4},
        ):
            with self.assertRaises(ValueError):
                openalex_search_record(identifier, title, {'results': [bad_work]}, now)

    def test_openalex_stale_fallback_retries_and_no_source_mixing(self):
        id1, title1 = 'ARXIV:2209.07753', 'Code as Policies'
        id2, title2 = 'ARXIV:2505.23450', 'Agentic Robot'
        id3, title3 = 'ARXIV:2612.99999', 'Unindexed Paper'
        html = (
            f'<article><h4 class="reading-title">{title1}</h4><span data-citation-id="{id1}"></span></article>'
            f'<article><h4 class="reading-title">{title2}</h4><span data-citation-id="{id2}"></span></article>'
            f'<article><h4 class="reading-title">{title3}</h4><span data-citation-id="{id3}"></span></article>'
        )
        page = BeautifulSoup(html, 'html.parser')

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            output = root / 'dist' / 'citations.json'
            output.parent.mkdir(parents=True)
            # Seed a Google Scholar file: OpenAlex must NEVER copy Google Scholar counts.
            scholar_seed = {
                'source': 'Google Scholar',
                'papers': {
                    id1: {'count': 9999, 'url': 'https://scholar.google.com/scholar?cluster=1&hl=en', 'updated_at': '2026-09-13T00:00:00+00:00'},
                    id3: {'count': 77, 'url': 'https://scholar.google.com/scholar?cluster=2&hl=en', 'updated_at': '2026-09-13T00:00:00+00:00'},
                },
            }
            (root / 'citations.json').write_text(json.dumps(scholar_seed))
            output.write_text(json.dumps(scholar_seed))

            batch_payload = {
                'meta': {'count': 1},
                'results': [{
                    'id': 'https://openalex.org/W3001',
                    'doi': 'https://doi.org/10.48550/arXiv.2209.07753',
                    'cited_by_count': 1850,
                    'title': title1,
                    'locations': [],
                }],
            }
            search_payload_id2 = {
                'meta': {'count': 1},
                'results': [{
                    'id': 'https://openalex.org/W3002',
                    'doi': 'https://doi.org/10.1109/icra.2026.55',
                    'cited_by_count': 4,
                    'title': title2,
                    'locations': [],
                }],
            }
            empty_search = {'meta': {'count': 0}, 'results': []}

            seen_urls = []
            search_calls = {'count': 0}

            def fake_urlopen(req, timeout=30):
                url = req.full_url if hasattr(req, 'full_url') else req
                seen_urls.append(url)
                if url == update_citations.PUBLIC_URL:
                    raise OSError('offline public url')
                if 'filter=doi' in url:
                    return BytesIO(json.dumps(batch_payload).encode())
                if 'search=' in url:
                    search_calls['count'] += 1
                    if search_calls['count'] == 1:
                        raise HTTPError(url, 429, 'Too Many Requests', {'Retry-After': '1'}, None)
                    if 'Agentic+Robot' in url:
                        return BytesIO(json.dumps(search_payload_id2).encode())
                    return BytesIO(json.dumps(empty_search).encode())
                raise AssertionError(f'Unexpected URL: {url}')

            with patch('update_citations.HERE', root), patch('update_citations.urlopen', side_effect=fake_urlopen), patch('update_citations.time.sleep'):
                update_openalex(page, output)

            saved = json.loads(output.read_text())
            self.assertEqual(saved['source'], 'OpenAlex')
            self.assertIn('updated_at', saved)
            self.assertEqual(saved['papers'][id1]['count'], 1850)
            self.assertEqual(saved['papers'][id1]['url'], 'https://openalex.org/W3001')
            self.assertEqual(saved['papers'][id2]['count'], 4)
            # Unindexed paper must not be fabricated as 0 or copied from Google Scholar
            self.assertNotIn(id3, saved['papers'])
            self.assertTrue(any('select=id%2Cdoi%2Cids%2Ctitle%2Ccited_by_count%2Clocations%2Cprimary_location' in u for u in seen_urls))

            # Transient outage must preserve previous OpenAlex records and timestamps
            previous_papers = dict(saved['papers'])
            with patch('update_citations.HERE', root), patch('update_citations.urlopen', side_effect=OSError('offline')), patch('update_citations.time.sleep'):
                update_openalex(page, output)
            after_failure = json.loads(output.read_text())
            self.assertEqual(after_failure['source'], 'OpenAlex')
            self.assertEqual(after_failure['papers'], previous_papers)

    def test_update_falls_back_to_openalex_when_serpapi_unset_or_under_quota(self):
        id1, title1 = 'ARXIV:2209.07753', 'Code as Policies'
        id2, title2 = 'ARXIV:2409.01652', 'ReKep'
        html = (
            f'<article><h4 class="reading-title">{title1}</h4><span data-citation-id="{id1}"></span></article>'
            f'<article><h4 class="reading-title">{title2}</h4><span data-citation-id="{id2}"></span></article>'
        )
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            dist = root / 'dist'
            dist.mkdir()
            (dist / 'index.html').write_text(html)
            (dist / 'citations.json').write_text(json.dumps({
                'source': 'Google Scholar',
                'papers': {
                    id1: {'count': 10, 'url': 'https://scholar.google.com/scholar?cluster=1&hl=en', 'updated_at': '2026-09-13T00:00:00+00:00'},
                },
            }))

            batch_payload = {
                'meta': {'count': 2},
                'results': [
                    {'id': 'https://openalex.org/W11', 'doi': 'https://doi.org/10.48550/arXiv.2209.07753', 'cited_by_count': 2000, 'title': title1, 'locations': []},
                    {'id': 'https://openalex.org/W12', 'doi': 'https://doi.org/10.48550/arXiv.2409.01652', 'cited_by_count': 450, 'title': title2, 'locations': []},
                ],
            }

            def fake_urlopen(req, timeout=30):
                url = req.full_url if hasattr(req, 'full_url') else req
                if url == update_citations.PUBLIC_URL:
                    raise OSError('offline')
                return BytesIO(json.dumps(batch_payload).encode())

            # SERPAPI_KEY set with insufficient quota (< 2 papers) falls back to OpenAlex
            with patch.dict('os.environ', {'SERPAPI_KEY': 'test-key'}), \
                 patch('update_citations.HERE', root), \
                 patch('update_citations.urlopen', side_effect=fake_urlopen), \
                 patch('update_citations.serpapi', return_value={'total_searches_left': 1, 'account_rate_limit_per_hour': 50}), \
                 patch('update_citations.time.sleep'):
                update()
            data = json.loads((dist / 'citations.json').read_text())
            self.assertEqual(data['source'], 'OpenAlex')
            self.assertEqual(data['papers'][id1]['count'], 2000)
            self.assertEqual(data['papers'][id2]['count'], 450)

            # SERPAPI_KEY unset runs OpenAlex directly
            (dist / 'citations.json').write_text(json.dumps({'source': 'Google Scholar', 'papers': {}}))
            with patch.dict('os.environ', {'SERPAPI_KEY': ''}), \
                 patch('update_citations.HERE', root), \
                 patch('update_citations.urlopen', side_effect=fake_urlopen), \
                 patch('update_citations.time.sleep'):
                update()
            data = json.loads((dist / 'citations.json').read_text())
            self.assertEqual(data['source'], 'OpenAlex')
            self.assertEqual(len(data['papers']), 2)

            # Completed Google Scholar round must NOT be overwritten by OpenAlex (even on cooldown)
            scholar_ok = {
                'search_metadata': {'status': 'Success'},
                'organic_results': [{
                    'title': title1,
                    'link': 'https://arxiv.org/abs/2209.07753',
                    'inline_links': {
                        'serpapi_cite_link': 'https://serpapi.com/search.json',
                        'cited_by': {'total': 2262, 'cites_id': '123'},
                    },
                }],
            }
            scholar_ok_2 = {
                'search_metadata': {'status': 'Success'},
                'organic_results': [{
                    'title': title2,
                    'link': 'https://arxiv.org/abs/2409.01652',
                    'inline_links': {
                        'serpapi_cite_link': 'https://serpapi.com/search.json',
                        'cited_by': {'total': 460, 'cites_id': '456'},
                    },
                }],
            }
            with patch.dict('os.environ', {'SERPAPI_KEY': 'test-key'}), \
                 patch('update_citations.HERE', root), \
                 patch('update_citations.urlopen', side_effect=OSError('offline')), \
                 patch('update_citations.serpapi', side_effect=[{'total_searches_left': 500, 'account_rate_limit_per_hour': 50}, scholar_ok, scholar_ok_2]) as mock_serp:
                update()
                data = json.loads((dist / 'citations.json').read_text())
                self.assertEqual(data['source'], 'Google Scholar')
                self.assertEqual(data['papers'][id1]['count'], 2262)
                self.assertEqual(data['papers'][id2]['count'], 460)
                # Cooldown run must retain Google Scholar without querying SerpApi or OpenAlex
                update()
                self.assertEqual(mock_serp.call_count, 3)
                self.assertEqual(json.loads((dist / 'citations.json').read_text())['source'], 'Google Scholar')

    def test_openalex_pagination_and_5xx_retry(self):
        page_html = (
            '<article><h4 class="reading-title">Paper One</h4><span data-citation-id="ARXIV:2401.00001"></span></article>'
            '<article><h4 class="reading-title">Paper Two</h4><span data-citation-id="ARXIV:2401.00002"></span></article>'
        )
        page = BeautifulSoup(page_html, 'html.parser')
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            output = root / 'dist' / 'citations.json'
            # Simulate page 1 returning 100 items with meta.count=101 so page=2 is requested after a 503 retry
            filler = [{'id': f'https://openalex.org/W9{i:03d}', 'doi': f'https://doi.org/10.9999/{i}', 'title': f'Other {i}', 'cited_by_count': 1, 'locations': []} for i in range(99)]
            page1 = {
                'meta': {'count': 101},
                'results': filler + [{'id': 'https://openalex.org/W5001', 'doi': 'https://doi.org/10.48550/arXiv.2401.00001', 'title': 'Paper One', 'cited_by_count': 7, 'locations': []}],
            }
            page2 = {
                'meta': {'count': 101},
                'results': [{'id': 'https://openalex.org/W5002', 'doi': 'https://doi.org/10.48550/arXiv.2401.00002', 'title': 'Paper Two', 'cited_by_count': 3, 'locations': []}],
            }
            attempts = {'batch': 0}

            def fake_urlopen(req, timeout=30):
                url = req.full_url if hasattr(req, 'full_url') else req
                if url == update_citations.PUBLIC_URL:
                    raise OSError('offline')
                attempts['batch'] += 1
                if attempts['batch'] == 1:
                    raise HTTPError(url, 503, 'Service Unavailable', {}, None)
                if 'page=2' in url:
                    return BytesIO(json.dumps(page2).encode())
                return BytesIO(json.dumps(page1).encode())

            with patch('update_citations.HERE', root), patch('update_citations.urlopen', side_effect=fake_urlopen), patch('update_citations.time.sleep'):
                update_openalex(page, output)

            saved = json.loads(output.read_text())
            self.assertEqual(saved['papers']['ARXIV:2401.00001']['count'], 7)
            self.assertEqual(saved['papers']['ARXIV:2401.00002']['count'], 3)


if __name__ == '__main__':
    unittest.main()
