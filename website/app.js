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
    if (!response.ok) throw new Error('Stars snapshot unavailable');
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
const demoFilter = document.querySelector('#demo-filter');
const demoTask = document.querySelector('#demo-task');
const tasks = new Map(entries.map(entry => [entry, JSON.parse(entry.dataset.tasks || '[]')]));
const codeFilter = document.querySelector('#code-filter');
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

const readingLists = ['papers', 'benchmarks-1'].map(id => {
  const section = document.getElementById(id);
  section.querySelector('.paper-toolbar').hidden = false;
  return {section, body: section.querySelector('.reading-sorted'), rows: [...section.querySelectorAll('.reading-entry')], order: 'newest', loading: false};
});
function readingValue(row, order) {
  if (order === 'newest') {
    const date = row.dataset.date;
    const value = Date.parse(date.length === 4 ? date + '-01-01' : date.length === 7 ? date + '-01' : date);
    return Number.isFinite(value) ? value : -1;
  }
  const counters = row.querySelectorAll(order === 'stars' ? '.reading-stars[data-count]' : '.reading-citations[data-count]');
  // Multiple code repositories: rank by the largest star count, not their sum.
  return Math.max(-1, ...[...counters].map(counter => Number(counter.dataset.count)));
}
function sortReadingList(list) {
  // Stable ties preserve release order; unavailable values rank last.
  list.body.append(...[...list.rows].sort((a, b) => readingValue(b, list.order) - readingValue(a, list.order)));
  for (const button of list.section.querySelectorAll('[data-reading-sort]')) button.setAttribute('aria-pressed', String(button.dataset.readingSort === list.order));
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

function sortDemos() {
  for (const {body, rows} of demoTables) {
    const sorted = [...rows];
    sorted.sort((a, b) => Number(b.dataset.demoPinned === 'true') - Number(a.dataset.demoPinned === 'true')
      || (demoOrder.value === 'curated' ? 0 : demoOrder.value === 'newest' ? b.dataset.date.localeCompare(a.dataset.date) : a.dataset.date.localeCompare(b.dataset.date)));
    for (const row of sorted) body.append(row);
  }
}
function resetFilters() {
  demoTask.value = 'all';
  category = 'all'; search.value = ''; demoFilter.value = 'all'; codeFilter.checked = false; demoOrder.value = 'curated'; sortDemos(); for (const list of readingLists) { list.order = 'newest'; sortReadingList(list); }
}

function update() {
  const terms = search.value.toLowerCase().trim().split(/\s+/).filter(Boolean);
  let count = 0;
  const demoCounts = {demos: 0, real: 0, simulation: 0, perception: 0};
  for (const group of groups) {
    let matches = 0;
    for (const entry of group.querySelectorAll('.entry')) {
      const matchesContext = terms.every(term => text.get(entry).includes(term))
        && (demoTask.value === 'all' || tasks.get(entry).includes(demoTask.value))
        && (!codeFilter.checked || entry.dataset.code === 'true');
      if (entry.dataset.demo && matchesContext) {
        demoCounts.demos++;
        demoCounts[entry.dataset.demo]++;
      }
      entry.hidden = !(category === 'all' || category === group.dataset.category) || !matchesContext
        || (demoFilter.value !== 'all' && !(demoFilter.value === 'demos' ? entry.dataset.demo : entry.dataset.demo === demoFilter.value));
      if (!entry.hidden) matches++;
      else entry.querySelector('video')?.pause();
    }
    for (const table of group.querySelectorAll('.preview-scroll, .demo-grid')) table.hidden = !table.querySelector('.entry:not([hidden])');
    for (const intro of group.querySelectorAll('[data-demo-intro]')) intro.hidden = !group.querySelector(`.entry[data-demo="${intro.dataset.demoIntro}"]:not([hidden])`);
    for (const disclosure of group.querySelectorAll('.project-group')) {
      disclosure.hidden = !disclosure.querySelector('.entry:not([hidden])');
      if ((terms.length || demoFilter.value !== 'all' || demoTask.value !== 'all' || codeFilter.checked) && !disclosure.hidden) disclosure.open = true;
    }
    const emptyCategory = !group.querySelector('.entry') && (category === 'all' || category === group.dataset.category)
      && terms.length === 0 && demoFilter.value === 'all' && demoTask.value === 'all' && !codeFilter.checked;
    group.hidden = matches === 0 && !emptyCategory;
    group.querySelector('.group-heading > span').textContent = String(matches).padStart(2, '0');
    count += matches;
  }
  for (const button of demoTabs) {
    button.setAttribute('aria-pressed', String(button.dataset.demoKind === (demoFilter.value === 'all' ? 'demos' : demoFilter.value)));
    button.querySelector('.demo-tab-count').textContent = demoCounts[button.dataset.demoKind];
  }
  const demoCount = document.querySelectorAll('.demo-card:not([hidden])').length;
  if (demoToolbar) {
    demoToolbar.hidden = category !== 'all' && category !== 'projects';
    document.querySelector('#demo-count').textContent = `${demoCount} demos`;
  }
  const selected = filters.find(button => button.dataset.filter === category);
  for (const button of filters) button.setAttribute('aria-pressed', String(button === selected));
  document.querySelector('#result-count').textContent = `${count} ${count === 1 ? 'entry' : 'entries'} · ${category === 'all' ? 'all categories' : selected.firstElementChild.textContent}`;
  document.querySelector('#empty').hidden = count !== 0 || groups.some(group => !group.hidden);
  clear.hidden = category === 'all' && terms.length === 0 && demoFilter.value === 'all' && demoTask.value === 'all' && !codeFilter.checked && demoOrder.value === 'curated' && readingLists.every(list => list.order === 'newest');
  document.querySelector('#resource-list').classList.toggle('is-filtering', terms.length > 0 || demoFilter.value !== 'all' || demoTask.value !== 'all' || codeFilter.checked);
}

for (const button of demoTabs) button.addEventListener('click', () => {
  category = 'all';
  demoFilter.value = button.dataset.demoKind;
  update();
});
for (const disclosure of document.querySelectorAll('.project-group')) disclosure.addEventListener('toggle', () => {
  if (!disclosure.open) for (const video of disclosure.querySelectorAll('video')) video.pause();
});
search.addEventListener('input', update);
demoTask.addEventListener('change', () => {
  category = 'all';
  if (demoFilter.value === 'all') demoFilter.value = 'demos';
  update();
});
for (const control of [demoFilter, codeFilter]) control.addEventListener('change', update);
demoOrder.addEventListener('change', () => { sortDemos(); update(); });
for (const button of filters) button.addEventListener('click', () => {
  category = button.dataset.filter;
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
