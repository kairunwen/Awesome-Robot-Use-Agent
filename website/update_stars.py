"""Refresh verified GitHub star counts via GraphQL; retain cached counts on errors."""
import json
import os
import re
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

from bs4 import BeautifulSoup

HERE = Path(__file__).resolve().parent
PUBLIC_URL = 'https://kairunwen.github.io/Awesome-Robot-Use-Agent/stars.json'
GRAPHQL_URL = 'https://api.github.com/graphql'
BATCH_SIZE = 80
SEGMENT_RE = re.compile(r'^[A-Za-z0-9_.-]+$')


def extract_repo(url):
    """Return (owner, repo) from a GitHub or Shields star URL, or None if invalid."""
    if not isinstance(url, str) or not url.strip():
        return None
    parsed = urlsplit(url.strip())
    host = parsed.netloc.lower()
    path = parsed.path.strip('/')
    if host == 'img.shields.io' and path.startswith('github/stars/'):
        path = path.removeprefix('github/stars/').removesuffix('.json')
    elif host not in ('github.com', 'www.github.com'):
        return None
    parts = [part for part in path.split('/') if part]
    if len(parts) < 2:
        return None
    owner, repo = parts[0], parts[1]
    if repo.lower().endswith('.git'):
        repo = repo[:-4]
    if (not owner or not repo or owner in ('.', '..') or repo in ('.', '..')
            or not SEGMENT_RE.fullmatch(owner) or not SEGMENT_RE.fullmatch(repo)):
        return None
    return owner, repo


def normalize_repo(url):
    """Return canonical lowercased 'owner/repo' from a GitHub or Shields star URL."""
    extracted = extract_repo(url)
    if not extracted:
        raise ValueError(f'Invalid GitHub repository URL: {url!r}')
    owner, repo = extracted
    return f'{owner}/{repo}'.lower()


def format_stars(count):
    """Format an exact star count in Shields compact style (e.g. 183, 1.2k, 12.4k)."""
    if type(count) is not int or not 0 <= count <= 2**53 - 1:
        raise ValueError(f'Invalid star count: {count!r}')
    if count < 1000:
        return str(count)
    units = ((1_000_000_000_000, 't', None), (1_000_000_000, 'b', 't'),
             (1_000_000, 'm', 'b'), (1_000, 'k', 'm'))
    for threshold, suffix, next_suffix in units:
        if count >= threshold:
            value = round(count / threshold, 1)
            if value >= 1000 and next_suffix:
                return f'1{next_suffix}'
            return f'{value:.1f}'.removesuffix('.0') + suffix


def validate_record(record):
    """Validate one cached star entry."""
    if (not isinstance(record, dict)
            or type(record.get('count')) is not int
            or not 0 <= record['count'] <= 2**53 - 1
            or not isinstance(record.get('label'), str)
            or not record['label'].strip()
            or not isinstance(record.get('updated_at'), str)
            or datetime.fromisoformat(record['updated_at']).tzinfo is None):
        raise ValueError('Invalid star record')
    return {
        'count': record['count'],
        'label': record['label'],
        'updated_at': record['updated_at'],
    }


def collect_repos(page):
    """Collect unique canonical repos keyed by owner/repo.lower() from [data-stars-url]."""
    repos = {}
    for node in page.select('[data-stars-url]'):
        extracted = extract_repo(node.get('data-stars-url', ''))
        if not extracted:
            continue
        owner, repo = extracted
        repos.setdefault(f'{owner}/{repo}'.lower(), (owner, repo))
    return dict(sorted(repos.items()))


def load_cached_stars(sources, allowed_keys=None):
    """Load newest valid cached star records from local and published snapshots."""
    repos = {}
    newest_snapshot_at = None
    for source in sources:
        try:
            if isinstance(source, Path):
                data = json.loads(source.read_text())
            else:
                with urlopen(source, timeout=15) as response:
                    data = json.load(response)
            if not isinstance(data, dict) or data.get('source') != 'GitHub' or not isinstance(data.get('repos'), dict):
                continue
            snap_at = data.get('updated_at')
            if isinstance(snap_at, str) and datetime.fromisoformat(snap_at).tzinfo is not None:
                if newest_snapshot_at is None or datetime.fromisoformat(snap_at) > datetime.fromisoformat(newest_snapshot_at):
                    newest_snapshot_at = snap_at
            for key, value in data['repos'].items():
                if not isinstance(key, str):
                    continue
                canonical = key.lower()
                if allowed_keys is not None and canonical not in allowed_keys:
                    continue
                try:
                    record = validate_record(value)
                except ValueError:
                    continue
                if (canonical not in repos
                        or datetime.fromisoformat(record['updated_at']) > datetime.fromisoformat(repos[canonical]['updated_at'])):
                    repos[canonical] = record
        except (OSError, ValueError, KeyError, TypeError):
            continue
    return repos, newest_snapshot_at


