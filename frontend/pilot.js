const BOTH_MARKETS = {north: 28.69, south: 28.34, west: 76.93, east: 77.36};
const CITY_LABELS = {Delhi: 'Delhi', Gurugram: 'Gurgaon'};
const SCORING = [
  ['net_margin', 'Post-tax margin', 35, 'Full points at a 12% margin on acquisition cost.'],
  ['downside', 'Downside margin', 25, 'Full points at an 8% margin after a 5% exit-price cut.'],
  ['entry_discount', 'Discount to recent comps', 25, 'Full points at a 15% discount to the median price per sq ft.'],
  ['possession', 'Possession assumption', 10, 'Awarded when the property is modeled as ready. Verify the certificate.'],
  ['comparable_depth', 'Comparable depth', 5, 'One point per entered sale from the last 12 months, up to five.'],
];

export function pilotCityLabel(city) { return CITY_LABELS[city] ?? city; }

export function pilotReferenceBlock(el, reference) {
  return el('div', {class: 'pilot-reference'},
    el('div', {}, el('h3', {}, 'Acquisition thesis'), el('p', {}, reference.thesis)),
    el('div', {}, el('h3', {}, 'What to verify'), el('p', {}, reference.diligence)),
    reference.entry_basis && el('p', {class: 'pilot-source-note'}, reference.entry_basis),
    reference.source_url && el('a', {href: reference.source_url, target: '_blank', rel: 'noopener noreferrer'}, reference.source_title));
}

function plotBounds(items, city) {
  if (!city || !items.length) return BOTH_MARKETS;
  const latitudes = items.map(item => item.location.latitude);
  const longitudes = items.map(item => item.location.longitude);
  return {
    north: Math.max(...latitudes) + .027, south: Math.min(...latitudes) - .027,
    east: Math.max(...longitudes) + .038, west: Math.min(...longitudes) - .038,
  };
}

function position(latitude, longitude, bounds) {
  const left = 100 * (longitude - bounds.west) / (bounds.east - bounds.west);
  const top = 100 * (bounds.north - latitude) / (bounds.north - bounds.south);
  return `left:${left}%;top:${top}%;`;
}

function mapLink(location) {
  const {latitude, longitude} = location;
  return `https://www.openstreetmap.org/?mlat=${latitude}&mlon=${longitude}#map=14/${latitude}/${longitude}`;
}

const THESIS_FOR_SAMPLE = {
  residential: 'Test the renovation allowance and exit assumption against recent transactions in the same building and layout.',
  commercial: 'Compare the model’s rent and exit assumption with current leases, registered transactions, and remaining tenant lock-in.',
};

function marginText(value, pct) {
  return value === null ? '—' : `${Number(value) > 0 ? '+' : ''}${pct(value)}`;
}

