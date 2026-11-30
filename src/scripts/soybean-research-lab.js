export function matchesResearchRow(row, query = '', family = 'all') {
 const text = String(row.search || '').toLocaleLowerCase('en');
 return (family === 'all' || row.family === family) && text.includes(query.trim().toLocaleLowerCase('en'));
}

export function initResearchLab(root) {
 if (!root) return;
 const get = id => root.querySelector('#' + id);
 const search = get('soy-lab-search'), family = get('soy-lab-family');
 const views = [...root.querySelectorAll('[data-lab-view]')];
 const daily = [...root.querySelectorAll('[data-lab-row]')];
 const swing = [...root.querySelectorAll('[data-swing-row]')];
 let view = 'daily';
 function filter() {
  let dailyCount = 0, swingCount = 0;
  for (const row of daily) {
   row.hidden = !matchesResearchRow({search: row.dataset.search, family: row.dataset.family}, search.value, family.value);
   if (!row.hidden) dailyCount++;
  }
  for (const row of swing) {
   row.hidden = !matchesResearchRow({search: row.dataset.search}, search.value);
   if (!row.hidden) swingCount++;
  }
  get('soy-lab-count').textContent = `${dailyCount} of ${daily.length} resumos de estratégias · all 105 candidates available in the CSV`;
  get('soy-lab-swing-count').textContent = `${swingCount} of ${swing.length} configurações · nenhuma aprovada na validação anterior`;
  get('soy-lab-daily-empty').hidden = dailyCount !== 0;
  get('soy-lab-swing-empty').hidden = swingCount !== 0;
 }
 function selectView(next) {
  view = next;
  get('soy-lab-daily').hidden = view !== 'daily';
  get('soy-lab-swing').hidden = view !== 'swing';
  get('soy-lab-family-label').hidden = view !== 'daily';
  for (const button of views) button.setAttribute('aria-pressed', String(button.dataset.labView === view));
  filter();
 }
 for (const button of views) {
  button.disabled = false;
  button.addEventListener('click', () => selectView(button.dataset.labView));
 }
 search.disabled = false; family.disabled = false;
 search.addEventListener('input', filter); family.addEventListener('change', filter);
 for (const button of root.querySelectorAll('[data-curve]')) {
  button.disabled = false;
  button.addEventListener('click', () => {
   const visible = button.getAttribute('aria-pressed') !== 'true';
   button.setAttribute('aria-pressed', String(visible));
   // SVG display is explicit: HTML's hidden attribute is not defined for SVG paths.
   const path = root.querySelector(`[data-series="${button.dataset.curve}"]`);
   if (path) path.style.display = visible ? '' : 'none';
  });
 }
 const followAnchor = () => {
  if (location.hash === '#soy-swing-research') selectView('swing');
  const target = document.getElementById(location.hash.slice(1));
  if (target instanceof HTMLDetailsElement && root.contains(target)) target.open = true;
 };
 selectView('daily'); followAnchor();
 window.addEventListener('hashchange', followAnchor);
}

if (typeof document !== 'undefined') initResearchLab(document.getElementById('soy-research-comparison'));