def get_github_token():
    """Resolve GitHub token from GITHUB_TOKEN env var or local gh CLI."""
    if token := os.environ.get('GITHUB_TOKEN', '').strip():
        return token
    try:
        result = subprocess.run(['gh', 'auth', 'token'], capture_output=True, text=True, check=True, timeout=10)
        return result.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ''


def build_graphql_query(batch):
    """Build a parameterized GraphQL query for a batch of (owner, repo) pairs."""
    var_defs = ', '.join(f'$owner{i}: String!, $name{i}: String!' for i in range(len(batch)))
    fields = ' '.join(f'r{i}: repository(owner: $owner{i}, name: $name{i}) {{ stargazerCount }}' for i in range(len(batch)))
    variables = {}
    for i, (owner, name) in enumerate(batch):
        variables[f'owner{i}'] = owner
        variables[f'name{i}'] = name
    return f'query({var_defs}) {{ {fields} }}', variables


def parse_batch_response(batch_keys, payload, now_iso, previous=None):
    """Parse one GitHub GraphQL batch response, keeping previous records for missing repos."""
    if not isinstance(payload, dict) or not isinstance(payload.get('data'), dict):
        raise ValueError('Unexpected GitHub GraphQL response')
    data = payload['data']
    previous = previous or {}
    parsed = {}
    for i, key in enumerate(batch_keys):
        node = data.get(f'r{i}')
        if node is None:
            if key in previous:
                parsed[key] = validate_record(previous[key])
            continue
        if not isinstance(node, dict):
            raise ValueError(f'Unexpected repository entry for {key}')
        count = node.get('stargazerCount')
        if type(count) is not int or not 0 <= count <= 2**53 - 1:
            raise ValueError(f'Invalid stargazerCount for {key}: {count!r}')
        parsed[key] = validate_record({
            'count': count,
            'label': format_stars(count),
            'updated_at': now_iso,
        })
    return parsed


def fetch_graphql_batch(batch, token):
    """Send one GraphQL batch request with retry on transient server/rate errors."""
    query, variables = build_graphql_query(batch)
    body = json.dumps({'query': query, 'variables': variables}).encode()
    request = Request(
        GRAPHQL_URL,
        data=body,
        headers={
            'Authorization': f'Bearer {token}',
            'Content-Type': 'application/json',
            'Accept': 'application/json',
            'User-Agent': 'RUA-catalogue/1.0',
        },
    )
    for attempt in range(3):
        try:
            with urlopen(request, timeout=30) as response:
                return json.load(response)
        except HTTPError as error:
            if error.code not in (429, 500, 502, 503, 504) or attempt == 2:
                raise
            time.sleep(15 * (attempt + 1))


def update():
    output = HERE / 'dist' / 'stars.json'
    page = BeautifulSoup((HERE / 'dist' / 'index.html').read_text(), 'html.parser')
    targets = collect_repos(page)
    repos, cached_updated_at = load_cached_stars((HERE / 'stars.json', output, PUBLIC_URL), set(targets))
    now_iso = datetime.now(timezone.utc).isoformat()
    token = get_github_token()
    refreshed = 0
    if token and targets:
        items = list(targets.items())
        for start in range(0, len(items), BATCH_SIZE):
            chunk = items[start:start + BATCH_SIZE]
            batch_keys = [key for key, _ in chunk]
            batch_pairs = [pair for _, pair in chunk]
            try:
                payload = fetch_graphql_batch(batch_pairs, token)
                batch_parsed = parse_batch_response(batch_keys, payload, now_iso, repos)
                repos.update(batch_parsed)
                refreshed += sum(1 for k, v in batch_parsed.items() if v['updated_at'] == now_iso)
            except Exception as error:
                print(f'::warning::GitHub star batch failed ({type(error).__name__} {getattr(error, "code", "")}); retaining cached counts.')
    elif not token:
        print('::warning::GitHub token unavailable; retaining cached star counts.')
    snapshot_updated_at = now_iso if refreshed > 0 or not cached_updated_at else cached_updated_at
    snapshot = {
        'source': 'GitHub',
        'updated_at': snapshot_updated_at,
        'repos': dict(sorted(repos.items())),
    }
    output.write_text(json.dumps(snapshot, indent=2) + '\n')
    print(f'GitHub star counts available for {len(repos)}/{len(targets)} unique repositories.')


if __name__ == '__main__':
    update()
