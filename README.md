# FlipPro India

FlipPro is a local real estate investment workspace for screening Indian property deals, modeling flips and lease rental discounting (LRD), comparing micromarkets, tracking a deal pipeline, and forecasting platform economics.

## Run locally

Use Python 3.12 or newer. From the repository root, install dependencies once.

```powershell
python -m pip install -r requirements.txt
```

Start the app with one command.

```powershell
python -m backend.main
```

Open [FlipPro at localhost](http://127.0.0.1:8000). The server creates `flippro.sqlite3` on first boot. It loads 18 sample deals, 54 comps, 18 sample micromarkets across 16 cities, 12 execution partners, and six pipeline items. A separate, additive seed loads six pilot reference scenarios and their micromarkets once per database. The bundled frontend assets work offline after installation. Use `DATABASE_URL` to point to a different SQLAlchemy database. For a non-SQLite URL, install its compatible SQLAlchemy driver separately and follow that database’s connection setup.

The built-in server binds to loopback and uses a single local workspace. A shared or internet-facing deployment requires its own authentication, tenant access controls, and operational setup. The sample deals, comps, partners, and RERA records are fictional. RERA audit results identify their simulated source. A live registry provider can implement the `RegistryAdapter` protocol and be injected through `create_app`.

## Workflow

| View | Workflow |
| --- | --- |
| Delhi–Gurgaon pilot | Filter the shortlist, select market pins or deals, and review modeled score drivers, evidence status and the 5% downside case. Add properties with diligence notes and an optional comparable. |
| Deal screener | Search, sort and filter active or archived inventory. Use the dossier to edit entry and exit assumptions, add or update entered comparables, print, run a simulated RERA audit, or archive and restore a deal. |
| Underwriting | Run flip and LRD models, compare the 5% downside and 5×5 grid, and save or reopen a historical result with its deal revision and model version status. |
| Market intelligence | Rank deals for a value flipper, income investor, capital preserver, or growth investor, and compare micromarket benchmarks. |
| Deal room | Assign an owner and next action, move a deal through execution, and filter the sample partner directory. |
| Platform economics | Change transaction mix, fee take rates, costs, and growth to forecast five years of revenue, EBITDA, and break-even. |

## Pilot evidence and ranking

The pilot opens with all Delhi and Gurugram properties in the local workspace. The six supplied reference scenarios use DDA publications and Haryana regulator records. Each card links to its source and describes the entry-price basis. Published auction reserves are dated references. Prospective profits, exit prices, and any inputs without a published basis are model assumptions. No current units, offers, or transaction prices are verified by the app. Map pins use approximate micromarket centres.

Flippability gives up to 35 points for post-tax margin on acquisition cost, 25 for the same margin with a 5% lower exit price, 25 for the entry discount to the median of recent entered comps, 10 for a ready-possession assumption, and five for comparable sales with a supplied age of 12 months or less. Older sales are retained in the dossier. The score shows data gaps and flags negative downside cases. Source links, acquisition thesis, and diligence notes also appear in the dossier. Labels identify `sample`, `published_reference`, and `user_entered` records and show when terms are assumptions or have been edited.

## Model assumptions

- `flippro-brief-2026.2` implements the requested planning profile. Rates, fees and possession are planning inputs. Confirm the effective rules for the specific city, deed type, transaction date and ownership profile before relying on the result. The model uses a ₹50,000 maximum in its Gurugram registration schedule, an elective UP authority surcharge and the male rate for corporate buyers in Chandigarh and Mohali. [CAG Haryana registration schedule](https://cag.gov.in/uploads/download_audit_report/2019/Report%20No.%204%20of%202020_Revenue_2018-19_English_HR-060509af60bc1f4.09937247.pdf)
- The acquisition model applies 5% GST and the builder transfer allowance to the under-construction case. The GST profile is simplified and treatment can differ for affordable residential, commercial, or assignment transactions. The builder transfer charge is modeled as a separate fee. [CBIC GST rates](https://cbic-gst.gov.in/hindi/gst-goods-services-rates.html)
- The brief applies a 90% circle-value threshold and computes resident withholding from agreement price. The output also shows reference buyer and seller screening flags and a resident withholding estimate using the higher value. For NRI deals the 13%–14.95% range is a gross-price planning assumption with a certificate-rate override. Confirm the filing route and rate with the official guidance and transaction facts. [Section 50C text](https://wmstatic-prd.incometaxindia.gov.in/web/guest/w/section-50c-22) · [Buyer deemed-income thresholds](https://wmstatic-prd.incometaxindia.gov.in/web/guest/w/threshold-limits-under-income-tax-act) · [TDS guidance](https://www.incometaxindia.gov.in/hi/w/section-194ia-10) · [Form 141](https://www.incometax.gov.in/iec/foportal/help/all-topics/e-filing-services/form-141-faqs)
- The exit model assumes an interest-only purchase loan paid off at sale and a constant nominal exit price in the month-24 cliff comparison. Vacancy-adjusted rent and carry are recorded in the intervening months. The final month records net sale proceeds after loan payoff, brokerage, and tax. The specified basis includes both brokerage fees and renovation. GST, builder transfer fees, Hyderabad transfer duty, and interest reduce cash profit without entering the modeled basis. The 24-month cutoff, STCG slab plus 4% cess, and 12.5% LTCG plus 4% cess follow the brief. The model excludes grandfathering, exemptions, unrelated losses, and investor-specific surcharge. [Income Tax Department capital gains overview](https://www.incometaxindia.gov.in/w/capital-gain)
- LRD lending is the lower of purchase-price LTV and a DSCR limit on an amortizing loan using modeled NOI. The caps round down to paise. For sensitivity, exit shifts by −10%, −5%, 0%, +5%, and +10% and holding period shifts by −6, −3, 0, +3, and +6 months. Cells outside the supported 1–120 months are unavailable. IRR is annual effective using monthly cash flows and is null when no supported rate is bracketed or the cash-flow signs permit ambiguity.

## API and tests

Machine-readable API documentation is at [OpenAPI](http://127.0.0.1:8000/openapi.json). Requests use INR units throughout and fractional rates (`0.60` is 60%). Money and calculated decimal ratios are returned as decimal strings, and IRR is a JSON number or null. List routes return `items` and a cursor. `/api/matches` and `/api/pilot` use `next_offset` for sorted rankings, and the other list routes use `next_after`. Writes validate the schema and return a request ID for tracing errors.

Deal changes use `PATCH /api/deals/{id}` with the dossier's `revision`. `DELETE /api/deals/{id}` archives the deal and keeps linked data. `POST /api/deals/{id}/restore` makes it active. `GET /api/deals?include_archived=true` includes archived deals. Duplicate names within a micromarket and stale writes return 409. Saved cases expose a comparison to the current deal revision and model version while retaining the saved inputs and result. Open pipeline stages can be reordered as needed. An item moves to Closed from Closing, and its stage then stays closed. Invalid pipeline transitions return 409.

```powershell
python -m pip install -r requirements-dev.txt
python -m pytest -q
node --check frontend/app.js
```

The tests use isolated SQLite databases. The vendored frontend uses Chart.js 4.5.1, Lucide 1.77.0, and Tailwind CSS 4.3.5. Their license files are in `frontend/vendor`. The Tailwind input is `frontend/tailwind.input.css`.

## Backup and local recovery

Use the SQLite snapshot command with a destination path that does not exist. It opens the source read-only and checks the destination for integrity and foreign-key violations.

```powershell
python -m backend.sqlite_snapshot <source.sqlite3> <new-backup.sqlite3>
python -m backend.sqlite_snapshot <new-backup.sqlite3> <new-restored.sqlite3>
```

To validate a rollback, run the corresponding app version against the restored copy by setting `DATABASE_URL` to its absolute SQLite URL. Check the deal, scenario and pipeline counts and IDs before switching your local startup to that file. This release adds lifecycle and scenario snapshot tables. The original tables and seed versions stay in place.

The standard module entry point suppresses access logs that include request URLs. With the Uvicorn CLI, use `--no-access-log`. Application errors log the request ID, method and error type. Active partner capacity, property availability, recorded comparable data and registry integrations require separate evidence or access. A shared deployment requires authentication, tenant isolation and a concurrency and recovery plan.

For optional browser checks, install `playwright` and `@axe-core/playwright` in a separate Node tooling directory and make them available through `NODE_PATH`. Start `python -m uvicorn backend.main:app --host 127.0.0.1 --port 8026 --no-access-log` with `DATABASE_URL` pointing to a **new disposable** SQLite file, then run `node tests/browser_remediation.cjs`. Use an installed Playwright Chromium build or set `FLIPPRO_CHROME_PATH` to a local Chromium executable. The script creates fictional deals in that disposable database.
