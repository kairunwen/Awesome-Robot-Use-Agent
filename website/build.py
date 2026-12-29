"""Build the resource website from the repository README."""
from pathlib import Path
from html import escape
import re
import shutil
import json
from urllib.parse import urlsplit
from bs4 import BeautifulSoup
from markdown_it import MarkdownIt

ROOT = Path(__file__).resolve().parents[1]
HERE = Path(__file__).resolve().parent
OUT = HERE / 'dist'
REPO = 'https://github.com/kairunwen/Awesome-Robot-Use-Agent'

TAXONOMY_AXES = [
    ('execution', 'Execution', [
        ('build-time', 'Build-Time'),
        ('open-loop', 'Open-Loop'),
        ('closed-loop', 'Closed-Loop'),
        ('governed', 'Governed'),
    ]),
    ('evolution', 'Evolution', [
        ('static', 'Static'),
        ('adapted', 'Adapted'),
        ('self-evolving', 'Self-Evolving'),
    ]),
    ('interface', 'Interface', [
        ('code-apis', 'Code & APIs'),
        ('callable-policies', 'Callable Policies'),
        ('direct-commands', 'Direct Commands'),
        ('hybrid', 'Hybrid'),
    ]),
]

TOPIC_LABELS = [
    ('manipulation', 'Manipulation'),
    ('navigation', 'Navigation'),
    ('humanoid-dexterous', 'Humanoid & Dexterous'),
    ('cua-streaming', 'CUA & Streaming'),
    ('code-harness', 'Code & Harness'),
    ('self-evolution', 'Self-Evolution'),
    ('real2sim-world', 'Real2Sim & World'),
    ('safety-verification', 'Safety & Verification'),
    ('real-robot', 'Real Robot'),
    ('vla-steering', 'VLA Steering'),
]
TAXONOMY_LABEL_MAP = {
    axis: dict(values) for axis, _, values in TAXONOMY_AXES
}
TOPIC_LABEL_MAP = dict(TOPIC_LABELS)

NON_CODE_GITHUB_LABELS = {
    'paper', 'data', 'dataset', 'datasets', 'training data', 'scene assets',
    'results data', 'models', 'model', 'license', 'licensing', 'docs',
    'documentation', 'leaderboard', 'rules', 'evaluation', 'installation',
    'architecture', 'postmortem', 'hardware test log', 'protocol', 'demos',
    'results', 'backends and setup', 'report', 'benchmarks',
}


def github_repo(url):
    """Return canonical 'owner/repo' from a GitHub or Shields star URL, or None."""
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
    if not owner or not repo:
        return None
    return f'{owner}/{repo}'


def slug(text):
    return re.sub(r'[^\w\- ]', '', text.lower()).replace(' ', '-')


def load_details():
    """Load externalized per-entry details notes keyed by section namespace."""
    path = ROOT / 'docs' / 'details.json'
    if not path.is_file():
        return {'article_summaries': {}, 'papers': {}, 'paper_summaries': {}, 'benchmarks': {}, 'projects': {}, 'datasets': {}}
    data = json.loads(path.read_text(encoding='utf-8'))
    return {
        'article_summaries': data.get('article_summaries', {}),
        'papers': data.get('papers', {}),
        'paper_summaries': data.get('paper_summaries', {}),
        'benchmarks': data.get('benchmarks', {}),
        'projects': data.get('projects', {}),
        'datasets': data.get('datasets', {}),
    }


def _primary_table_url(anchors):
    for a in anchors:
        img = a.find('img')
        if (img and (img.get('alt') or '').strip() == 'Paper') or a.get_text(' ', strip=True) == 'Paper':
            return a['href']
    return anchors[0]['href'] if anchors else None


def _hydrate_details_note(soup, cell, entry_val, default_summary):
    if not entry_val or cell.find('details', recursive=False):
        return
    if isinstance(entry_val, dict):
        summary_text = entry_val.get('summary') or default_summary
        body = entry_val.get('html', '')
    else:
        summary_text = default_summary
        body = str(entry_val)
    if not body:
        return
    if not re.search(r'<[a-zA-Z][^>]*>', body):
        body = MarkdownIt('commonmark').renderInline(body)
    det = soup.new_tag('details', attrs={'class': 'entry-notes'})
    summary = soup.new_tag('summary')
    summary.string = summary_text
    det.append(summary)
    fragment = BeautifulSoup(body, 'html.parser')
    for child in list(fragment.contents):
        det.append(child.extract())
    cell.append(det)


def _is_code_link(anchor):
    href = anchor.get('href', '')
    if not href.startswith('https://github.com/') or not github_repo(href):
        return False
    label = anchor.get_text(' ', strip=True).lower()
    if not label:
        return False
    if label in NON_CODE_GITHUB_LABELS:
        return False
    if re.search(r'\b(code|sdk|repo(?:sitory)?|framework|environment|library|plugin|skills?|server|client|harness|agent|source|enpire|aspire)\b', label, re.I):
        return True
    # Standalone project rows in Open Source link directly to repos with descriptive titles
    return bool(anchor.find_parent('details', class_='project-group'))


def _is_data_link(anchor):
    href = anchor.get('href', '')
    label = anchor.get_text(' ', strip=True)
    if re.search(r'\b(data|datasets?|training data|scene assets|results data)\b', label, re.I):
        return True
    if href.startswith('https://huggingface.co/datasets/') and not re.search(r'\.pdf(?:[?#]|$)', href, re.I):
        return True
    return False