export function renderPilot(pilot, ui) {
  const {el, button, metric, inr, pct, qty, empty, addDeal, showDeal, loadDeal, filterSelect, icon, icons, storeViewPreferences} = ui;
  const all = pilot.items;
  const mapBody = el('div', {class: 'pilot-map-body'});
  const listBody = el('div', {class: 'pilot-rank-list'});
  const inspector = el('section', {class: 'pilot-inspector', tabindex: '-1', 'aria-label': 'Selected property analysis'});
  const currentSelection = el('p', {class: 'pilot-map-selection', 'aria-live': 'polite'});
  const resultCount = el('p', {class: 'subtle', 'aria-live': 'polite'});
  let filtered = [];
  let rowButtons = new Map();
  let markers = [];

  function sectionHeader(title, subheading, action) {
    return el('header', {class: 'pilot-panel-head'}, el('div', {}, el('h2', {}, title), el('p', {}, subheading)), action);
  }

  function renderInspector(item) {
    if (!item) {
      inspector.replaceChildren(empty('Select a deal on the map or shortlist to see its flippability analysis.'));
      return;
    }
    const showScore = `${item.score} / 100`;
    const interpretation = Number(item.stress_profit) >= 0
      ? 'Profit remains after a 5% exit-price cut.' : 'A 5% exit-price cut puts this case at a loss.';
    const comparableLabel = item.comp_count === 1 ? '1 recent comp' : `${item.comp_count} recent comps`;
    const evidence = {sample: 'Fictional evidence', entered_comps: 'Entered evidence · verification pending', needs_comps: 'Recent comps needed'};
    const entryComparison = item.entry_discount === null ? 'Recent comps needed' : `${marginText(item.entry_discount, pct)} vs comps`;
    const drivers = SCORING.map(([key, label, max]) =>
      el('div', {class: 'pilot-driver'}, el('span', {}, label),
        el('meter', {min: 0, max, value: item.components[key], 'aria-label': label}),
        el('span', {class: 'num'}, `${item.components[key]}/${max}`)));
    inspector.replaceChildren(
      sectionHeader(item.name, `${pilotCityLabel(item.city)} · ${item.market} · ${item.basis}`,
        el('div', {class: 'actions'},
          button('View dossier', () => showDeal(item.id), {glyph: 'file-text'}),
          button('Underwrite', () => loadDeal(item.id), {primary: true, glyph: 'calculator'}))),
      el('div', {class: 'grid pilot-figures'},
        metric('Modeled flippability', showScore, item.signal, 'gauge'),
        metric('After-cost profit', inr(item.after_cost_profit), `${marginText(item.net_margin, pct)} modeled margin`, 'indian-rupee'),
        metric('Profit at −5% exit', inr(item.stress_profit), `${marginText(item.stress_margin, pct)} modeled margin`, 'activity'),
        metric('Entry vs comparables', entryComparison, comparableLabel, 'layers-3')),
      el('div', {class: 'pilot-analysis-grid'},
        el('div', {class: 'pilot-analysis'},
          el('p', {class: 'pilot-evidence-summary'}, evidence[item.evidence_status]),
          item.terms_basis === 'user_entered' && el('p', {}, 'Model uses user-entered terms.'),
          el('h3', {}, 'Why it ranks here'),
          el('p', {}, `${interpretation} The model assumes ${inr(item.entry)} at entry, ${inr(item.exit_price)} at exit and a ${item.holding_months}-month hold.`),
          el('div', {class: 'pilot-drivers'}, drivers)),
        el('div', {class: 'pilot-analysis'},
          item.reference ? pilotReferenceBlock(el, item.reference)
            : el('div', {class: 'pilot-reference'}, el('h3', {}, 'Acquisition thesis'),
              el('p', {}, THESIS_FOR_SAMPLE[item.asset_type] ?? THESIS_FOR_SAMPLE.residential)),
          item.flags.length ? el('ul', {class: 'pilot-flags'}, item.flags.map(flag => el('li', {}, flag))) : null)),
      el('details', {class: 'pilot-method'}, el('summary', {}, 'How scoring works'),
        el('ul', {}, SCORING.map(([, label, max, note]) => el('li', {}, `${label} (${max} points). ${note}`))),
        el('p', {}, 'Scores rank modelled deals for review. A project reference only establishes the facts described in its source. Confirm unit availability, pricing and diligence before making an offer.')),
    );
    icons();
  }

  function choose(item) {
    pilot.selectedId = item?.id ?? null;
    storeViewPreferences();
    for (const [id, row] of rowButtons) {
      row.setAttribute('aria-pressed', String(id === pilot.selectedId));
    }
    for (const {button: marker, items} of markers) {
      marker.setAttribute('aria-pressed', String(items.some(value => value.id === pilot.selectedId)));
    }
    currentSelection.replaceChildren(...(item
      ? [el('strong', {}, item.market), ' · ', pilotCityLabel(item.city),
        item.location.precision === 'city' ? ' · city-level location' : '', ' · ',
        el('a', {href: mapLink(item.location), target: '_blank', rel: 'noopener noreferrer'}, 'Open map location')]
      : ['Choose a market or shortlist item.']));
    renderInspector(item);
  }

  function drawMap() {
    const groups = new Map();
    for (const item of filtered) {
      const {latitude, longitude} = item.location;
      const key = `${latitude}:${longitude}`;
      if (!groups.has(key)) groups.set(key, []);
      groups.get(key).push(item);
    }
    const bounds = plotBounds(filtered, pilot.city);
    const canvas = el('div', {class: 'pilot-map', role: 'group', 'aria-label': 'Interactive Delhi and Gurgaon micromarket map'},
      el('div', {class: 'pilot-map-north', 'aria-hidden': 'true'}, icon('move-up'), 'N'),
      el('div', {class: 'pilot-map-axis', 'aria-hidden': 'true'},
        el('span', {}, `${bounds.west.toFixed(2)}°E`), el('span', {}, `${bounds.east.toFixed(2)}°E`)));
    if (!pilot.city) {
      canvas.append(
        el('span', {class: 'pilot-map-city delhi', style: position(28.66, 77.16, bounds), 'aria-hidden': 'true'}, 'DELHI'),
        el('span', {class: 'pilot-map-city gurgaon', style: position(28.408, 76.995, bounds), 'aria-hidden': 'true'}, 'GURGAON'),
        el('span', {class: 'pilot-map-landmark', style: position(28.556, 77.087, bounds), 'aria-hidden': 'true'}, icon('plane'), 'IGI Airport'));
    }
    markers = [];
    for (const items of groups.values()) {
      const first = items[0];
      const {latitude, longitude} = first.location;
      const markets = [...new Set(items.map(item => item.market))];
      const title = `${markets.join(' / ')}, ${pilotCityLabel(first.city)} · ${items.length} ${items.length === 1 ? 'property' : 'properties'}`;
      const marker = el('button', {type: 'button', class: `pilot-pin ${first.city === 'Delhi' ? 'delhi' : 'gurgaon'}`,
        title, 'aria-label': title, 'aria-pressed': 'false', style: position(latitude, longitude, bounds),
        onclick: () => {
          const previous = items.findIndex(item => item.id === pilot.selectedId);
          choose(items[(previous + 1) % items.length]);
        }}, items.length);
      markers.push({button: marker, items});
      canvas.append(marker);
    }
    mapBody.replaceChildren(filtered.length ? canvas : empty('No properties match these filters.'));
  }

  function buildList() {
    rowButtons = new Map();
    const rows = filtered.map(item => {
      const row = el('button', {type: 'button', class: 'pilot-rank-row', 'aria-pressed': 'false', onclick: () => choose(item)},
        el('span', {class: 'pilot-rank-score'}, item.score, el('span', {class: 'pilot-rank-score-denominator'}, '/100')),
        el('span', {class: 'pilot-rank-summary'}, el('strong', {}, item.name),
          el('span', {class: 'subtle'}, `${pilotCityLabel(item.city)} · ${item.market}`),
          el('span', {class: 'pilot-rank-metrics'},
            el('span', {class: 'pilot-evidence-tag'}, item.basis),
            el('span', {class: Number(item.net_margin) < 0 ? 'negative' : 'positive'}, `${marginText(item.net_margin, pct)} net margin`))),
        icon('chevron-right'));
      rowButtons.set(item.id, row);
      return row;
    });
    listBody.replaceChildren(...(rows.length ? rows : [empty('No properties match these filters.')]));
  }

  function applyFilters() {
    filtered = all.filter(item => (!pilot.city || item.city === pilot.city) && (!pilot.source || item.source === pilot.source));
    if (pilot.sort === 'margin') filtered.sort((a, b) => Number(b.net_margin) - Number(a.net_margin));
    if (pilot.sort === 'entry') filtered.sort((a, b) => Number(a.entry) - Number(b.entry));
    drawMap();
    buildList();
    resultCount.textContent = `${qty(filtered.length)} ${filtered.length === 1 ? 'property' : 'properties'}`;
    choose(filtered.find(item => item.id === pilot.selectedId) ?? filtered[0]);
  }

  const cityFilter = filterSelect('Market', [['', 'Delhi + Gurgaon'], ['Delhi', 'Delhi'], ['Gurugram', 'Gurgaon']],
    pilot.city, value => { pilot.city = value; applyFilters(); });
  const sourceFilter = filterSelect('Evidence', [['', 'All entries'], ['pilot', 'Published references'], ['sample', 'Sample data'], ['user', 'User entries']],
    pilot.source, value => { pilot.source = value; applyFilters(); });
  const order = filterSelect('Sort by', [['score', 'Flippability'], ['margin', 'Post-tax margin'], ['entry', 'Lowest entry']],
    pilot.sort, value => { pilot.sort = value; applyFilters(); });
  const marketOverview = el('div', {class: 'pilot-overview'},
    el('div', {class: 'pilot-intro'},
      el('div', {class: 'pilot-kicker'}, icon('map-pin'), 'Pilot workspace'),
      el('h1', {}, 'Delhi & Gurgaon'),
      el('p', {}, 'Map acquisition candidates and see which deals leave room to exit after costs.'),
      el('div', {class: 'actions'}, button('Add pilot property', addDeal, {primary: true, glyph: 'plus'}),
        el('a', {href: '#deals', class: 'button pilot-all-deals'}, 'Explore all deals', icon('arrow-up-right')))),
    el('div', {class: 'pilot-overview-stats'},
      el('div', {}, el('strong', {}, qty(all.length)), el('span', {}, 'Pilot properties')),
      el('div', {}, el('strong', {}, qty(all.filter(item => Number(item.stress_profit) > 0).length)), el('span', {}, 'Profitable at −5% exit')),
      el('div', {}, el('strong', {}, qty(all.filter(item => item.source === 'pilot').length)), el('span', {}, 'Published references'))));

  const workspace = el('div', {class: 'pilot-workspace'}, marketOverview,
    el('div', {class: 'pilot-toolbar'}, cityFilter, sourceFilter, order, resultCount),
    el('div', {class: 'pilot-split'},
      el('section', {class: 'panel pilot-map-panel'},
        sectionHeader('Market map', 'Approximate micromarket locations. Pins show property counts.'),
        mapBody, currentSelection),
      el('section', {class: 'panel pilot-ranks'},
        sectionHeader('Property shortlist', 'Select a property to inspect its score and sources.',
          button('Score reasons', () => inspector.focus(), {small: true})),
        listBody)), inspector);
  applyFilters();
  return workspace;
}
