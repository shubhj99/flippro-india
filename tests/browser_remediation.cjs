const assert = require('node:assert/strict');
const path = require('node:path');
const {chromium} = require('playwright');
const {AxeBuilder} = require('@axe-core/playwright');

const origin = 'http://127.0.0.1:8026';
const terms = {city: 'Delhi', agreement_price: '10000000', circle_rate_value: '10000000', exit_price: '9500000',
  area_sqft: '1000', holding_months: 24, ltv_pct: '0', buy_brokerage_pct: '0', sell_brokerage_pct: '0'};

async function main() {
  const browser = await chromium.launch({headless: true, executablePath: process.env.FLIPPRO_CHROME_PATH});
  try {
    const context = await browser.newContext({viewport: {width: 1440, height: 1000}});
    const page = await context.newPage();
    const issues = [];
    page.on('pageerror', error => issues.push(error.message));
    const exact = (role, name) => page.getByRole(role, {name, exact: true});
    const dialog = page.getByRole('dialog');
    const inspector = page.getByRole('region', {name: 'Selected property analysis'});
    async function axe(label) {
      const result = await new AxeBuilder({page}).analyze();
      assert.deepEqual(result.violations.map(issue => [issue.id, issue.nodes.map(node => node.target)]), [], label);
      console.log(`axe passed: ${label}`);
    }

    assert.equal((await page.request.get(`${origin}/openapi.json`)).status(), 200);
    await page.goto(origin);
    await exact('heading', 'Delhi & Gurgaon').waitFor();
    assert.equal(new URL(page.url()).hash, '#pilot');
    assert.equal(await page.locator('.pilot-rank-row').count(), 8);
    await axe('pilot desktop');
    if (process.env.FLIPPRO_DEMO_IMAGE_DIR) {
      await page.locator('.pilot-split').screenshot({path: path.join(process.env.FLIPPRO_DEMO_IMAGE_DIR, 'pilot-map.png')});
      await page.getByRole('button', {name: /Emaar Palm Drive/}).click();
      await inspector.screenshot({path: path.join(process.env.FLIPPRO_DEMO_IMAGE_DIR, 'pilot-evidence.png')});
    }

    await page.getByLabel('Market', {exact: true}).selectOption('Delhi');
    await page.getByLabel('Evidence', {exact: true}).selectOption('pilot');
    await page.getByLabel('Sort by', {exact: true}).selectOption('entry');
    assert.equal(await page.locator('.pilot-rank-row').count(), 3);
    const pin = page.getByRole('button', {name: /^Karkardooma, Delhi/});
    await pin.focus();
    await page.keyboard.press('Enter');
    await inspector.getByRole('heading', {name: /Towering Heights/}).waitFor();
    assert.equal(await pin.getAttribute('aria-pressed'), 'true');
    await page.getByLabel('Market', {exact: true}).selectOption('Gurugram');
    assert.match(await inspector.innerText(), /Gurgaon/);
    await page.getByLabel('Evidence', {exact: true}).selectOption('user');
    await page.getByText('No properties match these filters.').first().waitFor();
    await page.getByLabel('Evidence', {exact: true}).selectOption('pilot');

    await page.route('**/api/pilot?*', route => route.fulfill({status: 503, json: {detail: 'Fictional temporary failure'}}), {times: 1});
    await page.reload();
    await page.getByRole('alert').filter({hasText: 'Fictional temporary failure'}).waitFor();
    assert.equal(await exact('button', 'Retry').evaluate(node => node === document.activeElement), true);
    await exact('button', 'Retry').click();
    await exact('heading', 'Delhi & Gurgaon').waitFor();
    assert.equal(await page.getByLabel('Market', {exact: true}).inputValue(), 'Gurugram');
    await page.route('**/api/pilot?*', async route => {
      await new Promise(resolve => setTimeout(resolve, 600));
      await route.continue();
    }, {times: 1});
    await page.reload({waitUntil: 'domcontentloaded'});
    await page.getByText('Loading workspace…').waitFor();
    await exact('heading', 'Delhi & Gurgaon').waitFor();
    assert.equal(await page.getByLabel('Market', {exact: true}).inputValue(), 'Gurugram');
    assert.equal(await page.getByLabel('Evidence', {exact: true}).inputValue(), 'pilot');
    assert.equal(await page.getByLabel('Sort by', {exact: true}).inputValue(), 'entry');

    const created = await page.request.post(`${origin}/api/deals`, {data: {
      name: 'Fictional Delhi loss fixture', micromarket_id: 8, asset_type: 'residential', terms,
    }});
    assert.equal(created.status(), 201);
    await page.getByLabel('Market', {exact: true}).selectOption('Delhi');
    await page.getByLabel('Evidence', {exact: true}).selectOption('user');
    await page.reload();
    await inspector.getByRole('heading', {name: 'Fictional Delhi loss fixture'}).waitFor();
    await inspector.getByText('Downside loss').waitFor();
    await inspector.getByRole('button', {name: 'Underwrite', exact: true}).click();
    await exact('button', 'Calculate returns').click();
    await exact('heading', '5% lower exit').waitFor();
    await page.getByText('₹-12.00 L', {exact: true}).first().waitFor();
    await exact('button', 'Save scenario').click();
    await dialog.getByLabel('Scenario name').fill('Fictional saved copy');
    await dialog.getByRole('button', {name: 'Save', exact: true}).click();
    await page.getByText('Fictional saved copy', {exact: true}).waitFor();

    await page.goBack();
    await exact('heading', 'Delhi & Gurgaon').waitFor();
    await page.goForward();
    await exact('heading', 'Underwriting').waitFor();
    await page.goto(`${origin}/#deals`);
    await exact('heading', 'Deal screener').waitFor();
    await exact('link', 'Delhi–Gurgaon pilot').click();
    await inspector.getByRole('heading', {name: 'Fictional Delhi loss fixture'}).waitFor();
    await inspector.getByRole('button', {name: 'View dossier'}).click();
    await dialog.getByRole('button', {name: 'Edit deal'}).click();
    await dialog.getByLabel('Expected exit price (₹)').fill('12000000');
    await dialog.getByText('Comparable sales', {exact: true}).click();
    await dialog.getByLabel('Comparable name').fill('Fictional comparable');
    await dialog.getByLabel('Sale price (₹)', {exact: true}).fill('11500000');
    await dialog.getByLabel('Comparable area (sq ft)').fill('1000');
    await dialog.getByLabel('Age (months)').fill('13');
    await dialog.getByRole('button', {name: 'Save changes'}).click();
    await dialog.getByText('Excluded from scoring', {exact: false}).waitFor();
    await dialog.getByRole('button', {name: 'Close dialog'}).click();
    await exact('link', 'Underwriting').click();
    await page.getByText('Uses an earlier deal revision', {exact: true}).waitFor();
    await exact('button', 'Load').click();
    await page.getByText('Showing the saved calculation.', {exact: false}).waitFor();
    await page.getByText('₹-12.00 L', {exact: true}).first().waitFor();
    await exact('button', 'Calculate returns').click();
    await page.getByText('Underwriting calculated.', {exact: true}).waitFor();
    await exact('button', 'Save scenario').click();
    await dialog.getByLabel('Scenario name').fill('Fictional revised model copy');
    await dialog.getByRole('button', {name: 'Save', exact: true}).click();
    const oldSourceRow = page.getByRole('row').filter({hasText: 'Fictional revised model copy'});
    await oldSourceRow.getByText('Uses an earlier deal revision', {exact: true}).waitFor();

    await exact('link', 'Delhi–Gurgaon pilot').click();
    await inspector.getByRole('heading', {name: 'Fictional Delhi loss fixture'}).waitFor();
    await inspector.getByRole('button', {name: 'View dossier'}).click();
    await dialog.getByRole('button', {name: 'Archive deal'}).click();
    await dialog.getByRole('button', {name: 'Archive deal'}).click();
    await page.getByText('No properties match these filters.').first().waitFor();
    await exact('link', 'Underwriting').click();
    await oldSourceRow.getByText('Linked deal archived', {exact: true}).waitFor();
    await oldSourceRow.getByRole('button', {name: 'Load'}).click();
    const calculate = exact('button', 'Calculate returns');
    for (let pass = 0; pass < 2; pass += 1) {
      await Promise.all([page.waitForResponse(response => response.ok() && response.url().endsWith('/underwriting/sensitivity')),
        calculate.click()]);
      await calculate.waitFor();
    }
    await exact('button', 'Save scenario').click();
    await dialog.getByLabel('Scenario name').fill('Fictional standalone archived copy');
    const [archivedSave] = await Promise.all([
      page.waitForResponse(response => response.request().method() === 'POST' && response.url().endsWith('/underwriting/scenarios')),
      dialog.getByRole('button', {name: 'Save', exact: true}).click(),
    ]);
    assert.equal(archivedSave.status(), 201);
    await page.getByRole('row').filter({hasText: 'Fictional standalone archived copy'}).getByText('Standalone case').waitFor();
    await exact('link', 'Deal screener').click();
    await page.getByLabel('Inventory').selectOption('archived');
    await exact('button', 'Fictional Delhi loss fixture').click();
    await dialog.getByRole('button', {name: 'Restore deal'}).click();
    await dialog.getByRole('button', {name: 'Restore deal'}).click();
    await page.getByText('0 opportunities', {exact: true}).waitFor();

    await exact('link', 'Market intelligence').click();
    await exact('button', 'Fictional Delhi loss fixture').click();
    await dialog.getByText('₹1.20 Cr', {exact: true}).waitFor();
    await dialog.getByRole('button', {name: 'Add to deal room'}).click();
    await dialog.getByLabel('Owner or team').fill('Fictional team');
    await dialog.getByLabel('Next action').fill('Confirm the model inputs.');
    await dialog.getByRole('button', {name: 'Add to pipeline'}).click();
    await exact('heading', 'Deal room').waitFor();
    await exact('button', 'Fictional Delhi loss fixture').waitFor();
    await page.getByText('Sample listing · capacity unverified').first().waitFor();

    await exact('link', 'Delhi–Gurgaon pilot').click();
    await exact('button', 'Add pilot property').click();
    const longName = 'Fictional' + 'X'.repeat(90);
    await dialog.getByLabel('Deal name').fill(longName);
    await dialog.getByLabel('Micromarket').selectOption({label: 'Delhi · Dwarka'});
    await dialog.getByLabel('Agreement price (₹)').fill('8000000');
    await dialog.getByLabel('Circle-rate value (₹)').fill('8000000');
    await dialog.getByLabel('Expected exit price (₹)').fill('11000000');
    await dialog.getByLabel('Area (sq ft)', {exact: true}).fill('900');
    await dialog.getByLabel('Why might it flip?').fill('Fictional price and exit assumptions.');
    await dialog.getByLabel('What should be verified?').fill('Verify fictional input boundaries.');
    let posts = 0;
    page.on('request', request => { if (request.method() === 'POST' && request.url().endsWith('/api/deals')) posts += 1; });
    await dialog.locator('form').evaluate(form => { form.requestSubmit(); form.requestSubmit(); });
    await inspector.getByRole('heading', {name: longName}).waitFor();
    assert.equal(posts, 1);
    assert.equal((await page.request.get(`${origin}/api/deals`)).status(), 200);

    await page.setViewportSize({width: 360, height: 780});
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth), 360);
    await exact('button', 'Score reasons').focus();
    await page.keyboard.press('Enter');
    assert.equal(await inspector.evaluate(region => region === document.activeElement), true);
    await axe('pilot mobile and long property name');
    assert.deepEqual(issues, []);
    console.log('Passed pilot navigation, slow and failed request recovery, selection, calculation, scenario history, deal lifecycle and duplicate-submit checks.');
  } finally {
    await browser.close();
  }
}

main().catch(error => { console.error(error); process.exitCode = 1; });