def read_readme(source, details=None):
    """Read compact README tables into the website's catalogue fields."""
    details_map = load_details() if details is None else details
    soup = BeautifulSoup(MarkdownIt('commonmark').enable('table').render(source), 'html.parser')
    # Keep published README previews available in offline website builds.
    pages_base = 'https://kairunwen.github.io/Awesome-Robot-Use-Agent/'
    for tag, attribute in (('a', 'href'), ('img', 'src')):
        for node in soup.select(f'{tag}[{attribute}^="{pages_base}assets/previews/"]'):
            node[attribute] = node[attribute].removeprefix(pages_base)
    for gallery in soup.select('table.demo-gallery'):
        table = soup.new_tag('table', attrs={'class': 'layout-benchmark layout-social'})
        table.append(soup.new_tag('thead'))
        body = soup.new_tag('tbody'); table.append(body)
        for card in gallery.select('td.demo-gallery-card'):
            row = soup.new_tag('tr')
            if card.has_attr('data-demo-pinned'):
                row['data-demo-pinned'] = card['data-demo-pinned']
            for field in ('preview', 'name', 'environment', 'description'):
                cell = card.select_one('.gallery-' + field)
                if field == 'environment':
                    tasks = cell.select_one('.layout-tasks')
                    if tasks and tasks.select('img[alt]'):
                        tasks.string = ' · '.join(badge['alt'] for badge in tasks.select('img[alt]'))
                    for badge in cell.select('img[alt]'):
                        badge.replace_with(badge['alt'])
                for detail in cell.select('details.gallery-description'):
                    detail.find('summary', recursive=False).decompose()
                    detail.unwrap()
                for note in cell.select('.demo-notes'):
                    note.name = 'details'
                    note['class'] = ['entry-notes']
                    summary = soup.new_tag('summary'); summary.string = 'Details'
                    note.insert(0, summary)
                cell.name = 'td'
                row.append(cell.extract())
            body.append(row)
        gallery.replace_with(table)
    # Normalize compact GFM tables and inline <details> inside table cells so
    # Markdown tables and legacy HTML layout-* tables produce the same DOM.
    for detail in soup.select('td details'):
        classes = detail.get('class', [])
        if 'entry-notes' not in classes:
            detail['class'] = [*classes, 'entry-notes']
    for table in soup.select('table'):
        classes = table.get('class', [])
        if 'layout-paper' in classes or 'layout-benchmark' in classes:
            continue
        headers = [th.get_text(' ', strip=True) for th in table.select('thead th')]
        if headers in (['Date', 'Paper', 'Links'], ['Work', 'Links'], ['Work', 'Links', 'Summary']):
            table['class'] = [*classes, 'layout-paper']
            is_date_paper_links = headers == ['Date', 'Paper', 'Links']
            for row in table.select('tbody tr'):
                cells = row.find_all('td', recursive=False)
                if is_date_paper_links:
                    if len(cells) != 3:
                        continue
                    dt = cells[0].get_text(' ', strip=True)
                    if re.fullmatch(r'\d{6}', dt):
                        dt = f'20{dt[:2]}-{dt[2:4]}-{dt[4:6]}'
                    elif re.fullmatch(r'\d{4}', dt) and not dt.startswith('20'):
                        dt = f'20{dt[:2]}-{dt[2:4]}'
                    strong = cells[1].find('strong')
                    is_star = '⭐' in cells[1].get_text(' ', strip=True)
                    work_td = soup.new_tag('td')
                    if strong:
                        work_td.append(strong.extract())
                    else:
                        work_td.string = cells[1].get_text(' ', strip=True)
                    sub = soup.new_tag('sub', attrs={'class': 'layout-meta'})
                    sub.string = f'{dt} · ⭐' if is_star else dt
                    work_td.append(sub)
                    links_td = cells[2].extract()
                    row.clear()
                    row.append(work_td)
                    row.append(links_td)
                    cells = [work_td, links_td]
                elif len(cells) not in (2, 3):
                    continue
                primary = _primary_table_url(cells[1].select('a[href]'))
                if len(cells) == 2:
                    summary_cell = soup.new_tag('td')
                    summary_md = details_map.get('paper_summaries', {}).get(primary, '') if primary else ''
                    if summary_md:
                        summary_html = MarkdownIt('commonmark').renderInline(summary_md)
                        for child in list(BeautifulSoup(summary_html, 'html.parser').contents):
                            summary_cell.append(child.extract())
                    row.append(summary_cell)
                    cells.append(summary_cell)
                if primary:
                    _hydrate_details_note(soup, cells[2], details_map.get('papers', {}).get(primary), 'Details & sources')
                sub = cells[0].find('sub')
                if sub and 'layout-meta' not in sub.get('class', []):
                    sub['class'] = [*sub.get('class', []), 'layout-meta']
                if not cells[1].select_one('.layout-links'):
                    linkbar = soup.new_tag('div', attrs={'class': 'layout-links'})
                    for child in list(cells[1].contents):
                        linkbar.append(child.extract())
                    cells[1].append(linkbar)
                if not cells[2].select_one('.layout-description'):
                    notes = cells[2].find('details', recursive=False)
                    desc = soup.new_tag('p', attrs={'class': 'layout-description'})
                    for child in list(cells[2].contents):
                        if child is notes:
                            break
                        desc.append(child.extract())
                    if desc.contents and isinstance(desc.contents[-1], str):
                        trimmed = desc.contents[-1].rstrip()
                        if trimmed:
                            desc.contents[-1].replace_with(trimmed)
                        else:
                            desc.contents[-1].extract()
                    cells[2].insert(0, desc)
        elif headers == ['Date', 'Article', 'Links']:
            article_map = details_map.get('article_summaries', {})
            ul = soup.new_tag('ul')
            for row in table.select('tbody tr'):
                cells = row.find_all('td', recursive=False)
                if len(cells) != 3:
                    continue
                anchors = cells[2].select('a[href]')
                if not anchors:
                    continue
                primary = anchors[0]['href']
                strong = cells[1].find('strong')
                title_text = strong.get_text(' ', strip=True) if strong else cells[1].get_text(' ', strip=True)
                rec = article_map.get(primary, {})
                meta_text = rec.get('meta', '')
                summary_md = rec.get('summary', '')
                if not meta_text:
                    em = cells[1].find('em')
                    dt = cells[0].get_text(' ', strip=True)
                    if re.fullmatch(r'\d{6}', dt):
                        dt = f'20{dt[:2]}-{dt[2:4]}-{dt[4:6]}'
                    elif re.fullmatch(r'\d{4}', dt) and not dt.startswith('20'):
                        dt = f'20{dt[:2]}-{dt[2:4]}'
                    meta_text = em.get_text(' ', strip=True).strip('()') if em else ''
                    if dt and dt != '—':
                        meta_text = f'{meta_text} · {dt}' if meta_text else dt
                li = soup.new_tag('li')
                strong_out = soup.new_tag('strong')
                a_out = soup.new_tag('a', href=primary)
                a_out.string = title_text
                strong_out.append(a_out)
                li.append(strong_out)
                li.append(f' — {meta_text}. ' if meta_text else '. ')
                if summary_md:
                    summary_html = MarkdownIt('commonmark').renderInline(summary_md)
                    for child in list(BeautifulSoup(summary_html, 'html.parser').contents):
                        li.append(child.extract())
                existing_hrefs = {a['href'] for a in li.select('a[href]')}
                for extra_a in anchors[1:]:
                    href = extra_a['href']
                    if href in existing_hrefs:
                        continue
                    img = extra_a.find('img')
                    lbl = (img.get('alt', '').split(' · GitHub stars')[0] if img else extra_a.get_text(' ', strip=True)) or 'Link'
                    li.append(' ')
                    na = soup.new_tag('a', href=href)
                    na.string = lbl
                    li.append(na)
                ul.append(li)
            table.replace_with(ul)
        elif headers == ['Preview', 'Benchmark', 'Environment', 'Evaluation']:
            table['class'] = [*classes, 'layout-benchmark']
            for row in table.select('tbody tr'):
                cells = row.find_all('td', recursive=False)
                if len(cells) != 4:
                    continue
                primary = _primary_table_url(row.select('a[href]'))
                if primary:
                    _hydrate_details_note(soup, cells[3], details_map.get('benchmarks', {}).get(primary), 'Evaluation notes')
                sub = cells[1].find('sub')
                if sub and 'layout-meta' not in sub.get('class', []):
                    sub['class'] = [*sub.get('class', []), 'layout-meta']
                if not cells[3].select_one('.layout-links'):
                    notes = cells[3].find('details', recursive=False)
                    br = cells[3].find('br', recursive=False)
                    desc = soup.new_tag('p', attrs={'class': 'layout-description'})
                    linkbar = soup.new_tag('div', attrs={'class': 'layout-links'})
                    seen_br = False
                    for child in list(cells[3].contents):
                        if child is notes:
                            break
                        if child is br and not seen_br:
                            seen_br = True
                            child.decompose()
                            continue
                        (linkbar if seen_br else desc).append(child.extract())
                    for box in (desc, linkbar):
                        if box.contents and isinstance(box.contents[-1], str):
                            trimmed = box.contents[-1].rstrip()
                            if trimmed:
                                box.contents[-1].replace_with(trimmed)
                            else:
                                box.contents[-1].extract()
                    cells[3].insert(0, linkbar)
                    cells[3].insert(0, desc)
        elif headers == ['Date', 'Resource', 'Description', 'Links']:
            for row in table.select('tbody tr'):
                cells = row.find_all('td', recursive=False)
                if len(cells) != 4:
                    continue
                strong = cells[1].find('strong')
                name = strong.get_text(' ', strip=True) if strong else cells[1].get_text(' ', strip=True)
                _hydrate_details_note(soup, cells[2], details_map.get('datasets', {}).get(name), 'Dataset details')
        elif table.find_parent('details', class_='project-group') and headers and headers[0] == 'Resource':
            project_notes = details_map.get('projects', {})
            target_col = 2 if len(headers) >= 4 else 1
            for row in table.select('tbody tr'):
                cells = row.find_all('td', recursive=False)
                if len(cells) <= target_col:
                    continue
                strong = cells[0].find('strong')
                name = strong.get_text(' ', strip=True) if strong else cells[0].get_text(' ', strip=True)
                if name in project_notes:
                    _hydrate_details_note(soup, cells[target_col], project_notes[name], 'Feedback, setup & limits')
    for table in soup.select('table.layout-paper, table.layout-benchmark'):
        paper = 'layout-paper' in table.get('class', [])
        social = 'layout-social' in table.get('class', [])
        for img in table.select('.layout-links img'):
            label = img.get('alt', '').split(' · GitHub stars')[0]
            if 'github/stars/' in img['src'] and not re.search(r'\bcode\b', label, re.I):
                label = 'Code'
            img.replace_with(label)
        for row in table.select('tbody tr'):
            cells = row.find_all('td', recursive=False)
            name = cells[0] if paper else cells[1]
            metadata = name.select_one('.layout-meta')
            assert metadata is not None, name.get_text()
            date = metadata.get_text(' ', strip=True)
            metadata.extract()
            for br in name.select('br'):
                br.decompose()
            date_cell = soup.new_tag('td')
            date_cell.string = date.split(' · ')[0] if paper or social else date
            if paper and date.endswith('⭐'):
                date_cell.string += ' ⭐'
            if paper:
                # Keep link and description fields separate for the reading-list renderer.
                ordered = [date_cell, name, cells[2], cells[1]]
            else:
                ordered = [cells[0], name, date_cell, cells[2], cells[3]]
                linkbar = cells[3].select_one('.layout-links')
                if social and linkbar:
                    # Video links moved out of the thumbnail in the README.
                    video = next((a for a in linkbar.select('a[href]') if a.get_text(strip=True) in ('Video', '▶ Video')), None)
                    if video:
                        cells[0].append(BeautifulSoup(str(video), 'html.parser'))
                if linkbar:
                    notes = cells[3].find('details')
                    if notes:
                        notes.append(linkbar.extract())
            row.clear()
            for cell in ordered:
                row.append(cell)
        labels = ['Date', 'Name', 'Mechanism / release notes', 'Paper'] if paper else ['Preview', 'Name', 'Date', 'Environment', 'Description']
        table.thead.clear()
        head = soup.new_tag('tr')
        for label in labels:
            th = soup.new_tag('th'); th.string = label; head.append(th)
        table.thead.append(head)
    return soup


