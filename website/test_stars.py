import json
import os
import sys
import tempfile
import unittest
from io import BytesIO
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError

if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))

import update_stars


class StarsTest(unittest.TestCase):
    def test_repo_url_normalization(self):
        cases = {
            'https://img.shields.io/github/stars/kairunwen/Awesome-Robot-Use-Agent.json': 'kairunwen/awesome-robot-use-agent',
            'https://img.shields.io/github/stars/RLE-Bench/RLE-Bench.json?style=flat-square#top': 'rle-bench/rle-bench',
            'https://github.com/RLE-Bench/RLE-Bench#-news': 'rle-bench/rle-bench',
            'https://github.com/Owner-1/Repo.Name.git?tab=readme#install': 'owner-1/repo.name',
            'https://github.com/DAGroup-PKU/PyRUA-Lean/tree/Coder': 'dagroup-pku/pyrua-lean',
            'https://www.github.com/huggingface/lerobot.git': 'huggingface/lerobot',
        }
        for url, expected in cases.items():
            self.assertEqual(update_stars.normalize_repo(url), expected)

        for invalid in (
            '',
            'https://github.com/only-owner',
            'https://gitlab.com/owner/repo',
            'https://github.com/owner/..',
            'https://img.shields.io/badge/Code-555',
        ):
            with self.assertRaises(ValueError):
                update_stars.normalize_repo(invalid)

    def test_compact_label_formatting_and_invalid_count_rejection(self):
        self.assertEqual(update_stars.format_stars(0), '0')
        self.assertEqual(update_stars.format_stars(183), '183')
        self.assertEqual(update_stars.format_stars(999), '999')
        self.assertEqual(update_stars.format_stars(1000), '1k')
        self.assertEqual(update_stars.format_stars(1234), '1.2k')
        self.assertEqual(update_stars.format_stars(12400), '12.4k')
        self.assertEqual(update_stars.format_stars(29000), '29k')
        self.assertEqual(update_stars.format_stars(999950), '1m')
        self.assertEqual(update_stars.format_stars(1_240_000), '1.2m')
        self.assertEqual(update_stars.format_stars(2_000_000_000), '2b')

        for bad in (-1, True, False, None, '12', 1.5, 2**53):
            with self.assertRaises(ValueError):
                update_stars.format_stars(bad)

    def test_graphql_batch_parsing_and_invalid_counts(self):
        now = '2026-12-15T12:00:00+00:00'
        old = {'count': 42, 'label': '42', 'updated_at': '2026-12-10T00:00:00+00:00'}
        keys = ['owner/a', 'owner/b', 'owner/missing', 'owner/untracked']
        payload = {
            'data': {
                'r0': {'stargazerCount': 12400},
                'r1': {'stargazerCount': 0},
                'r2': None,
                'r3': None,
            },
            'errors': [{'type': 'NOT_FOUND', 'path': ['r2']}],
        }
        parsed = update_stars.parse_batch_response(keys, payload, now, previous={'owner/missing': old})
        self.assertEqual(parsed['owner/a'], {'count': 12400, 'label': '12.4k', 'updated_at': now})
        self.assertEqual(parsed['owner/b'], {'count': 0, 'label': '0', 'updated_at': now})
        self.assertEqual(parsed['owner/missing'], old)
        self.assertNotIn('owner/untracked', parsed)

        for bad_count in (-1, True, None, '123'):
            with self.assertRaises(ValueError):
                update_stars.parse_batch_response(['owner/a'], {'data': {'r0': {'stargazerCount': bad_count}}}, now)

        with self.assertRaises(ValueError):
            update_stars.parse_batch_response(['owner/a'], {'errors': [{'message': 'Bad credentials'}]}, now)

    def test_batching_gh_fallback_and_stale_cache_on_error(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            dist = root / 'dist'
            dist.mkdir()
            # 85 repos -> forces 2 batches (80 + 5).
            repos = [f'Org/Repo-{i:03d}' for i in range(85)]
            spans = ''.join(f'<span data-stars-url="https://img.shields.io/github/stars/{r}.json">☆ —</span>' for r in repos)
            (dist / 'index.html').write_text(f'<html><body>{spans}</body></html>')

            old_time = '2026-12-10T00:00:00+00:00'
            newer_time = '2026-12-12T00:00:00+00:00'
            (root / 'stars.json').write_text(json.dumps({
                'source': 'GitHub',
                'updated_at': old_time,
                'repos': {
                    'org/repo-080': {'count': 55, 'label': '55', 'updated_at': old_time},
                    'org/repo-081': {'count': 77, 'label': '77', 'updated_at': old_time},
                    'org/bad': {'count': -5, 'label': '-5', 'updated_at': old_time},
                },
            }))
            (dist / 'stars.json').write_text(json.dumps({
                'source': 'GitHub',
                'updated_at': newer_time,
                'repos': {
                    'org/repo-081': {'count': 88, 'label': '88', 'updated_at': newer_time},
                },
            }))

            call_sizes = []

            def fake_urlopen(req, timeout=30):
                url = req.full_url if hasattr(req, 'full_url') else req
                if url == update_stars.PUBLIC_URL:
                    raise OSError('offline')
                body = json.loads(req.data.decode())
                n = len(body['variables']) // 2
                call_sizes.append(n)
                if n == 5:
                    raise HTTPError(url, 502, 'Bad Gateway', {}, BytesIO(b''))
                data = {f'r{i}': {'stargazerCount': 1000 + i} for i in range(n)}
                return BytesIO(json.dumps({'data': data}).encode())

            env = {k: v for k, v in os.environ.items() if k != 'GITHUB_TOKEN'}
            with patch.dict(os.environ, env, clear=True), \
                 patch('update_stars.HERE', root), \
                 patch('update_stars.urlopen', side_effect=fake_urlopen), \
                 patch('update_stars.time.sleep'), \
                 patch('update_stars.subprocess.run') as gh_mock:
                gh_mock.return_value.stdout = 'gh-cli-token\n'
                update_stars.update()

            self.assertEqual(call_sizes, [80, 5, 5, 5])
            result = json.loads((dist / 'stars.json').read_text())
            self.assertEqual(result['source'], 'GitHub')
            self.assertEqual(result['repos']['org/repo-000']['count'], 1000)
            self.assertEqual(result['repos']['org/repo-000']['label'], '1k')
            # Second batch failed: cached repos retain exact prior counts & timestamps, never 0.
            self.assertEqual(result['repos']['org/repo-080'], {'count': 55, 'label': '55', 'updated_at': old_time})
            self.assertEqual(result['repos']['org/repo-081'], {'count': 88, 'label': '88', 'updated_at': newer_time})
            self.assertNotIn('org/repo-082', result['repos'])
            self.assertNotIn('org/bad', result['repos'])

    def test_public_url_fallback_without_token(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            dist = root / 'dist'
            dist.mkdir()
            (dist / 'index.html').write_text(
                '<span data-stars-url="https://img.shields.io/github/stars/RLE-Bench/RLE-Bench.json">☆ —</span>'
            )
            cached_time = '2026-12-11T00:00:00+00:00'
            public_payload = {
                'source': 'GitHub',
                'updated_at': cached_time,
                'repos': {
                    'rle-bench/rle-bench': {'count': 310, 'label': '310', 'updated_at': cached_time},
                },
            }

            def fake_urlopen(url, timeout=15):
                if url == update_stars.PUBLIC_URL:
                    return BytesIO(json.dumps(public_payload).encode())
                raise AssertionError(f'Unexpected URL: {url}')

            env = {k: v for k, v in os.environ.items() if k != 'GITHUB_TOKEN'}
            with patch.dict(os.environ, env, clear=True), \
                 patch('update_stars.HERE', root), \
                 patch('update_stars.urlopen', side_effect=fake_urlopen), \
                 patch('update_stars.subprocess.run', side_effect=FileNotFoundError('gh missing')):
                update_stars.update()

            result = json.loads((dist / 'stars.json').read_text())
            self.assertEqual(result['updated_at'], cached_time)
            self.assertEqual(result['repos'], public_payload['repos'])


if __name__ == '__main__':
    unittest.main()
