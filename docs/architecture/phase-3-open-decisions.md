# Phase 3 Open Decisions and Assumptions

- **Status:** Design only
- **Date:** 2026-12-09
- **Implementation note:** The prototype has since been implemented under D-022–D-031. Distributor names (O-01), GST (O-15–O-19), live inventory (O-21/O-22), shelf stock (O-36/O-37) and re-import stewardship (O-42) remain open. See `docs/decisions/decision-log.md` and `docs/reports/phase-3-implementation.md`.
- **Related:** `docs/architecture/phase-3-domain-model.md`, `docs/architecture/phase-3-erd.md`, `docs/architecture/phase-3-import-design.md`
- **Source workbook:** `data/raw/Marico_Synthetic_Data.xlsx` (read-only)

This document separates confirmed requirements, working assumptions, and unresolved business decisions. Nothing in the unresolved section may be silently decided during implementation.

---

## 1. Confirmed requirements

These are fixed for the design:

| ID | Requirement |
|---|---|
| C-01 | Distributors store code and actual business name; names are not invented; uniqueness is organization-scoped. |
| C-02 | Product identity is separate from sellable SKU/pack variants. |
| C-03 | Quantity is the number of sellable packs. |
| C-04 | One 5-litre pack is quantity 1; no implicit pack conversion. |
| C-05 | GST is handled through a configurable tax-calculation service boundary; no tax rates or inclusion assumption may be invented. |
| C-06 | Workbook inventory is historical development/test data; store dated snapshots; never treat it as live. |
| C-07 | DNC retailers are suppressed by default; removal requires an authorized, audited process; campaigns cannot bypass suppression. |
| C-08 | Every business record is organization-scoped; organization ID comes from authenticated context, never imported rows. |

---

## 2. Design assumptions

These are working assumptions used to make the design concrete. They must be confirmed before implementation where they affect business behavior.

| ID | Assumption | Impact if wrong |
|---|---|---|
| A-01 | The workbook is the intended synthetic test dataset and remains read-only. | Ingestion could use the wrong source version |
| A-02 | `INR` is the currency and `Asia/Kolkata` is the timezone. | Money/time interpretation changes |
| A-03 | The `README` sheet is non-data documentation and is not imported as business rows. | Extra rows would be imported incorrectly |
| A-04 | Dates in the workbook are ISO text and should not be interpreted as Excel serial dates. | Incorrect dates |
| A-05 | `README` counts that conflict with actual row counts are stale; actual rows are authoritative for ingestion. | Reconciliation could use wrong expected counts |
| A-06 | `Synthetic_Contact_ID` is not a phone number and must not be dialed. | A synthetic value could be treated as a contact |
| A-07 | `MRP_INR` is reference only; `Distributor_Billing_Price_INR` is the illustrative billing price. | Wrong order totals |
| A-08 | The 80% billing-to-MRP relationship is a property of the synthetic data, not a discount rule. | An unintended discount could be modeled |
| A-09 | `MOQ_Units` is stored as `moq_packs`; current values are all 1. | Future values might not be enforced |
| A-10 | The Phase 3 importer is restricted initially to Admin users. | Operational import roles may differ |
| A-11 | Import reports and raw rows are retained as audit evidence. | Retention policy may change |
| A-12 | The current distributor-retailer mapping has no business-effective date. | An invented date could affect historical interpretation |
| A-13 | The workbook pricing has no effective date. | Price history cannot be inferred |
| A-14 | The workbook has no shelf-stock data. | Shelf stock must not be inferred |
| A-15 | The workbook has no phone numbers, addresses beyond city/state, GSTIN, tax rate or pack conversion. | Missing source data must not be fabricated |

---

## 3. Unresolved decisions

### 3.1 Distributor master

| ID | Question | Why it matters | Options | Design stance | Blocks |
|---|---|---|---|---|---|
| O-01 | What is the source of actual distributor names for D001-D010? | `distributors.name` is required; workbook has codes only | Approved distributor registry, admin master entry, or external ERP extract | Import is blocked at distributor normalization until names are supplied; never derive names from codes | Phase 3 normalization; distributor/order workflows |
| O-02 | Are distributor names unique per organization? | Name uniqueness affects user-facing lookup | Unique name or code-only identity | Code is authoritative; name not required to be unique | Later |
| O-03 | What distributor fields are needed beyond code/name? | Future order handoff and tax may need state/contact | Add now, or defer | Defer state/contact/address until data exists | Phase 7 |
| O-04 | Are all ten distributor codes active? | Inactive distributors must not receive orders | Active flag per code | Import as active unless business says otherwise; do not silently deactivate | Phase 3 |

