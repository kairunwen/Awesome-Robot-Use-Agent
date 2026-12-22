import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))

import update_contributors as uc


class ContributorsTest(unittest.TestCase):
    def test_render_svg_layout_and_wrapping(self):
        entries = [(f'user{i}', 'data:image/png;base64,AAAA') for i in range(10)]
        svg = uc.render_svg(entries)
        self.assertIn('width="676" height="64"', svg)
        self.assertEqual(svg.count('<circle '), 10)
        self.assertIn('<title>user9</title>', svg)

        wrapped = uc.render_svg([(f'u{i}', 'data:image/png;base64,AAAA') for i in range(13)])
        self.assertIn('width="812" height="132"', wrapped)
        self.assertIn('<svg x="0" y="68" width="64" height="64">', wrapped)

    def test_bot_filtering_and_failure_fallback(self):
        payload = json.dumps([
            {'login': 'alice', 'avatar_url': 'https://avatars.githubusercontent.com/u/1?v=4', 'type': 'User'},
            {'login': 'dependabot[bot]', 'avatar_url': 'https://avatars.githubusercontent.com/u/2?v=4', 'type': 'Bot'},
            {'login': 'bob', 'avatar_url': 'https://avatars.githubusercontent.com/u/3?v=4', 'type': 'User'},
        ]).encode('utf-8')

        class FakeResp(io.BytesIO):
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

        with patch.object(uc, 'urlopen', return_value=FakeResp(payload)):
            people = uc.fetch_contributors()
        self.assertEqual([p['login'] for p in people], ['alice', 'bob'])

        with tempfile.TemporaryDirectory() as tmp:
            fallback = Path(tmp) / 'repo.svg'
            output = Path(tmp) / 'dist.svg'
            fallback.write_text('<svg>fallback</svg>\n', encoding='utf-8')
            with patch.object(uc, 'fetch_contributors', side_effect=OSError('offline')):
                ok = uc.update(output, fallback=fallback)
            self.assertFalse(ok)
            self.assertEqual(output.read_text(encoding='utf-8'), '<svg>fallback</svg>\n')


if __name__ == '__main__':
    unittest.main()
