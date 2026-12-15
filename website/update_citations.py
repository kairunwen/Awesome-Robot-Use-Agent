"""Refresh verified citation records; Google Scholar via SerpApi or OpenAlex."""
import json
import os
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from bs4 import BeautifulSoup

HERE = Path(__file__).resolve().parent
PUBLIC_URL = 'https://kairunwen.github.io/Awesome-Robot-Use-Agent/citations.json'
API_URL = 'https://api.semanticscholar.org/graph/v1/paper/batch?fields=title,citationCount,url,externalIds'
OPENALEX_API_URL = 'https://api.openalex.org/works'
OPENALEX_SELECT = 'id,doi,ids,title,cited_by_count,locations,primary_location'
OPENALEX_BATCH_SIZE = 40
USER_AGENT = 'RUA-catalogue/1.0 (https://github.com/kairunwen/Awesome-Robot-Use-Agent)'

RECORD_PATTERNS = {
    'Google Scholar': r'https://scholar\.google\.com/scholar\?(?:cluster=\d+|q=[^&#]+)&hl=en',
    'Semantic Scholar': r'https://www\.semanticscholar\.org/paper/[a-f0-9]{40}',
    'OpenAlex': r'https://openalex\.org/W\d+',
}
ARXIV_DOI_RE = re.compile(r'10\.48550/arxiv\.(\d{4}\.\d{4,5})(?:v\d+)?(?=$|[?#/])', re.IGNORECASE)
ARXIV_URL_RE = re.compile(r'arxiv\.org/(?:abs|pdf)/(\d{4}\.\d{4,5})(?:v\d+)?(?:\.pdf)?(?=$|[?#/])', re.IGNORECASE)
ARXIV_OAI_RE = re.compile(r'oai:arxiv\.org:(\d{4}\.\d{4,5})(?:v\d+)?(?=$|[^0-9])', re.IGNORECASE)
ARXIV_BARE_RE = re.compile(r'^(\d{4}\.\d{4,5})(?:v\d+)?$')


def normalize_title(value):
    """Normalize a paper title for punctuation- and case-insensitive matching."""
    return re.sub(r'[^\w]', '', (value or '').casefold())


def validate_record(record, source='Semantic Scholar'):
    """Validate citation count, source URL, and timezone-aware timestamp."""
    pattern = RECORD_PATTERNS.get(source)
    if (not pattern or not isinstance(record, dict)
            or type(record.get('count')) is not int or not 0 <= record['count'] <= 2**53 - 1
            or not isinstance(record.get('url'), str) or not re.fullmatch(pattern, record['url'])
            or not isinstance(record.get('updated_at'), str)
            or datetime.fromisoformat(record['updated_at']).tzinfo is None):
        raise ValueError('Invalid citation record')
    return record


def merge_records(previous, identifiers, response, now):
    if not isinstance(response, list) or len(response) != len(identifiers):
        raise ValueError('Unexpected Semantic Scholar batch response')
    papers = {key: validate_record(value) for key, value in previous.items() if key in identifiers}
    for identifier, result in zip(identifiers, response):
        if result is None:
            continue  # Unindexed is not zero; preserve any older verified record.
        if result.get('externalIds', {}).get('ArXiv') != identifier.removeprefix('ARXIV:'):
            raise ValueError(f'Paper ID mismatch: {identifier}')
        papers[identifier] = validate_record({'count': result.get('citationCount'),
            'url': result.get('url'), 'title': result.get('title'), 'updated_at': now})
    return papers


