# FlipPro India Remediation Report

The remediation preserves the all-city screener, the Delhi–Gurgaon pilot, underwriting, market intelligence, the deal room and platform economics. All execution and checks used isolated databases and fictional or seeded reference data.

## Findings and acceptance checks

| Finding | Implementation and verification |
| --- | --- |
| F01 Database upgrade | `backend/database.py` enables SQLite foreign keys. `backend/seed_data.py` rolls back the version marker and rows together if a seed fails. Isolated tests exercised a pre-pilot upgrade and two restarts, an invalid foreign key, and a deliberate pilot seed failure after a flush. The fault left 18 deals and zero pilot reference rows. A successful retry loaded eight pilot candidates. |
| F02 Flip calculation parity | `backend/services/underwriting.py` shares exit repricing across the underwriting API, pilot and sensitivity. The Delhi fixture reconciled the cost, two exits, cash flows and IRR. An isolated ₹95 lakh exit returned a ₹12 lakh loss in both the pilot and underwriting. An exit outside the supported IRR bracket returned null. |
| F03 Planning model and boundaries | API and UI results display the planning-model notice. Tests exercised circle-rate equality, stamp and fee boundaries, construction status, resident and NRI inputs, 23 and 24 months, zero and near-max leverage, and rejection at the flip LTV cap. Legal applicability requires the transaction facts and applicable official rules with effective dates. |
| F04 Navigation and recovery | `frontend/app.js` opens at `#pilot`, distinguishes loading from errors and exposes a focused Retry control. Browser checks on port 8026 covered direct screener navigation, back and forward, slow and failed requests, empty states and a long property label at a narrow width. |
| F05 Pilot ranking | `backend/routers/pilot.py` sorts by score, downside margin and deal ID. The map, list and inspector share a selection. The interface labels evidence quality beside the modeled score. Tests exercised offset pages, ties, filter combinations, pin selection and rescoring after changing the exit and comparable age. |
| F06 Intake and lifecycle | `backend/routers/deals.py` validates creation and edits, rejects duplicate normalized names within a micromarket, flags aged comparables and guards writes with a revision. Deals can be archived and restored, while their IDs, comparables, linked scenarios and pipeline history remain readable. Tests covered invalid inputs, archived visibility, restoration and stale writes. |
| F07 LRD and history | LRD caps round down to paise. Tests independently exercised LTV and DSCR limits, zero and negative operating income, zero interest, one-month tenor and the 5×5 base cell. Saved inputs and results survived restart. New snapshots carry the source revision through recalculation and resave. Older inputs stay marked as earlier, and requests without a source revision are marked untracked. |
| F08 Deal room and economics | Browser checks traced a fictional pilot property through its dossier, underwriting, market intelligence and pipeline. Pipeline tests covered duplicate creation and restricted closure transitions. Partners are labeled as sample listings with unverified capacity. Year 1 and Year 5 economics matched independent arithmetic. |
| F09 Operations and provenance | `backend/sqlite_snapshot.py` copied a disposable database to new paths and verified integrity and foreign keys. CLI startup and backup/restore instructions are in `README.md`. Fictional canaries verified redaction in exceptions and configuration errors. The same source link policy rejects credential, query, and fragment fields on intake and omits such links from responses. Sample and simulated data remain labeled. |
| F10 Scale and accessibility | Six offset requests traversed 508 fictional and seeded rows with no duplicates and stable order for tied scores. Repeating the first page reproduced the same IDs. Browser checks covered rapid repeated submissions, selection after refresh, keyboard access to the score inspector and a 360 px viewport. |

## Reconciliation and preservation

| Check | Observed result |
| --- | --- |
| Fresh database | 24 deals across 16 cities, eight pilot candidates including six published references, 54 sample comparables, six pipeline items and 12 execution partners. |
| Pre-pilot fixture | 19 existing deals grew to 25. All original rows and IDs matched, including the user deal and its comparable, the edited pipeline item and the saved scenario. `PRAGMA foreign_key_check` returned no violations. |
| Delhi base and downside | ₹1.07 crore acquisition cost. Base tax and profit were ₹1.69 lakh and ₹11.31 lakh. At a 5% lower exit, tax and profit were ₹91,000 and ₹6.09 lakh. |
| LRD | At zero rate and 120 months, ₹6,000 monthly NOI with a 1.25× DSCR sized a ₹5.76 lakh loan with a ₹4,800 payment. The LTV-bound fixture sized ₹6.50 lakh. The one-month paise case yielded ₹0.01 payment on ₹0.03 NOI, within the 2× DSCR constraint. |
| Platform economics | Year 1 had 120 deals, ₹2,11,50,000 revenue and ₹1,04,90,000 EBITDA. Year 5 had 343 deals, ₹6,04,50,000 revenue and ₹3,89,65,796.60 EBITDA. Modeled break-even was Year 1. |

## Commands and scope

- `python -m pytest -q -s -p no:cacheprovider` on Python 3.14 ran 91 tests. The 508-row test, including the repeat-page request, took 4.958 seconds in the final local test-client run. The suite emitted one existing Starlette test-client deprecation warning.
- `Get-Content -Encoding UTF8 -Raw frontend/app.js | node --input-type=module --check` and the same check for `frontend/pilot.js` passed.
- `python -m uvicorn backend.main:app --host 127.0.0.1 --port 8026 --no-access-log` served `/`, `/#pilot` and `/openapi.json` with a new SQLite database. `node tests/browser_remediation.cjs` exercised the desktop and mobile flows with headless Chrome and ran axe checks on the pilot.
- `python -m backend.sqlite_snapshot` ran twice against temporary SQLite files and restored a fictional row. Rollback starts the previous app version against a restored copy and verifies its record counts before cutover.
- In-memory mutations restored the prior LRD rounding error and disabled the archive filter. Both targeted tests failed as expected. The normal implementation passed again.

The working database and environment files were outside the test scope. Live registry checks need an authorized endpoint and credentials. Listing availability and comparable price claims need current source access and transaction evidence. Shared operation would need a deployment decision, authentication, tenant access controls, concurrency requirements and a recovery plan. Behavior with non-SQLite drivers and performance while the inventory changes across offset pages remain unverified.
