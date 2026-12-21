const search = document.querySelector('#search');
const clear = document.querySelector('#clear');
const groups = [...document.querySelectorAll('.resource-group')];
const entries = [...document.querySelectorAll('.entry')];
const starRequests = new Map();
function starsRepoKey(url) {
  try {
    const path = new URL(url).pathname.replace(/^\/+|\/+$/g, '');
    if (!path.startsWith('github/stars/')) return null;
    const parts = path.slice('github/stars/'.length).replace(/\.json$/i, '').split('/').filter(Boolean);
    if (parts.length < 2) return null;
    return `${parts[0]}/${parts[1].replace(/\.git$/i, '')}`.toLowerCase();
  } catch {
    return null;
  }
}
function validStarRecord(record) {
  return Boolean(
    record && Number.isSafeInteger(record.count) && record.count >= 0
    && typeof record.label === 'string' && record.label.trim()
    && Number.isFinite(Date.parse(record.updated_at))
  );
}
function applySnapshotStars(counter, record) {
  counter.dataset.count = record.count;
  counter.textContent = `☆ ${record.label}`;
  counter.title = `${record.count.toLocaleString('en-US')} GitHub stars · updated ${new Date(record.updated_at).toLocaleString()}`;
}
const starsSnapshotPromise = fetch('stars.json')
  .then(response => {
    if (!response.ok) throw new Error('Stars unavailable');
    return response.json();
  })
  .then(data => (data && data.source === 'GitHub' && data.repos && typeof data.repos === 'object' ? data.repos : null))
  .catch(() => null);
