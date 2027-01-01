import re
import sys
import json
import unittest
from pathlib import Path
from bs4 import BeautifulSoup
from markdown_it import MarkdownIt

if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))

from build import build, github_repo, load_source, read_readme, reading_entry, ROOT, OUT


class WebsiteTest(unittest.TestCase):
    def test_readme_resources_survive_build(self):
        total = build()
        html = (OUT / 'index.html').read_text(encoding='utf-8')
        page = BeautifulSoup(html, 'html.parser')
        # Video CDN rejects a localhost Referer; media requests must omit it.
        self.assertIsNotNone(page.select_one('meta[name="referrer"][content="no-referrer"]'))
        self.assertEqual(len(page.select('.entry')), total)
        self.assertEqual(total, 908)

        guide_image = page.select_one("#getting-started .guide-visual img")
        self.assertEqual(guide_image["src"], "assets/previews/robot-use-overview.png")
        self.assertEqual((OUT / guide_image["src"]).read_bytes(), (ROOT / guide_image["src"]).read_bytes())
        cucumber = page.select_one('.demo-card img[src="assets/demos/box2ai-cucumber-peeling.jpg"]')
        self.assertIsNotNone(cucumber)
        self.assertTrue((OUT / cucumber['src']).is_file())
        self.assertIsNone(page.select_one('.system-comparison'))

        # Starred landmarks: Code as Policies in Papers; CaP-X in Benchmarks.
        self.assertFalse(any('⭐' in title.get_text() for title in page.select('#papers .reading-title')))
        paper_starred = [
            entry.select_one('.reading-title').get_text()
            for entry in page.select('#papers .entry')
            if '⭐' in entry.select_one('.reading-publication').get_text()
        ]
        self.assertEqual({title.split(':')[0] for title in paper_starred}, {'Code as Policies'})
        bench_starred = [
            entry.select_one('.reading-title').get_text(strip=True)
            for entry in page.select('#benchmarks .entry')
            if '⭐' in entry.select_one('.reading-publication').get_text()
        ]
        self.assertEqual(bench_starred, ['CaP-X / CaP-Bench'])

        # Legacy anchors preserved without collisions.
        for legacy_id in (
            'articles', 'blogs', 'blogs-and-demos', 'blogs-and-perspectives',
            'research-papers', 'models--frameworks', 'projects',
            'systems--frameworks', 'agents-and-frameworks', 'agent-runtimes-and-orchestration',
            'environment--sandbox', 'tools--utilities', 'components', 'supporting-components',
            'other-tools', 'benchmarks-1', 'benchmark-papers',
            'datasets', 'dataset-resources', 'dataset-papers',
        ):
            self.assertIsNotNone(page.find(id=legacy_id), f'Missing legacy anchor #{legacy_id}')

        bibtex = re.search(r'```bibtex\n(.*?)```', (ROOT / 'README.md').read_text(encoding='utf-8'), re.S).group(1)
        code = page.select_one('#citation code.language-bibtex')
        self.assertEqual(code.get_text(), bibtex)
        self.assertFalse(code.select('span[style]'))
        self.assertIn('Awesome Computer Use Agent', page.select_one('#acknowledgements').get_text())

        source = load_source()
        raw_readme = (ROOT / 'README.md').read_text(encoding='utf-8')
        self.assertLess(len((ROOT / 'README.md').read_bytes()), 400_000)
        raw_dom = BeautifulSoup(MarkdownIt('commonmark').enable('table').render(raw_readme), 'html.parser')
        self.assertEqual(len(raw_dom.select('table details')), 0)
        self.assertNotIn('2607.15275', raw_readme)

        details_path = ROOT / 'docs' / 'details.json'
        self.assertTrue(details_path.is_file())
        details_data = json.loads(details_path.read_text(encoding='utf-8'))
        self.assertEqual(len(details_data.get('article_summaries', {})), 12)
        self.assertGreaterEqual(len(details_data.get('papers', {})), 407)
        self.assertEqual(len(details_data.get('paper_summaries', {})), 519)
        self.assertGreaterEqual(len(details_data.get('benchmarks', {})), 127)
        self.assertGreaterEqual(len(details_data.get('projects', {})), 66)
        articles_md = raw_readme.split('\n## Articles\n', 1)[1].split('\n## ', 1)[0]
        articles_dom = BeautifulSoup(MarkdownIt('commonmark').enable('table').render(articles_md), 'html.parser')
        self.assertEqual([[th.get_text(' ', strip=True) for th in t.select('thead th')] for t in articles_dom.select('table')], [['Date', 'Article', 'Links']])
        self.assertEqual(len(articles_dom.select('tbody tr')), 12)
        papers_md = raw_readme.split('\n## Papers\n', 1)[1].split('\n## ', 1)[0]
        papers_dom = BeautifulSoup(MarkdownIt('commonmark').enable('table').render(papers_md), 'html.parser')
        self.assertEqual(len(papers_dom.select('table')), 7)
        self.assertTrue(all([th.get_text(' ', strip=True) for th in t.select('thead th')] == ['Date', 'Paper', 'Links'] for t in papers_dom.select('table')))
        self.assertEqual(len(papers_dom.select('tbody tr')), 519)
        self.assertTrue(all(re.fullmatch(r'(?:\d{6}|\d{4})', tr.find('td').get_text(strip=True)) for tr in papers_dom.select('tbody tr')))
        self.assertEqual(len(papers_dom.select('details.paper-group')), 6)
        self.assertEqual(len(papers_dom.select('details.paper-group[open]')), 0)
        self.assertEqual(len(re.findall(r'img\.shields\.io/github/stars/', raw_readme)), 351)

        # Social Demos externalization & gallery invariants
        demos_path = ROOT / 'docs' / 'social-demos.md'
        self.assertTrue(demos_path.is_file())
        demos_text = demos_path.read_text(encoding='utf-8')
        demos_dom = BeautifulSoup(MarkdownIt('commonmark').enable('table').render(demos_text), 'html.parser')
        self.assertEqual(len(demos_dom.select('.demo-gallery-card')), 66)
        self.assertNotIn('src="assets/', demos_text)
        self.assertIn('src="../assets/', demos_text)
        self.assertIn('docs/social-demos.md', raw_readme)
        self.assertNotIn('demo-gallery-card', raw_readme)
        gallery_source = BeautifulSoup(MarkdownIt('commonmark').enable('table').render(source), 'html.parser')
        gallery_cards = gallery_source.select('.demo-gallery-card')
        self.assertEqual(len(gallery_cards), len(page.select('.demo-card')))
        self.assertTrue(all(1 <= len(row.find_all('td', recursive=False)) <= 3 for row in gallery_source.select('.demo-gallery tr')))
        for gallery in gallery_source.select('.demo-gallery'):
            self.assertTrue(all(len(row.find_all('td', recursive=False)) == 3 for row in gallery.select('tr')[:-1]))
            dates = [card.select_one('.layout-meta').get_text() for card in gallery.select('.demo-gallery-card') if card.get('data-demo-pinned') != 'true']
            self.assertEqual(dates, sorted(dates, reverse=True))
        self.assertTrue(all(card.select_one('.gallery-description > summary') for card in gallery_cards))
        for card in gallery_cards:
            self.assertEqual(len(card.select('.layout-tasks img')), 1)
            self.assertLessEqual(len(card.select('img[src*="img.shields.io"]')), 5)
            labels = [a.img['alt'] for a in card.select('.layout-links a')]
            self.assertIn(labels[0], ('Post', 'RedNote'))
            self.assertTrue(all(label in ('Post', 'RedNote', 'Video', 'Code · GitHub stars') for label in labels))
            self.assertEqual(len(card.select('details')), 1)
            self.assertEqual(card.select_one('summary img')['alt'], 'Details')
            outside = {a['href'] for a in card.select('.layout-links a[href]')}
            self.assertFalse(outside & {a['href'] for a in card.select_one('details').select('a[href]')})

        # Header badges reflect exact Tier 2 totals
        self.assertIn(f'/badge/Resources-{total}-', source)
        self.assertIn('/badge/Open_Source-126-', source)
        self.assertIn(f'/badge/Demo-{len(page.select(".entry[data-demo]"))}-', source)

        # Top-level MECE H2 groups & nav buttons
        self.assertEqual(
            [h.get_text() for h in page.select('.group-heading h2')],
            ['Articles', 'Papers', 'Open Source', 'Benchmarks', 'Social Demos', 'Learning Resources', 'Blogs', 'Related Links'],
        )
        self.assertEqual([h.get_text() for h in page.select('#papers h3')], ['Surveys', 'Methods & Frameworks'])
        self.assertIsNotNone(page.select_one('section#articles'))
        self.assertIsNotNone(page.select_one('section#benchmarks'))
        self.assertIsNotNone(page.select_one('section#open-source'))
        self.assertIsNotNone(page.select_one('section#social-demos'))
        self.assertIsNotNone(page.select_one('section#blogs'))
        self.assertIsNotNone(page.select_one('[data-filter="articles"]'))
        self.assertIsNotNone(page.select_one('[data-filter="open-source"]'))
        self.assertIsNotNone(page.select_one('[data-filter="benchmarks"]'))
        self.assertIsNotNone(page.select_one('[data-filter="social-demos"]'))
        self.assertIsNotNone(page.select_one('[data-filter="learning-resources"]'))
        self.assertIsNotNone(page.select_one('[data-filter="blogs"]'))
        self.assertIsNotNone(page.select_one('[data-filter="related-links"]'))
        self.assertIsNotNone(page.select_one('#code-filter'))
        self.assertIsNotNone(page.select_one('#data-filter'))

        # Global Has Data & Code filters populated
        self.assertGreaterEqual(len(page.select('.entry[data-code="true"]')), 390)
        self.assertGreaterEqual(len(page.select('.entry[data-has-data="true"]')), 85)

        # Exact section entry counts
        for ident, count in [
            ('articles', 12),
            ('papers', 519),
            ('open-source', 126),
            ('benchmarks', 152),
            ('social-demos', 66),
            ('learning-resources', 10),
            ('blogs', 11),
            ('related-links', 12),
        ]:
            self.assertEqual(len(page.select(f'#{ident} .entry')), count, ident)

        # Articles rendered as reading entries; Blogs restored between Learning Resources and Related Links
        self.assertEqual(len(page.select('#articles .reading-entry')), 12)
        self.assertEqual(len(page.select('#articles .reading-resources')), 12)
        self.assertIsNotNone(page.select_one('#articles .reading-entry a[href="https://hy.tencent.com/research/hypa"]'))
        self.assertIsNotNone(page.select_one('#articles .reading-entry a[href="https://yliangwu.github.io/agents-for-dexterous-hands/en.html"]'))
        self.assertIsNotNone(page.select_one('#articles .reading-entry a[href="https://labs.scale.com/blog/agentic-robotics-can-frontier-models-drive-a-real-robot"]'))
        self.assertIsNotNone(page.select_one('#articles .reading-entry a[href="https://robocurve.org/blog/codex-vs-inspect-robots/"]'))
        self.assertIsNotNone(page.select_one('#articles .reading-entry a[href="https://research.nvidia.com/labs/srl/projects/astranomy/"]'))
        self.assertEqual([a['href'] for a in page.select('#blogs .entry strong a')], [
            'https://kairunwen.github.io/blog/reset-2026.html',
            'https://x.com/YusenTheBot/status/2133100146108006495',
            'https://x.com/YusenTheBot/status/2131324410074480797',
            'https://x.com/JacklouisP/status/2130329499149451609',
            'https://x.com/bingao_chen/status/2130295900228784160',
            'https://x.com/ShuoYangAIR/status/2129968746865521130',
            'https://kevin.substack.com/p/agentic-robotics-is-behind-schedule',
            'https://x.com/MarilynLiu97/status/2128681942363304107',
            'https://yifank.github.io/post-astra-robotics/',
            'https://x.com/Ken_Goldberg/status/2100986412762087909',
            'https://trinkle23897.github.io/learning-beyond-gradients/',
        ])
        self.assertEqual([e['data-date'] for e in page.select('#blogs .entry')], [
            '2026-12-22', '2026-12-16', '2026-12-11', '2026-12-08', '2026-12-08', '2026-12-07', '2026-12-04', '2026-12-04', '2026-11-12', '2026-09-18', '2026-05-07',
        ])
        self.assertIsNotNone(page.select_one('#blogs a[href="https://yusenthebot.github.io/blog/posts/from-computer-use-to-robot-use/"]'))
        self.assertIsNotNone(page.select_one('#blogs a[href="https://yusenthebot.github.io/blog/posts/agentic-robot-evolution/"]'))

        # Learning Resources & Related Links invariants
        self.assertEqual(len(page.select('#learning-resources img[alt="YouTube"]')), 7)
        self.assertEqual([a['href'] for a in page.select('#learning-resources .entry strong a')], [
            'https://rua-seminar.github.io/',
            'https://wangjingbo1219.github.io/agentic_robotics_lecture/',
            'https://www.youtube.com/watch?v=SuZwqlS-weA',
            'https://www.youtube.com/watch?v=Hco-tpjsEuc',
            'https://www.youtube.com/watch?v=9YioJzz0tpk',
            'https://www.youtube.com/playlist?list=PLPRcF5HR02_U',
            'https://www.youtube.com/playlist?list=PLSN0qpDfUvTM',
            'https://www.youtube.com/watch?v=6YnLB0XbTnI',
            'https://lush-hellebore-4f7.notion.site/A-bunch-of-robot-harnesses-424ef18d714181dabc53f495d1681d82',
            'https://huggingface.co/blog/nvidia-reachy-mini',
        ])
        self.assertEqual([e['data-date'] for e in page.select('#learning-resources .entry')], [
            '2026-12-16', '2026-12-08', '2026-11-12', '2026-10-10', '2025-02-08', '2026-09-23', '2026-09-08', '2026-08-03', '2026-11-26', '2026-01-05',
        ])
        self.assertTrue(all(item.find('a', href=True).find('img', alt='YouTube') for item in page.select('#learning-resources .entry') if 'youtube.com' in item.select_one('strong a')['href']))
        self.assertTrue(all(img.get('align') == 'texttop' for img in page.select('#learning-resources img[alt="YouTube"]')))
        self.assertLess(source.index('\n## Benchmarks\n'), source.index('\n## Social Demos\n'))
        self.assertLess(source.index('\n## Social Demos\n'), source.index('\n## Learning Resources\n'))
        self.assertLess(source.index('\n## Learning Resources\n'), source.index('\n## Blogs\n'))
        self.assertLess(source.index('\n## Blogs\n'), source.index('\n## Related Links\n'))
        self.assertLess(source.index('\n## Related Links\n'), source.index('\n## 🤝 Contributing\n'))

        self.assertIsNotNone(page.select_one('#related-links a[href="https://jiafei1224.github.io/top10robotlearning2026.github.io/#agentic-robotics"]'))
        self.assertIsNotNone(page.select_one('#related-links a[href="https://github.com/YanjieZe/awesome-agentic-robotics"]'))
        self.assertIsNotNone(page.select_one('#related-links a[href="https://github.com/LambdaHumanoid/Awesome-skydive-robotics"]'))
        self.assertIsNotNone(page.select_one('#related-links a[href="https://github.com/worldbench/awesome-embodied-data-pyramid"]'))
        self.assertIsNotNone(page.select_one('#related-links a[href="https://datasets.bot/"]'))
        self.assertIsNotNone(page.select_one('#related-links a[href="https://x.com/vai_viswanathan/status/2081515935215587491"]'))

        # Open Source 5-group structure, star pills, and hydrated details.json['projects']
        oss_disclosures = page.select('#open-source details.project-group')
        self.assertEqual([d.select_one('summary > h4').get_text() for d in oss_disclosures], [
            'Agent Runtimes & Harnesses',
            'Agent Skills, MCP & Robot Bridges',
            'Simulators, Real2Sim & Data Toolkits',
            'Evaluation & Observability Tooling',
            'Perception, Planning & Control Primitives',
        ])
        self.assertEqual([len(d.select('.entry')) for d in oss_disclosures], [52, 17, 22, 9, 26])
        self.assertEqual([d.has_attr('open') for d in oss_disclosures], [False, False, False, False, False])
        self.assertEqual([b.get_text() for b in page.select('#open-source [data-oss-sort]')], ['Curated', 'Most stars'])
        self.assertEqual(len(page.select('#open-source .project-stars[data-stars-url]')), 127)
        self.assertFalse(page.select('#open-source img[src*="img.shields.io/github/stars/"]'))
        self.assertEqual(len(page.select('#open-source details.entry-notes')), 97)

        # AgenticROS preserves paragraph structure inside hydrated .entry-notes
        agenticros = page.find('span', class_='entry-title', string='AgenticROS').find_parent('details', class_='entry')
        self.assertEqual(len(agenticros.select('.entry-notes p')), 3)
        # Deduped papers (Kinex, AHa-3D, LiveRUA, OpenETA-RL, OmniRUA, RUA-RSI, ORA) and migrated benchmarks (OlympicBench, EmbodiedOSWorld) no longer duplicated in Open Source
        oss_text = page.select_one('#open-source').get_text()
        for removed_name in ('OlympicBench', 'EmbodiedOSWorld'):
            self.assertNotIn(removed_name, oss_text)
        for removed_repo in (
            'https://github.com/stacx-lab/kinex',
            'https://github.com/KevinXu02/aha-3d',
            'https://github.com/boss-server-ops/LiveRUA',
            'https://github.com/OpenMOSS/OpenETA-RL',
            'https://github.com/boss-server-ops/OmniRUA',
            'https://github.com/RUA-RSI/RUA-RSI',
            'https://github.com/fast-rua/ORA',
        ):
            self.assertIsNone(page.select_one(f'#open-source a[href="{removed_repo}"]'), removed_repo)

        # Spot-check key Open Source entries across all 5 groups
        self.assertIsNotNone(oss_disclosures[0].find('a', href='https://github.com/shutongliu-dev/RoboAReaL'))
        self.assertIsNotNone(oss_disclosures[0].find('a', href='https://github.com/VGDXHan/XR-RUA'))
        self.assertIsNotNone(oss_disclosures[0].find('a', href='https://github.com/zk-yue/DuplexRUA'))
        self.assertIsNotNone(oss_disclosures[0].find('a', href='https://github.com/Quchaosheng/workbench-mobile-home-robot'))
        self.assertIsNotNone(oss_disclosures[0].find('a', href='https://github.com/LatentVerseTech/Versal'))
        self.assertIsNotNone(oss_disclosures[0].find('a', href='https://github.com/autonomous-ai/physical-ai'))
        self.assertIsNotNone(oss_disclosures[0].find('a', href='https://github.com/eust-w/opengeniemaster'))
        self.assertIsNotNone(oss_disclosures[0].find('a', href='https://github.com/wendylabsinc/WendyOS'))
        self.assertIsNotNone(oss_disclosures[0].find('a', href='https://github.com/Corebrum/corebrum-synapse'))
        self.assertIsNotNone(oss_disclosures[0].find('a', href='https://github.com/OpenDCAI/Robodive'))
        self.assertIsNotNone(oss_disclosures[0].find('a', href='https://github.com/DeLin1001/RUADive'))
        self.assertIsNotNone(oss_disclosures[0].find('a', href='https://github.com/Mosi-AI/JevStream-RUA'))
        self.assertIsNotNone(oss_disclosures[0].find('a', href='https://github.com/fiue762/AnyRUA'))
        self.assertIsNotNone(oss_disclosures[0].find('a', href='https://github.com/isLinXu/Kinesis'))
        self.assertIsNotNone(oss_disclosures[0].find('a', href='https://github.com/zhaolin-Sun-AI/Uni-MapX'))
        self.assertIsNotNone(oss_disclosures[0].find('a', href='https://github.com/LeZheng-x/RUA-mm'))
        self.assertIsNotNone(oss_disclosures[0].find('a', href='https://github.com/JayCheng113/RUA-RunUp'))
        self.assertIsNotNone(oss_disclosures[0].find('a', href='https://github.com/yanlaihe/AMP1-Touch'))
        jevstream = oss_disclosures[0].find('a', href='https://github.com/Mosi-AI/JevStream-RUA').find_parent(class_='entry')
        jevstream_interface = jevstream.find('dt', string='Interface').find_next_sibling('dd')
        self.assertIn('original code license pending approval', ''.join(jevstream_interface.find_all(string=True, recursive=False)).lower())
        self.assertIn('pending approval', jevstream.select_one('.entry-notes').get_text().lower())
        self.assertIsNotNone(oss_disclosures[0].find('a', href='https://github.com/Agentic-Intelligence-Lab/CleanRUA'))
        self.assertIsNotNone(oss_disclosures[0].find('a', href='https://github.com/Luban-Agents/Luban'))
        self.assertIsNotNone(oss_disclosures[0].find('a', href='https://github.com/619lyz/skydive-in-robotics'))
        self.assertIsNotNone(oss_disclosures[0].find('a', href='https://github.com/QiuQiuCave/Humanoid-Use-Agent'))
        self.assertIsNotNone(oss_disclosures[0].find('a', href='https://github.com/YolandaXZhu/ARISE-harness'))
        self.assertIsNotNone(oss_disclosures[1].find('a', href='https://github.com/humanoidintelligence/hiTool'))
        self.assertIsNotNone(oss_disclosures[1].find('a', href='https://github.com/graph-robots/open-robot-skills'))
        self.assertIsNotNone(oss_disclosures[1].find('a', href='https://github.com/openrobokit/roboskills'))
        self.assertIsNotNone(oss_disclosures[1].find('a', href='https://github.com/google-deepmind/robotics-antigravity-plugin'))
        self.assertIsNotNone(oss_disclosures[1].find('a', href='https://github.com/YidaYang/embodify'))
        self.assertIsNotNone(oss_disclosures[1].find('a', href='https://github.com/Extelligence-ai/bagel'))
        self.assertIsNotNone(oss_disclosures[1].find('a', href='https://github.com/NelsenEW/rost2'))
        self.assertIsNotNone(oss_disclosures[1].find('a', href='https://github.com/wise-vision/ros2_mcp'))
        self.assertIsNotNone(oss_disclosures[1].find('a', href='https://github.com/abdumutalipabay0/itwalks'))
        self.assertIsNotNone(oss_disclosures[2].find('a', href='https://github.com/Jokejoker-designer/real2dsim'))
        self.assertIsNotNone(oss_disclosures[2].find('a', href='https://github.com/embodied-ai-nexus/Eden'))
        self.assertIsNotNone(oss_disclosures[2].find('a', href='https://github.com/google-deepmind/mujoco_warp'))
        self.assertIsNotNone(oss_disclosures[2].find('a', href='https://github.com/NVlabs/sage'))
        self.assertIsNotNone(oss_disclosures[2].find('a', href='https://github.com/real2gym/Real2Gym'))
        self.assertIsNotNone(oss_disclosures[2].find('a', href='https://github.com/wrong-nebula/forma'))
        self.assertIsNotNone(oss_disclosures[2].find('a', href='https://github.com/leejy2006/plumb'))
        self.assertIsNotNone(oss_disclosures[2].find('a', href='https://github.com/Tavish9/any4lerobot'))
        real2gym = oss_disclosures[2].find('a', href='https://github.com/real2gym/Real2Gym').find_parent(class_='entry')
        self.assertEqual(
            [el['data-stars-url'] for el in real2gym.select('.project-stars[data-stars-url]')],
            ['https://img.shields.io/github/stars/real2gym/Real2Gym.json', 'https://img.shields.io/github/stars/real2gym/R2G_Agent.json'],
        )
        self.assertIsNotNone(oss_disclosures[3].find('a', href='https://github.com/hud-evals/rua'))
        self.assertIsNotNone(oss_disclosures[3].find('a', href='https://github.com/Littleor/RUA-Leaderboards'))
        self.assertIsNotNone(oss_disclosures[3].find('a', href='https://github.com/remote-controlled-man/roborundiff'))
        self.assertIsNotNone(oss_disclosures[3].find('a', href='https://github.com/benchflow-ai/robouse'))
        self.assertIsNotNone(oss_disclosures[3].find('a', href='https://github.com/robojongit/thinkopenrobots'))
        self.assertIsNotNone(oss_disclosures[3].find('a', href='https://github.com/Agentic-Intelligence-Lab/ruaboard'))
        self.assertIsNotNone(oss_disclosures[3].find('a', href='https://github.com/robocurve/inspect-robots'))
        self.assertIsNotNone(oss_disclosures[3].find('a', href='https://github.com/allenai/vla-evaluation-harness'))
        self.assertIsNotNone(oss_disclosures[3].find('a', href='https://github.com/anonymous-report-421/eval-of-gpt-6-astra-as-policy'))
        self.assertIsNotNone(oss_disclosures[4].find('a', href='https://github.com/RLinf/RUAInfer'))
        self.assertIsNotNone(oss_disclosures[4].find('a', href='https://github.com/ultrafast-embodied/ultrafast-embodied'))
        self.assertIsNotNone(oss_disclosures[4].find('a', href='https://github.com/RLinf/RLark'))
        self.assertIsNotNone(oss_disclosures[4].find('a', href='https://github.com/Black-AI-Inc/robotune'))
        self.assertIsNotNone(oss_disclosures[4].find('a', href='https://github.com/ofraMesseJ/qnsai-constraint-bench'))

        # Folded notes must remain searchable but never leak into card summaries.
        for item in page.select('details.entry'):
            for note in item.select('.entry-notes'):
                note_text = note.get_text(' ', strip=True)
                self.assertNotIn(note_text, item.select_one('.entry-description').get_text())

        # Papers 3-axis taxonomy & subsection facets
        self.assertEqual(len(page.select('#papers .reading-entry')), 519)
        self.assertEqual(len(page.select('#papers .reading-entry[data-subsection="surveys"]')), 18)
        self.assertEqual(len(page.select('#papers .reading-entry[data-subsection="methods"]')), 501)
        self.assertEqual(len(page.select('#papers .reading-entry[data-execution][data-evolution][data-interface]')), 501)
        self.assertEqual(len(page.select('#papers .reading-entry[data-topics]')), 519)
        for new_paper in (
            'https://arxiv.org/abs/2612.45377',  # PodeRUA
            'https://arxiv.org/abs/2612.45317',  # η0-RL (OpenETA-RL)
            'https://arxiv.org/abs/2612.45239',  # OmniRUA
            'https://arxiv.org/abs/2612.45193',  # ORA
            'https://arxiv.org/abs/2612.44628',  # GoodRUA
            'https://arxiv.org/abs/2612.44558',  # ActBridge Agent
            'https://arxiv.org/abs/2612.43622',  # SAGE-PhyRUA
            'https://arxiv.org/abs/2612.43366',  # E5prit
            'https://arxiv.org/abs/2612.43096',  # Giving LLM Agents a Body
            'https://arxiv.org/abs/2612.43061',  # RUA-RSI
            'https://arxiv.org/abs/2612.43021',  # MidRobo
            'https://arxiv.org/abs/2612.42946',  # CRANE
            'https://arxiv.org/abs/2612.42826',  # Dive2Sky
            'https://arxiv.org/abs/2612.42814',  # LazyRUA
            'https://arxiv.org/abs/2612.42510',  # Narua-0
            'https://arxiv.org/abs/2612.42300',  # DexHarness
            'https://arxiv.org/abs/2612.42242',  # EvoPMG-Nav
            'https://arxiv.org/abs/2612.41881',  # Scaling Physical Intelligence through Verifiable Experience
            'https://arxiv.org/abs/2612.41662',  # Uni-MemRSI
            'https://arxiv.org/abs/2612.41437',  # RUA-R1
            'https://arxiv.org/abs/2612.41434',  # ProDigi
            'https://arxiv.org/abs/2612.41331',  # GroundedRUA
            'https://arxiv.org/abs/2612.41181',  # When Should Robot-Use Agents Forget?
            'https://arxiv.org/abs/2612.41040',  # Manicraft
            'https://arxiv.org/abs/2612.40976',  # ETA0
            'https://arxiv.org/abs/2612.40783',  # Obs2Act
            'https://arxiv.org/abs/2612.40699',  # LitchiCore
            'https://arxiv.org/abs/2612.40608',  # Auriga-Atom
            'https://arxiv.org/abs/2612.40577',  # Coding Agents as Task Compilers
            'https://arxiv.org/abs/2612.40549',  # LoopRUA
            'https://arxiv.org/abs/2612.40507',  # SkydivetoLab
            'https://arxiv.org/abs/2612.40330',  # STARS*
            'https://arxiv.org/abs/2612.40243',  # Open-Ended Capability Expansion
            'https://arxiv.org/abs/2612.38446',  # JevBot
            'https://arxiv.org/abs/2612.38306',  # WorldRUA
            'https://arxiv.org/abs/2612.38163',  # Litchi
            'https://arxiv.org/abs/2612.41074',  # ForeGuard
            'https://arxiv.org/abs/2612.40964',  # MoRA-World
            'https://arxiv.org/abs/2612.40251',  # InteractionGym
            'https://arxiv.org/abs/2612.39037',  # SKIM
            'https://arxiv.org/abs/2612.38342',  # CoCo
            'https://arxiv.org/abs/2612.38068',  # WAM-Guard
            'https://arxiv.org/abs/2612.37328',  # AgenDexGrasp
            'https://arxiv.org/abs/2612.39739',  # The Harness
            'https://arxiv.org/abs/2612.38661',  # Robo-Pi
            'https://arxiv.org/abs/2612.35350',  # Project MoMaInf
            'https://arxiv.org/abs/2612.33998',  # Where Thought Meets the World (Survey)
            'https://arxiv.org/abs/2612.37232',  # StreamingRUA
            'https://arxiv.org/abs/2612.37035',  # TouchICL
            'https://arxiv.org/abs/2612.36946',  # VSAP
            'https://arxiv.org/abs/2612.36461',  # FlashRobo
            'https://arxiv.org/abs/2612.36391',  # ForceDuplex
            'https://arxiv.org/abs/2612.36163',  # HomeBody
            'https://arxiv.org/abs/2612.36158',  # LongRua-Mech
            'https://arxiv.org/abs/2612.35514',  # SIMON
            'https://arxiv.org/abs/2612.35204',  # HoloAgent-1
            'https://arxiv.org/abs/2612.34811',  # LiveRUA
            'https://arxiv.org/abs/2612.33800',  # PRIME
        ):
            self.assertIsNotNone(page.select_one(f'#papers .reading-entry a[href="{new_paper}"]'), new_paper)
        self.assertIsNotNone(page.select_one('#papers .reading-entry a[href="https://arxiv.org/abs/2612.35146"]'))
        self.assertIsNotNone(page.select_one('#papers .reading-entry a[href="https://arxiv.org/abs/2612.23116"]'))
        self.assertIsNotNone(page.select_one('#papers .reading-entry a[href="https://arxiv.org/abs/2611.40331"]'))
        self.assertIsNotNone(page.select_one('#papers .reading-entry a[href="https://arxiv.org/abs/2606.07723"]'))
        self.assertIsNotNone(page.select_one('#papers .reading-entry a[href="https://arxiv.org/abs/2512.04069"]'))
        for added_paper, expected_taxonomy in (
            ('https://arxiv.org/abs/2612.36600', ('governed', 'adapted', 'code-apis')),            # BBM
            ('https://arxiv.org/abs/2612.12919', ('governed', 'static', 'callable-policies')),     # PreFlight
            ('https://arxiv.org/abs/2611.37941', ('governed', 'static', 'hybrid')),                # COMPASS
            ('https://arxiv.org/abs/2610.12424', ('governed', 'self-evolving', 'code-apis')),      # RoboRSI
            ('https://arxiv.org/abs/2610.10787', ('governed', 'adapted', 'hybrid')),               # NavGPT-3
            ('https://arxiv.org/abs/2610.03476', ('governed', 'self-evolving', 'callable-policies')),     # MobiAgent
            ('https://arxiv.org/abs/2609.15976', ('closed-loop', 'adapted', 'code-apis')),         # MessyMem
            ('https://arxiv.org/abs/2609.15195', ('governed', 'static', 'code-apis')),             # HarnessVLN
            ('https://arxiv.org/abs/2605.13119', ('closed-loop', 'adapted', 'callable-policies')), # VLAs-as-Tools
            ('https://arxiv.org/abs/2511.00917', ('closed-loop', 'static', 'code-apis')),          # MAESTRO
        ):
            paper_link = page.select_one(f'#papers .reading-entry a[href="{added_paper}"]')
            self.assertIsNotNone(paper_link, added_paper)
            card = paper_link.find_parent(class_='reading-entry')
            self.assertEqual(
                (card['data-execution'], card['data-evolution'], card['data-interface']),
                expected_taxonomy,
                added_paper,
            )
        navgpt3 = page.select_one('#papers .reading-entry a[href="https://arxiv.org/abs/2610.10787"]').find_parent(class_='reading-entry')
        bbm = page.select_one('#papers .reading-entry a[href="https://arxiv.org/abs/2612.36600"]').find_parent(class_='reading-entry')
        self.assertEqual(set(json.loads(bbm['data-topics'])), {'cua-streaming', 'manipulation', 'safety-verification'})
        self.assertEqual(bbm.select_one('.reading-cover img')['src'], 'previews/2ef3e646ffebf921.jpg')
        self.assertEqual(navgpt3['data-has-data'], 'true')
        self.assertIsNotNone(navgpt3.find('a', href='https://huggingface.co/datasets/ZGZzz/NavGPT-3-website-media/tree/main/evaluation'))
        self.assertIsNotNone(navgpt3.find('a', href='https://huggingface.co/Metacognition-AI'))
        mobiagent = page.select_one('#papers .reading-entry a[href="https://arxiv.org/abs/2610.03476"]').find_parent(class_='reading-entry')
        self.assertIsNotNone(mobiagent.find('a', href='https://huggingface.co/Liukaikai/MobiAgent'))
        for corl_paper in (
            'https://arxiv.org/abs/2610.03476',
            'https://arxiv.org/abs/2609.15976',
            'https://arxiv.org/abs/2511.00917',
        ):
            corl_card = page.select_one(f'#papers .reading-entry a[href="{corl_paper}"]').find_parent(class_='reading-entry')
            self.assertEqual(corl_card.select_one('.reading-publication dd').get_text(), 'CoRL 2026', corl_paper)
        self.assertEqual([b['data-paper-sub'] for b in page.select('#papers [data-paper-sub]')], ['all', 'surveys', 'methods'])
        self.assertIsNotNone(page.select_one('#paper-facets'))
        self.assertIsNotNone(page.select_one('#benchmark-facets'))

        # Spot-check papers moved from Dataset Papers & deduped from Open Source
        kinex = page.select_one('#papers .reading-entry a[href="https://arxiv.org/abs/2612.12448"]').find_parent(class_='reading-entry')
        self.assertIsNotNone(kinex.select_one('.reading-links a[href="https://stacx-lab.github.io/kinex/docs/"]'))
        self.assertIn('Pi SDK', kinex.select_one('.reading-details').get_text() or '') if 'Pi SDK' in kinex.get_text() else self.assertIn('RoboEnv/RoboTwin', kinex.select_one('.reading-details').get_text())
        aha3d = page.select_one('#papers .reading-entry a[href="https://arxiv.org/abs/2612.15487"]').find_parent(class_='reading-entry')
        self.assertIsNotNone(aha3d.select_one('.reading-links a[href="https://github.com/KevinXu02/aha-3d/blob/main/docs/INDEX.md"]'))
        simnetpp = page.select_one('#papers .reading-entry a[href="https://arxiv.org/abs/2612.13621"]').find_parent(class_='reading-entry')
        self.assertIn('SimNet++', simnetpp.get_text())
        self.assertEqual(simnetpp['data-subsection'], 'methods')
        robointervene = page.select_one('#papers .reading-entry a[href="https://arxiv.org/abs/2612.05133"]').find_parent(class_='reading-entry')
        self.assertIn('RoboIntervene', robointervene.get_text())
        demofoundry = page.select_one('#papers .reading-entry a[href="https://arxiv.org/abs/2611.34671"]').find_parent(class_='reading-entry')
        self.assertEqual(demofoundry['data-has-data'], 'true')
        guava = page.select_one('#papers .reading-entry a[href="https://arxiv.org/abs/2606.18363"]').find_parent(class_='reading-entry')
        self.assertIsNotNone(guava.select_one('.reading-details a[href="https://arxiv.org/html/2606.18363v1#A1"]'))
        show_harness = page.select_one('#papers [data-citation-id="ARXIV:2609.10522"]').find_parent('article')
        self.assertEqual(show_harness['data-has-data'], 'true')
        self.assertIn('Show-Harness Data', show_harness.select_one('.reading-details').get_text())
        self.assertIn('GUMI demonstration collection', show_harness.get_text())

        # Benchmarks unified SSOT (152 entries, 152 covers — 100% covers)
        self.assertEqual(len(page.select('#benchmarks .reading-entry')), 152)
        self.assertEqual(len(page.select('#benchmarks .reading-cover img')), 152)
        self.assertEqual(len(page.select('#benchmarks .reading-entry[data-topics]')), 152)
        for new_bench in (
            'https://arxiv.org/abs/2612.44596',  # RoboNCAP
            'https://arxiv.org/abs/2612.44088',  # BEHAVIOR Humanoid
            'https://arxiv.org/abs/2612.43849',  # REGAIN
            'https://arxiv.org/abs/2612.42555',  # LIBERO-Lens
            'https://arxiv.org/abs/2612.42551',  # Masonry Dojo
            'https://arxiv.org/abs/2612.41875',  # JoyBench 1.0
            'https://arxiv.org/abs/2612.41439',  # Seasoned Place
            'https://arxiv.org/abs/2612.41209',  # AWKN-Mark
            'https://arxiv.org/abs/2612.36576',  # CoMeBench
            'https://arxiv.org/abs/2612.40954',  # EmbodiedPerf
            'https://arxiv.org/abs/2612.40532',  # WEDex
            'https://arxiv.org/abs/2612.38776',  # IFRoboEval
            'https://arxiv.org/abs/2612.38303',  # DexGauge
            'https://arxiv.org/abs/2612.37516',  # RUA-Arena
            'https://arxiv.org/abs/2612.37610',  # Speak, Plan, Switch
            'https://arxiv.org/abs/2612.37604',  # Body-of-Thought
            'https://arxiv.org/abs/2612.36406',  # RoamBench
            'https://arxiv.org/abs/2612.35259',  # RoboNemesis
            'https://arxiv.org/abs/2612.34004',  # EmbodiGrade
            'https://arxiv.org/abs/2612.33569',  # Embodied Studio
        ):
            self.assertIsNotNone(page.select_one(f'#benchmarks .reading-entry a[href="{new_bench}"]'), new_bench)
        self.assertIsNotNone(page.select_one('#benchmarks .reading-entry a[href="https://arxiv.org/abs/2611.06881"]'))
        self.assertFalse(page.select('#benchmarks .preview-table'))
        for migrated_href in (
            'https://arxiv.org/abs/2612.25122',  # RoboRSIBench
            'https://arxiv.org/abs/2612.19531',  # CurrentDojo
            'https://arxiv.org/abs/2612.17522',  # starRoboEval
            'https://arxiv.org/abs/2612.17223',  # The Vase Test
            'https://arxiv.org/abs/2612.13899',  # CaP-Safe
            'https://arxiv.org/abs/2611.41757',  # WorldOlympiad 2.0
            'https://arxiv.org/abs/2611.26613',  # AgentRoboCritic
            'https://arxiv.org/abs/2611.11438',  # ArmedAgent
            'https://arxiv.org/abs/2611.08946',  # Flex-RSI
            'https://arxiv.org/abs/2611.08209',  # RoboARCade
            'https://arxiv.org/abs/2610.35385',  # EmbodiedLab
            'https://arxiv.org/abs/2610.25287',  # The Bitter Lesson Comes to Robotics
            'https://arxiv.org/abs/2610.13021',  # EmbodiedCLBench
            'https://arxiv.org/abs/2606.18847',  # WorldLines
            'https://arxiv.org/abs/2605.20544',  # RoboAbstention
            'https://arxiv.org/abs/2604.18463',  # DESPITE
            'https://arxiv.org/abs/2603.11975',  # HomeSafe-Bench
            'https://olympicbench.com',          # OlympicBench
            'https://embodiedos.world/',         # EmbodiedOSWorld
        ):
            self.assertIsNotNone(page.select_one(f'#benchmarks .reading-entry a[href="{migrated_href}"]'), migrated_href)

        cap_x_paper_url = 'https://arxiv.org/abs/2603.22435'
        for section in ('papers', 'benchmarks'):
            cap_x_cards = [
                card for card in page.select(f'#{section} .reading-entry')
                if card.find('a', href=cap_x_paper_url)
            ]
            self.assertEqual(len(cap_x_cards), 1, section)

        robocerebra = page.select_one('#benchmarks .reading-entry a[href="https://arxiv.org/abs/2506.06677"]').find_parent(class_='reading-entry')
        self.assertIsNotNone(robocerebra.find('a', href='https://huggingface.co/datasets/qiukingballball/RoboCerebraBench'))
        self.assertIsNotNone(robocerebra.find('a', href='https://huggingface.co/datasets/qiukingballball/RoboCerebra'))

        # Verify benchmark cards match README source rows and are sorted newest-first
        badge_defs = '\n'.join(re.findall(r'^\[b[a-z0-9]+\]: .+$', source, re.M))
        benchmark_source = read_readme(source.split('\n## Benchmarks\n', 1)[1].split('\n## ', 1)[0] + '\n\n' + badge_defs)
        for index, row in enumerate(benchmark_source.select('tbody tr')):
            card = page.select_one(f'#benchmarks-entry-{index}')
            cells = row.find_all('td')
            self.assertIn(cells[3].get_text(' ', strip=True), card.select_one('.reading-environment').get_text(' ', strip=True))
            self.assertEqual(cells[2].get_text(' ', strip=True).split(' · ')[0], card['data-date'])
            source_image = cells[0].find('img')
            rendered_image = card.select_one('.reading-cover img')
            if source_image:
                self.assertEqual(source_image['src'], rendered_image['src'])
            else:
                self.assertIsNone(rendered_image)
                self.assertIn(cells[1].strong.get_text(' ', strip=True), card.select_one('.reading-cover').get_text(' ', strip=True))
            for link in row.select('a[href]'):
                self.assertIsNotNone(card.find('a', href=link['href']), 'Benchmark source link lost')
            notes = cells[4].select_one('.entry-notes')
            for node in notes.select('summary, .layout-links'):
                node.decompose()
            self.assertIn(notes.get_text(' ', strip=True), card.select_one('.reading-details').get_text(' ', strip=True))
            self.assertFalse(card.select('.reading-details details, .reading-details .layout-links'))

        for section in ('papers', 'benchmarks'):
            cards = page.select(f'#{section} .reading-entry')
            dates = [(c['data-date'] + '-01-01')[:10] if c['data-date'] else '' for c in cards]
            self.assertEqual(dates, sorted(dates, reverse=True))
            self.assertEqual([b.get_text() for b in page.select(f'#{section} [data-reading-sort]')], ['Newest', 'Most stars', 'Most cited'])

        # Reading card quality & metadata invariants across Articles & Blogs, Papers, and Benchmarks
        for card in page.select('.reading-entry'):
            link_labels = [a.get_text(strip=True) for a in card.select('.reading-links a')]
            priorities = [{'Paper': 0, 'Report': 1, 'Project': 2, 'PDF': 3}.get(label, 4) for label in link_labels]
            self.assertEqual(priorities, sorted(priorities))
            self.assertFalse(card.select('.reading-details .layout-links'))
            self.assertIsNotNone(card.select_one('.reading-title a[href]'))
            self.assertTrue(card.select_one('.reading-description').get_text(strip=True))
            self.assertTrue(card.select('.reading-links a[href]'))
            self.assertIsNotNone(card.select_one('.reading-details .entry-body'))
            image = card.select_one('.reading-cover img')
            if image and not image['src'].startswith('https://'):
                self.assertTrue((OUT / image['src']).is_file(), image['src'])
            if card['data-date']:
                meta = card.select_one('.reading-meta')
                self.assertEqual(meta.find().name, 'time')
                self.assertEqual(meta.find()['datetime'], card['data-date'])
            for logo in card.select('.institution-logo img'):
                self.assertTrue(logo['alt'])
                self.assertTrue((OUT / logo['src']).is_file())

        for card in page.select('#papers .reading-entry, #benchmarks .reading-entry'):
            publication = card.select_one('.reading-details .reading-publication dd')
            self.assertIsNotNone(publication, card.select_one('.reading-title').get_text())
            self.assertIsNotNone(publication.select_one('a[href]'), card.select_one('.reading-title').get_text())
            self.assertRegex(publication.get_text(), r'20\d{2}')

        for publication in page.select('.reading-publication'):
            self.assertNotRegex(publication.get_text(), r'(?i)unverified|not verified|not independently verified|maintainer|no conference or journal')

        cap = page.select_one('.reading-title a[href="https://arxiv.org/abs/2209.07753"]').find_parent('article')
        self.assertEqual(cap['data-date'], '2022-09-16')
        self.assertEqual(cap.select_one('.reading-publication dd').get_text(), 'ICRA 2023 · ⭐')
        self.assertEqual(cap['data-interface'], 'code-apis')

        # Social Demos top-level H2 invariants
        self.assertIsNotNone(page.select_one('#social-demos .demo-toolbar'))
        self.assertIsNotNone(page.select_one('#social-demos #demo-order'))
        self.assertIsNotNone(page.select_one('#social-demos #demo-task'))
        cards = page.select('#social-demos .demo-card')
        self.assertEqual(len(cards), 66)
        self.assertEqual(len(page.select('.demo-grid')), 3)
        self.assertEqual({e['data-demo'] for e in page.select('.entry[data-demo]')}, {'real', 'simulation', 'perception'})
        self.assertEqual({e['data-demo-intro'] for e in page.select('[data-demo-intro]')}, {'real', 'simulation', 'perception'})
        task_labels = set()
        for card in cards:
            labels = json.loads(card['data-tasks'])
            self.assertTrue(labels, 'Every demo needs task labels')
            task_labels.update(labels)
        self.assertEqual(task_labels, {option['value'] for option in page.select('#demo-task option') if option['value'] != 'all'})
        self.assertEqual(len(page.select('.demo-card[data-demo-pinned="true"]')), 1)

        # Global uniqueness of IDs and internal link resolution
        ids = [tag['id'] for tag in page.select('[id]')]
        self.assertEqual(len(ids), len(set(ids)), 'Duplicate HTML IDs')
        for link in page.select('a[href^="#"]'):
            self.assertIn(link['href'][1:], ids)

        rendered_source = BeautifulSoup(MarkdownIt('commonmark').enable('table').render(source), 'html.parser')
        self.assertNotRegex(rendered_source.get_text(), r'\]\[[a-z][a-z0-9]{1,2}\]')
        for url in {a['href'] for a in rendered_source.select('a[href^="https://x.com/"]')}:
            self.assertIn(url, html)
        self.assertNotIn('better viewed on the', html.lower())
        self.assertNotIn('+1 authors', html)
        self.assertNotIn('localhost', html)
        self.assertNotIn('127.0.0.1', html)
        self.assertNotIn('star-history', html)

        self.assertTrue((OUT / 'stars.json').is_file())
        stars_data = json.loads((OUT / 'stars.json').read_text(encoding='utf-8'))
        self.assertEqual(stars_data['source'], 'GitHub')
        self.assertIn('rle-bench/rle-bench', stars_data['repos'])
        self.assertIn('luban-agents/luban', stars_data['repos'])
        self.assertIn('agentexams/olympicbench', stars_data['repos'])
        self.assertIn('delin1001/ruadive', stars_data['repos'])
        self.assertIn('mosi-ai/jevstream-rua', stars_data['repos'])
        self.assertIn('ultrafast-embodied/ultrafast-embodied', stars_data['repos'])
        self.assertIn('fiue762/anyrua', stars_data['repos'])
        self.assertIn('islinxu/kinesis', stars_data['repos'])
        self.assertIn('zhaolin-sun-ai/uni-mapx', stars_data['repos'])
        self.assertIn('lezheng-x/rua-mm', stars_data['repos'])
        self.assertIn('litchi-ai/litchicore', stars_data['repos'])
        self.assertIn('apple-aiml-research/ml-amp', stars_data['repos'])
        self.assertIn('openmoss/openeta-rl', stars_data['repos'])
        self.assertIn('boss-server-ops/omnirua', stars_data['repos'])
        self.assertIn('rua-rsi/rua-rsi', stars_data['repos'])
        self.assertIn('nelsenew/rost2', stars_data['repos'])
        self.assertIn('jaycheng113/rua-runup', stars_data['repos'])
        self.assertIn('shutongliu-dev/roboareal', stars_data['repos'])
        self.assertIn('vgdxhan/xr-rua', stars_data['repos'])
        self.assertIn('zk-yue/duplexrua', stars_data['repos'])
        self.assertIn('hud-evals/rua', stars_data['repos'])
        self.assertIn('quchaosheng/workbench-mobile-home-robot', stars_data['repos'])
        self.assertIn('jokejoker-designer/real2dsim', stars_data['repos'])
        self.assertIn('latentversetech/versal', stars_data['repos'])
        self.assertIn('krafton-ai/dexharness', stars_data['repos'])
        self.assertIn('humyushi/midrobo', stars_data['repos'])
        self.assertIn('sunnyraj10411/crane', stars_data['repos'])
        self.assertIn('yaowu-ai/actbridge-robodojo-submission', stars_data['repos'])
        self.assertIn('sgstq0811/libero-lens', stars_data['repos'])
        self.assertIn('stars-disassembly/stars', stars_data['repos'])
        self.assertIn('axellwppr/hitch', stars_data['repos'])
        self.assertIn('autolab-sai-sjtu/a2meas', stars_data['repos'])
        self.assertIn('remote-controlled-man/roborundiff', stars_data['repos'])
        self.assertIn('yanlaihe/amp1-touch', stars_data['repos'])
        self.assertIn('hzeroto/coevodagger', stars_data['repos'])
        self.assertIn('hexafuture/urai', stars_data['repos'])
        self.assertIn('williamlyh/interactiongym', stars_data['repos'])

    def test_reading_entry_star_normalization_and_logo_fallback(self):
        links = BeautifulSoup(
            '<a href="https://rle-bench.github.io/">Project</a>'
            '<a href="https://github.com/RLE-Bench/RLE-Bench#-news">Code</a>',
            'html.parser',
        ).select('a')
        metadata = {
            'https://rle-bench.github.io/': {
                'date': '2026-09-14',
                'institutions': [
                    {'name': 'No Logo', 'logo': None, 'url': 'https://example.com/1'},
                    {'name': 'No URL', 'logo': 'institutions/a.png', 'url': None},
                    {'name': 'Inst A', 'logo': 'institutions/a.png', 'url': 'https://example.com/a'},
                    {'name': 'Inst A Dup', 'logo': 'institutions/a.png', 'url': 'https://example.com/a2'},
                    {'name': 'Inst B', 'logo': 'institutions/b.png', 'url': 'https://example.com/b'},
                    {'name': 'Inst C', 'logo': 'institutions/c.png', 'url': 'https://example.com/c'},
                ],
                'topics': ['manipulation'],
            }
        }
        card = BeautifulSoup(
            reading_entry('RLE-Bench', 'Desc', '2026-09-14', '', 'benchmarks', 0, links, {}, metadata),
            'html.parser',
        )
        self.assertEqual(
            card.select_one('.reading-stars')['data-stars-url'],
            'https://img.shields.io/github/stars/RLE-Bench/RLE-Bench.json',
        )
        self.assertEqual(
            [img['alt'] for img in card.select('.institution-logo img')],
            ['Inst A', 'Inst B'],
        )
        self.assertEqual(card.select_one('.reading-entry')['data-topics'], '["manipulation"]')
        self.assertEqual(github_repo('https://github.com/RLE-Bench/RLE-Bench.git?tab=readme#top'), 'RLE-Bench/RLE-Bench')


if __name__ == '__main__':
    unittest.main()