### 3.2 Contacts and dialing

| ID | Question | Why it matters | Options | Design stance | Blocks |
|---|---|---|---|---|---|
| O-05 | What is the authoritative dialing/contact source? | Workbook has only synthetic contact IDs | Separate approved contact file, CRM source, manual entry, or no live dialing | Store `Synthetic_Contact_ID` only; phone fields null; no calls | Telephony, campaigns, calls |
| O-06 | Are any real phone numbers permitted for this project? | Compliance and privacy | Synthetic only, sandbox numbers, approved production numbers | No real calls; no numbers invented | Phase 6 |
| O-07 | How should phone numbers be stored/hashed for suppression? | Future phone-level DNC | Encrypted plaintext plus HMAC, hash only, or tokenized provider reference | Schema supports `phone_e164` and `phone_hash`; no data now | Suppression phone scope |
| O-08 | Is consent recorded separately from DNC? | Calling compliance | Add consent fields later or now | DNC is imported; consent is not present and must not be inferred | Phase 5/6 |

### 3.3 Products, packs and quantities

| ID | Question | Why it matters | Options | Design stance | Blocks |
|---|---|---|---|---|---|
| O-09 | What is the approved normalization for `Pack_Size` labels? | Parsing `1 litre` vs `1000 ml` affects validation, not conversion | Preserve raw only; parse to value/unit; approved canonical map | Store raw plus optional parsed value/unit; no cross-unit conversion | Phase 3 pack normalization |
| O-10 | Is `Selling_Unit` descriptive only? | Could be mistaken for a conversion | Descriptive label or conversion factor | Treat as descriptive; quantity remains pack count | Order validation |
| O-11 | Does one 5-litre Saffola Gold pack represent quantity 1? | Confirmed, but implementation must test it | Already confirmed | Yes, quantity 1; no expansion | Phase 7 order math |
| O-12 | Are purchase-history quantities counts of sellable packs? | Replenishment suggestions | Confirmed by business rules/README; verify | Yes, packs; store as pack counts | Phase 3 history |
| O-13 | Should `MOQ_Units` be enforced at order time? | Future order validation | Enforce now, later, or never | Store `moq_packs`; enforcement deferred | Phase 7 |
| O-14 | Are box/case conversions ever required? | Units can be ambiguous | Explicit conversion table, provider data, or no conversion | No conversion in Phase 3; reject/flag ambiguous units | Phase 7 |

### 3.4 Pricing and tax

| ID | Question | Why it matters | Options | Design stance | Blocks |
|---|---|---|---|---|---|
| O-15 | Is the distributor billing price global per SKU or distributor-specific? | Workbook has one price per SKU | Global SKU price, distributor-specific price ledger, or both | Store current SKU-global price on pack with `price_scope='sku_global'`; no distributor-specific inference | Order pricing |
| O-16 | What is the price effective date? | Historical price correctness | Import date, fixed effective date, or unknown | No effective date invented; `price_observed_at` is import time | Phase 7 price history |
| O-17 | Is the listed billing price GST-inclusive or GST-exclusive? | Order totals | Inclusive, exclusive, or unresolved | No assumption; tax service must fail safe on unknown basis | Phase 7 |
| O-18 | What GST rates and jurisdictions apply? | Tax calculation | State-wise, HSN-wise, fixed, or external tax service | No rates/tables in Phase 3; configurable service boundary only | Phase 7 |
| O-19 | How are state names mapped to tax jurisdictions? | Dataset has state names, no GSTIN/state code | Admin mapping, external tax service, or manual | Defer mapping; tax service boundary only | Phase 7 |
| O-20 | Are discounts or schemes allowed? | Workbook has none | No discounts, approved schemes, or future rules | No discounts; billing price only; MRP reference | Phase 7 |

### 3.5 Inventory

| ID | Question | Why it matters | Options | Design stance | Blocks |
|---|---|---|---|---|---|
| O-21 | What is the acceptable inventory freshness window? | Prevent stale stock from being treated as live | Minutes, hours, days, or source-defined | Workbook snapshot is historical/test; no freshness guarantee | Campaign/order validation |
| O-22 | What is the future live inventory source and cadence? | Need refreshed stock | Distributor API, file feed, ERP, manual | Design snapshot ingestion for future source; no integration now | Phase 7 |
| O-23 | Is `Low stock` orderable? | Affects campaign/order messaging | Orderable up to available packs, or blocked | Validate quantity against `available_packs`; status is descriptive unless business says otherwise | Phase 7 |
| O-24 | Are stock-status thresholds official? | Status semantics | Keep source status or derive thresholds | Preserve source status; no hidden threshold rule | Phase 3 validation |
| O-25 | Are reservations/holds required? | Prevent overselling | Validate only or soft reservations | Defer to Phase 7 | Phase 7 |