async function loadStars(counter) {
  const url = counter.dataset.starsUrl;
  const snapshot = await starsSnapshotPromise;
  const key = starsRepoKey(url);
  const cached = snapshot && key ? snapshot[key] : null;
  if (validStarRecord(cached)) {
    applySnapshotStars(counter, cached);
    return;
  }
  if (!starRequests.has(url)) starRequests.set(url, fetch(url, {signal: AbortSignal.timeout(10000)})
    .then(response => {
      if (!response.ok) throw new Error('Stars unavailable');
      return response.json();
    })
    .then(data => {
      const match = typeof data.value === 'string' && data.value.match(/^(\d+(?:,\d{3})*)(?:\.(\d+))?([kmbt])?$/i);
      if (data.isError || !match) throw new Error('Invalid star count');
      const count = Number(match[1].replaceAll(',', '') + (match[2] ? '.' + match[2] : ''))
        * ({k: 1e3, m: 1e6, b: 1e9, t: 1e12}[match[3]?.toLowerCase()] || 1);
      if (!Number.isSafeInteger(count) || count < 0) throw new Error('Invalid star count');
      return {count, label: data.value};
    }).catch(() => null));
  const data = await starRequests.get(url);
  if (data) {
    counter.dataset.count = data.count;
    counter.textContent = `☆ ${data.label}`;
    counter.title = `${data.label} GitHub stars`;
  } else counter.title = 'Star count unavailable; open the repository to check';
}
const starObserver = new IntersectionObserver(items => {
  for (const item of items) {
    if (!item.isIntersecting) continue;
    starObserver.unobserve(item.target);
    loadStars(item.target);
  }
}, {rootMargin: '200px'});
document.querySelectorAll('[data-stars-url]').forEach(counter => starObserver.observe(counter));
starsSnapshotPromise.then(snapshot => {
  if (!snapshot) return;
  for (const counter of document.querySelectorAll('[data-stars-url]')) {
    const key = starsRepoKey(counter.dataset.starsUrl);
    const record = key ? snapshot[key] : null;
    if (!validStarRecord(record)) continue;
    starObserver.unobserve(counter);
    applySnapshotStars(counter, record);
  }
  for (const list of readingLists) if (list.order === 'stars') sortReadingList(list);
  if (ossOrder === 'stars') sortOpenSource();
});
fetch('citations.json')
  .then(response => {
    if (!response.ok) throw new Error('Citations unavailable');
    return response.json();
  })
  .then(data => {
    const patterns = {
      'Google Scholar': /^https:\/\/scholar\.google\.com\/scholar\?(?:cluster=\d+|q=[^&#]+)&hl=en$/,
      'Semantic Scholar': /^https:\/\/www\.semanticscholar\.org\/paper\/[a-f0-9]{40}$/,
      'OpenAlex': /^https:\/\/openalex\.org\/W\d+$/,
    };
    const pattern = patterns[data.source] || null;
    if (!pattern) return;
    for (const counter of document.querySelectorAll('[data-citation-id]')) {
      const record = data.papers?.[counter.dataset.citationId];
      if (!record || !Number.isSafeInteger(record.count) || record.count < 0
          || !pattern.test(record.url)
          || !Number.isFinite(Date.parse(record.updated_at))) continue;
      counter.dataset.count = record.count;
      counter.textContent = record.count.toLocaleString('en-US');
      counter.title = `${data.source} · updated ${new Date(record.updated_at).toLocaleString()}`;
      const link = counter.closest('a');
      link.href = record.url;
      link.title = counter.title;
      link.setAttribute('aria-label', `${link.getAttribute('aria-label')} — ${record.count} citations on ${data.source}`);
    }
    for (const list of readingLists) if (list.order === 'citations') sortReadingList(list);
  })
  .catch(() => {}); // Leave unavailable counts as a dash.
for (const image of document.querySelectorAll('.reading-cover img')) {
  image.addEventListener('error', () => { image.hidden = true; });
  if (image.complete && !image.naturalWidth) image.hidden = true;
}
const filters = [...document.querySelectorAll('[data-filter]')];
const text = new Map(entries.map(entry => [entry, entry.textContent.toLowerCase()]));
const tasks = new Map(entries.map(entry => [entry, JSON.parse(entry.dataset.tasks || '[]')]));
const entryTopics = new Map(entries.map(entry => [entry, JSON.parse(entry.dataset.topics || '[]')]));
const codeFilter = document.querySelector('#code-filter');
const dataFilter = document.querySelector('#data-filter');
const demoTask = document.querySelector('#demo-task');
const demoOrder = document.querySelector('#demo-order');
const demoTables = [...document.querySelectorAll('.demo-grid')].map(body => ({body, rows: [...body.children]}));
document.querySelector('#discovery-tools').hidden = false;
const demoTabs = [...document.querySelectorAll('[data-demo-kind]')];
const demoToolbar = document.querySelector('.demo-toolbar');
if (demoToolbar) demoToolbar.hidden = false;
const videos = [...document.querySelectorAll('.demo-card video')];
for (const video of videos) {
  video.addEventListener('play', () => {
    for (const other of videos) if (other !== video) other.pause();
  });
  const showError = () => { video.closest('.demo-card').querySelector('.demo-media-error').hidden = false; };
  video.addEventListener('error', showError);
  video.querySelector('source').addEventListener('error', showError);
}

let category = 'all';
let demoKind = 'all'; // 'all' | 'demos' | 'real' | 'simulation' | 'perception'
let paperSub = 'all'; // 'all' | 'surveys' | 'methods'
const paperFacets = {execution: null, evolution: null, interface: null, topics: new Set()};
const benchmarkFacets = {topics: new Set()};

const readingLists = ['papers', 'benchmarks'].map(id => {
  const section = document.getElementById(id);
  section.querySelector('.paper-toolbar').hidden = false;
  return {
    id,
    scope: id === 'papers' ? 'paper' : 'benchmark',
    section,
    body: section.querySelector('.reading-sorted'),
    rows: [...section.querySelectorAll('.reading-entry')],
    order: 'newest',
    loading: false,
  };
});
function readingValue(row, order) {
  if (order === 'newest') {
    const date = row.dataset.date;
    const value = Date.parse(date.length === 4 ? date + '-01-01' : date.length === 7 ? date + '-01' : date);
    return Number.isFinite(value) ? value : -1;
  }
  const counters = row.querySelectorAll(order === 'stars' ? '.reading-stars[data-count]' : '.reading-citations[data-count]');
  return Math.max(-1, ...[...counters].map(counter => Number(counter.dataset.count)));
}
function sortReadingList(list) {
  list.body.append(...[...list.rows].sort((a, b) => readingValue(b, list.order) - readingValue(a, list.order)));
  for (const button of list.section.querySelectorAll('[data-reading-sort]')) {
    button.setAttribute('aria-pressed', String(button.dataset.readingSort === list.order));
  }
  list.section.querySelector('.reading-sort-status').textContent = list.order === 'stars' && list.loading ? 'Loading stars…' : '';
}
for (const list of readingLists) {
  for (const button of list.section.querySelectorAll('[data-reading-sort]')) button.addEventListener('click', async () => {
    list.order = button.dataset.readingSort;
    if (list.order === 'stars') {
      list.loading = true;
      sortReadingList(list); update();
      await Promise.all(list.rows.flatMap(row => [...row.querySelectorAll('[data-stars-url]')]).map(loadStars));
      list.loading = false;
    }
    sortReadingList(list); update();
  });
  sortReadingList(list);
}

// Open Source star sorting per project-group
const ossSection = document.getElementById('open-source');
const ossToolbar = ossSection ? ossSection.querySelector('.oss-toolbar') : null;
if (ossToolbar) ossToolbar.hidden = false;
const ossGroups = ossSection ? [...ossSection.querySelectorAll('details.project-group')].map(group => ({
  group,
  rows: [...group.querySelectorAll(':scope > details.entry')],
})) : [];
let ossOrder = 'curated';
let ossLoading = false;
function ossStars(row) {
  const counters = row.querySelectorAll('.project-stars[data-count]');
  return Math.max(-1, ...[...counters].map(c => Number(c.dataset.count)));
}
function sortOpenSource() {
  if (!ossSection) return;
  for (const {group, rows} of ossGroups) {
    const ordered = ossOrder === 'curated' ? rows : [...rows].sort((a, b) => ossStars(b) - ossStars(a));
    for (const row of ordered) group.append(row);
    if (ossOrder === 'stars') group.open = true;
  }
  for (const btn of ossSection.querySelectorAll('[data-oss-sort]')) {
    btn.setAttribute('aria-pressed', String(btn.dataset.ossSort === ossOrder));
  }
  const status = document.querySelector('#oss-sort-status');
  if (status) status.textContent = ossOrder === 'stars' && ossLoading ? 'Loading stars…' : '';
}
if (ossSection) {
  for (const btn of ossSection.querySelectorAll('[data-oss-sort]')) {
    btn.addEventListener('click', async () => {
      ossOrder = btn.dataset.ossSort;
      if (ossOrder === 'stars') {
        ossLoading = true;
        sortOpenSource(); update();
        await Promise.all(ossGroups.flatMap(g => g.rows).flatMap(row => [...row.querySelectorAll('[data-stars-url]')]).map(loadStars));
        ossLoading = false;
      }
      sortOpenSource(); update();
    });
  }
}

// Paper subsection tabs & taxonomy/topic facet toggles
const paperSubButtons = [...document.querySelectorAll('[data-paper-sub]')];
for (const btn of paperSubButtons) {
  btn.addEventListener('click', () => {
    paperSub = btn.dataset.paperSub;
    if (paperSub === 'surveys') {
      paperFacets.execution = null;
      paperFacets.evolution = null;
      paperFacets.interface = null;
    }
    update();
  });
}
for (const toggle of document.querySelectorAll('[data-facet-toggle]')) {
  toggle.addEventListener('click', () => {
    const drawer = document.getElementById(toggle.getAttribute('aria-controls'));
    const expanded = toggle.getAttribute('aria-expanded') === 'true';
    toggle.setAttribute('aria-expanded', String(!expanded));
    drawer.hidden = expanded;
  });
}
for (const row of document.querySelectorAll('.tax-row[data-tax-axis]')) {
  row.addEventListener('click', () => {
    const {taxAxis, taxValue} = row.dataset;
    resetFilters();
    category = 'papers';
    paperSub = 'methods';
    paperFacets[taxAxis] = taxValue;
    const toggle = document.querySelector('[data-facet-toggle="paper"]');
    const drawer = document.getElementById('paper-facets');
    if (toggle && drawer) {
      toggle.setAttribute('aria-expanded', 'true');
      drawer.hidden = false;
    }
    update();
    document.getElementById('papers')?.scrollIntoView({block: 'start'});
  });
}
const facetChips = [...document.querySelectorAll('.facet-chip')];
for (const chip of facetChips) {
  chip.addEventListener('click', () => {
    const {facetScope, facetAxis, facetValue} = chip.dataset;
    if (facetScope === 'paper') {
      if (facetAxis === 'topics') {
        if (paperFacets.topics.has(facetValue)) paperFacets.topics.delete(facetValue);
        else paperFacets.topics.add(facetValue);
      } else {
        paperFacets[facetAxis] = paperFacets[facetAxis] === facetValue ? null : facetValue;
        if (paperFacets[facetAxis] && paperSub === 'surveys') paperSub = 'methods';
      }
    } else if (facetScope === 'benchmark') {
      if (benchmarkFacets.topics.has(facetValue)) benchmarkFacets.topics.delete(facetValue);
      else benchmarkFacets.topics.add(facetValue);
    }
    update();
  });
}

function paperActiveFacetCount() {
  return Number(Boolean(paperFacets.execution)) + Number(Boolean(paperFacets.evolution))
    + Number(Boolean(paperFacets.interface)) + paperFacets.topics.size;
}
function benchmarkActiveFacetCount() {
  return benchmarkFacets.topics.size;
}

function matchesPaperFacets(entry, omitAxis = null) {
  if (paperSub !== 'all' && entry.dataset.subsection !== paperSub) return false;
  if (omitAxis !== 'execution' && paperFacets.execution && entry.dataset.execution !== paperFacets.execution) return false;
  if (omitAxis !== 'evolution' && paperFacets.evolution && entry.dataset.evolution !== paperFacets.evolution) return false;
  if (omitAxis !== 'interface' && paperFacets.interface && entry.dataset.interface !== paperFacets.interface) return false;
  if (omitAxis !== 'topics' && paperFacets.topics.size) {
    const t = entryTopics.get(entry);
    for (const req of paperFacets.topics) if (!t.includes(req)) return false;
  }
  return true;
}
function matchesBenchmarkFacets(entry, omitTopics = false) {
  if (!omitTopics && benchmarkFacets.topics.size) {
    const t = entryTopics.get(entry);
    for (const req of benchmarkFacets.topics) if (!t.includes(req)) return false;
  }
  return true;
}

function sortDemos() {
  if (!demoOrder) return;
  for (const {body, rows} of demoTables) {
    const sorted = [...rows];
    sorted.sort((a, b) => Number(b.dataset.demoPinned === 'true') - Number(a.dataset.demoPinned === 'true')
      || (demoOrder.value === 'curated' ? 0 : demoOrder.value === 'newest' ? b.dataset.date.localeCompare(a.dataset.date) : a.dataset.date.localeCompare(b.dataset.date)));
    for (const row of sorted) body.append(row);
  }
}

function resetFilters() {
  if (demoTask) demoTask.value = 'all';
  if (demoOrder) demoOrder.value = 'curated';
  category = 'all';
  demoKind = 'all';
  paperSub = 'all';
  paperFacets.execution = null;
  paperFacets.evolution = null;
  paperFacets.interface = null;
  paperFacets.topics.clear();
  benchmarkFacets.topics.clear();
  search.value = '';
  codeFilter.checked = false;
  if (dataFilter) dataFilter.checked = false;
  ossOrder = 'curated';
  sortOpenSource();
  sortDemos();
  for (const list of readingLists) {
    list.order = 'newest';
    sortReadingList(list);
  }
}

function update() {
  const terms = search.value.toLowerCase().trim().split(/\s+/).filter(Boolean);
  let count = 0;
  const demoCounts = {demos: 0, real: 0, simulation: 0, perception: 0};
  const paperSubCounts = {all: 0, surveys: 0, methods: 0};
  const matchesGlobal = entry => terms.every(term => text.get(entry).includes(term))
    && (!codeFilter.checked || entry.dataset.code === 'true')
    && (!dataFilter || !dataFilter.checked || entry.dataset.hasData === 'true');

  const demoTaskVal = demoTask ? demoTask.value : 'all';

  for (const group of groups) {
    let matches = 0;
    const cat = group.dataset.category;
    for (const entry of group.querySelectorAll('.entry')) {
      const globalOk = matchesGlobal(entry);
      if (cat === 'papers' && globalOk && demoKind === 'all' && demoTaskVal === 'all') {
        // Count subsection totals under current search/code/data filters
        paperSubCounts.all++;
        if (entry.dataset.subsection === 'surveys') paperSubCounts.surveys++;
        if (entry.dataset.subsection === 'methods') paperSubCounts.methods++;
      }
      const taskOk = demoTaskVal === 'all' || tasks.get(entry).includes(demoTaskVal);
      if (entry.dataset.demo && globalOk && taskOk) {
        demoCounts.demos++;
        demoCounts[entry.dataset.demo]++;
      }
      let sectionOk = true;
      if (cat === 'papers') sectionOk = matchesPaperFacets(entry);
      else if (cat === 'benchmarks') sectionOk = matchesBenchmarkFacets(entry);
      const demoOk = demoKind === 'all' || (demoKind === 'demos' ? Boolean(entry.dataset.demo) : entry.dataset.demo === demoKind);
      const catOk = category === 'all' || category === cat;
      entry.hidden = !catOk || !globalOk || !taskOk || !demoOk || !sectionOk;
      if (!entry.hidden) matches++;
      else entry.querySelector('video')?.pause();
    }
    for (const table of group.querySelectorAll('.preview-scroll, .demo-grid')) table.hidden = !table.querySelector('.entry:not([hidden])');
    for (const intro of group.querySelectorAll('[data-demo-intro]')) intro.hidden = !group.querySelector(`.entry[data-demo="${intro.dataset.demoIntro}"]:not([hidden])`);
    for (const disclosure of group.querySelectorAll('.project-group')) {
      disclosure.hidden = !disclosure.querySelector('.entry:not([hidden])');
      if ((terms.length || demoKind !== 'all' || demoTaskVal !== 'all' || codeFilter.checked || (dataFilter && dataFilter.checked)) && !disclosure.hidden) {
        disclosure.open = true;
      }
    }
    const emptyCategory = !group.querySelector('.entry') && (category === 'all' || category === cat)
      && terms.length === 0 && demoKind === 'all' && demoTaskVal === 'all' && !codeFilter.checked && (!dataFilter || !dataFilter.checked);
    group.hidden = matches === 0 && !emptyCategory;
    group.querySelector('.group-heading > span').textContent = String(matches).padStart(2, '0');
    count += matches;
  }

  // Update paper subsection counts & pressed states
  for (const btn of paperSubButtons) {
    btn.setAttribute('aria-pressed', String(btn.dataset.paperSub === paperSub));
    const badge = btn.querySelector('.subtab-count');
    if (badge) badge.textContent = paperSubCounts[btn.dataset.paperSub] ?? 0;
  }

  // Update facet chip counts & pressed states
  const paperEntries = readingLists.find(l => l.id === 'papers')?.rows || [];
  const benchEntries = readingLists.find(l => l.id === 'benchmarks')?.rows || [];
  for (const chip of facetChips) {
    const {facetScope, facetAxis, facetValue} = chip.dataset;
    let active = false;
    let chipCount = 0;
    if (facetScope === 'paper') {
      active = facetAxis === 'topics' ? paperFacets.topics.has(facetValue) : paperFacets[facetAxis] === facetValue;
      for (const e of paperEntries) {
        if (!matchesGlobal(e) || !matchesPaperFacets(e, facetAxis)) continue;
        if (facetAxis === 'topics') {
          if (entryTopics.get(e).includes(facetValue)) chipCount++;
        } else if (e.dataset[facetAxis] === facetValue) {
          chipCount++;
        }
      }
    } else if (facetScope === 'benchmark') {
      active = benchmarkFacets.topics.has(facetValue);
      for (const e of benchEntries) {
        if (!matchesGlobal(e) || !matchesBenchmarkFacets(e, true)) continue;
        if (entryTopics.get(e).includes(facetValue)) chipCount++;
      }
    }
    chip.setAttribute('aria-pressed', String(active));
    const cnt = chip.querySelector('.facet-chip-count');
    if (cnt) cnt.textContent = chipCount;
  }

  // Update active facet count badges on toggle buttons
  for (const [scope, n] of [['paper', paperActiveFacetCount()], ['benchmark', benchmarkActiveFacetCount()]]) {
    const btn = document.querySelector(`[data-facet-toggle="${scope}"]`);
    if (!btn) continue;
    const badge = btn.querySelector('.facet-active-badge');
    if (badge) {
      badge.textContent = String(n);
      badge.hidden = n === 0;
    }
  }

  // Update Social Demos toolbar
  for (const button of demoTabs) {
    button.setAttribute('aria-pressed', String(button.dataset.demoKind === (demoKind === 'all' ? 'demos' : demoKind)));
    button.querySelector('.demo-tab-count').textContent = demoCounts[button.dataset.demoKind];
  }
  const demoCount = document.querySelectorAll('.demo-card:not([hidden])').length;
  if (demoToolbar) {
    demoToolbar.hidden = category !== 'all' && category !== 'social-demos';
    document.querySelector('#demo-count').textContent = `${demoCount} demos`;
  }

  const selected = filters.find(button => button.dataset.filter === category);
  for (const button of filters) button.setAttribute('aria-pressed', String(button === selected));
  document.querySelector('#result-count').textContent = `${count} ${count === 1 ? 'entry' : 'entries'} · ${category === 'all' ? 'all categories' : selected.firstElementChild.textContent}`;
  document.querySelector('#empty').hidden = count !== 0 || groups.some(group => !group.hidden);
  const hasFilters = category !== 'all' || terms.length > 0 || demoKind !== 'all' || demoTaskVal !== 'all'
    || codeFilter.checked || Boolean(dataFilter && dataFilter.checked)
    || (demoOrder && demoOrder.value !== 'curated')
    || paperSub !== 'all' || paperActiveFacetCount() > 0 || benchmarkActiveFacetCount() > 0
    || ossOrder !== 'curated'
    || readingLists.some(list => list.order !== 'newest');
  clear.hidden = !hasFilters;
  document.querySelector('#resource-list').classList.toggle(
    'is-filtering',
    terms.length > 0 || demoKind !== 'all' || demoTaskVal !== 'all' || codeFilter.checked || Boolean(dataFilter && dataFilter.checked)
      || paperSub !== 'all' || paperActiveFacetCount() > 0 || benchmarkActiveFacetCount() > 0
  );
}

for (const button of demoTabs) button.addEventListener('click', () => {
  if (category !== 'all' && category !== 'social-demos') category = 'social-demos';
  demoKind = button.dataset.demoKind;
  update();
});
for (const disclosure of document.querySelectorAll('.project-group')) disclosure.addEventListener('toggle', () => {
  if (!disclosure.open) for (const video of disclosure.querySelectorAll('video')) video.pause();
});
search.addEventListener('input', update);
if (demoTask) demoTask.addEventListener('change', () => {
  if (category !== 'all' && category !== 'social-demos') category = 'social-demos';
  if (demoKind === 'all') demoKind = 'demos';
  update();
});
for (const control of [codeFilter, dataFilter].filter(Boolean)) control.addEventListener('change', update);
if (demoOrder) demoOrder.addEventListener('change', () => { sortDemos(); update(); });
for (const button of filters) button.addEventListener('click', () => {
  category = button.dataset.filter;
  if (category !== 'all' && category !== 'social-demos') {
    demoKind = 'all';
    if (demoTask) demoTask.value = 'all';
  }
  update();
  document.querySelector('.catalogue-heading').scrollIntoView({block:'start'});
});
clear.addEventListener('click', () => { resetFilters(); update(); search.focus(); });
document.addEventListener('keydown', event => {
  if (event.key === '/' && !event.ctrlKey && !event.metaKey && !event.altKey && !event.target.closest('input,textarea,[contenteditable]')) {
    event.preventDefault(); search.focus();
  }
  if (event.key === 'Escape' && event.target === search) { search.value = ''; update(); }
});
function revealAnchor() {
  let anchor;
  try { anchor = decodeURIComponent(location.hash.slice(1)); } catch { return; }
  if (!anchor) return;
  if (anchor === 'surveys') {
    resetFilters();
    category = 'papers';
    paperSub = 'surveys';
    update();
    document.getElementById('papers')?.scrollIntoView({block: 'start'});
    return;
  }
  if (anchor === 'methods--frameworks' || anchor === 'models--frameworks') {
    resetFilters();
    category = 'papers';
    paperSub = 'methods';
    update();
    document.getElementById('papers')?.scrollIntoView({block: 'start'});
    return;
  }
  const target = document.getElementById(anchor);
  if (!target) return;
  if (target.closest('.resource-group') && !clear.hidden) {
    resetFilters(); update();
  }
  if (target.matches('.guide')) target.querySelector('details').open = true;
  let parent = target.parentElement;
  while (parent) { if (parent.tagName === 'DETAILS') parent.open = true; parent = parent.parentElement; }
  (target.closest('.reading-outline') ? target.closest('.resource-group') : target).scrollIntoView({block:'start'});
}
window.addEventListener('hashchange', revealAnchor);
update();
if (location.hash) revealAnchor();

async function loadViews() {
  const counter = document.querySelector('#view-count');
  try {
    const response = await fetch('views.json', {cache: 'no-cache', signal: AbortSignal.timeout(10000)});
    if (!response.ok) throw new Error('Views unavailable');
    const data = await response.json();
    if (data.source !== 'ga4' || !Number.isSafeInteger(data.total) || data.total < 0
        || data.start_date !== '2026-09-13' || !Number.isFinite(Date.parse(data.updated_at))) throw new Error('Invalid views');
    counter.textContent = data.total.toLocaleString('en-US');
    counter.title = `Google Analytics page views since ${data.start_date}. Updated ${new Date(data.updated_at).toLocaleString()}. Refreshed hourly; GA processing may be delayed.`;
  } catch {
    counter.title = 'Google Analytics view count temporarily unavailable';
  }
}
loadViews();
