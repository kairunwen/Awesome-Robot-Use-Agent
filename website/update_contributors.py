"""Refresh README/website contributor avatars SVG from the GitHub Contributors API."""
from __future__ import annotations

import argparse
import base64
from html import escape
import json
import os
from pathlib import Path
import shutil
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
REPO = 'kairunwen/Awesome-Robot-Use-Agent'
API_URL = f'https://api.github.com/repos/{REPO}/contributors?per_page=100'
AVATAR_SIZE = 64
AVATAR_GAP = 4
MAX_COLS = 12


def _github_headers() -> dict[str, str]:
    headers = {
        'Accept': 'application/vnd.github+json',
        'User-Agent': 'Awesome-Robot-Use-Agent/contributors-sync',
    }
    token = os.environ.get('GITHUB_TOKEN') or os.environ.get('GH_TOKEN')
    if token:
        headers['Authorization'] = f'Bearer {token}'
    return headers


def _with_size(url: str, size: int = 128) -> str:
    parts = urlsplit(url)
    query = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True) if k not in ('s', 'size')]
    query.append(('s', str(size)))
    return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(query), parts.fragment))


def _sniff_mime(raw: bytes, fallback: str = 'image/png') -> str:
    if raw.startswith(b'\x89PNG\r\n\x1a\n'):
        return 'image/png'
    if raw.startswith(b'\xff\xd8\xff'):
        return 'image/jpeg'
    if raw.startswith(b'RIFF') and raw[8:12] == b'WEBP':
        return 'image/webp'
    if raw.startswith((b'GIF87a', b'GIF89a')):
        return 'image/gif'
    return fallback


def fetch_contributors(api_url: str = API_URL) -> list[dict[str, str]]:
    """Return non-bot contributors ordered by GitHub contribution count."""
    req = Request(api_url, headers=_github_headers())
    with urlopen(req, timeout=20) as response:
        payload = json.load(response)
    if not isinstance(payload, list):
        raise ValueError('Expected contributor list from GitHub API')
    contributors = []
    for item in payload:
        if not isinstance(item, dict):
            continue
        login = item.get('login')
        avatar_url = item.get('avatar_url')
        if not login or not avatar_url:
            continue
        if item.get('type') == 'Bot' or str(login).endswith('[bot]'):
            continue
        contributors.append({'login': str(login), 'avatar_url': str(avatar_url)})
    if not contributors:
        raise ValueError('GitHub API returned zero contributors')
    return contributors


def fetch_avatar_data_uri(avatar_url: str) -> str:
    req = Request(_with_size(avatar_url, 128), headers={'User-Agent': 'Awesome-Robot-Use-Agent/contributors-sync'})
    with urlopen(req, timeout=20) as response:
        raw = response.read()
        header_type = response.headers.get_content_type()
    if not raw:
        raise ValueError(f'Empty avatar payload for {avatar_url}')
    mime = _sniff_mime(raw, header_type if header_type.startswith('image/') else 'image/png')
    encoded = base64.b64encode(raw).decode('ascii')
    return f'data:{mime};base64,{encoded}'


def render_svg(
    entries: list[tuple[str, str]],
    *,
    size: int = AVATAR_SIZE,
    gap: int = AVATAR_GAP,
    max_cols: int = MAX_COLS,
) -> str:
    """Render circular contributor avatars with embedded base64 images."""
    if not entries:
        raise ValueError('Cannot render empty contributor strip')
    cols = min(len(entries), max_cols)
    rows = (len(entries) + max_cols - 1) // max_cols
    stride = size + gap
    width = cols * stride - gap
    height = rows * stride - gap
    radius = size / 2 - 0.5
    center = size / 2
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<svg width="{width}" height="{height}" viewBox="0 0 {width} {height}" '
        'xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink">',
    ]
    for idx, (login, data_uri) in enumerate(entries):
        col = idx % max_cols
        row = idx // max_cols
        x = col * stride
        y = row * stride
        safe_login = escape(login)
        lines.append(
            f'<svg x="{x}" y="{y}" width="{size}" height="{size}">'
            f'<title>{safe_login}</title>'
            f'<defs><pattern id="fill{idx}" x="0" y="0" width="{size}" height="{size}" patternUnits="userSpaceOnUse">'
            f'<image x="0" y="0" width="{size}" height="{size}" preserveAspectRatio="xMidYMid slice" '
            f'href="{data_uri}" xlink:href="{data_uri}"/>'
            f'</pattern></defs>'
            f'<circle cx="{center:g}" cy="{center:g}" r="{radius:g}" stroke="#c0c0c0" stroke-width="1" fill="url(#fill{idx})"/>'
            '</svg>'
        )
    lines.append('</svg>')
    return '\n'.join(lines) + '\n'


def update(output: Path, fallback: Path | None = None, write_repo: Path | None = None) -> bool:
    try:
        contributors = fetch_contributors()
        entries = [(c['login'], fetch_avatar_data_uri(c['avatar_url'])) for c in contributors]
        svg = render_svg(entries)
    except Exception as error:
        print(f'::warning::Contributor avatars refresh failed ({type(error).__name__}: {error}); retaining committed contributors.svg.')
        if fallback and fallback.is_file() and output != fallback:
            output.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(fallback, output)
        return False

    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(svg, encoding='utf-8')
    if write_repo and write_repo != output:
        write_repo.parent.mkdir(parents=True, exist_ok=True)
        write_repo.write_text(svg, encoding='utf-8')
    print(f'Published contributor avatars SVG: {len(entries)} contributors → {output}')
    return True


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        '--write-repo',
        action='store_true',
        help='Also write the generated SVG to assets/contributors.svg in the repository.',
    )
    args = parser.parse_args()
    repo_svg = ROOT / 'assets' / 'contributors.svg'
    dist_svg = Path(__file__).resolve().parent / 'dist' / 'assets' / 'contributors.svg'
    target = dist_svg if dist_svg.parent.exists() else repo_svg
    update(target, fallback=repo_svg, write_repo=repo_svg if args.write_repo else None)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