def load_source():
    """Load root README.md with split sections (Social Demos) re-inlined for the website."""
    readme = (ROOT / 'README.md').read_text(encoding='utf-8')
    demos_doc = (ROOT / 'docs' / 'social-demos.md').read_text(encoding='utf-8')
    _, sep, body = demos_doc.partition('<!-- social-demos:body -->\n')
    assert sep, 'Missing <!-- social-demos:body --> marker in docs/social-demos.md'
    body = body.rstrip('\n')
    body = body.replace('src="../assets/', 'src="assets/')
    body = body.replace('href="../README.md#', 'href="#')
    body = body.replace('](../README.md#', '](#')
    body = body.replace('[Back to top](#social-demos)', '[Back to top](#awesome-robot-use-agent-rua)')
    combined, replacements = re.subn(
        r'<!-- social-demos:placeholder:start -->.*?<!-- social-demos:placeholder:end -->',
        lambda _: body,
        readme,
        flags=re.S,
    )
    assert replacements == 1, f'Expected 1 social-demos placeholder, found {replacements}'
    return combined.replace('docs/social-demos.md#', '#')


TAXONOMY_CARD_DATA = [
    (
        '1', 'execution', 'Execution', 'How does the agent act?', '+ Proactive · always-on stream',
        [
            ('build-time', 'Build-Time', 'Offline synthesis; agent exits at deploy', 'Eureka, DrEureka, Text2Reward, RoboCat, RESET, COAP, BennuFork'),
            ('open-loop', 'Open-Loop', 'One-shot online plan; no outcome loop', 'VoxPoser, LLM+P, SayPlan, LM-Nav, OK-Robot, Instruct2Act'),
            ('closed-loop', 'Closed-Loop', 'Obs & receipts redirect next call', 'SayCan, Inner Monologue, PaLM-E, NavGPT, Hi Robot, TidyBot, PEAR'),
            ('governed', 'Governed', 'Explicit gate blocks, halts, or recovers', 'ReKep, AutoRT, REFLECT, KnowNo, LEASH, SpecMotion, Robo-COP'),
        ],
    ),
    (
        '2', 'evolution', 'Evolution', 'How does it improve across trials?', 'Update loop · Sim/Twin vs. Real',
        [
            ('static', 'Static', 'Frozen across trials; state resets clean', 'SayCan, CaP, VoxPoser, LM-Nav, Auriga, OpenRUA'),
            ('adapted', 'Adapted', 'Fixed SFT/RL, memory, or human edits', 'PaLM-E, Hi Robot, PEAR, Gemini Robotics 1.5, EvoLife'),
            ('self-evolving', 'Self-Evolving', 'Autonomous edits + regression gate', 'Eureka, DrEureka, GenSim, RESET, SHAPER, Robo-COP'),
        ],
    ),
    (
        '3', 'interface', 'Interface', 'How does it drive the robot?', 'Action boundary · APIs, skills & poses',
        [
            ('code-apis', 'Code & APIs', 'Tool calls, TAMP APIs, Python scripts', 'Code as Policies, ProgPrompt, VoxPoser, RESET, CaPtain, Auriga'),
            ('callable-policies', 'Callable Policies', 'Routes, conditions, or trains VLA skills', 'SayCan, Hi Robot, PaLM-E, LM-Nav, RoboHarness, RoboClaw'),
            ('direct-commands', 'Direct Commands', 'Inspectable poses, waypoints, force', 'PEAR, MOKA, PIVOT, RoboPoint, SPAR, SpecMotion, ForceHarness'),
            ('hybrid', 'Hybrid', 'First-class fusion of code/ctrl + VLAs', 'Gemini Robotics 1.5, RoboOS, Physical Agency, RoboEvo², Zetta'),
        ],
    ),
]


def _build_taxonomy_matrix(counts):
    cards = []
    for num, axis, title, question, note, items in TAXONOMY_CARD_DATA:
        note_html = f'<span class="tax-axis-note">{escape(note)}</span>' if note else ''
        rows = []
        for val, label, desc, examples in items:
            n = counts.get((axis, val), 0)
            rows.append(
                f'<button type="button" class="tax-row" data-tax-axis="{axis}" data-tax-value="{val}" '
                f'title="Filter Papers by {escape(title)}: {escape(label)}">'
                f'<span class="tax-row-head"><strong>{escape(label)}</strong><span class="tax-row-count">{n}</span></span>'
                f'<span class="tax-row-desc">{escape(desc)}</span>'
                f'<span class="tax-row-ex">{escape(examples)}</span>'
                f'</button>'
            )
        cards.append(
            f'<div class="tax-card">'
            f'<header class="tax-card-head"><span class="tax-axis-num">{num}</span><div><h3>{escape(title)}</h3><p>{escape(question)}</p>{note_html}</div></header>'
            f'<div class="tax-rows">{"".join(rows)}</div>'
            f'</div>'
        )
    return (
        f'<div class="tax-grid">{"".join(cards)}</div>'
        '<div class="tax-footer">'
        '<p><strong>Scope boundary — Standalone policies:</strong> RT-2, ACT, OpenVLA, π<sub>0.5</sub>, and RoboTTT fall outside RUA scope without an inspectable task-level invocation boundary.</p>'
        '<a href="assets/previews/rua-taxonomy.png">Open figure PNG ↗</a>'
        '</div>'
    )


