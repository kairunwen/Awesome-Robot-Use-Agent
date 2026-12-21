"""Refresh optional reading-list covers; uses pdftoppm or Ghostscript+sips. Builds stay offline."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import http.client
import json
from pathlib import Path
import random
import re
import shutil
import subprocess
import tempfile
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin
from urllib.request import Request, urlopen

from bs4 import BeautifulSoup
from build import read_readme

HERE = Path(__file__).resolve().parent
USER_AGENT = 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36'
RETRYABLE_STATUS = {408, 425, 429, 500, 502, 503, 504}
GENERIC_COVERS = {
    'https://app.notion.com/images/meta/default.png',
}


def fetch(url, attempts=4):
    last_error = None
    for attempt in range(attempts):
        time.sleep(0.25 + random.uniform(0.0, 0.25))
        try:
            with urlopen(Request(url, headers={'User-Agent': USER_AGENT}), timeout=45) as response:
                return response.read()
        except HTTPError as error:
            last_error = error
            if error.code not in RETRYABLE_STATUS or attempt == attempts - 1:
                raise
            retry_after = error.headers.get('Retry-After') if error.headers else None
            delay = float(retry_after) if retry_after and retry_after.isdigit() else (1.5 * (2 ** attempt) + random.uniform(0.0, 0.8))
            time.sleep(delay)
        except (URLError, TimeoutError, OSError, http.client.HTTPException) as error:
            last_error = error
            if attempt == attempts - 1:
                raise
            time.sleep(1.5 * (2 ** attempt) + random.uniform(0.0, 0.8))
    raise last_error


def is_paper_link(anchor):
    if anchor.get_text(strip=True) == 'Paper':
        return True
    return any((img.get('alt') or '').strip() == 'Paper' for img in anchor.select('img'))


def local_cover_path(image_path):
    base = HERE.parent if image_path.startswith('assets/') else HERE
    return base / image_path


def render_pdf_first_page(pdf_path, target_stem):
    pdftoppm = shutil.which('pdftoppm')
    if pdftoppm:
        subprocess.run(
            [pdftoppm, '-f', '1', '-singlefile', '-scale-to', '560', '-jpeg', str(pdf_path), str(target_stem)],
            check=True,
            capture_output=True,
            timeout=45,
        )
        return
    gs_bin = shutil.which('gs') or '/usr/local/bin/gs'
    sips_bin = shutil.which('sips') or '/usr/bin/sips'
    if not Path(gs_bin).exists() or not Path(sips_bin).exists():
        raise FileNotFoundError('Neither pdftoppm nor Ghostscript+sips is available')
    tmp_jpg = pdf_path.with_name('page1.jpg')
    scaled_jpg = pdf_path.with_name('page1_560.jpg')
    target_jpg = target_stem.with_suffix('.jpg')
    subprocess.run(
        [
            gs_bin, '-q', '-dSAFER', '-dBATCH', '-dNOPAUSE',
            '-sDEVICE=jpeg', '-dJPEGQ=85', '-r150',
            '-dFirstPage=1', '-dLastPage=1',
            f'-sOutputFile={tmp_jpg}', str(pdf_path),
        ],
        check=True,
        capture_output=True,
        timeout=45,
    )
    subprocess.run(
        [sips_bin, '-Z', '560', str(tmp_jpg), '--out', str(scaled_jpg)],
        check=True,
        capture_output=True,
        timeout=45,
    )
    if not scaled_jpg.exists() or scaled_jpg.stat().st_size == 0:
        raise ValueError('Rendered cover image is empty')
    shutil.move(str(scaled_jpg), str(target_jpg))


def refresh():
    soup = read_readme((HERE.parent / 'README.md').read_text())
    manifest_path = HERE / 'previews.json'
    manifest = json.loads(manifest_path.read_text()) if manifest_path.exists() else {}
    all_urls = {a['href'] for a in soup.select('a[href]')}
    stale_spar = 'https://manyuan97.github.io/spar/paper/SPAR_Technical_Report.pdf'
    if stale_spar not in all_urls:
        manifest.pop(stale_spar, None)

    jobs = {}
    for title in ('Articles & Blogs', 'Articles', 'Papers'):
        heading = next((h for h in soup.select('h2') if h.get_text() == title), None)
        if not heading:
            continue
        for node in heading.next_siblings:
            if getattr(node, 'name', None) == 'h2':
                break
            if not getattr(node, 'select', None):
                continue
            targets = node.select('tbody tr') if title == 'Papers' else node.select('li')
            for item in targets:
                links = item.select('a[href]')
                source = next((a['href'] for a in links if is_paper_link(a)), None) if title == 'Papers' else (links[0]['href'] if links else None)
                if source:
                    jobs[source] = 'Papers' if title == 'Papers' else 'Articles'
    (HERE / 'previews').mkdir(exist_ok=True)

    def cover(job):
        url, kind = job
        cached = manifest.get(url)
        if cached and (cached['image'].startswith('https://') or local_cover_path(cached['image']).exists()):
            return url, cached
        try:
            if kind == 'Articles':
                page = BeautifulSoup(fetch(url), 'html.parser')
                image = page.select_one('meta[property="og:image"], meta[name="twitter:image"]')
                if not image or not image.get('content'):
                    raise ValueError('No official social cover')
                image_url = urljoin(url, image['content'])
                if not image_url.startswith('https://'):
                    raise ValueError('Cover must use HTTPS')
                if image_url in GENERIC_COVERS:
                    raise ValueError(f'Generic platform placeholder cover: {image_url}')
                og_url = page.select_one('meta[property="og:url"]')
                if og_url and og_url.get('content', '').rstrip('/') == 'https://app.notion.com':
                    raise ValueError('Notion generic app shell metadata')
                return url, {'image': image_url, 'source': url}
            pdf = re.sub(r'arxiv.org/abs/', 'arxiv.org/pdf/', url)
            pdf = pdf.replace('github.com/', 'raw.githubusercontent.com/').replace('/blob/', '/')
            if '/pdf/' not in pdf and not pdf.lower().endswith('.pdf'):
                raise ValueError('No direct PDF source')
            data = fetch(pdf)
            if b'%PDF' not in data[:64]:
                raise ValueError('Source did not return a PDF')
            name = sha256(url.encode()).hexdigest()[:16]
            target = HERE / 'previews' / name
            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / 'paper.pdf'
                path.write_bytes(data)
                render_pdf_first_page(path, target)
            return url, {'image': f'previews/{name}.jpg', 'source': pdf}
        except Exception as error:
            print(f'Cover unavailable: {url}: {error}', flush=True)
            return url, None

    with ThreadPoolExecutor(max_workers=4) as pool:
        for url, result in pool.map(cover, jobs.items()):
            if result:
                manifest[url] = result
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + '\n')
    print(f'{sum(url in manifest for url in jobs)}/{len(jobs)} covers available', flush=True)


if __name__ == '__main__':
    refresh()
