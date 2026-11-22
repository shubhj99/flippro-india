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

Open [FlipPro at localhost](http://127.0.0.1:8000). The server creates `flippro.sqlite3` and seeds 18 deals, 54 comps, 18 micromarkets across 16 cities, 12 execution partners, and six pipeline items on first boot. The bundled frontend assets work offline after installation. Use `DATABASE_URL` to point to a different SQLAlchemy database. For a non-SQLite URL, install its compatible SQLAlchemy driver separately and follow that database’s connection setup.

The built-in server binds to loopback and uses a single local workspace. A shared or internet-facing deployment requires its own authentication, tenant access controls, and operational setup. The sample deals, comps, partners, and RERA records are fictional. RERA audit results identify their simulated source. A live registry provider can implement the `RegistryAdapter` protocol and be injected through `create_app`.

## Workflow

| View | Workflow |
| --- | --- |
| Deal screener | Search, sort, and filter opportunities, add a record, open its comp and risk dossier, and print or run a simulated RERA audit. |
| Underwriting | Load a deal or enter assumptions, run the flip and LRD models, inspect the 5×5 sensitivity table, and save or reload a case. |
| Market intelligence | Rank deals for a value flipper, income investor, capital preserver, or growth investor, and compare micromarket benchmarks. |
| Deal room | Assign an owner and next action, move a deal through execution, and filter the sample partner directory. |
| Platform economics | Change transaction mix, fee take rates, costs, and growth to forecast five years of revenue, EBITDA, and break-even. |

## Model assumptions

- `flippro-brief-2026.1` reproduces the requested planning profile. Confirm the city, deed type, ownership profile, and applicable rates before relying on it for a transaction. Chandigarh uses the brief’s rates under its own `CH` jurisdiction. The brief leaves the corporate rates for Chandigarh and Mohali unspecified, so the model uses the male rate for corporate buyers. The UP authority surcharge is elective. The Gurugram registration table uses the Haryana schedule with a ₹50,000 maximum. [CAG Haryana registration schedule](https://cag.gov.in/uploads/download_audit_report/2019/Report%20No.%204%20of%202020_Revenue_2018-19_English_HR-060509af60bc1f4.09937247.pdf)
- The acquisition model applies 5% GST and the builder transfer allowance to the under-construction case. The GST profile is simplified and treatment can differ for affordable residential, commercial, or assignment transactions. The builder transfer charge is modeled as a separate fee. [CBIC GST rates](https://cbic-gst.gov.in/hindi/gst-goods-services-rates.html)
- The brief applies a 90% circle-value threshold and computes resident withholding from agreement price. The output also shows reference buyer and seller screening flags and a resident withholding estimate using the higher value. For NRI deals the 13%–14.95% range is a gross-price planning assumption with a certificate-rate override. The filing route and rate depend on the transaction. For transactions from 1 April 2026, use the applicable item under the Income-tax Act, 2025. [Section 50C text](https://wmstatic-prd.incometaxindia.gov.in/web/guest/w/section-50c-22) · [Buyer deemed-income thresholds](https://wmstatic-prd.incometaxindia.gov.in/web/guest/w/threshold-limits-under-income-tax-act) · [TDS guidance](https://www.incometaxindia.gov.in/hi/w/section-194ia-10) · [Form 141](https://www.incometax.gov.in/iec/foportal/help/all-topics/e-filing-services/form-141-faqs)
- The exit model assumes an interest-only purchase loan paid off at sale and a constant nominal exit price in the month-24 cliff comparison. Vacancy-adjusted rent and carry are recorded in the intervening months. The final month records net sale proceeds after loan payoff, brokerage, and tax. The specified basis includes both brokerage fees and renovation. GST, builder transfer fees, Hyderabad transfer duty, and interest reduce cash profit without entering the modeled basis. The 24-month cutoff, STCG slab plus 4% cess, and 12.5% LTCG plus 4% cess follow the brief. The model excludes grandfathering, exemptions, unrelated losses, and investor-specific surcharge. [Income Tax Department capital gains overview](https://www.incometaxindia.gov.in/w/capital-gain)
- LRD lending is the lower of purchase-price LTV and a DSCR limit on an amortizing loan using modeled NOI. For sensitivity, exit shifts by −10%, −5%, 0%, +5%, and +10% and holding period shifts by −6, −3, 0, +3, and +6 months. Cells outside the supported 1–120 months are unavailable. IRR is annual effective using monthly cash flows and is null when no supported rate is bracketed or the cash-flow signs permit ambiguity.

## API and tests

Machine-readable API documentation is at [OpenAPI](http://127.0.0.1:8000/openapi.json). Requests use INR units throughout and fractional rates (`0.60` is 60%). Money and calculated decimal ratios are returned as decimal strings, and IRR is a JSON number or null. List routes return `items` and a cursor. `/api/matches` uses `next_offset` for its sorted rankings, and the other list routes use `next_after`. Writes validate the schema and return a request ID for tracing errors.

```powershell
python -m pip install -r requirements-dev.txt
python -m pytest -q
node --check frontend/app.js
```

The tests use isolated SQLite databases. The vendored frontend uses Chart.js 4.5.1, Lucide 1.77.0, and Tailwind CSS 4.3.5. Their license files are in `frontend/vendor`. The Tailwind input is `frontend/tailwind.input.css`.