def scholar_record(identifier, title, response, now, expected_cluster=None):
    if response.get('error') or response.get('search_metadata', {}).get('status') != 'Success':
        raise ValueError('Scholar query failed')
    matches = {}
    target_title = normalize_title(title)
    for result in response.get('organic_results', []):
        # Exclude citation-only fragments that lack an actual paper link.
        if not result.get('link', '').startswith('https://'):
            continue
        urls = [result['link']] + [item.get('link', '') for item in result.get('resources', [])]
        ids = {match[1] for url in urls if (match := re.match(r'https?://arxiv.org/(?:abs|pdf)/(\d{4}\.\d{4,5})(?:v\d+)?(?:\.pdf)?(?:[?#].*)?$', url))}
        if ids and ids != {identifier.removeprefix('ARXIV:')}:
            continue
        if not ids and normalize_title(result.get('title', '')) != target_title:
            continue
        links = result.get('inline_links', {})
        if not links.get('serpapi_cite_link'):
            continue
        # On a matched indexed result, Scholar omits Cited by when it has no citations.
        count = links['cited_by'].get('total') if 'cited_by' in links else 0
        cluster = str(links.get('versions', {}).get('cluster_id') or links.get('cited_by', {}).get('cites_id') or '')
        if expected_cluster and cluster != expected_cluster:
            continue  # Version listings can omit counts; keep the aggregate cluster record.
        query = f'cluster={cluster}' if cluster.isascii() and cluster.isdigit() else urlencode({'q': '"' + result['title'] + '"'})
        url = f'https://scholar.google.com/scholar?{query}&hl=en'
        if url in matches and matches[url]['count'] != count:
            return None
        matches[url] = validate_record({'count': count, 'title': result.get('title'),
            'url': url, 'updated_at': now}, 'Google Scholar')
    return next(iter(matches.values())) if len(matches) == 1 else None


def serpapi(path, key, **params):
    with urlopen('https://serpapi.com/' + path + '?' + urlencode(dict(params, api_key=key)), timeout=40) as response:
        data = json.load(response)
    if data.get('search_metadata', {}).get('status') == 'Success' and data.get('error') == "Google hasn't returned any results for this query.":
        data.pop('error')
    if data.get('error'):
        raise ValueError('SerpApi query failed')
    return data


def collect_citation_titles(page):
    """Collect unique {data-citation-id: title} pairs from the rendered page."""
    titles = {}
    for node in page.select('[data-citation-id]'):
        article = node.find_parent('article')
        title_node = article.select_one('.reading-title') if article else None
        title = title_node.get_text(' ', strip=True) if title_node else ''
        titles.setdefault(node['data-citation-id'], title)
    return titles


def load_citation_snapshots(output):
    """Yield parsed citation snapshot dicts from local, build, and public URLs."""
    seen = set()
    for source in (HERE / 'citations.json', output, PUBLIC_URL):
        if not source:
            continue
        key = source.resolve() if isinstance(source, Path) else source
        if key in seen:
            continue
        seen.add(key)
        try:
            if isinstance(source, Path):
                data = json.loads(source.read_text())
            else:
                with urlopen(source, timeout=15) as response:
                    data = json.load(response)
            if isinstance(data, dict):
                yield data
        except (OSError, ValueError, KeyError, TypeError):
            continue


def _extract_arxiv_ids_from_text(text):
    ids = set()
    if not isinstance(text, str) or not text:
        return ids
    for regex in (ARXIV_DOI_RE, ARXIV_URL_RE, ARXIV_OAI_RE):
        ids.update(match.group(1) for match in regex.finditer(text))
    return ids


def extract_openalex_arxiv_ids(work):
    """Extract normalized arXiv IDs from an OpenAlex work's DOIs, IDs, and locations."""
    if not isinstance(work, dict):
        return set()
    ids = _extract_arxiv_ids_from_text(work.get('doi'))
    work_ids = work.get('ids')
    if isinstance(work_ids, dict):
        for key, value in work_ids.items():
            ids.update(_extract_arxiv_ids_from_text(value))
            if key == 'arxiv' and isinstance(value, str):
                if bare := ARXIV_BARE_RE.fullmatch(value.strip()):
                    ids.add(bare.group(1))
    locations = list(work['locations']) if isinstance(work.get('locations'), list) else []
    if isinstance(work.get('primary_location'), dict):
        locations.append(work['primary_location'])
    for location in locations:
        if not isinstance(location, dict):
            continue
        for field in ('doi', 'landing_page_url', 'pdf_url', 'id'):
            ids.update(_extract_arxiv_ids_from_text(location.get(field)))
    return ids


