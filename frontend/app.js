import {pilotCityLabel, pilotReferenceBlock, renderPilot} from './pilot.js';

const routes = {
  pilot: 'Delhi–Gurgaon pilot',
  deals: 'Deal screener', underwriting: 'Underwriting', matches: 'Market intelligence',
  pipeline: 'Deal room', economics: 'Platform economics',
};
const personas = {
  value_flipper: 'Value flipper', income_investor: 'Income investor',
  capital_preserver: 'Capital preserver', growth_investor: 'Growth investor',
};
const stages = ['Screening', 'Diligence', 'Financing', 'Closing', 'Closed'];
const main = document.querySelector('main');
const dialog = document.querySelector('#dialog');
const modalContent = document.querySelector('#dialog-content');
const state = {
  route: 'pilot', unit: 'auto', filters: {city: '', asset: '', search: '', sort: 'score', inventory: 'active'}, persona: 'value_flipper',
  matchCity: '', partnerCategory: '', deals: [], markets: [], scenarios: [], pipeline: [], partners: [],
  under: {dealId: null, inputs: null, result: null, sensitivity: null}, economics: {},
  pilot: {items: [], city: '', source: '', sort: 'score', selectedId: null},
};
let revision = 0;
let controller;
let toastTimer;
let controlCount = 0;
let dossierRequest = 0;
const charts = [];
const preferenceKey = 'flippro-view-preferences';

function readViewPreferences() {
  try {
    const stored = JSON.parse(sessionStorage.getItem(preferenceKey) ?? '{}');
    if (['auto', 'lakh', 'rupee'].includes(stored.unit)) state.unit = stored.unit;
    if (['', 'Delhi', 'Gurugram'].includes(stored.city)) state.pilot.city = stored.city;
    if (['', 'pilot', 'sample', 'user'].includes(stored.source)) state.pilot.source = stored.source;
    if (['score', 'margin', 'entry'].includes(stored.sort)) state.pilot.sort = stored.sort;
    if (Number.isSafeInteger(stored.selectedId) && stored.selectedId > 0) state.pilot.selectedId = stored.selectedId;
  } catch { /* Storage may be disabled or contain an older format. */ }
}

function storeViewPreferences() {
  const {city, source, sort, selectedId} = state.pilot;
  try { sessionStorage.setItem(preferenceKey, JSON.stringify({city, source, sort, selectedId, unit: state.unit})); }
  catch { /* In-memory preferences still work. */ }
}

function el(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(attrs)) {
    if (value === null || value === undefined || value === false) continue;
    if (key === 'class') node.className = value;
    else if (key.startsWith('on')) node.addEventListener(key.slice(2), value);
    else node.setAttribute(key, value === true ? '' : String(value));
  }
  for (const child of children.flat(Infinity)) {
    if (child === null || child === undefined || child === false) continue;
    node.append(child instanceof Node ? child : document.createTextNode(String(child)));
  }
  return node;
}
const icon = name => el('i', {'data-lucide': name, 'aria-hidden': 'true'});
const icons = () => window.lucide?.createIcons({attrs: {'aria-hidden': 'true'}});
const displayOrDash = (value, format) => value === null || value === undefined ? '—' : format(Number(value));
const indian = new Intl.NumberFormat('en-IN', {maximumFractionDigits: 2});
const fixed = new Intl.NumberFormat('en-IN', {minimumFractionDigits: 2, maximumFractionDigits: 2});
const inr = value => displayOrDash(value, number => {
  if (state.unit === 'rupee') return `₹${indian.format(number)}`;
  if (state.unit === 'auto' && Math.abs(number) >= 1e7) return `₹${fixed.format(number / 1e7)} Cr`;
  if (state.unit === 'lakh' || Math.abs(number) >= 1e5) return `₹${fixed.format(number / 1e5)} L`;
  return `₹${indian.format(number)}`;
});
const pct = value => displayOrDash(value, number => `${(100 * number).toFixed(1)}%`);
const multiple = value => displayOrDash(value, number => `${number.toFixed(2)}×`);
const qty = value => displayOrDash(value, number => indian.format(number));
const signed = value => Number(value) < 0 ? 'negative' : Number(value) > 0 ? 'positive' : '';

