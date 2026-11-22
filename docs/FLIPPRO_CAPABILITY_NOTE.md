# FlipPro India Capability Note

FlipPro India is a local workspace for property acquisition screening, flip and lease rental discounting (LRD) underwriting, and deal execution. The current workspace opens on the Delhi–Gurgaon pilot. It helps an operator shortlist deals, explain what drives the ranking, and decide which assumptions need stronger evidence before an offer.

## Current capabilities

| Area | What an operator can do |
| --- | --- |
| Delhi–Gurgaon pilot | Select a market pin or shortlist card, filter by city and evidence type, and sort by flippability, post-tax margin, or entry price. Add a property with a thesis, diligence note, optional source and optional comparable. Open its dossier or carry the assumptions into underwriting. |
| Deal screener | Search, filter, and sort inventory across 16 cities. Create, edit, archive, or restore a deal. Review its comparables, print its dossier, or run a simulated Real Estate Regulatory Authority (RERA) audit. |
| Underwriting | Calculate post-tax economics and equity IRR, compare the 5% lower-exit case, and see LRD sizing based on loan-to-value and debt service coverage. Run a 5×5 sensitivity and reopen saved results with deal revision and model version status. |
| Market intelligence | Compare micromarket benchmarks and rank deals for four investor personas. Inspect a deal’s score and source data. |
| Deal room | Put a deal in the execution pipeline, assign an owner and next action, move it between stages, and filter the sample partner directory. |
| Platform economics | Model five years of transaction volumes, B2B/B2C revenue, costs, EBITDA, and break-even using configurable inputs. |

## Pilot scoring and evidence

The pilot scope is Delhi and Gurugram, displayed as Gurgaon in the pilot UI. The map plots approximate micromarket centres. Selecting a pin or shortlist card opens the same analysis, with the entry and exit assumptions, score components, a downside case, and diligence notes.

| Component | Maximum points | How it is scored |
| --- | ---: | --- |
| Post-tax margin | 35 | Scales from zero to full points at 12% post-tax profit on modeled acquisition cost. |
| Downside margin | 25 | Recalculates the flip at a 5% lower exit price. Full points at an 8% margin under stress. |
| Entry discount | 25 | Compares entry price per sq ft with the median for entered comparable sales dated within the last 12 months. Full points at a 15% discount. Missing recent comparables earn zero points. |
| Possession | 10 | Awarded when the input models the property as ready. The possession input still needs documentary confirmation. |
| Comparable depth | 5 | One point for each recent comparable, up to five. |

The product labels sample data, published references, and user entries. DDA publications and Haryana RERA records support project identity or a dated reference price where specified. Current availability, executable asking prices, and recorded comparable sales for the six published-reference scenarios remain unverified. Model inputs such as exit price, carry, hold period, and renovation costs can materially change the order.

On a fresh pilot database there are **24 deals** across the original 16 cities, including **eight Delhi–Gurgaon candidates**. Those eight consist of two existing sample deals and six new published-reference scenarios. The original 54 comparable records are sample data. The fixture also includes six pipeline items and 12 execution partners.

## Architecture and access

The current build uses Python 3.12 or later, FastAPI, SQLAlchemy, SQLite by default, and a browser interface served by the same local process. `DATABASE_URL` selects the database. The application creates its schema at startup and adds seed data once per seed version. Core underwriting lives in `backend/services/underwriting.py`. Pilot scoring lives in `backend/services/pilot.py`. OpenAPI describes the running HTTP contract.

| Entry point | Path |
| --- | --- |
| Pilot | `http://127.0.0.1:8000/#pilot` |
| API contract | `http://127.0.0.1:8000/openapi.json` |
| Pilot and deals | `/api/pilot`, `/api/deals` |
| Calculations and saved cases | `/api/underwriting/calculate`, `/api/underwriting/sensitivity`, `/api/underwriting/scenarios` |
| Market intelligence | `/api/matches`, `/api/micromarkets` |
| Execution and economics | `/api/pipeline`, `/api/partners`, `/api/economics/simulate` |

Inputs use INR and fractional rates at the API boundary. Monetary amounts and calculated decimal ratios are serialized as strings. Annualized IRR is a JSON number or null. Ranked list routes use an offset, while other list routes use a cursor.

## Current limits and verification

- FlipPro is configured for one local workspace. Shared operation would require authentication, tenant isolation, and an operational recovery plan.
- Registry checks use the supplied simulator by default. The partner directory and original market data are fixtures. Deal archive keeps the original ID, linked cases, and pipeline history. Older comparable sales stay visible and are excluded from scoring. Archives can be restored through the dossier.
- The tax engine implements the brief’s simplified planning profile. Confirm the applicable rules and transaction facts for actual underwriting. `README.md` documents modeled assumptions and statutory reference differences.
- Isolated SQLite tests cover the additive upgrade, exact retention of existing rows, repeated startup, recovery from a failed seed, backup and restore. The tests also cover API behavior, underwriting calculations and the effect of deal changes on saved scenarios. Non-SQLite operation, production-scale data, and live integrations remain unverified.

For an external review, pair this note with `LLM_STRESS_TEST_PROMPT.md` and the current FlipPro source snapshot. Give each model the same revision and run the reviews independently to compare results. Share source, seeded test fixtures, and redacted evidence as needed. Keep the live SQLite database, environment files, credentials, and personal deal records local.