def openalex_record(work, now, fallback_title=None):
    """Build and validate a citation record from an OpenAlex work object."""
    if not isinstance(work, dict):
        raise ValueError('Invalid OpenAlex work')
    return validate_record({
        'count': work.get('cited_by_count'),
        'url': work.get('id'),
        'title': work.get('title') or fallback_title,
        'updated_at': now,
    }, 'OpenAlex')


def openalex_get(params, timeout=30):
    """Query the OpenAlex works API with a polite User-Agent and 429/5xx backoff."""
    query = dict(params)
    if api_key := os.environ.get('OPENALEX_API_KEY', '').strip():
        query['api_key'] = api_key
    request = Request(
        f'{OPENALEX_API_URL}?{urlencode(query)}',
        headers={'User-Agent': USER_AGENT, 'Accept': 'application/json'},
    )
    for attempt in range(4):
        try:
            with urlopen(request, timeout=timeout) as response:
                return json.load(response)
        except HTTPError as error:
            if (error.code != 429 and not 500 <= error.code < 600) or attempt == 3:
                raise
            retry_after = error.headers.get('Retry-After') if error.headers else None
            delay = int(retry_after) if retry_after and retry_after.isdigit() else 2 ** (attempt + 1)
            time.sleep(min(max(delay, 1), 30))


def match_openalex_batch(identifiers, titles, results, now, strict=True):
    """Match OpenAlex batch results back to ARXIV:<id> identifiers."""
    if not isinstance(results, list):
        raise ValueError('Unexpected OpenAlex batch response')
    id_candidates = {}
    title_candidates = {}
    for work in results:
        if not isinstance(work, dict):
            continue
        work_arxiv_ids = extract_openalex_arxiv_ids(work)
        id_hits = [cid for cid in identifiers if cid.removeprefix('ARXIV:') in work_arxiv_ids]
        target, by_id = None, False
        if len(id_hits) == 1:
            target, by_id = id_hits[0], True
        elif len(id_hits) > 1:
            norm_work = normalize_title(work.get('title'))
            title_hits = [cid for cid in id_hits if norm_work and normalize_title(titles.get(cid)) == norm_work]
            if len(title_hits) == 1:
                target, by_id = title_hits[0], True
        elif not work_arxiv_ids:
            # Title fallback is allowed only when the work carries no conflicting arXiv ID.
            norm_work = normalize_title(work.get('title'))
            if norm_work:
                title_hits = [cid for cid in identifiers if normalize_title(titles.get(cid)) == norm_work]
                if len(title_hits) == 1:
                    target = title_hits[0]
        if not target:
            continue
        try:
            record = openalex_record(work, now, titles.get(target))
        except ValueError:
            if strict:
                raise
            continue
        bucket = id_candidates if by_id else title_candidates
        by_url = bucket.setdefault(target, {})
        if record['url'] in by_url and by_url[record['url']]['count'] != record['count']:
            by_url[record['url']] = None
        elif record['url'] not in by_url:
            by_url[record['url']] = record

    matched = {}
    for cid in identifiers:
        for bucket in (id_candidates, title_candidates):
            by_url = bucket.get(cid, {})
            if len(by_url) == 1:
                record = next(iter(by_url.values()))
                if record is not None:
                    matched[cid] = record
                break
            if len(by_url) > 1:
                break
    return matched