def _build_facet_drawer(scope, include_taxonomy=False):
    rows = []
    if include_taxonomy:
        for axis, axis_label, values in TAXONOMY_AXES:
            chips = ''.join(
                f'<button type="button" class="facet-chip" data-facet-scope="{scope}" data-facet-axis="{axis}" data-facet-value="{val}" aria-pressed="false">'
                f'{escape(label)} <span class="facet-chip-count">0</span></button>'
                for val, label in values
            )
            rows.append(f'<div class="facet-row"><span class="facet-label">{escape(axis_label)}</span><div class="facet-chips" role="group" aria-label="{escape(axis_label)}">{chips}</div></div>')
    topic_chips = ''.join(
        f'<button type="button" class="facet-chip" data-facet-scope="{scope}" data-facet-axis="topics" data-facet-value="{val}" aria-pressed="false">'
        f'{escape(label)} <span class="facet-chip-count">0</span></button>'
        for val, label in TOPIC_LABELS
    )
    rows.append(f'<div class="facet-row"><span class="facet-label">Topics</span><div class="facet-chips" role="group" aria-label="Topics">{topic_chips}</div></div>')
    return f'<div class="facet-drawer" id="{scope}-facets" hidden>{"".join(rows)}</div>'


def build():
    previews_path = HERE / 'previews.json'
    previews = json.loads(previews_path.read_text(encoding='utf-8')) if previews_path.exists() else {}
    metadata_path = HERE / 'metadata.json'
    reading_metadata = json.loads(metadata_path.read_text(encoding='utf-8')) if metadata_path.exists() else {}
    source = load_source()
    # These invitations belong in the README; visitors are already on the website.
    source = re.sub(r'(, better| Better) viewed on the \[website\]\(https://kairunwen.github.io/Awesome-Robot-Use-Agent/#social-demos\)\.', lambda match: '.' if match[1].startswith(',') else '', source)
    source = re.sub(r'^> Extended [^\n]+`docs/details\.json`[^\n]+\n\n', '', source, flags=re.M)
    soup = read_readme(source)
    star_callout = soup.find(id="star-callout").extract()
    # Section borders are styled outside collapsible content on the website.
    for divider in soup.find_all("hr", recursive=False):
        divider.decompose()
    for summary in soup.select('summary'):
        if not set(summary.parent.get('class', [])) & {'project-group', 'entry-notes'}:
            summary.decompose()
    for details in soup.select('details'):
        if not set(details.get('class', [])) & {'project-group', 'entry-notes'}:
            details.unwrap()
    for img in list(soup.select('img[src*="img.shields.io/github/stars/"]')):
        if img.find_parent('table', class_=['layout-paper', 'layout-benchmark']):
            continue
        badge_link = img.find_parent('a', href=True)
        if not badge_link or not badge_link['href'].startswith('https://github.com/'):
            continue
        table = img.find_parent('table')
        cell = img.find_parent('td')
        if not table or not cell:
            continue
        repo = github_repo(badge_link['href']) or github_repo(img.get('src', ''))
        if not repo:
            continue
        badge = soup.new_tag(
            'span',
            attrs={
                'class': 'project-stars',
                'data-stars-url': f'https://img.shields.io/github/stars/{repo}.json',
                'title': 'GitHub stars',
            },
        )
        badge.string = '☆ —'
        alt = img.get('alt', '').strip()
        prefix = alt[:-len(' stars')].strip() if alt.lower().endswith(' stars') and alt.lower() != 'github stars' else ''
        only_star_img = not badge_link.get_text(strip=True) and len(badge_link.find_all(recursive=False)) == 1
        has_sibling_repo_link = any(
            a is not badge_link and (github_repo(a['href']) or '').lower() == repo.lower()
            for a in cell.select('a[href]')
        )
        if only_star_img and has_sibling_repo_link:
            if prefix:
                label_tag = soup.new_tag('span', attrs={'class': 'project-stars-label'})
                label_tag.string = prefix
                badge_link.insert_before(label_tag)
                badge_link.insert_before(' ')
            badge_link.replace_with(badge)
        elif only_star_img:
            img.replace_with(alt or 'GitHub stars')
            badge_link.insert_after(badge)
            badge_link.insert_after(' ')
        else:
            img.decompose()
            badge_link.insert_after(badge)
            badge_link.insert_after(' ')
    # Synthesize live GitHub star pills for Open-Source project rows whose README links omit inline Shields badges.
    for group in soup.select('details.project-group'):
        for table in group.select('table'):
            if set(table.get('class', [])) & {'layout-paper', 'layout-benchmark'}:
                continue
            for row in table.select('tbody tr'):
                cells = row.find_all('td', recursive=False)
                if not cells:
                    continue
                cell = cells[-1]
                if cell.select_one('.project-stars'):
                    continue
                matched, seen_repos = [], set()
                for link in cell.select('a[href]'):
                    repo = github_repo(link['href'])
                    if not repo or repo.lower() in seen_repos:
                        continue
                    if re.search(r'\b(code|sdk|repo(?:sitory)?|github)\b', link.get_text(' ', strip=True), re.I):
                        seen_repos.add(repo.lower())
                        matched.append((link, repo))
                if not matched:
                    for link in cell.select('a[href]'):
                        repo = github_repo(link['href'])
                        if repo and repo.lower() not in seen_repos:
                            seen_repos.add(repo.lower())
                            matched.append((link, repo))
                            break
                for link, repo in matched:
                    badge = soup.new_tag(
                        'span',
                        attrs={
                            'class': 'project-stars',
                            'data-stars-url': f'https://img.shields.io/github/stars/{repo}.json',
                            'title': 'GitHub stars',
                        },
                    )
                    badge.string = '☆ —'
                    link.insert_after(badge)
                    link.insert_after(' ')
    for img in soup.select('img'):
        cell = img.find_parent('td')
        table = img.find_parent('table')
        is_preview = cell and not cell.find_previous_sibling('td') and table.find('th').get_text(strip=True) == 'Preview'
        badge_link = img.find_parent('a', href=True)
        is_youtube_badge = img.get('alt') == 'YouTube' and badge_link and badge_link['href'].startswith((
            'https://www.youtube.com/watch?v=',
            'https://www.youtube.com/playlist?list=',
            'https://www.youtube.com/@',
        ))
        if not is_preview and not img.find_parent(class_="guide-visual") and not is_youtube_badge:
            img.decompose()  # Keep resource previews, the guide illustration, and YouTube badges.
    for link in list(soup.select('a[href]')):
        if not link.get_text(strip=True) and not link.find(['picture', 'img']):
            link.decompose()
    for link in soup.select('a[href]'):
        href = link['href']
        if href == 'CONTRIBUTING.md':
            link['href'] = REPO + '/blob/main/CONTRIBUTING.md'
    # The template provides the citation anchor.
    for anchor in soup.select('a#citation'):
        anchor.decompose()
    # Reserve explicit <a id="..."> legacy anchors so headings never collide with them.
    reserved_ids = {
        tag['id'] for tag in soup.select('[id]')
        if tag.name not in ('h1', 'h2', 'h3', 'h4', 'h5', 'h6')
    }
    heading_ids = set(reserved_ids)
    for heading in soup.select('h1,h2,h3,h4,h5,h6'):
        base = slug(heading.get_text())
        ident = base
        suffix = 0
        while ident in heading_ids:
            suffix += 1
            ident = f'{base}-{suffix}'
        heading['id'] = ident
        heading_ids.add(ident)
    for paragraph in soup.select('p'):
        if paragraph.get_text(strip=True) == 'Back to top':
            paragraph.decompose()

    groups = []
    for heading in soup.find_all('h2'):
        nodes = []
        for node in heading.next_siblings:
            if getattr(node, 'name', None) == 'h2':
                break
            nodes.append(str(node))
        groups.append((heading.get_text(), heading['id'], BeautifulSoup(''.join(nodes), 'html.parser')))

    sections, nav, total = [], [], 0
    guide = ''
    figures = []
    citation = ''
    acknowledgements = ''
    for title, ident, content in groups:
        if title in ('Contents', 'Contributing', '🤝 Contributing', 'Star History'):
            continue
        if title in ('Citation', '📖 Citation'):
            citation = str(content)
            continue
        if title == '🙏 Acknowledgements':
            acknowledgements = str(content)
            continue
        if title == 'Getting started':
            glance = content.find(id='at-a-glance')
            if glance:
                for node in list(glance.next_siblings):
                    node.extract()
                glance.extract()
            guide = str(content)
            continue
        if title == 'Taxonomy':
            tax_counts = {}
            for rec in reading_metadata.values():
                tax = rec.get('taxonomy')
                if not tax:
                    continue
                for axis in ('execution', 'evolution', 'interface'):
                    val = tax.get(axis)
                    if val:
                        tax_counts[(axis, val)] = tax_counts.get((axis, val), 0) + 1
            figures.append(
                f'<section class="guide guide-figure" id="{ident}"><details open>'
                f'<summary>Taxonomy <span>3-axis framework · click any category to filter papers</span></summary>'
                f'<div class="guide-content">{_build_taxonomy_matrix(tax_counts)}</div>'
                '</details></section>'
            )
            continue
        if title == 'Landscape':
            figures.append(
                f'<section class="guide guide-figure" id="{ident}"><details>'
                f'<summary>Landscape <span>2022–2026 systems map · click to expand</span></summary>'
                f'<div class="guide-content">{content}</div>'
                '</details></section>'
            )
            continue
        count = 0
        for anchor, kind in [('real-robot-demonstrations', 'real'), ('simulation-demonstrations', 'simulation'), ('perception-and-reconstruction', 'perception')]:
            marker = content.find(id=anchor)
            if marker:
                demo_table = marker.find_next('table')
                demo_table['data-demo'] = kind
                marker_block = marker.parent if marker.parent.name == 'p' else marker
                for node in marker_block.next_siblings:
                    if node is demo_table:
                        break
                    if getattr(node, 'name', None) == 'p':
                        node['data-demo-intro'] = kind
        for table in list(content.select('table')):
            labels = [c.get_text(' ', strip=True) for c in table.select('thead th')]
            if labels[0] == 'Preview' and table.has_attr('data-demo'):
                kind = table['data-demo']
                cards = []
                for row in table.select('tbody tr'):
                    cells = row.find_all('td', recursive=False)
                    assert len(cells) == 5, (title, labels)
                    cards.append(demo_card(cells, kind, ident, count, row.get('data-demo-pinned') == 'true'))
                    count += 1
                table.replace_with(BeautifulSoup(f'<div class="demo-grid" data-demo="{kind}">{"".join(cards)}</div>', 'html.parser'))
                continue
            if labels[0] == 'Preview':
                if title == 'Benchmarks':
                    cards = []
                    for row in table.select('tbody tr'):
                        preview, name_cell, year, environment, description_cell = row.find_all('td', recursive=False)
                        name = name_cell.get_text(' ', strip=True)
                        abstract = BeautifulSoup(description_cell.decode_contents(), 'html.parser')
                        for note in abstract.select('details.entry-notes'):
                            note.decompose()
                        links = row.select('a[href]')
                        primary = next((a['href'] for a in links if a.get_text(strip=True) == 'Paper'), links[0]['href'])
                        image = preview.find('img')
                        covers = {**previews, primary: {'image': image['src']}} if image else previews
                        fields = f'<div><dt>Environment</dt><dd>{environment.decode_contents()}</dd></div><div><dt>Description &amp; evidence</dt><dd>{description_cell.decode_contents()}</dd></div>'
                        card = reading_entry(name, abstract.get_text(' ', strip=True), year.get_text(' ', strip=True), fields, ident, count, links, covers, reading_metadata)
                        card = BeautifulSoup(card, 'html.parser')
                        preview_anchor = preview.find('a', href=True)
                        card.select_one('.reading-cover')['href'] = preview_anchor['href'] if preview_anchor else primary
                        cards.append(str(card))
                        count += 1
                    table.replace_with(BeautifulSoup(''.join(cards), 'html.parser'))
                    continue
                table['class'] = 'preview-table'
                for row in table.select('tbody tr'):
                    cells = row.find_all('td', recursive=False)
                    assert len(cells) == len(labels), (title, labels)
                    row['class'] = ['entry', 'preview-entry']
                    row['id'] = f'{ident}-entry-{count}'
                    row['data-date'] = cells[2].get_text(strip=True)
                    if table.has_attr('data-demo'):
                        row['data-demo'] = table['data-demo']
                    count += 1
                table.wrap(content.new_tag('div', attrs={'class': 'preview-scroll', 'tabindex': '0', 'role': 'region', 'aria-label': f'{title} previews'}))
                continue
            # Determine paper subsection from nearest preceding H3
            paper_sub = ''
            if title == 'Papers':
                prev_h3 = table.find_previous('h3')
                if prev_h3:
                    h3_txt = prev_h3.get_text(' ', strip=True).lower()
                    paper_sub = 'surveys' if 'survey' in h3_txt else 'methods'
            rows = []
            for row in table.select('tbody tr'):
                cells = row.find_all('td', recursive=False)
                assert len(cells) == len(labels), (title, labels)
                has_date = labels[0] == 'Date'
                name_index = 1 if has_date else 0
                primary = cells[name_index]
                strong = primary.find('strong')
                name = strong.get_text(' ', strip=True) if strong else primary.get_text(' ', strip=True)
                if 'Mechanism / release notes' in labels:
                    description_index = labels.index('Mechanism / release notes')
                elif 'Capability & integration boundary' in labels:
                    description_index = labels.index('Capability & integration boundary')
                else:
                    description_index = name_index + 1
                abstract = BeautifulSoup(cells[description_index].decode_contents(), 'html.parser')
                for note in abstract.select('details.entry-notes'):
                    note.decompose()
                description = abstract.get_text(' ', strip=True)
                date = cells[0].get_text(strip=True) if has_date else (
                    cells[labels.index('Layer')].get_text(strip=True) if 'Layer' in labels else ''
                )
                fields = ''.join(
                    f'<div><dt>{escape(label)}</dt><dd>{cell.decode_contents()}</dd></div>'
                    for label, cell in zip(labels, cells)
                    if cell is not primary and label != 'Date'
                )
                project = ''.join(str(a) for a in primary.find_all('a'))
                if project:
                    fields = f'<div><dt>Related links</dt><dd>{project}</dd></div>' + fields
                if title == 'Papers':
                    rows.append(reading_entry(name, description, date, fields, ident, count, row.select('a[href]'), previews, reading_metadata, subsection=paper_sub))
                else:
                    rows.append(entry(name, description, date, fields, ident, count))
                count += 1
            listing = ''.join(rows)
            if title == 'Papers':
                listing = f'<div class="paper-list">{listing}</div>'
            table.replace_with(BeautifulSoup(listing, 'html.parser'))
        if title in ('Learning Resources', 'Blogs', 'Related Links'):
            for listing in content.find_all('ul'):
                listing['class'] = ['learning-list']
                for item in listing.find_all('li', recursive=False):
                    link = item.find('a', href=True)
                    if not link:
                        continue
                    item['class'] = ['entry', 'learning-entry']
                    item['id'] = f'{ident}-entry-{count}'
                    item['data-date'] = reading_metadata.get(link['href'], {}).get('date', '')
                    count += 1
        if title in ('Articles', 'Articles & Blogs'):
            for listing in list(content.find_all('ul')):
                rows = []
                for item in listing.find_all('li', recursive=False):
                    first = item.find('a')
                    if not first:
                        continue
                    name = first.get_text(' ', strip=True)
                    description = item.get_text(' ', strip=True).removeprefix(name).strip(' —')
                    metadata, separator, description = description.partition('. ')
                    if not separator:
                        description, metadata = metadata, ''
                    rows.append(reading_entry(name, description, metadata, '<div><dt>Source and context</dt><dd>'+item.decode_contents()+'</dd></div>', ident, count, item.select('a[href]'), previews, reading_metadata))
                    count += 1
                listing.replace_with(BeautifulSoup(''.join(rows), 'html.parser'))
        demo_heading = content.find(id='social-demos')
        if ident == 'social-demos' or demo_heading:
            tasks = sorted({task for card in content.select('.demo-card') for task in json.loads(card['data-tasks'])})
            task_options = ''.join(f'<option value="{escape(task, quote=True)}">{escape(task)}</option>' for task in tasks)
            for navigation in content.select('p:has(> a[href="#real-robot-demonstrations"]):has(> a[href="#simulation-demonstrations"])'):
                navigation.decompose()  # The website provides demo filter buttons above.
            toolbar_html = '''<div class="demo-toolbar" hidden>
<div class="demo-tabs" role="group" aria-label="Demo scenes">
<button type="button" data-demo-kind="demos" aria-pressed="true">All demos <span class="demo-tab-count">0</span></button>
<button type="button" data-demo-kind="real" aria-pressed="false">Real robots <span class="demo-tab-count">0</span></button>
<button type="button" data-demo-kind="simulation" aria-pressed="false">Simulation <span class="demo-tab-count">0</span></button>
<button type="button" data-demo-kind="perception" aria-pressed="false">Perception &amp; reconstruction <span class="demo-tab-count">0</span></button>
</div><div class="demo-controls-right"><label class="demo-task-filter">Task <select id="demo-task"><option value="all">All tasks</option>TASK_OPTIONS</select></label><label class="demo-order-filter" title="Sort dates within each demo group">Order <select id="demo-order"><option value="curated">Curated</option><option value="newest">Newest first</option><option value="oldest">Oldest first</option></select></label><span id="demo-count" role="status" aria-live="polite"></span></div></div>'''.replace('TASK_OPTIONS', task_options)
            toolbar_soup = BeautifulSoup(toolbar_html, 'html.parser')
            if demo_heading:
                demo_heading.insert_after(toolbar_soup)
            else:
                content.insert(0, toolbar_soup)
        if ident == 'open-source':
            oss_toolbar = BeautifulSoup('''<div class="oss-toolbar" hidden>
<div class="paper-sort" role="group" aria-label="Sort open source">
<button type="button" data-oss-sort="curated" aria-pressed="true">Curated</button>
<button type="button" data-oss-sort="stars" aria-pressed="false">Most stars</button>
</div><span class="reading-sort-status" id="oss-sort-status" role="status" aria-live="polite"></span></div>''', 'html.parser')
            first_group = content.select_one('details.project-group')
            if first_group:
                first_group.insert_before(oss_toolbar)
            else:
                content.insert(0, oss_toolbar)
        for item in content.select('.entry'):
            anchors = item.select('a[href]')
            item['data-code'] = str(any(_is_code_link(a) for a in anchors)).lower()
            item['data-has-data'] = str(any(_is_data_link(a) for a in anchors)).lower()
        # Comparison guidance remains available without competing with resources.
        comparison = content.find(id='how-to-compare-systems')
        if comparison:
            wrapper = content.new_tag('details', attrs={'class':'reading-notes'})
            summary = content.new_tag('summary'); summary.string = 'How to compare systems'
            wrapper.append(summary)
            for node in list(comparison.next_siblings):
                wrapper.append(node.extract())
            comparison.replace_with(wrapper)
        if title in ('Papers', 'Benchmarks'):
            prefix = 'paper' if title == 'Papers' else 'benchmark'
            cards = content.select('.reading-entry')
            for card in cards:
                card.extract()
            cards.sort(key=lambda card: (card['data-date'] + '-01-01')[:10] if card['data-date'] else '', reverse=True)
            if title == 'Papers':
                n_surveys = sum(1 for c in cards if c.get('data-subsection') == 'surveys')
                n_methods = sum(1 for c in cards if c.get('data-subsection') == 'methods')
                sub_controls = (
                    f'<div class="paper-subtabs" role="group" aria-label="Paper subsections">'
                    f'<button type="button" data-paper-sub="all" aria-pressed="true">All <span class="subtab-count">{len(cards)}</span></button>'
                    f'<button type="button" data-paper-sub="surveys" aria-pressed="false">Surveys <span class="subtab-count">{n_surveys}</span></button>'
                    f'<button type="button" data-paper-sub="methods" aria-pressed="false">Methods <span class="subtab-count">{n_methods}</span></button>'
                    f'</div>'
                )
                facet_btn = '<button type="button" class="facet-toggle" data-facet-toggle="paper" aria-expanded="false" aria-controls="paper-facets">Taxonomy &amp; Topics <span class="facet-active-badge" hidden>0</span></button>'
                facet_drawer = _build_facet_drawer('paper', include_taxonomy=True)
            else:
                sub_controls = ''
                facet_btn = '<button type="button" class="facet-toggle" data-facet-toggle="benchmark" aria-expanded="false" aria-controls="benchmark-facets">Topics <span class="facet-active-badge" hidden>0</span></button>'
                facet_drawer = _build_facet_drawer('benchmark', include_taxonomy=False)
            content = f'''<div class="paper-toolbar" hidden>
<div class="paper-toolbar-row">{sub_controls}<div class="paper-sort" role="group" aria-label="Sort {title.lower()}">
<button type="button" data-reading-sort="newest" aria-pressed="true">Newest</button>
<button type="button" data-reading-sort="stars" aria-pressed="false">Most stars</button>
<button type="button" data-reading-sort="citations" aria-pressed="false">Most cited</button>
</div>{facet_btn}<span class="reading-sort-status" id="{prefix}-sort-status" role="status" aria-live="polite"></span></div>
{facet_drawer}</div>
<div class="reading-outline" hidden>{content}</div><div class="reading-sorted" id="{prefix}-sorted">{''.join(map(str, cards))}</div>'''
        sections.append(f'<section class="resource-group" id="{ident}" data-category="{ident}"><header class="group-heading"><h2>{escape(title)}</h2><span>{count:02d}</span></header>{content}</section>')
        nav.append(f'<button type="button" data-filter="{ident}" aria-pressed="false"><span>{escape(title)}</span><span>{count}</span></button>')
        total += count

    template = (HERE / 'template.html').read_text(encoding='utf-8')
    for key, value in {'GUIDE':guide, 'FIGURES':''.join(figures), 'CITATION':citation, 'STAR':str(star_callout), 'ACKNOWLEDGEMENTS':acknowledgements, 'SECTIONS':''.join(sections), 'NAV':''.join(nav), 'TOTAL':str(total), 'REPO':REPO}.items():
        template = template.replace('{{'+key+'}}', value)
    assert not re.search(r'\{\{[A-Z]+\}\}', template)
    OUT.mkdir(exist_ok=True)
    (OUT / 'index.html').write_text(template, encoding='utf-8')
    for asset in ('style.css', 'app.js'):
        shutil.copyfile(HERE / asset, OUT / asset)
    for snapshot in ('citations.json', 'stars.json'):
        if (HERE / snapshot).exists():
            shutil.copyfile(HERE / snapshot, OUT / snapshot)
    shutil.copytree(ROOT / 'assets' / 'demos', OUT / 'assets' / 'demos', dirs_exist_ok=True)
    shutil.copytree(ROOT / 'assets' / 'previews', OUT / 'assets' / 'previews', dirs_exist_ok=True)
    shutil.copyfile(HERE / 'logo-warm.png', OUT / 'logo.png')
    for asset in ('logo.png', 'contributors.svg'):
        shutil.copyfile(ROOT / 'assets' / asset, OUT / 'assets' / asset)
    if (HERE / 'previews').exists():
        shutil.copytree(HERE / 'previews', OUT / 'previews', dirs_exist_ok=True)
    if (HERE / 'institutions').exists():
        shutil.copytree(HERE / 'institutions', OUT / 'institutions', dirs_exist_ok=True)
    return total


