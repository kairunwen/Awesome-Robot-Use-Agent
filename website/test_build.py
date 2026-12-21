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
        html = (OUT / 'index.html').read_text()
        page = BeautifulSoup(html, 'html.parser')
        # Video CDN rejects a localhost Referer; media requests must omit it.
        self.assertIsNotNone(page.select_one('meta[name="referrer"][content="no-referrer"]'))
        self.assertEqual(len(page.select('.entry')), total)
        guide_image = page.select_one("#getting-started .guide-visual img")
        self.assertEqual(guide_image["src"], "assets/previews/robot-use-overview.png")
        self.assertEqual((OUT / guide_image["src"]).read_bytes(), (ROOT / guide_image["src"]).read_bytes())
        cucumber = page.select_one('.demo-card img[src="assets/demos/box2ai-cucumber-peeling.jpg"]')
        self.assertIsNotNone(cucumber)
        self.assertTrue((OUT / cucumber['src']).is_file())
        self.assertIsNone(page.select_one('.system-comparison'))
        self.assertFalse(any('⭐' in title.get_text() for title in page.select('#papers .reading-title')))
        starred = [entry.select_one('.reading-title').get_text() for entry in page.select('#papers .entry') if '⭐' in entry.select_one('.reading-publication').get_text()]
        self.assertEqual({title.split(':')[0] for title in starred}, {'ASPIRE', 'ENPIRE', 'CaP-X', 'Code as Policies'})
        self.assertIsNotNone(page.find(id='models--frameworks'))
        bibtex = re.search(r'```bibtex\n(.*?)```', (ROOT / 'README.md').read_text(), re.S).group(1)
        code = page.select_one('#citation code.language-bibtex')
        self.assertEqual(code.get_text(), bibtex)
        self.assertFalse(code.select('span[style]'))
        self.assertIn('Awesome Computer Use Agent', page.select_one('#acknowledgements').get_text())
        source = load_source()
        raw_readme = (ROOT / 'README.md').read_text()
        self.assertLess(len((ROOT / 'README.md').read_bytes()), 512_000)
        details_path = ROOT / 'docs' / 'details.json'
        self.assertTrue(details_path.is_file())
        details_data = json.loads(details_path.read_text(encoding='utf-8'))
        self.assertGreaterEqual(len(details_data.get('papers', {})), 456)
        self.assertGreaterEqual(len(details_data.get('benchmarks', {})), 107)
        self.assertGreaterEqual(len(details_data.get('datasets', {})), 4)
        self.assertEqual(len(re.findall(r'img\.shields\.io/github/stars/', raw_readme)), 1)
        demos_path = ROOT / 'docs' / 'social-demos.md'
        self.assertTrue(demos_path.is_file())
        demos_text = demos_path.read_text()
        demos_dom = BeautifulSoup(MarkdownIt('commonmark').enable('table').render(demos_text), 'html.parser')
        self.assertEqual(len(demos_dom.select('.demo-gallery-card')), 62)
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

        self.assertIn(f'/badge/Resources-{total}-', source)
        self.assertIn(f'/badge/Demo-{len(page.select(".entry[data-demo]"))}-', source)
        projects = source.split('## Projects\n', 1)[1].split('\n## ', 1)[0]
        project_source = read_readme(projects)
        self.assertEqual(len(page.select('#projects .entry')), len(project_source.select('tbody tr')))
        self.assertEqual([(h.name, h.get_text()) for h in page.select('#projects h3, #projects h4:not(.demo-title), #projects h5')], [
            ('h3', 'Open Source'), ('h4', 'Systems & Frameworks'),
            ('h4', 'Environment & Sandbox'), ('h4', 'Tools & Utilities'),
            ('h3', 'Social Demos'),
        ])
        self.assertEqual([h.get_text() for h in page.select('.group-heading h2')], ['Articles', 'Papers', 'Projects', 'Datasets', 'Benchmarks', 'Learning Resources', 'Blogs', 'Related Links'])
        self.assertEqual([h.get_text() for h in page.select('#papers h3')], ['Surveys', 'Methods & Frameworks', 'Dataset Papers', 'Benchmarks'])
        self.assertIsNotNone(page.select_one('#papers h3#benchmarks'))
        self.assertIsNotNone(page.select_one('section#benchmarks-1'))
        self.assertIsNotNone(page.select_one('[data-filter="learning-resources"]'))
        self.assertEqual(len(page.select('#learning-resources .entry')), 7)
        self.assertEqual(len(page.select('#learning-resources img[alt="YouTube"]')), 6)
        self.assertEqual([a['href'] for a in page.select('#learning-resources .entry strong a')], ['https://wangjingbo1219.github.io/agentic_robotics_lecture/', 'https://www.youtube.com/watch?v=SuZwqlS-weA', 'https://www.youtube.com/watch?v=Hco-tpjsEuc', 'https://www.youtube.com/watch?v=9YioJzz0tpk', 'https://www.youtube.com/playlist?list=PLPRcF5HR02_U', 'https://www.youtube.com/playlist?list=PLSN0qpDfUvTM', 'https://www.youtube.com/watch?v=6YnLB0XbTnI'])
        self.assertEqual([e['data-date'] for e in page.select('#learning-resources .entry')], ['2026-12-08', '2026-11-12', '2026-10-10', '2025-02-08', '2026-09-23', '2026-09-08', '2026-08-03'])
        self.assertTrue(all(item.find('a', href=True).find('img', alt='YouTube') for item in page.select('#learning-resources .entry') if 'youtube.com' in item.select_one('strong a')['href']))
        self.assertTrue(all(img.get('align') == 'texttop' for img in page.select('#learning-resources img[alt="YouTube"]')))
        self.assertLess(source.index('\n## Benchmarks\n'), source.index('\n## Learning Resources\n'))
        self.assertLess(source.index('\n## Learning Resources\n'), source.index('\n## 🤝 Contributing\n'))
        self.assertLess(source.index('\n## Learning Resources\n'), source.index('\n## Blogs\n'))
        self.assertLess(source.index('\n## Blogs\n'), source.index('\n## Related Links\n'))
        self.assertIsNotNone(page.select_one('[data-filter="blogs"]'))
        self.assertEqual(len(page.select('#blogs .entry')), 8)
        self.assertEqual([a['href'] for a in page.select('#blogs .entry strong a')], [
            'https://x.com/YusenTheBot/status/2133100146108006495',
            'https://x.com/YusenTheBot/status/2131324410074480797',
            'https://x.com/JacklouisP/status/2130329499149451609',
            'https://x.com/bingao_chen/status/2130295900228784160',
            'https://x.com/ShuoYangAIR/status/2129968746865521130',
            'https://kevin.substack.com/p/agentic-robotics-is-behind-schedule',
            'https://x.com/MarilynLiu97/status/2128681942363304107',
            'https://yifank.github.io/post-astra-robotics/',
        ])
        self.assertEqual([e['data-date'] for e in page.select('#blogs .entry')], [
            '2026-12-16', '2026-12-11', '2026-12-08', '2026-12-08', '2026-12-07', '2026-12-04', '2026-12-04', '2026-11-12',
        ])
        self.assertIsNotNone(page.select_one('#blogs a[href="https://yusenthebot.github.io/blog/posts/from-computer-use-to-robot-use/"]'))
        self.assertIsNotNone(page.select_one('#blogs a[href="https://yusenthebot.github.io/blog/posts/agentic-robot-evolution/"]'))
        self.assertIsNotNone(page.select_one('#blogs a[href="https://x.com/kvablack/status/2128919996499972173"]'))
        self.assertIsNotNone(page.select_one('#blogs a[href="https://x.com/kyiiiifan/status/2122389760903659532"]'))
        self.assertIsNotNone(page.select_one('#related-links a[href="https://jiafei1224.github.io/top10robotlearning2026.github.io/#agentic-robotics"]'))
        self.assertIsNotNone(page.select_one('#related-links a[href="https://github.com/YanjieZe/awesome-agentic-robotics"]'))
        self.assertIsNotNone(page.select_one('#related-links a[href="https://github.com/LambdaHumanoid/Awesome-skydive-robotics"]'))
        for ident, count in [('articles', 10), ('papers', 477), ('datasets', 5), ('benchmarks-1', 107)]:
            self.assertEqual(len(page.select(f'#{ident} .entry')), count)
        self.assertNotIn('Closed-source multimodal model families', page.select_one('#projects').get_text())
        disclosures = page.select('#projects details.project-group')
        self.assertEqual([len(d.select('.entry')) for d in disclosures], [37, 20, 42, 62])
        self.assertEqual([d.has_attr('open') for d in disclosures], [False, False, False, True])
        ruaboard = disclosures[2].find('a', href='https://github.com/Agentic-Intelligence-Lab/ruaboard').find_parent(class_='entry')
        self.assertIn('RUABoard', ruaboard.get_text())
        self.assertIsNotNone(ruaboard.find('a', href='https://pypi.org/project/ruaboard/'))
        forma = disclosures[2].find('a', href='https://github.com/wrong-nebula/forma').find_parent(class_='entry')
        self.assertIn('Forma', forma.get_text())
        self.assertIsNotNone(forma.find('a', href='https://github.com/wrong-nebula/forma/blob/main/docs/how-to/connect-ai-agents.md'))
        self.assertIsNotNone(forma.find('a', href='https://github.com/wrong-nebula/forma/blob/main/SKILL.md'))
        policy_eval = disclosures[2].find("a", href="https://github.com/anonymous-report-421/eval-of-gpt-6-astra-as-policy").find_parent(class_="entry")
        self.assertIn("10 RoboDojo tasks", policy_eval.get_text())
        self.assertIsNotNone(policy_eval.find("a", href="https://github.com/anonymous-report-421/eval-of-gpt-6-astra-as-policy/tree/main/public_results"))
        mjwarp = disclosures[2].find('a', href='https://github.com/google-deepmind/mujoco_warp').find_parent(class_='entry')
        self.assertIn('MuJoCo Warp (MJWarp)', mjwarp.get_text())
        self.assertIsNotNone(mjwarp.find('a', href='https://mujoco.readthedocs.io/en/latest/mjwarp/index.html'))
        self.assertIsNotNone(mjwarp.find('a', href='https://pypi.org/project/mujoco-warp/'))
        self.assertIsNotNone(mjwarp.find('a', href='https://google-deepmind.github.io/mujoco_warp/nightly/'))
        self.assertTrue(all(d.find('summary', recursive=False) for d in disclosures))
        self.assertEqual([d.select_one('summary > h4').get_text() for d in disclosures[:3]], ['Systems & Frameworks', 'Environment & Sandbox', 'Tools & Utilities'])
        kinex = disclosures[0].find('a', href='https://github.com/stacx-lab/kinex').find_parent(class_='entry')
        self.assertIn('Kinex', kinex.get_text())
        self.assertIsNotNone(kinex.find('a', href='https://stacx-lab.github.io/kinex/'))
        self.assertIsNotNone(kinex.find('a', href='https://stacx-lab.github.io/kinex/docs/'))
        self.assertIsNotNone(kinex.find('a', href='https://arxiv.org/abs/2612.12448'))
        aha3d = disclosures[1].find('a', href='https://github.com/KevinXu02/aha-3d').find_parent(class_='entry')
        self.assertIsNotNone(aha3d.find('a', href='https://arxiv.org/abs/2612.15487'))
        rax = disclosures[0].find('a', href='https://github.com/robot-agent-exploration/rax').find_parent(class_='entry')
        self.assertIn('RAX', rax.get_text())
        self.assertIsNotNone(rax.find('a', href='https://arxiv.org/abs/2610.22496'))
        self.assertIsNotNone(rax.find('a', href='https://robot-agent-exploration.com/rax.pdf'))
        cleanrua = disclosures[0].find('a', href='https://github.com/Agentic-Intelligence-Lab/CleanRUA').find_parent(class_='entry')
        self.assertIn('CleanRUA', cleanrua.get_text())
        self.assertIsNotNone(cleanrua.find('a', href='https://agentic-intelligence-lab.org/CleanRUA/'))
        self.assertIsNotNone(cleanrua.find('a', href='https://github.com/Agentic-Intelligence-Lab/CleanRUA/blob/main/docs/evaluation.md'))
        luban = disclosures[0].find('a', href='https://github.com/Luban-Agents/Luban').find_parent(class_='entry')
        self.assertIn('Luban', luban.get_text())
        self.assertIsNotNone(luban.find('a', href='https://liutong-luban-project.netlify.app/'))
        self.assertIsNotNone(luban.find('a', href='https://github.com/Luban-Agents/Luban/blob/main/docs/README.md'))
        self.assertEqual(luban.select_one('.project-stars')['data-stars-url'], 'https://img.shields.io/github/stars/Luban-Agents/Luban.json')
        real2gym = disclosures[2].find('a', href='https://github.com/real2gym/Real2Gym').find_parent(class_='entry')
        self.assertEqual(
            [el['data-stars-url'] for el in real2gym.select('.project-stars[data-stars-url]')],
            ['https://img.shields.io/github/stars/real2gym/Real2Gym.json', 'https://img.shields.io/github/stars/real2gym/R2G_Agent.json'],
        )
        self.assertEqual(len(page.select('#projects .project-stars[data-stars-url]')), 100)
        robodive = disclosures[0].find('a', href='https://github.com/OpenDCAI/Robodive').find_parent(class_='entry')
        self.assertIn('Robodive', robodive.get_text())
        desk_harness = disclosures[0].find('a', href='https://github.com/NikeSong/desk-harness').find_parent(class_='entry')
        self.assertIn('Desk Harness', desk_harness.get_text())
        plumb = disclosures[2].find('a', href='https://github.com/leejy2006/plumb').find_parent(class_='entry')
        self.assertIn('PLUMB', plumb.get_text())
        anydive = disclosures[0].find('a', href='https://github.com/jd-opensource/AnyDive').find_parent(class_='entry')
        self.assertIn('AnyDive', anydive.get_text())
        bart = disclosures[0].find('a', href='https://github.com/BerkeleyAutomation/Berkeley-Agentic-Robotics-Toolkit').find_parent(class_='entry')
        self.assertIn('BART', bart.get_text())
        ora = disclosures[0].find('a', href='https://github.com/fast-rua/ORA').find_parent(class_='entry')
        self.assertIsNotNone(ora.find('a', href='https://fastrua.ai/blog/2026-11-code-mode/'))
        robotune = disclosures[2].find('a', href='https://github.com/Black-AI-Inc/robotune').find_parent(class_='entry')
        self.assertIn('robotune', robotune.get_text())
        sage = disclosures[1].find('a', href='https://github.com/NVlabs/sage').find_parent(class_='entry')
        self.assertIn('SAGE', sage.get_text())
        self.assertIsNotNone(sage.find('a', href='https://arxiv.org/abs/2602.10116'))
        self.assertIsNotNone(sage.find('a', href='https://research.nvidia.com/labs/cosmos-lab/sage/'))
        self.assertIsNotNone(sage.find('a', href='https://huggingface.co/datasets/nvidia/SAGE-10k'))
        self.assertEqual(sage.select_one('.project-stars')['data-stars-url'], 'https://img.shields.io/github/stars/NVlabs/sage.json')
        self.assertFalse(page.select('#projects img[src*="img.shields.io/github/stars/"]'))
        pirua = disclosures[0].find('a', href='https://github.com/hku-sail/Pi-RUA').find_parent(class_='entry')
        self.assertIn('Pi-RUA', pirua.get_text())
        self.assertIsNotNone(pirua.find('a', href='https://hku-sail.github.io/Pi-RUA/'))
        olympicbench = disclosures[1].find('a', href='https://github.com/AgentExams/OlympicBench').find_parent(class_='entry')
        self.assertIn('OlympicBench', olympicbench.get_text())
        self.assertIsNotNone(olympicbench.find('a', href='https://olympicbench.com'))
        embodied_osworld = disclosures[1].find('a', href='https://github.com/enkerewpo/EmbodiedOSWorld').find_parent(class_='entry')
        self.assertIn('EmbodiedOSWorld', embodied_osworld.get_text())
        self.assertIsNotNone(embodied_osworld.find('a', href='https://embodiedos.world/'))
        ruainfer = disclosures[2].find('a', href='https://github.com/RLinf/RUAInfer').find_parent(class_='entry')
        self.assertIn('RUAInfer', ruainfer.get_text())
        self.assertIsNotNone(ruainfer.find('a', href='https://rlinf.github.io/RUAInfer/en/'))
        rlark = disclosures[2].find('a', href='https://github.com/RLinf/RLark').find_parent(class_='entry')
        self.assertIn('RLark', rlark.get_text())
        self.assertIsNotNone(rlark.find('a', href='https://rlark.readthedocs.io/en/latest/'))
        hitool = disclosures[2].find('a', href='https://github.com/humanoidintelligence/hiTool').find_parent(class_='entry')
        self.assertIn('hiTool', hitool.get_text())
        self.assertIsNotNone(hitool.find('a', href='https://pypi.org/project/hitool/'))
        self.assertNotRegex(page.select_one('#projects').get_text(), r'Browse \d+ resources')
        self.assertEqual(len(page.select('#projects .demo-card')), 62)
        self.assertEqual(len(page.select('#benchmarks-1 .reading-cover img')), 106)
        self.assertEqual(len(page.select('#benchmarks-1 .reading-entry')), 107)
        self.assertIsNotNone(page.select_one('#benchmarks-1 .reading-entry a[href="https://arxiv.org/abs/2612.31228"]'))
        self.assertIsNotNone(page.select_one('#benchmarks-1 .reading-entry a[href="https://arxiv.org/abs/2612.30665"]'))
        self.assertIsNotNone(page.select_one('#benchmarks-1 .reading-entry a[href="https://arxiv.org/abs/2612.30279"]'))
        self.assertIsNotNone(page.select_one('#benchmarks-1 .reading-entry a[href="https://arxiv.org/abs/2612.30271"]'))
        self.assertIsNotNone(page.select_one('#benchmarks-1 .reading-entry a[href="https://arxiv.org/abs/2612.30012"]'))
        self.assertIsNotNone(page.select_one('#benchmarks-1 .reading-entry a[href="https://arxiv.org/abs/2612.28978"]'))
        self.assertIsNotNone(page.select_one('#benchmarks-1 .reading-entry a[href="https://arxiv.org/abs/2612.25847"]'))
        self.assertIsNotNone(page.select_one('#benchmarks-1 .reading-entry a[href="https://arxiv.org/abs/2612.25045"]'))
        self.assertIsNotNone(page.select_one('#benchmarks-1 .reading-entry a[href="https://arxiv.org/abs/2612.25287"]'))
        self.assertIsNotNone(page.select_one('#benchmarks-1 .reading-entry a[href="https://arxiv.org/abs/2612.28817"]'))
        self.assertIsNotNone(page.select_one('#benchmarks-1 .reading-entry a[href="https://arxiv.org/abs/2612.29393"]'))
        self.assertIsNotNone(page.select_one('#benchmarks-1 .reading-entry a[href="https://vegetabledogzy.github.io/robo-panda/bench.html"]'))
        self.assertIsNotNone(page.select_one('#benchmarks-1 .reading-entry a[href="https://embodied-olympics.embodied-first-exam.ai/"]'))
        self.assertIsNotNone(page.select_one('#benchmarks-1 .reading-entry a[href="https://arxiv.org/abs/2612.15352"]'))
        self.assertIsNotNone(page.select_one('#benchmarks-1 .reading-entry a[href="https://arxiv.org/abs/2610.24587"]'))
        self.assertIsNotNone(page.select_one('#papers .reading-entry a[href="https://arxiv.org/abs/2609.39207"]'))
        self.assertIsNotNone(page.select_one('#benchmarks-1 .reading-entry a[href="https://robouse.ai/hub/leaderboard/"]'))
        roboshift = page.select_one('#benchmarks-1 .reading-entry a[href="https://github.com/cyanseek/RoboShift/blob/v0.2.0/docs/RoboShift.pdf"]').find_parent(class_='reading-entry')
        self.assertEqual(roboshift['data-date'], '2026-12-16')
        self.assertIsNotNone(roboshift.select_one('.reading-links a[href="https://cyanseek.github.io/RoboShift/"]'))
        self.assertIsNotNone(roboshift.select_one('.reading-resources a[href="https://github.com/cyanseek/RoboShift"]'))
        self.assertFalse(page.select('#benchmarks-1 .preview-table'))
        badge_defs = '\n'.join(re.findall(r'^\[b[a-z0-9]+\]: .+$', source, re.M))
        benchmark_source = read_readme(source.rsplit('## Benchmarks\n', 1)[1].split('\n## ', 1)[0] + '\n\n' + badge_defs)
        for index, row in enumerate(benchmark_source.select('tbody tr')):
            card = page.select_one(f'#benchmarks-1-entry-{index}')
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
        for section in ('papers', 'benchmarks-1'):
            cards = page.select(f'#{section} .reading-entry')
            dates = [(c['data-date'] + '-01-01')[:10] if c['data-date'] else '' for c in cards]
            self.assertEqual(dates, sorted(dates, reverse=True))
            self.assertEqual([b.get_text() for b in page.select(f'#{section} [data-reading-sort]')], ['Newest', 'Most stars', 'Most cited'])
        self.assertFalse(page.select('#papers .preview-table'))
        self.assertEqual(len(page.select('#papers .reading-entry')), 477)
        aurorua = page.select_one('#papers .reading-entry a[href="https://arxiv.org/abs/2612.31345"]').find_parent(class_='reading-entry')
        self.assertIn('AuroRUA', aurorua.get_text())
        dexskydive = page.select_one('#papers .reading-entry a[href="https://arxiv.org/abs/2612.30130"]').find_parent(class_='reading-entry')
        self.assertIn('DexSkydive', dexskydive.get_text())
        aerodive = page.select_one('#papers .reading-entry a[href="https://arxiv.org/abs/2612.30655"]').find_parent(class_='reading-entry')
        self.assertIsNotNone(aerodive.select_one('.reading-resources a[href="https://github.com/Admire-ljb/AeroDive"]'))
        guava = page.select_one('#papers .reading-entry a[href="https://arxiv.org/abs/2606.18363"]').find_parent(class_='reading-entry')
        self.assertIsNotNone(guava.select_one('.reading-resources a[href="https://github.com/hdacnw/guava-release"]'))
        adc = page.select_one('#papers .reading-entry a[href="https://arxiv.org/abs/2612.06252"]').find_parent(class_='reading-entry')
        self.assertIsNotNone(adc.select_one('.reading-resources a[href="https://github.com/YolandaXZhu/agentic-data-curation"]'))
        worldrua = page.select_one('#papers .reading-entry a[href="https://arxiv.org/abs/2612.29099"]').find_parent(class_='reading-entry')
        self.assertIn('HERON-WorldRUA-Preview', worldrua.get_text())
        nativerua = page.select_one('#papers .reading-entry a[href="https://arxiv.org/abs/2612.28879"]').find_parent(class_='reading-entry')
        self.assertIsNotNone(nativerua.select_one('.reading-resources a[href="https://github.com/WZDTHU/NativeRUA"]'))
        xr_harness = page.select_one('#papers .reading-entry a[href="https://arxiv.org/abs/2612.26417"]').find_parent(class_='reading-entry')
        self.assertIsNotNone(xr_harness.select_one('.reading-resources a[href="https://github.com/X-Square-Robot/xr-harness"]'))
        supersonic = page.select_one('#papers .reading-entry a[href="https://nvlabs.github.io/SuperSONIC/SuperSONIC_v0.pdf"]').find_parent(class_='reading-entry')
        self.assertIn('SuperSONIC', supersonic.get_text())
        auto_insert = page.select_one('#papers .reading-entry a[href="https://arxiv.org/abs/2612.22108"]').find_parent(class_='reading-entry')
        self.assertIsNotNone(auto_insert.select_one('.reading-resources a[href="https://github.com/dexmal/Auto-Insert"]'))
        robota_rsi = page.select_one('#papers .reading-entry a[href="https://arxiv.org/abs/2612.13193"]').find_parent(class_='reading-entry')
        self.assertIsNotNone(robota_rsi.select_one('.reading-resources a[href="https://github.com/robota-ai/robota"]'))
        lento = page.select_one('#papers .reading-entry a[href="https://arxiv.org/abs/2612.18627"]').find_parent(class_='reading-entry')
        self.assertIn('Lento 1.0', lento.get_text())
        self.assertIn('Tsinghua University', lento.select_one('.reading-meta').get_text())
        self.assertIsNotNone(lento.select_one('.reading-links a[href="https://lento-1.github.io/"]'))
        self.assertIsNotNone(lento.select_one('.reading-resources a[href="https://github.com/RLinf/RPent"]'))
        self.assertIsNotNone(lento.select_one('.reading-resources a[href="https://huggingface.co/RLinf/Lento-1.0"]'))
        spar = page.select_one('#papers .reading-entry a[href="https://arxiv.org/abs/2612.22941"]').find_parent(class_='reading-entry')
        self.assertIn('SPAR: Scaling Native Robot Control in Foundation Models', spar.get_text())
        self.assertIn('Meituan Robotics', spar.select_one('.reading-meta').get_text())
        self.assertIn('ArXiv 2026', spar.select_one('.reading-publication').get_text())
        self.assertIsNotNone(spar.select_one('.reading-links a[href="https://manyuan97.github.io/spar/"]'))
        self.assertIsNotNone(spar.select_one('.reading-resources a[href="https://github.com/manyuan97/spar"]'))
        self.assertIsNotNone(spar.select_one('.reading-resources a[href="https://huggingface.co/datasets/manyuan97/SPAR-CPT-RoboDesk"]'))
        self.assertIsNotNone(spar.select_one('.reading-resources a[href="https://huggingface.co/collections/manyuan97/spar"]'))
        atom_harness = page.select_one('#papers .reading-entry a[href="https://arxiv.org/abs/2612.22959"]').find_parent(class_='reading-entry')
        self.assertIn('AtomHarness', atom_harness.get_text())
        self.assertIsNotNone(atom_harness.select_one('.reading-links a[href="https://bwr-hhh.github.io/AtomHarness/"]'))
        self.assertIsNotNone(atom_harness.select_one('.reading-resources a[href="https://github.com/BWR-hhh/AtomHarness"]'))
        turborua = page.select_one('#papers .reading-entry a[href="https://arxiv.org/abs/2612.21840"]').find_parent(class_='reading-entry')
        self.assertIn('TurboRUA', turborua.get_text())
        self.assertIn('Shanghai Jiao Tong University', turborua.select_one('.reading-meta').get_text())
        self.assertIsNotNone(turborua.select_one('.reading-links a[href="https://littleor.github.io/TurboRUA"]'))
        self.assertIsNotNone(turborua.select_one('.reading-resources a[href="https://github.com/Littleor/TurboRUA"]'))
        self.assertIsNotNone(turborua.select_one('.reading-resources a[href="https://huggingface.co/collections/336labs/turborua"]'))
        star_robo_eval = page.select_one('#papers .reading-entry a[href="https://arxiv.org/abs/2612.17522"]').find_parent(class_='reading-entry')
        self.assertIn('starRoboEval', star_robo_eval.get_text())
        self.assertIsNotNone(star_robo_eval.select_one('.reading-links a[href="https://starvla.github.io/blogs/starRoboEval/"]'))
        self.assertIsNotNone(star_robo_eval.select_one('.reading-resources a[href="https://github.com/starVLA/starRoboEval"]'))
        svg_manip = page.select_one('#papers .reading-entry a[href="https://zhangcxlvii.github.io/robot-manipulation-without-visual-tokens/assets/Robot_Manipulation_without_Visual_Tokens_git.pdf"]').find_parent(class_='reading-entry')
        self.assertIn('Robot Manipulation without Visual Tokens', svg_manip.get_text())
        self.assertIn('Chinese University of Hong Kong, Shenzhen', svg_manip.select_one('.reading-meta').get_text())
        self.assertIn('Peking University', svg_manip.select_one('.reading-meta').get_text())
        self.assertIn('Preprint 2026', svg_manip.select_one('.reading-publication').get_text())
        self.assertIsNotNone(svg_manip.select_one('.reading-links a[href="https://zhangcxlvii.github.io/robot-manipulation-without-visual-tokens/"]'))
        cario = page.select_one('#papers .reading-entry a[href="https://arxiv.org/abs/2612.10357"]').find_parent(class_='reading-entry')
        self.assertIn('CARIO: Coding Agents for Long-Horizon Mobile Manipulation', cario.get_text())
        self.assertEqual(cario['data-date'], '2026-12-07')
        self.assertIn('D-Star Robotics', cario.select_one('.reading-meta').get_text())
        self.assertIsNotNone(cario.select_one('.reading-links a[href="https://www.dstarai.com/cario/"]'))
        self.assertIsNotNone(cario.select_one('.reading-cover img'))
        self.assertIsNotNone(cario.select_one('.institution-logo img'))
        pyrua = page.select_one('#papers .reading-entry a[href="https://arxiv.org/abs/2612.17172"]').find_parent(class_='reading-entry')
        self.assertIn('PyRUA-Coder 1.0', pyrua.get_text())
        self.assertIsNotNone(pyrua.select_one('.reading-resources a[href="https://github.com/DAGroup-PKU/PyRUA-Lean/tree/Coder"]'))
        opensauce = page.select_one('#papers .reading-entry a[href="https://arxiv.org/abs/2612.17072"]').find_parent(class_='reading-entry')
        self.assertIn('(OpenSauce)', opensauce.select_one('.reading-title').get_text())
        self.assertIsNotNone(opensauce.select_one('.reading-links a[href="https://robot-opensauce.github.io/"]'))
        self.assertIsNotNone(opensauce.select_one('.reading-links a[href="https://robot-opensauce.com/"]'))
        simnetpp = page.select_one('#papers .reading-entry a[href="https://arxiv.org/abs/2612.13621"]').find_parent(class_='reading-entry')
        self.assertIn('SimNet++', simnetpp.get_text())
        self.assertIn('Technical University of Munich', simnetpp.select_one('.reading-meta').get_text())
        self.assertIsNotNone(simnetpp.select_one('.reading-links a[href="https://kaldir.vc.cit.tum.de/simnetpp/"]'))
        self.assertIsNotNone(simnetpp.select_one('.reading-resources a[href="https://github.com/quan-meng/simnetpp"]'))
        roboharness_p = page.select_one('#papers .reading-entry a[href="https://arxiv.org/abs/2610.14018"]').find_parent(class_='reading-entry')
        self.assertIsNotNone(roboharness_p.select_one('.reading-resources a[href="https://github.com/BinceQu/RoboHarness"]'))
        self.assertIsNotNone(roboharness_p.select_one('.reading-resources a[href="https://huggingface.co/BinceQu/robocoder-27b"]'))
        bennufork = page.select_one('#papers .reading-entry a[href="https://arxiv.org/abs/2612.07080"]').find_parent(class_='reading-entry')
        self.assertIsNotNone(bennufork.select_one('.reading-resources a[href="https://github.com/Embodion/BennuFork"]'))
        cleo = page.select_one('#papers .reading-entry a[href="https://arxiv.org/abs/2612.07934"]').find_parent(class_='reading-entry')
        self.assertIsNotNone(cleo.select_one('.reading-cover img[src="previews/cleo.jpg"]'))
        self.assertIsNotNone(cleo.select_one('.reading-links a[href="https://cleo.blog/"]'))
        pass_critic = page.select_one('#papers .reading-entry a[href="https://arxiv.org/abs/2612.05317"]').find_parent(class_='reading-entry')
        self.assertIn('AAAI 2027', pass_critic.select_one('.reading-publication').get_text())
        self.assertIsNotNone(pass_critic.select_one('.reading-resources a[href="https://github.com/dreamkeeperhu/Pass-Critic"]'))
        embodied_evo = page.select_one('#papers .reading-entry a[href="https://arxiv.org/abs/2610.18867"]').find_parent(class_='reading-entry')
        self.assertIn('EmbodiedEvo: Self-Evolving Coding Agent For Physical Intelligence', embodied_evo.get_text())
        self.assertIsNotNone(embodied_evo.select_one('.reading-cover img[src="https://raw.githubusercontent.com/Einsia/EmbodiedEvo/main/docs/images/embodiedevo-hero.png"]'))
        self.assertIsNotNone(embodied_evo.select_one('.reading-resources a[href="https://github.com/Einsia/EmbodiedEvo"]'))
        self.assertIsNotNone(embodied_evo.select_one('.reading-links a[href="https://lab.einsia.ai/embodiedevo/"]'))
        agentic_rsr = page.select_one('#papers .reading-entry a[href="https://arxiv.org/abs/2610.10479"]').find_parent(class_='reading-entry')
        self.assertIn('Agentic RSR: Real-to-Sim-to-Real', agentic_rsr.get_text())
        self.assertIsNotNone(agentic_rsr.select_one('.reading-cover img[src="https://agentic-rsr.github.io/assets/overview.png"]'))
        self.assertIsNotNone(agentic_rsr.select_one('.reading-resources a[href="https://github.com/HY-LiYihan/agentic_rsr"]'))
        agentic_robots = page.select_one('#papers .reading-entry a[href="https://arxiv.org/abs/2610.20442"]').find_parent(class_='reading-entry')
        self.assertIn('Towards Agentic Robots: Model, Data, Environment, and Harness', agentic_robots.get_text())
        self.assertIsNotNone(agentic_robots.find('a', href='https://github.com/chonghanqin/Awesome-Agentic-Robots'))
        x_harness = page.select_one('#papers .reading-entry a[href="https://arxiv.org/abs/2611.34778"]').find_parent(class_='reading-entry')
        self.assertIsNotNone(x_harness.select_one('.reading-links a[href="https://google-research.github.io/x-as-policies/"]'))
        self.assertIsNotNone(x_harness.select_one('.reading-resources a[href="https://github.com/google-research/x-as-policies"]'))
        self.assertIsNotNone(x_harness.select_one('.reading-resources a[href="https://huggingface.co/datasets/yuxianglai117/x-as-policies"]'))
        self.assertEqual(len(page.select('#articles .reading-entry')), 10)
        self.assertIsNotNone(page.select_one('#articles .reading-entry a[href="https://yliangwu.github.io/agents-for-dexterous-hands/en.html"]'))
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
                self.assertTrue((OUT / image['src']).is_file())
            if card['data-date']:
                meta = card.select_one('.reading-meta')
                self.assertEqual(meta.find().name, 'time')
                self.assertEqual(meta.find()['datetime'], card['data-date'])
            for logo in card.select('.institution-logo img'):
                self.assertTrue(logo['alt'])
                self.assertTrue((OUT / logo['src']).is_file())
        cap = page.select_one('.reading-title a[href="https://arxiv.org/abs/2209.07753"]').find_parent('article')
        self.assertEqual(cap['data-date'], '2022-09-16')
        self.assertIn('Jacky Liang, Wenlong Huang, Fei Xia, +5 authors', cap.select_one('.reading-meta').get_text())
        self.assertIn('Robotics at Google', cap.select_one('.reading-meta').get_text())
        self.assertIn('Andy Zeng', cap.select_one('.reading-details').get_text())
        self.assertEqual(cap.select_one('.reading-publication dd').get_text(), 'ICRA 2023 · ⭐')
        for card in page.select('#papers .reading-entry, #benchmarks-1 .reading-entry'):
            publication = card.select_one('.reading-details .reading-publication dd')
            self.assertIsNotNone(publication)
            self.assertIsNotNone(publication.select_one('a[href]'))
            self.assertRegex(publication.get_text(), r'20\d{2}')
        embodied = [c.select_one('.reading-publication').get_text(' ', strip=True) for c in page.select('.reading-entry') if c.select_one('[data-citation-id="ARXIV:2502.09560"]')]
        self.assertEqual(embodied, ['Publication ICML 2025'] * 2)
        # Thumbnail destinations do not replace visible paper/project badges.
        compact = BeautifulSoup(MarkdownIt('commonmark').enable('table').render(source), 'html.parser')
        self.assertNotRegex(compact.get_text(), r'\]\[[a-z][a-z0-9]{1,2}\]')
        for name in ('EmbodiedBench', 'Embodied Agent Interface (EAI)'):
            row = compact.find('strong', string=name).find_parent('tr')
            badges = row.select('img[src*="img.shields.io"]')
            labels = {img['alt'] for img in badges}
            self.assertTrue({'Paper', 'Project', 'Data'} <= labels, name)
            self.assertEqual(badges[0]['alt'], 'Paper')
        for arxiv_id in ('2502.09560', '2410.07166'):
            card = page.select_one(f'#benchmarks-1 [data-citation-id="ARXIV:{arxiv_id}"]').find_parent('article')
            self.assertIsNotNone(card.select_one('.reading-links a[href*="github.io"]'))
            self.assertIsNotNone(card.select_one('a[href*="huggingface.co"]'))
        show_harness = page.select_one('#papers [data-citation-id="ARXIV:2609.10522"]').find_parent('article')
        self.assertNotIn('Show-Harness Data', page.select_one('#papers').get_text())
        dataset = next(e for e in page.select('#datasets .entry') if e.select_one('.entry-title').get_text() == 'Show-Harness Data')
        self.assertEqual(dataset.select_one('.entry-title').get_text(), 'Show-Harness Data')
        self.assertNotIn('Guava-Agent-4B training data', page.select_one('#papers').get_text())
        guava_data = next(e for e in page.select('#datasets .entry') if e.select_one('.entry-title').get_text() == 'Guava-Agent-4B training data')
        self.assertEqual(guava_data['data-date'], '2026-06-16')
        self.assertEqual({a['href'] for a in guava_data.select('a[href]')}, {'https://arxiv.org/abs/2606.18363', 'https://guava-harness.github.io/', 'https://arxiv.org/html/2606.18363v1#A1'})
        self.assertIsNotNone(dataset.select_one('a[href="https://huggingface.co/datasets/showlab/Show-Harness-Data"]'))
        survey_pdf = page.select_one('.reading-links a[href="https://arxiv.org/pdf/2610.30108"]')
        self.assertEqual(survey_pdf.get_text(), 'PDF')
        self.assertIn('ArXiv 2026', show_harness.select_one('.reading-publication').get_text())
        self.assertEqual(show_harness.get_text().count(show_harness.select_one('.reading-description').get_text()), 1)
        self.assertIsNone(show_harness.select_one('.reading-details details'))
        self.assertNotIn('not independently deployed here', show_harness.get_text())
        self.assertIn('GUMI demonstration collection', show_harness.get_text())
        self.assertIn('documented dependencies and site configuration', show_harness.get_text())
        for publication in page.select('.reading-publication'):
            self.assertNotRegex(publication.get_text(), r'(?i)unverified|not verified|not independently verified|maintainer|no conference or journal')
        self.assertIn('Extended version: Autonomous Robots · 2023', html)
        # Paper/project/code links stay outside the disclosure; evidence stays inside.
        doremi = page.select_one('.reading-title a[href="https://arxiv.org/abs/2307.00329"]').find_parent('article')
        self.assertEqual([a['href'] for a in doremi.select('.reading-links a')], [
            'https://arxiv.org/abs/2307.00329', 'https://sites.google.com/view/doremi-paper',
            'https://arxiv.org/pdf/2307.00329',
        ])
        self.assertNotIn('implementation availability is unverified', doremi.select_one('.reading-details').get_text())
        self.assertIn('disturbances or imperfect controllers', doremi.select_one('.reading-details').get_text())
        for field in page.select('.reading-details .entry-body > div > dt'):
            self.assertNotIn(field.get_text(), ['Paper', 'Code', 'Related links', 'Metadata source', 'Release date'])
        for row in page.select('.preview-entry'):
            self.assertEqual(len(row.find_all('td', recursive=False)), 5)
            self.assertTrue(row.select_one('td:first-child a img')['alt'])
            self.assertIsNotNone(row.select_one('details.entry-notes summary'))
        tool_tables = [t for t in project_source.select('table') if 'Deployment & evidence' in [h.get_text() for h in t.select('th')]]
        self.assertEqual(sum(len(t.select('tbody tr')) for t in tool_tables), 54)
        for table in tool_tables:
            self.assertEqual([h.get_text() for h in table.select('th')], ['Resource', 'Role', 'Interface', 'Deployment & evidence', 'Official source'])
            for row in table.select('tbody tr'):
                self.assertIsNotNone(row.find_all('td')[-1].select_one('a[href]'), 'Official source link missing')
        # Folded notes must remain searchable but never leak into card summaries.
        for item in page.select('details.entry'):
            for note in item.select('.entry-notes'):
                note_text = note.get_text(' ', strip=True)
                self.assertNotIn(note_text, item.select_one('.entry-description').get_text())
        show = show_harness
        self.assertEqual([a.find('span').get_text(strip=True) for a in show.select('.reading-resources a')], ['Data', 'Models', 'Code', 'Citation'])
        self.assertEqual([a['href'] for a in show.select('.reading-resources a')], [
            'https://huggingface.co/datasets/showlab/Show-Harness-Data',
            'https://huggingface.co/showlab/Show-Harness-VLMs',
            'https://github.com/showlab/Show-Harness',
            'https://arxiv.org/abs/2609.10522',
        ])
        self.assertFalse(page.select('.reading-resource.is-unlisted[href]'))
        self.assertEqual(len(page.select('#articles .reading-resources')), 10)
        self.assertNotIn('not independently deployed here', show.select_one('.entry-body').get_text())
        self.assertNotIn('not independently deployed here', show.select_one('.reading-description').get_text())
        source_demos = project_source.select('table:has(th:first-child)')
        source_demos = [t for t in source_demos if t.select_one('th').get_text() == 'Preview']
        cards = page.select('.demo-card')
        source_rows = [r for t in source_demos for r in t.select('tbody tr')]
        self.assertEqual(len(cards), len(source_rows))
        self.assertEqual(len(page.select('.demo-grid')), 3)
        outcomes = {
            '2101118049944543545': 'Evaluation',
            '2098427488787730636': 'Evaluation', '2096064315115839904': 'Evaluation',
            '2098103320208712049': 'Evaluation', '2098038921301311753': 'Evaluation',
            '2097999274025927156': 'Evaluation', '2097119396032569555': 'Evaluation',
            '2098118000499171340': 'Failure', '2097106221513720170': 'Recovery',
        }
        self.assertEqual(len(page.select('.demo-outcome')), len(outcomes))
        for card in cards:
            post = card.select_one('.demo-links a')['href'].split('/')[-1]
            badge = card.select_one('.demo-outcome')
            self.assertEqual(badge.get_text() if badge else None, outcomes.get(post))
            self.assertNotIn('Not specified', card.get_text())
            self.assertIsNone(card.select_one('.layout-outcome'))
        for post_id, scene in (
            ('2132690652102037679', 'real'),
            ('2099191606280863951', 'simulation'),
            ('2098813770730471827', 'simulation'),
        ):
            card = next(c for c in cards if post_id in str(c))
            self.assertIsNotNone(card.select_one('video source[src]'))
            self.assertNotIn('unverified', card.get_text().lower())
            self.assertTrue(card.select_one('.entry-notes').get_text(strip=True))
            self.assertEqual(card['data-demo'], scene)
        task_labels = set()
        for card in cards:
            labels = json.loads(card['data-tasks'])
            self.assertTrue(labels, 'Every demo needs task labels')
            self.assertTrue(set(tag.get_text() for tag in card.select('.demo-task')) <= set(labels))
            task_labels.update(labels)
        self.assertEqual(task_labels, {option['value'] for option in page.select('#demo-task option') if option['value'] != 'all'})
        self.assertEqual(len(page.select('.demo-card[data-demo-pinned="true"]')), 1)
        self.assertEqual(cards[0]['data-demo-pinned'], 'true')
        self.assertIn('2098427488787730636', str(cards[0]))
        for row, card in zip(source_rows, cards):
            cells = row.find_all('td', recursive=False)
            for link in row.select('a[href]'):
                self.assertIn(link['href'], str(card), 'A demo source link was lost')
            self.assertEqual(card['data-date'], cells[2].get_text(strip=True))
            self.assertIn(cells[0].find('img')['src'].replace('&', '&amp;'), str(card))
            for linkbar in cells[4].select('.layout-links'):
                linkbar.decompose()
            self.assertEqual(card.select_one('.entry-notes').get_text(), cells[4].select_one('.entry-notes').get_text())
            primary_links = {a['href'] for a in card.select('.demo-links a')}
            self.assertFalse(primary_links & {a['href'] for a in card.select('.entry-notes a')})
            self.assertNotIn(card.select_one('.entry-notes').get_text(), card.select_one('.demo-description').get_text())
            video = card.select_one('video')
            if video:
                self.assertEqual(video['preload'], 'none')
                self.assertTrue(video.has_attr('controls') and video.has_attr('playsinline'))
                self.assertFalse(video.has_attr('autoplay'))
                self.assertTrue(video['aria-label'])
            else:
                self.assertEqual(card.select_one('img')['loading'], 'lazy')
        self.assertEqual(len(page.select('.entry[data-demo]')), 62)
        self.assertEqual({e['data-demo'] for e in page.select('.entry[data-demo]')}, {'real', 'simulation', 'perception'})
        self.assertTrue(page.select('.entry[data-demo][data-code="true"]'))
        self.assertEqual({e['data-demo-intro'] for e in page.select('[data-demo-intro]')}, {'real', 'simulation', 'perception'})
        for table in project_source.select('table'):
            names = [r.find('strong').get_text() for r in table.select('tbody tr') if r.find('strong')]
            self.assertEqual(len(names), len(set(names)), 'Duplicate entry within a table')
        for img in page.select('.preview-entry img'):
            self.assertTrue(img['src'].startswith('https://'))
        self.assertIn('progress scores from 0 to 100 in 25-point increments', page.select_one('#benchmarks-1').get_text())
        self.assertIsNone(page.find(id='resource'))
        rendered_source = BeautifulSoup(MarkdownIt('commonmark').enable('table').render(source), 'html.parser')
        posts = {a['href'] for a in rendered_source.select('a[href^="https://x.com/"]')}
        for url in posts:
            self.assertIn(url, html)
        ids = [tag['id'] for tag in page.select('[id]')]
        self.assertEqual(len(ids), len(set(ids)), 'Duplicate HTML IDs')
        for link in page.select('a[href^="#"]'):
            self.assertIn(link['href'][1:], ids)
        for word in ('19/20', '2/20', 'non-blind'):
            self.assertIn(word, html)
        self.assertNotIn('better viewed on the', html.lower())
        self.assertNotIn('+1 authors', html)
        stationery = next(c for c in cards if 'StationeryBench' in c.get_text())
        self.assertIn('Pouring & pipetting', json.loads(stationery['data-tasks']))
        self.assertNotIn('localhost', html)
        self.assertNotIn('127.0.0.1', html)
        self.assertNotIn('star-history', html)
        for link in page.select('.reading-resources a[href^="https://github.com/"]'):
            if link.find('span').get_text(strip=True) != 'Code':
                continue
            repo = github_repo(link['href'])
            self.assertEqual(f'https://img.shields.io/github/stars/{repo}.json', link.select_one('.reading-stars')['data-stars-url'])
        rle_bench = page.select_one('#benchmarks-1 .reading-entry a[href="https://github.com/RLE-Bench/RLE-Bench"]').find_parent(class_='reading-entry')
        self.assertEqual(rle_bench['data-date'], '2026-09-14')
        self.assertIsNotNone(rle_bench.select_one('.reading-links a[href="https://arxiv.org/abs/2609.34210"]'))
        self.assertIn('ArXiv 2026', rle_bench.select_one('.reading-publication').get_text())
        self.assertEqual(rle_bench.select_one('.reading-stars')['data-stars-url'], 'https://img.shields.io/github/stars/RLE-Bench/RLE-Bench.json')
        omnibrain = page.select_one('#papers .reading-entry a[href="https://arxiv.org/abs/2610.36013"]').find_parent(class_='reading-entry')
        self.assertIn('OmniBrain-0', omnibrain.get_text())
        self.assertEqual(omnibrain['data-date'], '2026-10-20')
        self.assertIn('ArXiv 2026', omnibrain.select_one('.reading-publication').get_text())
        self.assertIsNotNone(omnibrain.select_one('.reading-links a[href="https://public-bots.github.io/OmniBrain-0/"]'))
        self.assertIsNone(omnibrain.select_one('.reading-resources a[href*="github.com"]'))
        roborsibench = page.select_one('#papers .reading-entry a[href="https://arxiv.org/abs/2612.25122"]').find_parent(class_='reading-entry')
        self.assertIn('RoboRSIBench', roborsibench.get_text())
        self.assertIsNotNone(roborsibench.select_one('.reading-links a[href="https://scalelab-evolve.github.io/roborsibench.github.io/"]'))
        glancer = page.select_one('#papers .reading-entry a[href="https://arxiv.org/abs/2612.24607"]').find_parent(class_='reading-entry')
        self.assertIn('Glancer', glancer.get_text())
        self.assertIsNotNone(glancer.select_one('.reading-resources a[href="https://github.com/Jackie-Li-0228/Glancer"]'))
        self.assertIsNotNone(glancer.select_one('.reading-resources a[href="https://huggingface.co/datasets/AlexLi0228/Glancer-Anomaly-50K"]'))
        self.assertIsNotNone(glancer.select_one('.reading-resources a[href="https://huggingface.co/AlexLi0228/Glancer-4B"]'))
        hy_vlm = page.select_one('#papers .reading-entry a[href="https://arxiv.org/abs/2607.12894"]').find_parent(class_='reading-entry')
        self.assertIn('Hy-Embodied-VLM-1.0', hy_vlm.get_text())
        self.assertIsNotNone(hy_vlm.select_one('.reading-resources a[href="https://github.com/Tencent-Hunyuan/HY-Embodied"]'))
        self.assertIsNotNone(hy_vlm.select_one('.reading-resources a[href="https://huggingface.co/tencent/Hy-Embodied-VLM-1.0"]'))
        agentchord = page.select_one('#papers .reading-entry a[href="https://arxiv.org/abs/2605.11951"]').find_parent(class_='reading-entry')
        self.assertIn('AgentChord', agentchord.get_text())
        self.assertIn('RSS 2026', agentchord.select_one('.reading-publication').get_text())
        self.assertIsNotNone(agentchord.select_one('.reading-resources a[href="https://github.com/EDEM-AI/AgentChord"]'))
        worldolympiad = page.select_one('#papers .reading-entry a[href="https://arxiv.org/abs/2611.41757"]').find_parent(class_='reading-entry')
        self.assertIn('WorldOlympiad 2.0', worldolympiad.get_text())
        self.assertIsNotNone(worldolympiad.select_one('.reading-resources a[href="https://github.com/alibaba-damo-academy/WorldOlympiad/tree/v2"]'))
        self.assertEqual(worldolympiad.select_one('.reading-resources a[href="https://github.com/alibaba-damo-academy/WorldOlympiad/tree/v2"] .reading-stars')['data-stars-url'], 'https://img.shields.io/github/stars/alibaba-damo-academy/WorldOlympiad.json')
        self.assertIsNotNone(worldolympiad.select_one('.reading-resources a[href="https://huggingface.co/datasets/ziplab/WorldOlympiad2.0"]'))
        worldlines = page.select_one('#papers .reading-entry a[href="https://arxiv.org/abs/2606.18847"]').find_parent(class_='reading-entry')
        self.assertIn('WorldLines', worldlines.get_text())
        self.assertIn('EMNLP 2026', worldlines.select_one('.reading-publication').get_text())
        paper_2612_22199 = page.select_one('#papers .reading-entry a[href="https://arxiv.org/abs/2612.22199"]').find_parent(class_='reading-entry')
        self.assertEqual([img['alt'] for img in paper_2612_22199.select('.institution-logo img')], ['Tsinghua University', 'Southern University of Science and Technology'])
        paper_2612_16642 = page.select_one('#papers .reading-entry a[href="https://arxiv.org/abs/2612.16642"]').find_parent(class_='reading-entry')
        self.assertEqual([img['alt'] for img in paper_2612_16642.select('.institution-logo img')], ['Tianjin University', 'Northeastern University'])
        paper_2612_13810 = page.select_one('#papers .reading-entry a[href="https://arxiv.org/abs/2612.13810"]').find_parent(class_='reading-entry')
        self.assertEqual([img['alt'] for img in paper_2612_13810.select('.institution-logo img')], ['Tencent Robotics X'])
        self.assertTrue((OUT / 'stars.json').is_file())
        stars_data = json.loads((OUT / 'stars.json').read_text())
        self.assertEqual(stars_data['source'], 'GitHub')
        self.assertIn('rle-bench/rle-bench', stars_data['repos'])
        self.assertIn('luban-agents/luban', stars_data['repos'])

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
            }
        }
        card = BeautifulSoup(
            reading_entry('RLE-Bench', 'Desc', '2026-09-14', '', 'benchmarks-1', 0, links, {}, metadata),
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
        self.assertEqual(github_repo('https://github.com/RLE-Bench/RLE-Bench.git?tab=readme#top'), 'RLE-Bench/RLE-Bench')


if __name__ == '__main__':
    unittest.main()