def openalex_search_record(identifier, title, response, now):
    """Return an unambiguous exact-title OpenAlex match with no conflicting arXiv ID."""
    if not isinstance(response, dict):
        raise ValueError('Unexpected OpenAlex search response')
    target_arxiv_id = identifier.removeprefix('ARXIV:')
    target_title = normalize_title(title)
    if not target_title:
        return None
    matches = {}
    for work in response.get('results', []):
        if not isinstance(work, dict):
            continue
        work_arxiv_ids = extract_openalex_arxiv_ids(work)
        if work_arxiv_ids and work_arxiv_ids != {target_arxiv_id}:
            continue
        if normalize_title(work.get('title')) != target_title:
            continue
        record = openalex_record(work, now, title)
        if record['url'] in matches and matches[record['url']]['count'] != record['count']:
            return None
        matches[record['url']] = record
    return next(iter(matches.values())) if len(matches) == 1 else None


def update_openalex(page, output):
    """Refresh citation records from OpenAlex DOI batches and title fallback."""
    titles = collect_citation_titles(page)
    papers = {}
    for data in load_citation_snapshots(output):
        if data.get('source') != 'OpenAlex':
            continue
        try:
            raw_papers = data['papers']
            if not isinstance(raw_papers, dict):
                continue
        except KeyError:
            continue
        for identifier, value in raw_papers.items():
            if identifier not in titles:
                continue
            try:
                record = validate_record(value, 'OpenAlex')
            except (ValueError, TypeError):
                continue
            if identifier not in papers or datetime.fromisoformat(record['updated_at']) > datetime.fromisoformat(papers[identifier]['updated_at']):
                papers[identifier] = record

    now_iso = datetime.now(timezone.utc).isoformat()
    identifiers = list(titles)
    freshly_matched = set()
    made_request = False

    for offset in range(0, len(identifiers), OPENALEX_BATCH_SIZE):
        batch = identifiers[offset:offset + OPENALEX_BATCH_SIZE]
        if made_request:
            time.sleep(0.1)
        made_request = True
        doi_filter = '|'.join(f'https://doi.org/10.48550/arXiv.{cid.removeprefix("ARXIV:")}' for cid in batch)
        params = {'filter': f'doi:{doi_filter}', 'per-page': 100, 'select': OPENALEX_SELECT}
        try:
            results = []
            page_num = 1
            while True:
                page_params = params if page_num == 1 else dict(params, page=page_num)
                payload = openalex_get(page_params)
                page_results = payload.get('results', [])
                results.extend(page_results)
                total_count = payload.get('meta', {}).get('count', len(results))
                if len(page_results) < 100 or len(results) >= total_count:
                    break
                page_num += 1
                time.sleep(0.1)
            matched = match_openalex_batch(batch, titles, results, now_iso, strict=False)
            papers.update(matched)
            freshly_matched.update(matched)
        except Exception as error:
            print(f'::warning::OpenAlex batch failed ({type(error).__name__} {getattr(error, "code", "")}); retaining previous records.')

    for identifier in identifiers:
        if identifier in freshly_matched or not normalize_title(titles[identifier]):
            continue
        if made_request:
            time.sleep(0.1)
        made_request = True
        try:
            payload = openalex_get({'search': titles[identifier], 'per-page': 5, 'select': OPENALEX_SELECT})
            record = openalex_search_record(identifier, titles[identifier], payload, now_iso)
            if record:
                papers[identifier] = record
                freshly_matched.add(identifier)
        except Exception as error:
            print(f'::warning::OpenAlex title search failed for {identifier} ({type(error).__name__} {getattr(error, "code", "")}); retaining previous record.')

    ordered = {identifier: papers[identifier] for identifier in identifiers if identifier in papers}
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps({'source': 'OpenAlex', 'updated_at': now_iso, 'papers': ordered}, indent=2) + '\n')
    print(f'OpenAlex citation counts available for {len(ordered)}/{len(identifiers)} unique papers.')
    return ordered