def reading_entry(name, description, metadata, fields, category, index, links, previews, reading_metadata, subsection=''):
    primary = next((a['href'] for a in links if a.get_text(strip=True) == 'Paper'), links[0]['href'] if links else '#papers')
    cover = previews.get(primary)
    record = reading_metadata.get(primary, {})
    is_article = category in ('articles', 'articles--blogs')
    is_benchmark = category in ('benchmarks', 'benchmarks-1')
    kind = 'Article' if is_article else 'Benchmark' if is_benchmark else 'Paper'
    media = f'<span class="reading-cover-text"><span>{kind}</span><strong>{escape(name)}</strong><span>Robot Use Agent collection</span></span>'
    if cover:
        media += f'<img src="{escape(cover["image"], quote=True)}" alt="{escape(name, quote=True)} — {"first page" if kind == "Paper" else "official preview" if kind == "Benchmark" else "official cover"}" loading="lazy" decoding="async">'
    sources, seen = [], set()
    resources = {'Data': [], 'Models': [], 'Code': [], 'Citation': []}
    for link in links:
        if link.find_parent('details', class_='entry-notes') and not link.find_parent(class_='layout-links'):
            continue  # Contextual references remain beside the notes they support.
        url = link['href']
        label = link.get_text(' ', strip=True)
        if not label or url in seen:
            continue
        seen.add(url)
        if label == name:
            label = 'Read article' if kind == 'Article' else 'Paper'
        types = []
        if re.search(r'\b(data|datasets?)\b', label, re.I) or (url.startswith('https://huggingface.co/datasets/') and label != 'Paper' and not re.search(r'\.pdf(?:[?#]|$)', url, re.I)):
            types.append('Data')
        if re.search(r'\bcode\b', label, re.I) and url.startswith('https://github.com/'):
            types.append('Code')
        if re.search(r'\b(models?|weights|checkpoints?)\b', label, re.I):
            types.append('Models')
        for resource in types:
            resources[resource].append((url, label))
        if types:
            continue
        tone = 'code' if 'code' in label.lower() else 'paper' if label == 'Paper' else 'source'
        sources.append((label, f'<a class="reading-link reading-link-{tone}" href="{escape(url, quote=True)}">{escape(label)}</a>'))
    citation = next((a['href'] for a in links if a.get_text(strip=True) == 'Paper'), record.get('date_source') or (primary if kind in ('Article', 'Benchmark') else None))
    if citation:
        resources['Citation'].append((citation, 'Citation source'))
    icons = {
        'Data': '<ellipse cx="12" cy="5" rx="8" ry="3"/><path d="M4 5v14c0 4 16 4 16 0V5M4 12c0 4 16 4 16 0"/>',
        'Code': '<path d="m8 6-6 6 6 6m8-12 6 6-6 6m-3-15-2 18"/>',
        'Models': '<path d="m12 2 9 5v10l-9 5-9-5V7Zm0 10 9-5M12 12 3 7m9 5v10"/>',
        'Citation': '<path d="M12 5c-3-2-6-2-10-1v15c4-1 7-1 10 1 3-2 6-2 10-1V4c-4-1-7-1-10 1Zm0 0v15"/>',
    }
    actions = []
    for resource, targets in resources.items():
        actions.append('<div class="reading-resource-group">')
        icon = f'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">{icons[resource]}</svg>'
        if targets:
            for url, label in targets:
                stars = ''
                if resource == 'Code':
                    repo = github_repo(url)
                    if repo:
                        stars = f'<span class="reading-stars" data-stars-url="https://img.shields.io/github/stars/{escape(repo, quote=True)}.json" title="GitHub stars">☆ —</span>'
                if resource == 'Citation':
                    arxiv = re.fullmatch(r'https://arxiv.org/abs/(\d{4}\.\d{4,5})(?:v\d+)?', url)
                    identifier = f' data-citation-id="ARXIV:{arxiv[1]}"' if arxiv else ''
                    stars = f'<span class="reading-citations"{identifier} title="Citation count unavailable">—</span>'
                actions.append(f'<a class="reading-resource" href="{escape(url, quote=True)}" title="{escape(label, quote=True)}" aria-label="{escape(name + ": " + label, quote=True)}">{icon}<span>{resource}</span>{stars}</a>')
        else:
            actions.append(f'<span class="reading-resource is-unlisted" title="No {resource.lower()} link listed">{icon}<span>{resource}</span><span class="sr-only"> — no link listed</span></span>')
        actions.append('</div>')
    # Source links already appear in the visible link bar or resource panel.
    detail_fields = BeautifulSoup(fields, 'html.parser')
    for linkbar in detail_fields.select('.layout-links'):
        linkbar.decompose()
    for paragraph in detail_fields.select('.layout-description'):
        if paragraph.get_text(' ', strip=True) == description:
            paragraph.decompose()
    for note in detail_fields.select('details.entry-notes'):
        summary = note.find('summary', recursive=False)
        if summary:
            summary.decompose()
            first = note.find(string=lambda text: bool(text.strip()))
            if first and description and first.lstrip().startswith(description):
                first.replace_with(first.lstrip()[len(description):].lstrip())
            note.unwrap()
    for field in list(detail_fields.find_all('div', recursive=False)):
        label = field.find('dt').get_text(strip=True)
        if label in ('Paper', 'Code', 'Related links'):
            field.decompose()
        elif label == 'Sources':
            remainder = BeautifulSoup(field.dd.decode_contents(), 'html.parser')
            for link in remainder.select('a'):
                link.decompose()
            if not remainder.get_text(strip=True).strip(' ·'):
                field.decompose()
    fields = str(detail_fields)
    date_match = re.search(r'\b\d{4}(?:-\d{2}(?:-\d{2})?)?\b', metadata)
    date = record.get('date', date_match.group() if date_match else '')
    authors = record.get('authors', [])
    institutions = record.get('institutions', [])
    meta = [f'<time datetime="{escape(date, quote=True)}">{escape(date)}</time>'] if date else []
    if authors:
        extra = len(authors) - 3
        author_text = ', '.join(authors[:3]) + (f', +{extra} {"author" if extra == 1 else "authors"}' if extra > 0 else '')
        meta.append(f'<span class="reading-authors" title="{escape(", ".join(authors), quote=True)}">{escape(author_text)}</span>')
        fields = f'<div><dt>Authors</dt><dd>{escape(", ".join(authors))}</dd></div>' + fields
    if institutions:
        names = [i['name'] for i in institutions]
        institution_text = ', '.join(names[:2]) + (f' +{len(names)-2}' if len(names) > 2 else '')
        meta.append(f'<span class="reading-affiliations" title="{escape(", ".join(names), quote=True)}">{escape(institution_text)}</span>')
        fields = f'<div><dt>Institutions</dt><dd>{escape(", ".join(names))}</dd></div>' + fields
    if not authors and not institutions:
        remainder = metadata.replace(date, '').strip(' ·') if date else metadata
        if remainder and not (kind == 'Benchmark' and '(' in metadata):
            meta.append(escape(remainder))
    elif is_article:
        meta.append(escape(metadata.split(' · ')[-1]))
    if kind == 'Benchmark' and '(' in metadata:
        meta.append(escape(metadata))
    if kind in ('Paper', 'Benchmark'):
        publication = record.get('publication')
        if publication:
            venue = 'ArXiv' if publication['venue'].lower() == 'arxiv' else publication['venue']
            label = f'{venue} {publication["year"]}'
            label += " · ⭐" if metadata.endswith("⭐") else ""
            publication_html = f'<a href="{escape(publication["source"], quote=True)}">{escape(label)}</a>'
            if publication.get('note'):
                publication_html += f' — {escape(publication["note"])}'
        else:
            arxiv_source = next((u for u in (primary, record.get('date_source', ''), record.get('source', '')) if 'arxiv.org/' in u), '')
            label = f'ArXiv {date[:4]}' if arxiv_source else f'Online resource {date[:4]}'
            label += " · ⭐" if metadata.endswith("⭐") else ""
            publication_html = escape(label)
        fields = f'<div class="reading-publication"><dt>Publication</dt><dd>{publication_html}</dd></div>' + fields
    # Taxonomy & Topics attributes and detail pills
    extra_attrs = []
    if subsection:
        extra_attrs.append(f'data-subsection="{escape(subsection, quote=True)}"')
    taxonomy = record.get('taxonomy') if kind == 'Paper' and subsection != 'surveys' else None
    topics = record.get('topics') or []
    if taxonomy:
        tax_pills = []
        for axis in ('execution', 'evolution', 'interface'):
            val = taxonomy.get(axis)
            if val:
                extra_attrs.append(f'data-{axis}="{escape(val, quote=True)}"')
                lbl = TAXONOMY_LABEL_MAP.get(axis, {}).get(val, val)
                tax_pills.append(f'<span class="taxonomy-pill">{escape(lbl)}</span>')
        if tax_pills:
            fields += f'<div class="reading-taxonomy"><dt>Taxonomy</dt><dd>{"".join(tax_pills)}</dd></div>'
    if topics and kind in ('Paper', 'Benchmark'):
        extra_attrs.append(f'data-topics="{escape(json.dumps(topics), quote=True)}"')
        topic_pills = ''.join(f'<span class="taxonomy-pill taxonomy-pill-topic">{escape(TOPIC_LABEL_MAP.get(t, t))}</span>' for t in topics)
        fields += f'<div class="reading-topics"><dt>Topics</dt><dd>{topic_pills}</dd></div>'
    environment = detail_fields.find('dt', string='Environment')
    environment_html = f'<p class="reading-meta reading-environment"><strong>Environment:</strong> {environment.find_next_sibling("dd").decode_contents()}</p>' if environment else ''
    # Environment is already visible; retain only additional context in Details.
    rendered_fields = BeautifulSoup(fields, 'html.parser')
    for field in rendered_fields.find_all('div', recursive=False):
        label = field.find('dt')
        if label and (label.get_text() in ('Environment', 'Source and context') or not field.dd.get_text(strip=True)):
            field.decompose()
    fields = str(rendered_fields)
    logos, seen_logos = [], set()
    for institution in institutions:
        logo = institution.get('logo')
        inst_url = institution.get('url')
        if not logo or not inst_url or logo in seen_logos:
            continue
        seen_logos.add(logo)
        logos.append(f'<a class="institution-logo" href="{escape(inst_url, quote=True)}" title="{escape(institution["name"], quote=True)}"><img src="{escape(logo, quote=True)}" alt="{escape(institution["name"], quote=True)}" width="20" height="20" loading="lazy"></a>')
        if len(logos) == 2:
            break
    for url, label in [(record.get('source'), 'PDF' if re.search(r'/pdf/|\.pdf(?:[?#]|$)', record.get('source', ''), re.I) else 'Source'),
                       (record.get('date_source'), 'Paper' if kind == 'Benchmark' and 'arxiv.org/' in record.get('date_source', '') else 'Source')]:
        if url and url not in seen:
            sources.append((label, f'<a class="reading-link reading-link-source" href="{escape(url, quote=True)}">{label}</a>'))
            seen.add(url)
    sources.sort(key=lambda item: {'Paper': 0, 'Report': 1, 'Project': 2, 'PDF': 3}.get(item[0], 4))
    cover_accessibility = f'aria-label="Preview for {escape(name, quote=True)}"' if kind == 'Benchmark' else 'tabindex="-1" aria-hidden="true"'
    attr_str = (' ' + ' '.join(extra_attrs)) if extra_attrs else ''
    return f'''<article class="entry reading-entry" id="{category}-entry-{index}" data-date="{escape(date, quote=True)}"{attr_str}>
<a class="reading-cover reading-cover-{category}" href="{escape(primary, quote=True)}" {cover_accessibility}>{media}</a>
<div class="reading-content"><h4 class="reading-title"><a href="{escape(primary, quote=True)}">{escape(name)}</a>{' ' + ''.join(logos) if logos else ''}</h4>
<p class="reading-meta">{' · '.join(meta) if meta else kind}</p>
{environment_html}
<p class="reading-description">{escape(description)}</p>
<nav class="reading-links" aria-label="Sources for {escape(name, quote=True)}">{''.join(html for label, html in sources)}</nav>
<details class="reading-details"><summary>Details &amp; sources</summary><dl class="entry-body">{fields}</dl></details>
</div><nav class="reading-resources" aria-label="Resources for {escape(name, quote=True)}">{''.join(actions)}</nav></article>'''