### 3.6 DNC and suppression

| ID | Question | Why it matters | Options | Design stance | Blocks |
|---|---|---|---|---|---|
| O-26 | What is the effective date of the workbook DNC flags? | Compliance tracking | Unknown, import date, or business date | No date invented; suppression is active on import, `effective_from` stays null | Phase 3 |
| O-27 | Who may remove a DNC suppression? | Confirmed authorized process | Admin only, dual approval, compliance role | Require `suppression.remove`, reason and audit; initial Admin only | Phase 5 |
| O-28 | Is phone-level suppression required later? | Future contact source | Retailer-only, phone-level, both | Schema supports phone hash; no data now | Phase 5/6 |
| O-29 | Does a DNC `No` in a later workbook remove suppression? | Confirmed removal must be authorized | No, require review, or auto-remove | Never auto-remove; issue `DNC_REMOVAL_REQUIRES_REVIEW` | Phase 3/5 |
| O-30 | Should a previously removed suppression be reactivated by re-import? | Confirmed audited removal | No, require review, or auto-reactivate | Never auto-reactivate; issue `DNC_REACTIVATION_BLOCKED` | Phase 3/5 |
| O-31 | Are complaints/opt-outs separate suppression reasons? | Queue workflows | Same table with different reasons, or separate tables | Use `suppression_entries.reason`; no Phase 3 complaint data | Phase 8 |

### 3.7 Retailer assignment

| ID | Question | Why it matters | Options | Design stance | Blocks |
|---|---|---|---|---|---|
| O-32 | Is the workbook assignment the permanent mapping? | Stock/price routing | Freeze, allow manager reassignment, or external source | Import as current assignment; allow future manager workflow | Phase 3/4 |
| O-33 | What effective date applies to the initial assignment? | Historical orders | Unknown, import date, or business date | `effective_from` null; `recorded_at` import time | Phase 7 |
| O-34 | What happens when a retailer has no valid distributor? | Prevent cross-distributor orders | Block retailer, allow with warning, or assign later | Store retailer; no current assignment; block campaign/order eligibility | Phase 4/7 |
| O-35 | Who can reassign a retailer? | Audit and permissions | Admin, sales manager, operations | Defer role decision; require audited service | Phase 4 |

### 3.8 Shelf stock and purchase history

| ID | Question | Why it matters | Options | Design stance | Blocks |
|---|---|---|---|---|---|
| O-36 | How is shelf stock captured during a call? | Business rule requires asking | Structured quantity/unit, free text, photo, or both | Defer observation table to call phase; never use purchase history as stock | Phase 6 |
| O-37 | Which units can a retailer report for shelf stock? | Pack/unit clarity | Sellable packs, pieces, boxes, mixed | Capture reported quantity and unit; no conversion without rule | Phase 6 |
| O-38 | Is `Days_Since_Last_Order` relative to 2026-11-20 for all rows? | Data interpretation | Confirmed by math; verify business | Store `snapshot_reference_date=2026-11-20`; validate | Phase 3 |
| O-39 | Are `Estimated_Monthly_Sales_INR` and `Typical_Order_Value_INR` estimates only? | Avoid false performance claims | Estimates, actuals, or both | Treat as synthetic estimates; never actual performance | Phase 3/4 |

### 3.9 Workbook and import behavior

| ID | Question | Why it matters | Options | Design stance | Blocks |
|---|---|---|---|---|---|
| O-40 | Which is authoritative: workbook README counts or actual rows? | Reconciliation | Actual rows, README, or business correction | Actual rows; report README mismatch as warning | Phase 3 |
| O-41 | Is the workbook version final and immutable? | Reproducible imports | Confirm checksum/version, allow replacement, or versioned uploads | Require owner confirmation; store checksum/version | Phase 3 |
| O-42 | What happens to records missing from a newer workbook? | Data stewardship | Leave, deactivate, delete, or review | Never auto-delete; report stale/absent; explicit authorized stewardship | Phase 3/4 |
| O-43 | Are forced re-imports allowed? | Fixing mapping/normalization issues | Always allowed, Admin-only, or never | Allow with `data.import.force` and new import version | Phase 3 |
| O-44 | How long are raw rows and reports retained? | Audit/storage | Indefinite, fixed retention, or archive | Retain as audit evidence; retention policy to be confirmed | Phase 3 |
| O-45 | Are the call-scenario texts truncated? | Evaluation quality | Keep as-is, obtain corrected source, or exclude | Import as-is with warning; do not rewrite | Phase 3/8 |
| O-46 | How should language labels map to BCP-47 codes? | Voice configuration | Admin mapping, standard map, or raw only | Store raw label; code mapping requires approval | Phase 6 |
| O-47 | Are all 10 languages required for voice? | Scope | English/Hindi first, all languages, or phased | Preserve all labels; voice priority remains en-IN/hi-IN | Phase 6 |
| O-48 | Are retailer addresses needed beyond city/state? | CRM/territory | Add source, defer, or no | Defer; do not invent street addresses | Phase 4 |
| O-49 | Are named retailer contacts needed? | Calling workflow | Add source, defer, or no | Workbook has none; defer | Phase 6 |
| O-50 | What is the tax jurisdiction source? | GST | State name mapping, GSTIN, external service | Defer; no tax tables in Phase 3 | Phase 7 |

