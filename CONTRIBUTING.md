# Contributing

Resources, corrections, broken-link reports, and website improvements are welcome.

**Just suggesting something?** [Open an issue](https://github.com/kairunwen/Awesome-Robot-Use-Agent/issues) with its **name, official link, and one sentence about its relevance**. No coding required.

**Making a pull request?** Fork the repository and follow these four steps.

## 1. Choose a section

We collect robot-use agents and resources that help build or evaluate them. Preprints and demos are welcome; there is no minimum star count.

| Section | Add here |
| --- | --- |
| **Articles** | Research articles, introductions, evaluation reports, and perspectives. |
| **Papers → Surveys** | Survey papers, tutorials, and roadmaps for robot-use and self-evolving embodied agents. |
| **Papers → Methods & Frameworks** | Research papers proposing agent architectures, harnesses, data-generation methods, or execution-feedback loops. Keep each paper's code, data, and model links on its single canonical row here. |
| **Open Source → Agent Runtimes & Harnesses** | Standalone robot-use agent harnesses, runtimes, and multi-paper infrastructure. |
| **Open Source → Agent Skills, MCP & Robot Bridges** | Reusable `SKILL.md` packages, MCP servers, and ROS/hardware bridges. |
| **Open Source → Simulators, Real2Sim & Data Toolkits** | Simulation engines, Real2Sim reconstruction pipelines, and robot-data verification toolkits. |
| **Open Source → Evaluation & Observability Tooling** | Standalone rollout runners, dashboards, and episode loggers (not task suites). |
| **Open Source → Perception, Planning & Control Primitives** | Reusable perception, grasp, planning, execution-infra, and base-policy libraries connected behind robot APIs. |
| **Benchmarks** | All benchmark papers and open-source evaluation suites (single source of truth—do not duplicate under **Papers**). |
| **Social Demos** | Original real-robot, simulation, or perception demonstrations in [`docs/social-demos.md`](docs/social-demos.md). |
| **Learning Resources** | Tutorials, courses, talks, and interviews. |
| **Blogs** | Technical blogs, field notes, and engineering retrospectives. |
| **Related Links** | Companion awesome lists, leaderboards, and dataset directories. |

**5-second placement rule (`Papers` vs `Open Source` vs `Benchmarks`):**
- If the primary contribution is an **evaluation suite or leaderboard**, place it in **Benchmarks** only.
- If the primary contribution is a **research paper + its companion repo**, place it in **Papers** with Paper / Project / Code / Data / Models badges on one row. Add to **Open Source** only when the software is a standalone reusable harness/toolkit or powers multiple independent papers.
- Standalone policies without an inspectable task-level invocation boundary (e.g., pure VLA/RL checkpoints) fall outside RUA scope unless listed as foundational base-policy primitives. General dependencies such as PyTorch or Open3D do not need standalone entries.

## 2. Edit the README and extended notes

**Copy a nearby row in the same section of [README.md](README.md).** Articles (`|Date|Article|Links|`) and Papers (`|Date|Paper|Links|`) use single-line three-column tables with compact non-wrapping `YYMMDD` dates like `` `261228` `` (`Methods & Frameworks` folded by month in `<details class="paper-group">` blocks, with summaries in [`docs/details.json`](docs/details.json) under `article_summaries` / `paper_summaries`); Open Source groups use four columns; Benchmarks use four columns (including preview). Social Demos live in [`docs/social-demos.md`](docs/social-demos.md) using a three-column gallery (fill the existing last row before starting another; only the final row may have fewer than three cards). Preserve HTML structure, legacy anchors, and `layout-*` classes.

- **Name and summary:** Official name plus one short English sentence describing what it does.
- **Date and type:** Below the name, use the first release date and verified venue/year, e.g. `2024-10-30 · ICLR 2025`, `2026-05-28 · ArXiv 2026`, or `2026-12-08 · Open-source benchmark 2026`. Use `YYYY-MM-DD`, or `YYYY-MM` if only the month is known. Never guess acceptance or dates. Keep Papers newest-first within each subsection and Benchmarks newest-first. Social Demo dates use UTC+8.
- **Links and previews:** Use official sources and descriptive image alt text. Give each available Paper, Project, Code, Data, and Models link its own visible badge; a thumbnail link is not enough. For GitHub code repositories in **Papers** and **Benchmarks**, use the live star badge `[![Code](https://img.shields.io/github/stars/<owner>/<repo>?style=flat-square&logo=github&label=Code%20%E2%98%85&color=333)](https://github.com/<owner>/<repo>)`. Order badges as Paper → Project → Code → Data → Models → other links, omitting unavailable items. Keep badge labels descriptive—the website reads them (including detecting `Has Data` from `Data` / `Dataset` badges or `huggingface.co/datasets/` links). Preserve original post/video links for demos in [`docs/social-demos.md`](docs/social-demos.md).
- **Extended notes & paper summaries (`docs/details.json`):** Put each paper's one-line summary in [`docs/details.json`](docs/details.json) under `paper_summaries` (keyed by primary Paper URL), and additional setup, feedback, evidence, and limitations under `papers` (keyed by primary Paper URL), `benchmarks` (keyed by primary Paper or Project URL), or `projects` (keyed by exact bold resource title in **Open Source**). Do not add inline `<details>` blocks inside README tables—the website hydrates `docs/details.json` automatically while keeping `README.md` well below GitHub's 512 KB rendering limit. Distinguish real robots from simulation, released code from planned releases, and progress scores from success rates.

Missing a date or suitable preview? Flag it in the PR so a maintainer can help.

## 3. Keep the website in sync

**The website reads `README.md`, `docs/social-demos.md`, and `docs/details.json`—do not add the same resource twice.**

| Change | Edit |
| --- | --- |
| Resource content and links | [README.md](README.md) (or [docs/social-demos.md](docs/social-demos.md) for Social Demos) |
| Extended per-entry notes & summaries | [docs/details.json](docs/details.json) (`article_summaries`, `paper_summaries`, `papers`, `benchmarks`, `projects`) |
| Paper/article/benchmark dates, authors, institutions, venue, and 3-axis taxonomy / topic tags | [website/metadata.json](website/metadata.json): use the source URL as the key and include evidence links. |
| Website paper/article covers | [website/previews.json](website/previews.json) and `website/previews/`; see [cover instructions](website/README.md#paper-and-article-previews). |
| Website design or behavior | `website/style.css`, `website/template.html`, or `website/app.js`. Parsing/rendering lives in `website/build.py`. |

Copy nearby metadata records. Edit source files, **not `website/dist/`**. Stars and citations update automatically; local contributions need no API keys.

## 4. Check and open a PR

For new entries or website changes, run from the repository root. Choose the commands for your platform. Create the virtual environment once; skip the first command when reusing an existing environment.

**Linux / macOS**

```sh
python3 -m venv website/.venv
website/.venv/bin/pip install -r website/requirements.txt
website/.venv/bin/python -m unittest discover -s website -p 'test_*.py'
git diff --check
python3 -m http.server 8000 --directory website/dist
```

**Windows (CMD or PowerShell)**

```powershell
python -m venv website\.venv
.\website\.venv\Scripts\python.exe -m pip install -r website\requirements.txt
.\website\.venv\Scripts\python.exe -X utf8 -m unittest discover -s website -p "test_*.py"
git diff --check
.\website\.venv\Scripts\python.exe -X utf8 -m http.server 8000 --directory website\dist
```

Tests build the website and finish with `OK` when successful. `git diff --check` produces no output on success. Open [localhost:8000](http://localhost:8000) and check the rendered README on GitHub. Keep the preview server running while viewing the site; press **Ctrl+C** to stop it. After further edits, rerun the tests and refresh the browser. Local builds do not publish anything.

- Check changed images, badges, links, and notes. For website behavior changes, check mobile layout and affected filters/sorting too.
- When adding/removing entries, update the README's **Resources**, **Open Source**, and **Demo** badges as applicable, plus expected counts in `website/test_build.py`.
- Describe **what changed, why it belongs, and what you checked**. Mention missing metadata or checks you could not run.

For typo-only edits, a rendered read-back and `git diff --check` are enough. Optional link checks, browser tests, and deployment details are in the [website guide](website/README.md).