def update_scholar(page, output, key):
    titles = collect_citation_titles(page)
    papers = {}
    last_attempt = datetime.min.replace(tzinfo=timezone.utc)
    last_round = datetime.min.replace(tzinfo=timezone.utc)
    for data in load_citation_snapshots(output):
        try:
            attempted = datetime.fromisoformat(data.get('scholar_last_attempt_at', '1970-01-01T00:00:00+00:00'))
            last_attempt = max(last_attempt, attempted)
            if round_at := data.get('scholar_last_round_at'):
                last_round = max(last_round, datetime.fromisoformat(round_at))
            for identifier, record in data['papers'].items():
                if identifier not in titles:
                    continue
                validate_record(record, data.get('source'))
                if record.get('title'):
                    titles[identifier] = record['title']
                if data.get('source') == 'Google Scholar' and (identifier not in papers or record['updated_at'] > papers[identifier]['updated_at']):
                    papers[identifier] = record
        except (ValueError, KeyError, TypeError):
            continue
    now = datetime.now(timezone.utc)
    existing = {}
    if output.exists():
        try:
            existing = json.loads(output.read_text())
        except (OSError, ValueError):
            existing = {}
    fetched_any = False
    completed_round = False
    if (now - last_attempt).total_seconds() >= 8 * 86400:
        last_attempt = now  # Persist even unsuccessful rounds to avoid spending quota on retries.
        try:
            account = serpapi('account.json', key)
            remaining = account.get('total_searches_left', 0)
            hourly = account.get('account_rate_limit_per_hour', 0)
            if type(remaining) is not int or type(hourly) is not int or min(remaining, hourly) < len(titles):
                raise ValueError('Insufficient quota for a complete round')
            staged = dict(papers)
            for identifier, title in titles.items():
                old = staged.get(identifier, {})
                cluster = re.search(r'cluster=(\d+)', old.get('url', ''))
                query = {'cluster': cluster[1]} if cluster else {'q': old.get('search_query') or '"' + title.replace('"', '') + '"'}
                response = serpapi('search.json', key, engine='google_scholar', hl='en', **query)
                record = scholar_record(identifier, title, response, now.isoformat(), cluster[1] if cluster else None)
                if record and cluster and record['url'] != old['url']:
                    record = None
                if record:
                    if 'q' in query:
                        record['search_query'] = query['q']
                    staged[identifier] = record
                    fetched_any = True
                print(f'{identifier}: {record["count"] if record else "unmatched"}', flush=True)
            papers = staged
            completed_round = True
            last_round = now
        except Exception as error:
            # Request URLs contain the private key: never log exception messages or URLs.
            print(f'::warning::Google Scholar refresh stopped ({type(error).__name__}); retaining previous records.')
    has_fresh_round = completed_round or (
        existing.get('source') == 'Google Scholar'
        and ((now - last_round).total_seconds() < 8 * 86400
             or (bool(titles) and len(papers) == len(titles)
                 and all((now - datetime.fromisoformat(r['updated_at'])).total_seconds() < 8 * 86400 for r in papers.values())))
    )
    if papers and (completed_round or (fetched_any and existing.get('source') == 'Google Scholar') or existing.get('source') == 'Google Scholar' or not existing):
        data = {'source': 'Google Scholar', 'papers': papers}
    else:
        data = existing
    data['scholar_last_attempt_at'] = last_attempt.isoformat()
    if last_round > datetime.min.replace(tzinfo=timezone.utc):
        data['scholar_last_round_at'] = last_round.isoformat()
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(data, indent=2) + '\n')
    print(f'Google Scholar counts available for {len(papers)}/{len(titles)} unique papers.')
    return has_fresh_round


def update():
    output = HERE / 'dist' / 'citations.json'
    page = BeautifulSoup((HERE / 'dist' / 'index.html').read_text(), 'html.parser')
    if key := os.environ.get('SERPAPI_KEY', '').strip():
        if update_scholar(page, output, key):
            return
    update_openalex(page, output)


if __name__ == '__main__':
    update()