async function api(path, {method = 'GET', body, signal} = {}) {
  const deadline = AbortSignal.timeout(12000);
  let response;
  try {
    response = await fetch(`/api/${path}`, {
      method, signal: signal ? AbortSignal.any([signal, deadline]) : deadline,
      headers: body === undefined ? {} : {'Content-Type': 'application/json'},
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch (error) {
    if (error.name === 'TimeoutError') throw new Error('The server took too long to respond. Try again when it is reachable.');
    if (error.name === 'AbortError') throw error;
    throw new Error('Could not reach the workspace. Check the local server and retry.');
  }
  if (!response.ok) {
    const data = await response.json().catch(() => ({}));
    const detail = data.detail;
    const message = Array.isArray(detail) ? detail.map(item => {
      const field = item.loc.slice(1).join(' › ').replaceAll('_', ' ');
      return field ? `${field} — ${item.msg}` : item.msg;
    }).join(' · ') : typeof detail === 'string' ? detail : `Request failed (${response.status}).`;
    throw new Error(message);
  }
  return response.json();
}

async function allItems(path, signal, cursor = 'after') {
  const rows = [];
  let next = 0;
  do {
    const joiner = path.includes('?') ? '&' : '?';
    const data = await api(`${path}${joiner}${cursor}=${next}&limit=100`, {signal});
    const continuation = data[`next_${cursor}`];
    if (continuation !== null && (!Number.isSafeInteger(continuation) || continuation <= next)) {
      throw new Error('The server returned an invalid page cursor. Retry the request.');
    }
    rows.push(...data.items);
    next = continuation;
  } while (next !== null);
  return rows;
}

function button(title, fn, {primary = false, small = false, glyph = null, submit = false} = {}) {
  return el('button', {type: submit ? 'submit' : 'button', class: `button${primary ? ' primary' : ''}${small ? ' small' : ''}`, onclick: fn},
    glyph && icon(glyph), title);
}
function pill(title, type = '') { return el('span', {class: `pill ${type}`}, title); }
function empty(text, role = 'status') { return el('div', {class: 'state', role}, text); }
function heading(title, subtitle, action) {
  return el('div', {class: 'heading'}, el('div', {}, el('h1', {}, title), subtitle && el('p', {}, subtitle)), action);
}
function panel(title, subtitle, ...body) {
  return el('section', {class: 'panel'}, el('div', {class: 'panel-head'}, el('div', {}, el('h2', {}, title), subtitle && el('p', {}, subtitle))), body);
}
function metric(label, value, detail, glyph) {
  return el('div', {class: 'metric'}, el('div', {class: 'metric-label'}, glyph && icon(glyph), label),
    el('div', {class: 'metric-value'}, value), detail && el('div', {class: 'metric-detail'}, detail));
}
function table(headers, rows, label) {
  const wrap = el('div', {class: 'table-wrap', tabindex: '0', role: 'region', 'aria-label': label});
  if (!rows.length) return empty('No records match this view.');
  const header = el('tr', {}, headers.map(entry => el('th', {scope: 'col', class: entry.num ? 'num' : ''}, entry.text ?? entry)));
  const body = rows.map(row => el('tr', {}, row.map((value, index) => {
    if (value instanceof HTMLTableCellElement) return value;
    return el('td', {class: headers[index].num ? 'num' : ''}, value);
  })));
  wrap.append(el('table', {}, el('thead', {}, header), el('tbody', {}, body)));
  return wrap;
}
const numberCol = text => ({text, num: true});

function chart(label, labels, datasets, {format = qty, fallback, type = 'bar'} = {}) {
  const canvas = el('canvas', {role: 'img', 'aria-label': label});
  const box = el('div', {class: 'chart'}, canvas);
  const detail = el('details', {class: 'chart-note'}, el('summary', {}, 'View chart data'), fallback);
  queueMicrotask(() => {
    if (!canvas.isConnected) return;
    if (!window.Chart) { box.hidden = true; detail.open = true; return; }
    charts.push(new window.Chart(canvas, {
      type, data: {labels, datasets},
      options: {responsive: true, maintainAspectRatio: false, animation: false,
        plugins: {legend: {display: datasets.length > 1, labels: {boxWidth: 10, color: '#334b64'}},
          tooltip: {callbacks: {label: context => `${context.dataset.label}: ${format(context.parsed.y)}`}}},
        scales: {x: {grid: {display: false}, ticks: {color: '#526379', maxRotation: 0}},
          y: {beginAtZero: true, grid: {color: '#e8eef3'}, ticks: {color: '#526379', callback: format}}}},
    }));
  });
  return el('div', {}, box, detail);
}

function notify(message) {
  const toast = document.querySelector('#toast');
  clearTimeout(toastTimer);
  toast.textContent = message;
  toast.hidden = false;
  toastTimer = setTimeout(() => { toast.hidden = true; }, 3800);
}
function presentDialog(title, body) {
  modalContent.replaceChildren(el('div', {class: 'dialog-inner'},
    el('div', {class: 'dialog-top'}, el('h2', {id: 'dialog-title'}, title),
      el('button', {type: 'button', class: 'icon-button', 'aria-label': 'Close dialog', onclick: () => dialog.close()}, icon('x'))), body));
  if (!dialog.open) dialog.showModal();
  icons();
}
function runForm(form, submit) {
  const message = el('div', {class: 'form-message', role: 'alert'});
  let pending = false;
  form.append(message);
  form.addEventListener('submit', async event => {
    event.preventDefault();
    if (pending) return;
    pending = true;
    const clicked = event.submitter;
    if (clicked) clicked.disabled = true;
    form.setAttribute('aria-busy', 'true');
    message.textContent = '';
    try { await submit(new FormData(form)); }
    catch (error) { message.textContent = error.message; }
    finally {
      form.removeAttribute('aria-busy');
      if (clicked) clicked.disabled = false;
      pending = false;
    }
  });
  return form;
}
function selectOptions(options, selected, attrs = {}) {
  return el('select', attrs, options.map(([value, title]) => el('option', {value, selected: String(value) === String(selected)}, title)));
}
function labeledControl(label, control) {
  control.id = `control-${++controlCount}`;
  return el('div', {class: 'field'}, el('label', {for: control.id}, label), control);
}
function field(name, label, {options, value, type = 'number', ...attrs} = {}) {
  const input = options ? selectOptions(options, value, {name, ...attrs}) : type === 'textarea'
    ? el('textarea', {name, ...attrs}, value ?? '') : el('input', {name, type, ...attrs, value: value ?? ''});
  return labeledControl(label, input);
}
function filterSelect(label, options, selected, onChange) {
  return labeledControl(label, selectOptions(options, selected, {onchange: event => onChange(event.target.value)}));
}
function registryPill(audit) {
  const labels = {matched: 'Sample match', review: 'Review required', not_found: 'Sample absent', missing: 'No reference', pending: 'Pending'};
  const status = audit?.status ?? 'pending';
  return pill(labels[status] ?? status, status === 'matched' ? 'green' : status === 'review' ? 'warn' : '');
}
function linkToDeal(deal) {
  return el('button', {type: 'button', class: 'sort-button table-link', onclick: () => showDeal(deal.id)}, deal.name ?? deal.deal_name);
}
const cityChoices = () => [...new Set(state.markets.map(market => market.city))].sort().map(city => [city, city]);
const assetChoices = [['residential', 'Residential'], ['commercial', 'Commercial']];
const viewAsset = asset => assetChoices.find(([value]) => value === asset)?.[1] ?? asset;
const evidenceLabel = value => ({sample: 'Sample data', published_reference: 'Published reference', user_entered: 'User entered', planning_assumption: 'Planning assumption'})[value] ?? 'Source pending';

function dealRows(deals) {
  return deals.map(deal => [el('div', {}, linkToDeal(deal), el('div', {class: 'subtle'}, deal.market.city, ' · ', deal.market.name,
    ' · ', evidenceLabel(deal.provenance), deal.archived ? ' · Archived' : '')),
    viewAsset(deal.asset_type), registryPill(deal.rera_audit), inr(deal.terms.agreement_price),
    el('span', {class: signed(deal.indicative_irr)}, pct(deal.indicative_irr)), pill(deal.score.composite, deal.score.composite >= 68 ? 'green' : '')]);
}

function renderDeals() {
  const deals = state.deals.filter(deal => !deal.archived);
  const prices = deals.reduce((sum, deal) => sum + Number(deal.terms.agreement_price), 0);
  const ranks = [...deals].sort((a, b) => b.score.composite - a.score.composite || a.id - b.id);
  const cityTotals = Object.entries(deals.reduce((groups, deal) => {
    const city = deal.market.city;
    groups[city] = (groups[city] ?? 0) + Number(deal.terms.agreement_price);
    return groups;
  }, {})).sort((a, b) => b[1] - a[1]).slice(0, 6);
  const list = el('div');
  const refreshTable = () => {
    const filters = state.filters;
    let filtered = state.deals.filter(deal => (filters.inventory === 'all' || deal.archived === (filters.inventory === 'archived')) &&
      (!filters.city || filters.city === deal.market.city) &&
      (!filters.asset || filters.asset === deal.asset_type) &&
      `${deal.name} ${deal.market.city} ${pilotCityLabel(deal.market.city)} ${deal.market.name}`.toLowerCase().includes(filters.search.toLowerCase().trim()));
    if (filters.sort === 'score') filtered = [...filtered].sort((a, b) => b.score.composite - a.score.composite || a.id - b.id);
    if (filters.sort === 'price') filtered = [...filtered].sort((a, b) => a.terms.agreement_price - b.terms.agreement_price || a.id - b.id);
    if (filters.sort === 'irr') filtered = [...filtered].sort((a, b) => (b.indicative_irr ?? -Infinity) - (a.indicative_irr ?? -Infinity) || a.id - b.id);
    list.replaceChildren(el('p', {class: 'subtle', role: 'status'}, `${filtered.length} ${filtered.length === 1 ? 'opportunity' : 'opportunities'}`),
      table(['Opportunity', 'Asset class', 'RERA audit', numberCol('Modeled entry'), numberCol('Equity IRR'), numberCol('Score')], dealRows(filtered), 'Deal opportunities'));
    icons();
  };
  const filters = el('div', {class: 'filters'},
    field('search', 'Search deals', {type: 'search', value: state.filters.search, oninput: event => { state.filters.search = event.target.value; refreshTable(); }}),
    filterSelect('City', [['', 'All cities'], ...cityChoices()], state.filters.city, value => { state.filters.city = value; refreshTable(); }),
    filterSelect('Asset class', [['', 'All asset classes'], ...assetChoices], state.filters.asset, value => { state.filters.asset = value; refreshTable(); }),
    filterSelect('Inventory', [['active', 'Active'], ['archived', 'Archived'], ['all', 'All inventory']], state.filters.inventory,
      value => { state.filters.inventory = value; refreshTable(); }),
    filterSelect('Sort by', [['score', 'Composite score'], ['irr', 'Highest IRR'], ['price', 'Lowest price']], state.filters.sort,
      value => { state.filters.sort = value; refreshTable(); }));
  refreshTable();
  main.append(
    el('section', {class: 'hero'}, el('div', {}, el('h1', {}, 'Deal screener'),
      el('p', {}, 'Screen Indian real estate opportunities by pricing, liquidity and execution risk.')),
      button('Add deal', newDeal, {primary: true, glyph: 'plus'})),
    el('div', {class: 'grid metrics'}, metric('Opportunities', qty(deals.length), 'Deals in the screener', 'layers-3'),
      metric('Aggregate entry value', inr(prices), 'Across all modeled deals', 'indian-rupee'),
      metric('Cities covered', qty(new Set(deals.map(deal => deal.market.city)).size), 'Tier 1 and Tier 2', 'map-pin'),
      metric('Sample RERA matches', qty(deals.filter(deal => deal.rera_audit?.status === 'matched').length), 'Simulated registry records', 'shield-check')),
    el('div', {class: 'grid two'},
      panel('Entry value by city', 'Six largest exposures by modeled entry value', cityTotals.length ? chart('Entry value by city', cityTotals.map(row => row[0]),
        [{label: 'Entry value', data: cityTotals.map(row => row[1]), backgroundColor: '#147962', borderRadius: 5, maxBarThickness: 44}],
        {format: inr, fallback: table(['City', numberCol('Asking value')], cityTotals.map(([city, total]) => [city, inr(total)]), 'City exposure data')}) : empty('Deal exposure will appear when there are opportunities.')),
      panel('Highest-scoring opportunities', 'Composite score out of 100', ranks.length ? el('ul', {class: 'rank-list'}, ranks.slice(0, 4).map(deal =>
        el('li', {}, el('div', {}, linkToDeal(deal), el('small', {}, `${deal.market.city} · ${deal.market.name}`)), pill(deal.score.composite, 'green')))) : empty('No deals to rank.'))),
    panel('Opportunities', null, filters, list));
}

async function showDeal(dealId) {
  const current = ++dossierRequest;
  try {
    const deal = await api(`deals/${dealId}`);
    if (current === dossierRequest) renderDealDialog(deal);
  } catch (error) {
    if (current === dossierRequest) presentDialog('Deal dossier', empty(error.message, 'alert'));
  }
}

function renderDealDialog(deal) {
  const auditSlot = el('div');
  const showAudit = audit => {
    const statuses = {registry_match: 'Registry reference', jurisdiction_match: 'Jurisdiction', filings_current: 'Filings current'};
    auditSlot.replaceChildren(registryPill(audit), el('p', {class: 'muted'}, audit?.detail ?? 'Run a simulated registry audit.'),
      audit?.checks ? el('ul', {class: 'audit-list'}, Object.entries(audit.checks).map(([key, value]) =>
        el('li', {}, statuses[key] ?? key, value === null ? 'Unassessed' : value ? 'Yes' : 'No'))) : null);
  };
  showAudit(deal.rera_audit);
  const verify = button('Run simulated audit', async () => {
    verify.disabled = true;
    try {
      const audit = await api(`deals/${deal.id}/verify-rera`, {method: 'POST'});
      showAudit(audit);
      notify('Registry audit recorded.');
      if (state.route === 'deals' || state.route === 'matches') refresh();
    } catch (error) { auditSlot.append(el('p', {role: 'alert', class: 'form-message'}, error.message)); }
    finally { verify.disabled = false; }
  }, {glyph: 'shield-check', small: true});
  presentDialog(deal.name, el('div', {},
    el('p', {class: 'muted'}, `${deal.market.name}, ${deal.market.city} · ${viewAsset(deal.asset_type)} · ${qty(deal.terms.area_sqft)} sq ft`),
    el('div', {class: 'actions form-actions'}, pill(evidenceLabel(deal.provenance)), pill(`${evidenceLabel(deal.terms_basis)} terms`),
      deal.archived && pill('Archived', 'warn')),
    el('div', {class: 'actions form-actions'}, !deal.archived && [
      button('Underwrite deal', () => loadDealUnderwriting(deal), {primary: true, glyph: 'calculator'}),
      button('Add to deal room', () => pipelineDialog(null, deal), {glyph: 'plus'}),
      button('Edit deal', () => editDeal(deal), {glyph: 'pencil'}),
    ], button(deal.archived ? 'Restore deal' : 'Archive deal', () => archiveDialog(deal), {glyph: 'archive'}),
    button('Print dossier', () => window.print(), {glyph: 'printer'})),
    el('div', {class: 'grid metrics form-actions'}, metric('Modeled entry', inr(deal.terms.agreement_price)), metric('Modeled exit', inr(deal.terms.exit_price)),
      metric('Annualized equity IRR', pct(deal.indicative_irr)), metric('Composite score', qty(deal.score.composite))),
    deal.pilot_reference && panel('Pilot evidence', null, pilotReferenceBlock(el, deal.pilot_reference)),
    panel('Comparable transactions', deal.source === 'sample' ? 'Sample transaction data' : 'Entered comparable sales',
      table(['Comparable', numberCol('Area (sq ft)'), numberCol('Sale price'), numberCol('Price / sq ft'), 'Age and source'],
        deal.comps.map(comp => [comp.name, qty(comp.area_sqft), inr(comp.sale_price), inr(comp.price_sqft),
          `${comp.months_ago} mo · ${evidenceLabel(comp.provenance)}${comp.recent ? '' : ' · Excluded from scoring'}`]), 'Comparable properties')),
    panel('RERA audit', 'Simulated registry · reference ' + (deal.rera_number ?? 'unavailable'), auditSlot, verify),
    panel('Score breakdown', 'Four equally weighted components',
      el('ul', {class: 'audit-list'}, [['RERA', 'rera'], ['Comparables', 'comparables'], ['Liquidity', 'liquidity'], ['Exit spread', 'spread']].map(([label, key]) =>
        el('li', {}, label, pill(deal.score[key])))))));
}

function newDeal({pilot = false} = {}) {
  const markets = pilot ? state.markets.filter(market => ['Delhi', 'Gurugram'].includes(market.city)) : state.markets;
  const defaultMarket = pilot
    ? state.pilot.items.find(item => item.id === state.pilot.selectedId)?.market_id
    : null;
  const fields = el('div', {class: 'form-grid'},
    field('name', 'Deal name', {type: 'text', maxlength: 100, required: true}),
    field('market', 'Micromarket', {options: markets.map(m => [m.id, `${pilotCityLabel(m.city)} · ${m.name}`]), value: defaultMarket, required: true}),
    field('asset', 'Asset class', {options: assetChoices}),
    field('rera', 'RERA number', {type: 'text', minlength: 3, maxlength: 64, pattern: '[A-Za-z0-9\\x2F\\x2D]+'}),
    field('price', 'Agreement price (₹)', {min: '.01', max: 1e12, step: '.01', required: true}),
    field('circle', 'Circle-rate value (₹)', {min: '.01', max: 1e12, step: '.01', required: true}),
    field('exit', 'Expected exit price (₹)', {min: '.01', max: 1e12, step: '.01', required: true}),
    field('area', 'Area (sq ft)', {min: '.01', max: 1e12, step: '.01', required: true}));
  const evidence = pilot && el('div', {class: 'grid form-actions'},
    el('div', {class: 'form-grid'},
      field('possession', 'Possession assumption', {options: [['ready_oc_received', 'Ready · OC received'], ['under_construction', 'Under construction / OC pending']]}),
      field('hold', 'Hold (months)', {required: true, min: 1, max: 120, step: 1, value: 24})),
    field('thesis', 'Why might it flip?', {type: 'textarea', rows: 2, maxlength: 400, required: true}),
    field('diligence', 'What should be verified?', {type: 'textarea', rows: 2, maxlength: 300, required: true}),
    field('source_url', 'Public source link (optional, omit query or fragment)', {type: 'url', maxlength: 2048}),
    el('details', {class: 'form-block'}, el('summary', {}, 'Financing, rent and work costs'),
      el('div', {class: 'form-grid'},
        field('ltv', 'Loan LTV (%)', {min: 0, max: 89.99, step: '.01', value: 45}),
        field('rent', 'Monthly rent (₹)', {min: 0, max: 1e12, step: '.01', value: 0}),
        field('maintenance', 'Monthly maintenance (₹)', {min: 0, max: 1e12, step: '.01', value: 0}),
        field('renovation', 'Renovation budget (₹)', {min: 0, max: 1e12, step: '.01', value: 0}))),
    el('details', {class: 'form-block'}, el('summary', {}, 'Add a comparable sale (optional)'),
      el('div', {class: 'form-grid'},
        field('comp_name', 'Comparable name', {type: 'text', maxlength: 100}),
        field('comp_price', 'Comparable sale price (₹)', {min: 1, max: 1e12, step: 1}),
        field('comp_area', 'Comparable area (sq ft)', {min: 1, max: 1e7, step: 1}),
        field('comp_age', 'Comparable age (months)', {min: 0, max: 120, step: 1}))));
  const form = el('form', {}, fields, evidence,
    el('div', {class: 'form-actions'}, button(pilot ? 'Add to pilot' : 'Create deal', null, {primary: true, submit: true})));
  runForm(form, async values => {
    const market = markets.find(item => item.id === Number(values.get('market')));
    if (!market) throw new Error('Choose a micromarket.');
    const payload = {
      name: values.get('name'), asset_type: values.get('asset'), micromarket_id: market.id,
      rera_number: values.get('rera') || null,
      terms: {city: market.city, agreement_price: values.get('price'), circle_rate_value: values.get('circle'),
        exit_price: values.get('exit'), area_sqft: values.get('area')},
    };
    if (pilot) {
      Object.assign(payload.terms, {holding_months: Number(values.get('hold')), construction_status: values.get('possession'),
        ltv_pct: (Number(values.get('ltv') || '45') / 100).toFixed(4), monthly_rent: values.get('rent') || '0',
        monthly_maintenance: values.get('maintenance') || '0', capital_renovation_cost: values.get('renovation') || '0'});
      payload.pilot_evidence = {thesis: values.get('thesis'), diligence: values.get('diligence'), source_url: values.get('source_url') || null};
      const comp = ['comp_name', 'comp_price', 'comp_area', 'comp_age'].map(name => values.get(name).trim());
      if (comp.some(Boolean)) {
        if (!comp.every(Boolean)) throw new Error('Complete the comparable name, price, area and age.');
        payload.comps = [{name: comp[0], sale_price: Number(comp[1]), area_sqft: Number(comp[2]), months_ago: Number(comp[3])}];
      }
    }
    const result = await api('deals', {method: 'POST', body: payload});
    notify(pilot ? 'Property added to the pilot.' : 'Deal created.');
    if (pilot) {
      state.pilot.selectedId = result.id;
      if (state.pilot.city && state.pilot.city !== market.city) state.pilot.city = market.city;
      if (state.pilot.source && state.pilot.source !== 'user') state.pilot.source = '';
      if (dialog.open) dialog.close();
    } else renderDealDialog(result);
    refresh();
  });
  presentDialog(pilot ? 'Add pilot property' : 'Add deal', form);
}

function comparableEditor(comp, index) {
  return el('fieldset', {class: 'form-grid comp-editor'}, el('legend', {}, comp ? `Comparable ${index + 1}` : 'New comparable'),
    field(`comp-name-${index}`, 'Comparable name', {type: 'text', maxlength: 100, value: comp?.name}),
    field(`comp-price-${index}`, 'Sale price (₹)', {min: 1, max: 1e12, step: 1, value: comp?.sale_price}),
    field(`comp-area-${index}`, 'Comparable area (sq ft)', {min: 1, max: 1e7, step: 1, value: comp?.area_sqft}),
    field(`comp-age-${index}`, 'Age (months)', {min: 0, max: 120, step: 1, value: comp?.months_ago}));
}

function editDeal(deal) {
  const terms = deal.terms;
  const comps = deal.provenance === 'sample' ? [] : [...deal.comps, null];
  const advanced = el('details', {class: 'form-block'}, el('summary', {}, 'Buyer, financing and costs'),
    el('div', {class: 'form-grid'},
      field('buyer_profile', 'Buyer profile', {options: buyerProfiles, value: terms.buyer_profile}),
      field('construction_status', 'Construction status', {options: constructionStatuses, value: terms.construction_status}),
      field('seller_residency', 'Seller residency', {options: sellerResidencies, value: terms.seller_residency}),
      modelFields(financeFields, terms), ['Noida', 'Lucknow'].includes(terms.city) && el('label', {class: 'checkbox'},
        el('input', {type: 'checkbox', name: 'up_authority_surcharge', checked: terms.up_authority_surcharge}), 'Apply UP authority surcharge')));
  const form = el('form', {},
    el('div', {class: 'form-grid'}, field('name', 'Deal name', {type: 'text', maxlength: 100, required: true, value: deal.name}),
      modelFields(coreFields, terms)),
    advanced,
    deal.provenance !== 'sample' && el('details', {class: 'form-block'}, el('summary', {}, 'Comparable sales'),
      el('p', {class: 'subtle'}, 'Sales older than 12 months stay in the dossier. The score uses recent transactions.'),
      comps.map(comparableEditor)),
    el('div', {class: 'actions form-actions'}, button('Save changes', null, {primary: true, submit: true}),
      button('Back to dossier', () => renderDealDialog(deal))));
  runForm(form, async values => {
    const changes = [];
    comps.forEach((comp, index) => {
      const [name, price, area, age] = ['name', 'price', 'area', 'age'].map(key => values.get(`comp-${key}-${index}`).trim());
      if (!comp && ![name, price, area, age].some(Boolean)) return;
      if (![name, price, area, age].every(Boolean)) throw new Error('Complete the name, price, area and age for each comparable.');
      const updated = {name, sale_price: Number(price), area_sqft: Number(area), months_ago: Number(age)};
      if (!comp || updated.name !== comp.name || updated.sale_price !== Number(comp.sale_price)
        || updated.area_sqft !== comp.area_sqft || updated.months_ago !== comp.months_ago) {
        changes.push(comp ? {...updated, id: comp.id} : updated);
      }
    });
    const nextTerms = {...terms, ...valuesOf(values, [...coreFields, ...financeFields]),
      buyer_profile: values.get('buyer_profile'), construction_status: values.get('construction_status'),
      seller_residency: values.get('seller_residency'), up_authority_surcharge: values.has('up_authority_surcharge')};
    if (nextTerms.seller_residency !== 'nri') nextTerms.lower_deduction_rate = null;
    const updated = await api(`deals/${deal.id}`, {method: 'PATCH', body: {
      revision: deal.revision, name: values.get('name'), terms: nextTerms,
      ...(changes.length ? {comps: changes} : {}),
    }});
    renderDealDialog(updated);
    notify('Deal saved. Rankings use the updated inputs.');
    refresh();
  });
  presentDialog('Edit deal', form);
}

function archiveDialog(deal) {
  const action = deal.archived ? 'Restore deal' : 'Archive deal';
  const form = el('form', {}, el('p', {}, deal.archived
    ? 'Restore this property to active inventory and rankings.'
    : 'Archive this property from active rankings. Its dossier, scenarios and pipeline history remain available.'),
  el('div', {class: 'actions form-actions'}, button(action, null, {primary: true, submit: true}),
    button('Back to dossier', () => renderDealDialog(deal))));
  runForm(form, async () => {
    if (deal.archived) await api(`deals/${deal.id}/restore`, {method: 'POST'});
    else await api(`deals/${deal.id}`, {method: 'DELETE'});
    dialog.close();
    notify(deal.archived ? 'Deal restored.' : 'Deal archived.');
    refresh();
  });
  presentDialog(action, form);
}

const buyerProfiles = [['male', 'Male'], ['female', 'Female sole owner'], ['joint', 'Joint'], ['corporate', 'Corporate']];
const constructionStatuses = [['ready_oc_received', 'Ready · OC received'], ['under_construction', 'Under construction']];
const sellerResidencies = [['resident', 'Resident'], ['nri', 'Non-resident (NRI)']];

const financeFields = [
  ['ltv_pct', 'Flip loan LTV (%)', .60, 'rate', 89.9999],
  ['annual_interest_rate', 'Flip loan annual interest (%)', .095, 'rate'],
  ['buy_brokerage_pct', 'Buy brokerage (%)', .01, 'rate'],
  ['sell_brokerage_pct', 'Sell brokerage (%)', .01, 'rate'],
  ['capital_renovation_cost', 'Capital renovation (₹)', 0, 'money'],
  ['monthly_maintenance', 'Monthly maintenance (₹)', 0, 'money'],
  ['monthly_rent', 'Monthly contracted rent (₹)', 0, 'money'],
  ['vacancy_pct', 'Vacancy (%)', .05, 'rate'],
  ['marginal_tax_rate', 'STCG marginal slab (%)', .30, 'rate'],
  ['builder_transfer_fee_per_sqft', 'Builder transfer fee (₹/sq ft)', 150, 'money'],
  ['nri_tds_rate', 'NRI gross withholding assumption (%)', .13, 'rate', 14.95, 13],
  ['lower_deduction_rate', 'Lower deduction certificate (%)', null, 'rate'],
  ['lrd_ltv_pct', 'LRD collateral LTV (%)', .65, 'rate'],
  ['lrd_interest_rate', 'LRD annual interest (%)', .09, 'rate'],
  ['lrd_tenor_months', 'LRD tenure (months)', 120, 'integer', 120, 1],
  ['lrd_min_dscr', 'LRD minimum DSCR (×)', 1.25, 'number', 5, 1],
];
const coreFields = [
  ['agreement_price', 'Agreement price (₹)', null, 'money', 1e12, .01],
  ['circle_rate_value', 'Circle-rate value (₹)', null, 'money', 1e12, .01],
  ['exit_price', 'Expected exit price (₹)', null, 'money', 1e12, .01],
  ['area_sqft', 'Area (sq ft)', null, 'money', 1e12, .01],
  ['holding_months', 'Holding period (months)', 21, 'integer', 120, 1],
];
function modelFields(specs, inputs) {
  return specs.map(([name, title, initial, type, max, min]) => {
    const value = inputs[name] ?? initial;
    const shown = value === null ? '' : type === 'rate' ? Number((Number(value) * 100).toFixed(4)) : value;
    return field(name, title, {value: shown, min: min ?? 0, max: max ?? (type === 'rate' ? 100 : 1e12),
      step: {rate: '.0001', money: '.01', integer: '1', number: '.0001'}[type], required: name !== 'lower_deduction_rate'});
  });
}
function valuesOf(formData, specs) {
  return Object.fromEntries(specs.map(([name, , , type]) => {
    const value = formData.get(name);
    if (value === '' || value === null) return [name, null];
    if (type === 'rate') return [name, (Number(value) / 100).toFixed(6)];
    return [name, type === 'integer' ? Number(value) : value];
  }));
}
function setUnderwriting(inputs, dealId, dealRevision = null) {
  state.under = {inputs: {...inputs}, dealId, dealRevision, result: null, sensitivity: null};
}
function loadDealUnderwriting(deal) {
  setUnderwriting(deal.terms, deal.id, deal.revision);
  if (dialog.open) dialog.close();
  if (location.hash === '#underwriting') refresh();
  else location.hash = '#underwriting';
}
function scenarioStatus(comparison) {
  if (!comparison) return 'Snapshot status unavailable';
  const status = {changed: 'Uses an earlier deal revision', archived: 'Linked deal archived',
    legacy_untracked: 'Source revision unavailable', current: 'Current deal revision', unlinked: 'Standalone case'};
  return `${status[comparison.deal_status]}${comparison.model_changed ? ' · model version changed' : ''}`;
}

function renderUnderwriting() {
  const draft = state.under;
  const inputs = draft.inputs ?? state.deals[0]?.terms ?? {};
  const results = el('div');
  const scenarios = el('div');
  const loadSelect = filterSelect('Use a deal', [['', 'Custom underwriting'], ...state.deals.map(deal => [deal.id, deal.name])],
    draft.dealId ?? '', selection => {
      const deal = state.deals.find(item => item.id === Number(selection));
      if (deal) loadDealUnderwriting(deal);
      else { setUnderwriting(inputs, null); renderCurrent(); }
    });
  const marketChoices = cityChoices();
  const city = field('city', 'Underwriting city', {options: marketChoices, value: inputs.city, required: true});
  const authority = el('input', {type: 'checkbox', name: 'up_authority_surcharge', checked: inputs.up_authority_surcharge});
  const syncAuthority = () => {
    authority.disabled = !['Noida', 'Lucknow'].includes(city.querySelector('select').value);
    if (authority.disabled) authority.checked = false;
  };
  const residency = field('seller_residency', 'Seller residency', {options: sellerResidencies, value: inputs.seller_residency});
  const advanced = el('details', {class: 'form-block', open: draft.advanced}, el('summary', {}, 'Financing, carry and tax assumptions'),
    el('div', {class: 'form-grid'}, modelFields(financeFields, inputs), el('label', {class: 'checkbox'}, authority, 'Apply UP authority surcharge')));
  advanced.addEventListener('toggle', () => { draft.advanced = advanced.open; });
  const form = el('form', {}, el('div', {class: 'form-grid'}, city, modelFields(coreFields, inputs),
    field('buyer_profile', 'Buyer profile', {options: buyerProfiles, value: inputs.buyer_profile}),
    field('construction_status', 'Construction status', {options: constructionStatuses, value: inputs.construction_status}), residency),
    advanced, el('div', {class: 'actions form-actions'}, button('Calculate returns', null, {primary: true, glyph: 'calculator', submit: true})));
  function read(values) {
    const terms = {...valuesOf(values, [...coreFields, ...financeFields]), city: values.get('city'),
      buyer_profile: values.get('buyer_profile'), construction_status: values.get('construction_status'),
      seller_residency: values.get('seller_residency'), up_authority_surcharge: values.has('up_authority_surcharge')};
    if (terms.seller_residency !== 'nri') terms.lower_deduction_rate = null;
    return terms;
  }
  syncAuthority();
  form.addEventListener('input', () => {
    syncAuthority();
    draft.inputs = read(new FormData(form));
    if (draft.dealId && state.deals.find(deal => deal.id === draft.dealId)?.market.city !== draft.inputs.city) {
      draft.dealId = null;
      draft.dealRevision = null;
      loadSelect.querySelector('select').value = '';
    }
  });
  const update = () => {
    results.replaceChildren(draft.result ? underwritingOutputs(draft) : empty('Enter assumptions and calculate to view returns, tax and financing.'));
    scenarios.replaceChildren(state.scenarios.length ? table(['Scenario', 'Snapshot status', 'Tax regime', numberCol('Post-tax profit'), 'Action'],
      state.scenarios.map(scenario => [scenario.name, scenarioStatus(scenario.comparison), scenario.result.capital_gains_regime, inr(scenario.result.post_tax_net_profit),
        button('Load', () => reloadScenario(scenario), {small: true})]), 'Saved scenarios') : empty('No scenarios saved.'));
    icons();
  };
  function reloadScenario(scenario) {
    const sourceRevision = scenario.comparison?.saved_deal_revision ?? null;
    setUnderwriting(scenario.inputs, scenario.deal_id, sourceRevision);
    Object.assign(state.under, {result: scenario.result, resultInputs: scenario.inputs, resultDealId: scenario.deal_id,
      resultDealRevision: sourceRevision, loadedScenario: scenario.comparison});
    renderCurrent();
    notify('Scenario loaded. Calculate to refresh sensitivity.');
  }
  runForm(form, async values => {
    const terms = read(values);
    const detach = draft.loadedScenario?.deal_status === 'archived';
    const resultDealId = detach ? null : draft.dealId;
    const resultDealRevision = resultDealId ? draft.dealRevision : null;
    const options = {method: 'POST', body: terms};
    const [result, sensitivity] = await Promise.all([api('underwriting/calculate', options), api('underwriting/sensitivity', options)]);
    if (state.under !== draft) return;
    if (detach) {
      draft.dealId = null;
      draft.dealRevision = null;
      loadSelect.querySelector('select').value = '';
    }
    Object.assign(draft, {result, sensitivity, resultInputs: terms, resultDealId, resultDealRevision, loadedScenario: null});
    update();
    notify('Underwriting calculated.');
  });
  main.append(heading('Underwriting', 'Model flip returns and lease rental financing with auditable cash flows.'),
    panel('Transaction assumptions', 'All form amounts are in rupees. Percent fields use whole percentages.', loadSelect, el('div', {class: 'form-actions'}, form)),
    results, panel('Saved scenarios', null, scenarios));
  update();
}

function underwritingOutputs(draft) {
  const result = draft.result;
  const d = result.duties;
  const lrd = result.lrd;
  const rows = entries => el('ul', {class: 'audit-list'}, entries.map(([label, value]) =>
    el('li', {}, label, el('strong', {class: 'num'}, value))));
  const cf = result.cash_flows.map((value, month) => [month, inr(value)]);
  const cliff = result.ltcg_cliff;
  return el('div', {},
    el('p', {class: 'notice'}, result.planning_notice ?? 'Saved planning assumptions. Review transaction-specific taxes and evidence before relying on them.'),
    draft.loadedScenario && el('p', {class: 'notice'}, `${scenarioStatus(draft.loadedScenario)}. Showing the saved calculation.`),
    el('div', {class: 'grid metrics'},
      metric('Annualized equity IRR', pct(result.annualized_equity_irr), 'Monthly cash-flow model', 'chart-no-axes-combined'),
      metric('Post-tax net profit', inr(result.post_tax_net_profit), 'After economic carry', 'indian-rupee'),
      metric('Capital gains tax', inr(result.capital_gains_tax), `${result.capital_gains_regime} · ${pct(result.capital_gains_tax_rate)}`, 'receipt'),
      metric('Starting equity', inr(result.purchase_equity), `${multiple(result.equity_multiple)} equity multiple`, 'wallet')),
    result.downside && panel('5% lower exit', `Modeled exit of ${inr(result.downside.exit_price)}`, rows([
      ['Post-tax net profit', inr(result.downside.post_tax_net_profit)], ['Margin on acquisition cost', pct(result.downside.net_margin)],
      ['Capital gains tax', inr(result.downside.capital_gains_tax)], ['Annualized equity IRR', pct(result.downside.annualized_equity_irr)],
    ])),
    cliff && el('p', {class: 'notice'}, el('strong', {}, cliff.label), ` · Profit change at month 24: ${inr(cliff.post_tax_profit_change)}. Tax savings: ${inr(cliff.tax_savings)} over ${cliff.extra_months} additional months.`),
    result.warnings.map(warning => el('p', {class: 'notice'}, warning)),
    el('div', {class: 'grid equal two'},
      panel('Acquisition and tax audit', `Planning model ${result.model_version}`, rows([
        ['Assessable value', inr(d.assessable_value)], ['Base stamp duty', inr(d.base_stamp_duty)],
        ['Cess on base duty', inr(d.cess_on_stamp_duty)], ['Surcharge on base duty', inr(d.surcharge_on_stamp_duty)],
        ['Mumbai Metro Cess', inr(d.metro_cess)], ['Delhi corporate surcharge', inr(d.corporate_surcharge)],
        ['Stamp duty concession', inr(d.stamp_concession)], ['Authority surcharge', inr(d.authority_surcharge)],
        ['Total stamp duty', inr(d.stamp_duty)], ['Registration', inr(d.registration)], ['Transfer duty', inr(d.transfer_duty)],
        ['GST', inr(result.gst)], ['Builder transfer fee', inr(result.builder_transfer_fee)], ['Buy brokerage', inr(result.buy_brokerage)],
        ['Sell brokerage', inr(result.sell_brokerage)], ['Capital renovation', inr(result.renovation_cost)],
        ['Allowable tax basis', inr(result.allowable_cost_basis)], ['Taxable capital gain', inr(result.taxable_capital_gain)],
        ['Modeled circle-rate threshold', inr(result.safe_harbor_threshold)], ['Modeled deemed-value differential', inr(result.phantom_taxable_differential)],
        ['Reference buyer / seller screening', `${result.circle_rate_reference.buyer_screening_alert ? 'Flagged' : 'Clear'} / ${result.circle_rate_reference.seller_screening_alert ? 'Flagged' : 'Clear'}`],
      ])),
      el('div', {}, panel('Buyer withholding', result.tds.section, rows([
        ['Modeled withholding', inr(result.tds.withholding)], ['Modeled rate', pct(result.tds.rate)], ['Seller payout', inr(result.tds.seller_payout)],
        ['Additional buyer cost', inr(result.tds.additional_buyer_cost)], ['Resident higher-value estimate', inr(result.tds.resident_higher_value_estimate)],
      ])), panel('Lease rental discounting', 'Indicative loan sized by collateral and scheduled debt coverage', rows([
        ['Monthly net operating income', inr(lrd.monthly_net_operating_income)], ['Gross rental yield', pct(lrd.gross_rental_yield)],
        ['Net rental yield', pct(lrd.net_rental_yield)], ['Collateral limit', inr(lrd.ltv_limit)], ['Income limit', inr(lrd.dscr_limit)],
        ['Indicative LRD proceeds', inr(lrd.indicative_lrd_proceeds)], ['Monthly DSCR payment cap', inr(lrd.monthly_dscr_payment_limit)],
        ['Monthly debt service', inr(lrd.monthly_lrd_debt_service)],
        ['Debt service coverage', multiple(lrd.dscr)], ['Annual cash after debt', inr(lrd.annual_cash_after_debt_service)],
        ['Yield on equity after LRD', pct(lrd.yield_on_equity_after_lrd)],
      ])))),
    panel('Monthly equity cash flows', `Interest carry ${inr(result.total_interest_carry)} · Loan payoff ${inr(result.loan_principal)} · Net monthly carry ${inr(result.monthly_net_cash_flow)}`,
      el('div', {class: 'cashflow-list'}, table(['Month', numberCol('Net equity cash flow')], cf, 'Monthly equity cash flow'))),
    draft.sensitivity && sensitivityPanel(draft.sensitivity),
    el('div', {class: 'actions'}, draft.loadedScenario?.deal_status !== 'archived' &&
      button('Save scenario', () => saveScenario(draft), {primary: true, glyph: 'bookmark'}),
      button('Print underwriting', () => window.print(), {glyph: 'printer'})));
}
function sensitivityPanel(data) {
  return panel('Exit price × hold sensitivity', 'Annualized equity IRR and gain classification by scenario',
    table(['Holding period', ...data.exit_price_changes.map(change => numberCol(pct(change)))], data.rows.map((row, index) => [
      `${row.holding_months} months`, ...row.cases.map((cell, col) => {
        const value = cell?.annualized_equity_irr;
        const tone = value == null ? '' : value < 0 ? 'heat-negative' : 'heat-positive';
        return el('td', {class: `num ${tone}${index === 2 && col === 2 ? ' heat-base' : ''}`}, pct(value),
          cell && el('div', {class: 'subtle'}, cell.capital_gains_regime, ' · ', inr(cell.post_tax_net_profit)));
      }),
    ]), 'Sensitivity matrix'));
}
function saveScenario(draft) {
  const form = el('form', {}, field('name', 'Scenario name', {type: 'text', maxlength: 100, required: true}),
    el('div', {class: 'form-actions'}, button('Save', null, {primary: true, submit: true})));
  runForm(form, async values => {
    await api('underwriting/scenarios', {method: 'POST', body: {name: values.get('name'),
      deal_id: draft.resultDealId, deal_revision: draft.resultDealRevision, inputs: draft.resultInputs}});
    dialog.close();
    notify('Scenario saved.');
    refresh();
  });
  presentDialog('Save scenario', form);
}

function renderMatches() {
  const filters = el('div', {class: 'filters'},
    filterSelect('Investor persona', Object.entries(personas), state.persona, value => { state.persona = value; refresh(); }),
    filterSelect('City', [['', 'All cities'], ...cityChoices()], state.matchCity, value => { state.matchCity = value; refresh(); }));
  const matched = state.matches.map(row => [linkToDeal(row.deal), `${row.deal.market.city} · ${row.deal.market.name}`,
    pill(row.match_score, 'green'), pct(row.deal.score.discount_to_benchmark), pct(row.deal.indicative_net_yield),
    registryPill(row.deal.rera_audit)]);
  const marketRows = state.markets.filter(market => !state.matchCity || state.matchCity === market.city)
    .map(market => [market.name, market.city, `Tier ${market.tier}`, inr(market.median_price_sqft),
      `${market.liquidity_days} days`, pct(market.annual_growth_bps / 10_000)]);
  const descriptions = {
    value_flipper: 'Emphasizes comparable sales, acquisition pricing and expected exit spread.',
    income_investor: 'Emphasizes recurring net rent and income-producing commercial assets.',
    capital_preserver: 'Emphasizes registry evidence and resale liquidity, with a construction risk adjustment.',
    growth_investor: 'Emphasizes baseline micromarket growth and exit spread.',
  };
  main.append(heading('Market intelligence', 'Compare micromarkets and rank deals for a selected investment mandate.'),
    panel('Investor matches', descriptions[state.persona], filters,
      table(['Deal', 'Micromarket', numberCol('Fit score'), numberCol('Discount to benchmark'), numberCol('Net rental yield'), 'RERA audit'], matched, 'Investor matches')),
    panel('Micromarkets', 'Pricing, liquidity and annual growth from the sample dataset',
      table(['Micromarket', 'City', 'Coverage', numberCol('Median / sq ft'), numberCol('Liquidity'), numberCol('Annual growth')], marketRows, 'Micromarket benchmarks')));
}

function pipelineDialog(item = null, preselected = null) {
  const dealChoices = preselected && !state.deals.some(deal => deal.id === preselected.id)
    ? [...state.deals, preselected] : state.deals;
  const dealSelection = item ? el('p', {class: 'muted'}, item.deal_name) : field('deal', 'Deal', {required: true,
    options: dealChoices.map(deal => [deal.id, `${deal.name} · ${deal.market.city}`]), value: preselected?.id});
  const stageChoices = item?.stage === 'Closed' ? ['Closed'] : item?.stage === 'Closing' ? stages : stages.slice(0, -1);
  const form = el('form', {}, dealSelection, el('div', {class: 'grid form-actions'},
    field('stage', 'Stage', {options: stageChoices.map(stage => [stage, stage]), value: item?.stage ?? stages[0]}),
    field('owner', 'Owner or team', {type: 'text', required: true, maxlength: 100, value: item?.owner}),
    field('next_action', 'Next action', {type: 'textarea', required: true, maxlength: 280, rows: 3, value: item?.next_action})),
  el('div', {class: 'form-actions'}, button(item ? 'Update item' : 'Add to pipeline', null, {primary: true, submit: true})));
  runForm(form, async values => {
    const payload = {stage: values.get('stage'), owner: values.get('owner'), next_action: values.get('next_action')};
    if (item) await api(`pipeline/${item.id}`, {method: 'PATCH', body: payload});
    else await api('pipeline', {method: 'POST', body: {...payload, deal_id: Number(values.get('deal'))}});
    dialog.close();
    notify(item ? 'Pipeline item updated.' : 'Deal added to the pipeline.');
    if (state.route === 'pipeline') refresh();
    else location.hash = '#pipeline';
  });
  presentDialog(item ? 'Edit pipeline item' : 'Add deal to pipeline', form);
}

function renderPipeline() {
  const partnerList = el('div');
  function renderPartners() {
    const partners = state.partners.filter(partner => !state.partnerCategory || partner.category === state.partnerCategory);
    partnerList.replaceChildren(partners.length ? el('div', {class: 'grid partner-grid'}, partners.map(partner =>
      el('article', {class: 'partner'}, el('h3', {}, partner.name), el('p', {class: 'subtle'}, `${partner.city} · ${partner.category}`),
        el('p', {}, partner.specialty), el('p', {class: 'subtle'}, 'Sample listing · capacity unverified'))))
      : empty('No partners match this category.'));
  }
  main.append(heading('Deal room', 'Track execution from screening through closing.',
    button('Add pipeline item', () => pipelineDialog(), {primary: true, glyph: 'plus'})),
    el('div', {class: 'grid board', tabindex: '0', role: 'region', 'aria-label': 'Deal pipeline by stage'}, stages.map(stage => {
      const deals = state.pipeline.filter(item => item.stage === stage);
      return el('section', {class: 'stage'}, el('h2', {}, stage, pill(deals.length)), deals.length
        ? deals.map(item => el('article', {class: 'pipeline-card'}, el('h3', {}, linkToDeal({...item, id: item.deal_id})),
          el('span', {class: 'subtle'}, `${item.city} · ${item.owner}`), el('p', {}, item.next_action),
          item.deal_archived ? pill('Archived deal', 'warn') : button('Edit item', () => pipelineDialog(item), {small: true}))) : el('p', {class: 'subtle'}, 'No deals at this stage.'));
    })),
    panel('Execution partners', 'Sample directory covering financing, valuations, legal and transaction execution',
      el('div', {class: 'filters'}, filterSelect('Partner category', [['', 'All categories'], ...['Legal', 'Valuation', 'Financing', 'Execution'].map(value => [value, value])],
        state.partnerCategory, category => { state.partnerCategory = category; renderPartners(); })), partnerList));
  renderPartners();
}

const economyFields = [
  ['annual_transactions', 'Year-one transactions', 120, 'integer', 100000, 1],
  ['average_deal_value', 'Average deal value (₹)', 12500000, 'money', 1e12, .01],
  ['b2b_share', 'B2B transaction share (%)', .65, 'rate'],
  ['b2b_take_rate', 'B2B take rate (%)', .012, 'rate'],
  ['b2c_take_rate', 'B2C take rate (%)', .018, 'rate'],
  ['annual_growth', 'Annual volume growth (%)', .3, 'rate'],
  ['annual_fixed_cost', 'Year-one fixed cost (₹)', 8500000, 'money'],
  ['cost_per_deal', 'Year-one variable cost per deal (₹)', 18000, 'money'],
  ['annual_cost_growth', 'Annual cost growth (%)', .1, 'rate'],
];
function renderEconomics() {
  const economics = state.economics;
  const result = economics.result;
  const form = el('form', {}, el('div', {class: 'form-grid three'}, modelFields(economyFields, economics.inputs ?? result.assumptions)),
    el('div', {class: 'form-actions'}, button('Run simulation', null, {primary: true, submit: true, glyph: 'chart-no-axes-combined'})));
  form.addEventListener('input', () => { economics.inputs = valuesOf(new FormData(form), economyFields); });
  runForm(form, async values => {
    const inputs = valuesOf(values, economyFields);
    const params = new URLSearchParams(inputs);
    const updated = await api(`economics/simulate?${params}`);
    economics.inputs = inputs;
    economics.result = updated;
    if (state.route === 'economics') renderCurrent();
    notify('Five-year forecast updated.');
  });
  const fifth = result.years[4];
  main.append(heading('Platform economics', 'Model five years of transaction volume, fee revenue and operating contribution.'),
    el('div', {class: 'grid metrics'}, metric('Year 5 transactions', qty(fifth.transactions), 'B2B and B2C combined', 'layers-3'),
      metric('Year 5 revenue', inr(fifth.revenue), `${pct(fifth.effective_take_rate)} effective take rate`, 'indian-rupee'),
      metric('Year 5 EBITDA', inr(fifth.ebitda), `${pct(fifth.ebitda_margin)} EBITDA margin`, 'chart-no-axes-combined'),
      metric('Break-even year', result.break_even_year ?? 'Outside horizon', `Cumulative EBITDA ${inr(result.cumulative_ebitda)}`, 'target')),
    panel('Operating assumptions', null, form), panel('Fee revenue and EBITDA', 'Five-year forecast',
      chart('Revenue and EBITDA by year', result.years.map(row => `Year ${row.year}`), [
        {label: 'Fee revenue', data: result.years.map(row => Number(row.revenue)), backgroundColor: '#147962', borderRadius: 5},
        {label: 'EBITDA', data: result.years.map(row => Number(row.ebitda)), backgroundColor: '#547995', borderRadius: 5},
      ], {format: inr, fallback: table(['Year', numberCol('Fee revenue'), numberCol('EBITDA')],
        result.years.map(row => [row.year, inr(row.revenue), inr(row.ebitda)]), 'Forecast chart data')})),
    panel('Unit economics', null, table(['Year', numberCol('B2B / B2C deals'), numberCol('GMV'), numberCol('B2B revenue'),
      numberCol('B2C revenue'), numberCol('Fixed cost'), numberCol('Variable cost'), numberCol('Contribution'), numberCol('EBITDA')],
    result.years.map(y => [y.year, `${qty(y.b2b_transactions)} / ${qty(y.b2c_transactions)}`, inr(y.gmv), inr(y.b2b_revenue),
      inr(y.b2c_revenue), inr(y.fixed_cost), inr(y.variable_cost), inr(y.contribution), el('span', {class: signed(y.ebitda)}, inr(y.ebitda))]), 'Yearly economics')));
}

function clearCharts() { charts.splice(0).forEach(instance => instance.destroy()); }
function renderPilotWorkspace() {
  main.append(renderPilot(state.pilot, {el, button, metric, inr, pct, qty, empty, showDeal, filterSelect, icon, icons,
    storeViewPreferences,
    addDeal: () => newDeal({pilot: true}),
    loadDeal: id => api(`deals/${id}`).then(loadDealUnderwriting, error => presentDialog('Underwriting', empty(error.message, 'alert'))),
  }));
}
const views = {pilot: renderPilotWorkspace, deals: renderDeals, underwriting: renderUnderwriting,
  matches: renderMatches, pipeline: renderPipeline, economics: renderEconomics};
function renderCurrent() {
  clearCharts();
  main.replaceChildren();
  views[state.route]();
  main.dataset.renderedRoute = state.route;
  icons();
}
async function refresh({focus = false} = {}) {
  const current = ++revision;
  controller?.abort();
  controller = new AbortController();
  const {signal} = controller;
  const route = state.route;
  if (!main.firstChild || focus) {
    delete main.dataset.renderedRoute;
    clearCharts();
    main.replaceChildren(heading(routes[route]), empty('Loading workspace…'));
    if (focus) main.focus();
  }
  main.setAttribute('aria-busy', 'true');
  try {
    const marketRequest = route === 'economics' ? Promise.resolve([]) : allItems('micromarkets', signal);
    const dealRequest = route === 'deals' ? allItems('deals?include_archived=true', signal)
      : ['underwriting', 'pipeline'].includes(route) ? allItems('deals', signal) : Promise.resolve([]);
    const requests = [
      marketRequest, dealRequest,
      route === 'underwriting' ? allItems('underwriting/scenarios', signal) : Promise.resolve([]),
      route === 'matches' ? allItems(`matches?${new URLSearchParams({persona: state.persona, ...(state.matchCity && {city: state.matchCity})})}`, signal, 'offset') : Promise.resolve([]),
      route === 'pipeline' ? allItems('pipeline', signal) : Promise.resolve([]),
      route === 'pipeline' ? allItems('partners', signal) : Promise.resolve([]),
      route === 'economics' && !state.economics.result ? api('economics/simulate', {signal}) : Promise.resolve(null),
      route === 'pilot' ? allItems('pilot', signal, 'offset') : Promise.resolve([]),
    ];
    const [markets, deals, scenarios, matches, pipeline, partners, economics, pilotItems] = await Promise.all(requests);
    if (current !== revision) return;
    Object.assign(state, {markets, deals, scenarios, matches, pipeline, partners});
    if (route === 'pilot') state.pilot.items = pilotItems;
    if (economics) state.economics.result = economics;
    const retryFocused = document.activeElement?.closest('.refresh-error');
    renderCurrent();
    if (retryFocused) main.focus();
  } catch (error) {
    if (current !== revision || error.name === 'AbortError') return;
    const retry = button('Retry', () => refresh());
    const banner = el('div', {class: 'refresh-error'}, empty(error.message, 'alert'), retry);
    main.querySelector('.refresh-error')?.remove();
    if (main.dataset.renderedRoute === route) main.prepend(banner);
    else main.replaceChildren(heading(routes[route]), banner);
    retry.focus();
  } finally {
    if (current === revision) main.removeAttribute('aria-busy');
  }
}
function navigate() {
  const candidate = location.hash.slice(1);
  if (candidate === 'main') return;
  dossierRequest += 1;
  if (dialog.open) dialog.close();
  state.route = Object.hasOwn(routes, candidate) ? candidate : 'pilot';
  if (!Object.hasOwn(routes, candidate)) history.replaceState(null, '', '#pilot');
  document.querySelector('#breadcrumb').textContent = routes[state.route];
  document.title = `${routes[state.route]} | FlipPro India`;
  for (const item of document.querySelectorAll('[data-route]')) {
    if (item.dataset.route === state.route) item.setAttribute('aria-current', 'page');
    else item.removeAttribute('aria-current');
  }
  refresh({focus: true});
}
document.querySelector('#units').addEventListener('change', event => {
  state.unit = event.target.value;
  storeViewPreferences();
  if (main.dataset.renderedRoute && !main.hasAttribute('aria-busy') && !main.querySelector('.refresh-error')) renderCurrent();
});
document.querySelector('.skip').addEventListener('click', event => { event.preventDefault(); main.focus(); });
window.addEventListener('hashchange', navigate);
readViewPreferences();
document.querySelector('#units').value = state.unit;
icons();
navigate();