---

## 4. Decision impact summary

### Blocking Phase 3 normalization

- O-01 actual distributor names/master source.
- O-09/O-10 pack-label and selling-unit parsing policy.
- O-15/O-16 price scope and effective-date handling.
- O-21/O-23 inventory freshness and low-stock semantics.
- O-26/O-29/O-30 DNC effective date and removal/reactivation rules.
- O-40/O-41 workbook README count authority and version confirmation.
- O-45 scenario text authority.
- O-46 language code mapping.

### Blocking later phases only

- O-05/O-06/O-07/O-08 contact and consent policy.
- O-17/O-18/O-19/O-20 GST rates, jurisdiction and discounts.
- O-22/O-25 live inventory and reservations.
- O-27/O-28 DNC roles and phone-level suppression.
- O-32/O-33/O-34/O-35 assignment workflow and effective dates.
- O-36/O-37 shelf-stock capture.
- O-42/O-43/O-44 re-import stewardship and retention.
- O-47 language voice priority.
- O-48/O-49 addresses and named contacts.

---

## 5. External dependencies

| Dependency | Needed by | Status |
|---|---|---|
| Actual distributor names/registry | Phase 3 distributor normalization | Missing |
| Confirmed workbook version/checksum | Phase 3 import | Locally present; owner confirmation pending |
| Contact/dialing source | Phase 6 | Missing |
| Tax strategy/rates/jurisdiction | Phase 7 | Unresolved |
| Live inventory source/freshness | Phase 7 | Missing |
| DNC removal policy and authorized roles | Phase 5 | Unresolved |
| Shelf-stock capture specification | Phase 6 | Unresolved |
| Language code mapping | Phase 6 | Unresolved |
| Secure workbook delivery for CI/other environments | Phase 3 CI | `data/raw` is gitignored |

No telephony, voice, LLM or OMS provider credentials are required for Phase 3.

---

## 6. Entry criteria for Phase 3 implementation

| ID | Criterion | Status |
|---|---|---|
| E-01 | Phase 2 accepted | Reported and read-only verified |
| E-02 | Workbook present at canonical path and checksum recorded | Satisfied |
| E-03 | Workbook version confirmed by owner | Pending |
| E-04 | Data dictionary and mapping approved | Pending |
| E-05 | Distributor names/registry supplied | Pending |
| E-06 | Pack/selling-unit policy approved | Pending |
| E-07 | Price scope/effective-date policy approved | Pending |
| E-08 | Inventory freshness and low-stock policy approved | Pending |
| E-09 | DNC effective-date/removal/reactivation policy approved | Pending |
| E-10 | Workbook README count authority confirmed | Pending |
| E-11 | Import transaction/idempotency/report design approved | Pending |
| E-12 | Contact/dialing source and no-call policy confirmed | Pending for later phases |
| E-13 | Explicit implementation authorization | Pending |

Phase 3 implementation must not start until E-03 through E-11 and E-13 are resolved. E-12 is a later-phase dependency but must remain explicit because the workbook has no phone numbers.

---

## 7. Change control

- Any change to confirmed requirements must be recorded in the decision log.
- Any change to this open-decisions list must update the domain model and import design.
- No implementation may choose an option silently.
- Assumptions that become confirmed should be promoted and linked to the decision log.
- Unresolved items must remain visible in the Phase 3 implementation report.

---

## 8. No silent invention policy

The following must never be invented during Phase 3 implementation:

- distributor names
- phone numbers
- GST rates or tax inclusion
- pack conversion factors
- price effective dates
- shelf stock
- DNC effective dates or removal approvals
- actual sales performance from synthetic estimates
- distributor-specific prices not present in source
- tax jurisdiction mappings
- product availability beyond the stored snapshot