def demo_card(cells, kind, category, index, pinned=False):
    preview, name_cell, date_cell, environment, description = cells
    outcome = environment.select_one('.layout-outcome')
    outcome_label = outcome.get_text(strip=True) if outcome else ''
    if outcome:
        outcome.extract()
    outcome_badge = f'<span class="demo-outcome demo-outcome-{outcome_label.lower()}">{escape(outcome_label)}</span>' if outcome_label else ''
    annotation = environment.select_one('.layout-tasks')
    tasks = annotation.get_text(strip=True).removeprefix('Task: ').split(' · ') if annotation else []
    if annotation:
        annotation.extract()
    task_labels = ''.join(f'<span class="demo-task">{escape(task)}</span>' for task in tasks)
    # Additional documented tasks remain searchable without adding more badges.
    for paragraph in description.select('.entry-notes p'):
        text = paragraph.get_text(' ', strip=True)
        if text.startswith('Tasks: '):
            tasks = list(dict.fromkeys(tasks + text[7:].rstrip('.').split(', ')))
    name = name_cell.get_text(' ', strip=True)
    author, separator, task = name.partition(' — ')
    date = date_cell.get_text(strip=True)
    image = preview.find('img')
    post = next((a['href'] for a in description.select('.layout-links a[href]') if a.get_text(strip=True).lower().endswith('post') or a.get_text(strip=True) == 'RedNote'), preview.find('a', href=True)['href'])
    video = next((a['href'] for a in preview.select('a[href]') if a.get_text(strip=True) in ('Video', '▶ Video')), None)
    extra_links = []
    for linkbar in description.select('.layout-links'):
        extra_links.extend(str(a) for a in linkbar.select('a[href]') if a['href'] not in (post, video))
        linkbar.decompose()
    notes = description.select_one('details.entry-notes')
    notes_html = str(notes.extract()) if notes else ''
    if video:
        media = f'<video controls playsinline preload="none" poster="{escape(image["src"], quote=True)}" aria-label="{escape(name, quote=True)}"><source src="{escape(video, quote=True)}" type="video/mp4"><a href="{escape(video, quote=True)}">Watch video</a></video>'
    else:
        media = f'<a href="{escape(post, quote=True)}"><img src="{escape(image["src"], quote=True)}" alt="{escape(image.get("alt", name), quote=True)}" loading="lazy" decoding="async"></a>'
    return f'''<article class="entry demo-card" id="{category}-entry-{index}" data-date="{escape(date)}" data-demo="{kind}" data-demo-pinned="{str(pinned).lower()}" data-tasks="{escape(json.dumps(tasks), quote=True)}">
<div class="demo-media">{media}</div>
<div class="demo-content"><div class="demo-meta"><span class="demo-environment">{escape(environment.get_text(' ', strip=True))}</span><time datetime="{escape(date)}">{escape(date)}</time></div>
<p class="demo-author">{escape(author) if separator else 'Community demo'}</p>
<h4 class="demo-title">{escape(task if separator else name)}</h4>
<div class="demo-tasks" aria-label="Demo labels">{outcome_badge}{task_labels}</div>
<div class="demo-description">{description.decode_contents()}</div>
<p class="demo-media-error" hidden>Video unavailable here. Use the original post below.</p>
<div class="demo-links"><a href="{escape(post, quote=True)}">Open original post ↗</a>{f'<a href="{escape(video, quote=True)}">Video ↗</a>' if video else ''}{''.join(extra_links)}</div>
{notes_html}</div></article>'''


def entry(name, description, date, fields, category, index):
    return f'''<details class="entry" data-date="{escape(date)}" id="{category}-entry-{index}">
<summary><span class="entry-title">{escape(name)}</span><span class="entry-description">{escape(description)}</span><span class="entry-date">{escape(date) if date else '—'}</span><span class="entry-toggle" aria-hidden="true">+</span></summary>
<dl class="entry-body">{fields}</dl></details>'''


if __name__ == '__main__':
    print(f'Built {build()} catalogue entries → {OUT / "index.html"}')
