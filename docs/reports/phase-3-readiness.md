# Phase 3 Readiness Report

- **Date:** 2026-12-09
- **Status:** Phase 2 verified for acceptance; Phase 3 is conditionally ready for design, not authorized for implementation
- **Repository:** `C:\Users\bunny\DEV\resume_projects\Marico_voiceagent`
- **Workbook:** `data/raw/Marico_Synthetic_Data.xlsx`
- **Scope of this review:** Read-only inspection, Phase 2 consistency check, dataset inspection, and Phase 3 planning
- **Phase 3 implementation status:** Not started

---

## 1. Phase 2 verification summary

### 1.1 What was inspected

- Backend application structure and imports.
- SQLAlchemy models and Alembic configuration.
- Migration history and database schema.
- Authentication, token, RBAC and tenant-scoping code.
- Audit, idempotency and outbox models and services.
- API endpoints for authentication, users, audit and outbox visibility.
- Integration and unit tests.
- Phase 2 decision records, architecture documents and milestone report.
- Frontend existence and typed API generation setup.
- Docker Compose service state.

### 1.2 Fresh read-only evidence collected in this review

| Check | Result |
|---|---|
| `ruff check app tests scripts alembic` | Passed |
| `ruff format --check app tests scripts alembic` | Passed |
| `mypy app` | Passed |
| `pytest --collect-only -q` | 36 tests collected |
| `alembic history` | Single head `b9ba1491c6eb` |
| `alembic check` | No new upgrade operations detected |
| Database schema query | 10 application tables plus `alembic_version` |
| `docker compose ps` | PostgreSQL and Redis both healthy |
| `docker compose config --quiet` | Valid |

The schema query returned:

```text
alembic_version, audit_events, idempotency_keys, organizations,
outbox_events, permissions, refresh_tokens, role_permissions,
roles, user_roles, users
```

The migration version matched `b9ba1491c6eb`.

### 1.3 What was not re-run

The reported result of 36 passing tests was not re-executed in this review. The integration suite creates and truncates a test database and runs Alembic migrations, which would conflict with the instruction to make no database schema changes. The test count was verified by collection only, and the static checks above were run fresh.

Frontend lint, typecheck and production build were not re-run in this readiness pass. The reported results are treated as reported, not as freshly verified here.

### 1.4 Phase 2 implementation findings

The Phase 2 code matches the documented scope:

- **Models and migration:** identity, roles, permissions, role links, refresh tokens, audit, idempotency and outbox models exist. The migration baseline is linear and current.
- **Authentication:** Argon2id password hashing, JWT access tokens, opaque hashed refresh tokens, rotation and revocation are implemented.
- **RBAC:** permission codes are enforced in the backend dependency layer. The initial roles are `admin`, `sales_manager`, `sales_operator` and `distributor`.
- **Tenant isolation:** organisation-scoped models and queries exist. Cross-tenant tests cover reads and writes.
- **Audit:** audit events include actor, organisation, action, entity, before/after, request ID and source metadata. Audit queries are permission-protected.
- **Idempotency:** organisation/operation/key uniqueness, request fingerprints, replay, conflict and in-progress states are implemented and tested.
- **Outbox:** transactional enqueue, `FOR UPDATE SKIP LOCKED` claiming, retry backoff, terminal failure, processing state and stale reclaim are implemented and tested.

No contradictory Phase 2 implementation was found. The following limitations are consistent with the documented scope but should remain tracked:

1. **Outbox worker/consumer wiring:** the outbox service primitives and tests exist, but no long-running worker entrypoint or event consumer is part of Phase 2.
2. **Audit append-only protection:** application code treats audit rows as append-only; database-level trigger or privilege enforcement is documented as future hardening.
3. **Idempotency coverage:** Phase 2 applies idempotency to user creation. There are no other Phase 2 business mutations.
4. **Frontend authentication UI:** Phase 2 is backend-only; the frontend remains a foundation shell.
5. **Documentation drift:** several documents still state that the workbook is missing. That is now false; this report records the correction but does not modify them.

**Verdict:** Phase 2 can be accepted based on the reported results plus the read-only evidence above. No application code changes are recommended before Phase 3 planning is approved.

---

## 2. Dataset availability and findings

### 2.1 File availability

The expected workbook is present:

```text
Path:       data/raw/Marico_Synthetic_Data.xlsx
Size:       83,316 bytes
SHA-256:    AE0C07A92988E2AE51C3E1792F7B5ED82DC6B5B965EC9FF8FAB3A63274E167B7
Modified:   2026-12-07 17:43:48
```

The file is ignored by the current `.gitignore` rule for `data/raw/*`. It is present locally but is not tracked by Git. No `.gitignore` change was made.

### 2.2 Sheets and record counts

The workbook contains **7 sheets**, not 6:

| Sheet | Data rows | Columns | Expected data rows | Match |
|---|---:|---:|---:|---|
| `README` | 9 notes | 2 | Not a data sheet | N/A |
| `Retailer_Master` | 100 | 10 | 100 | Yes |
| `Product_Master` | 20 | 9 | 20 | Yes |
| `Purchase_History` | 1,000 | 8 | 1,000 | Yes |
| `Distributor_Inventory` | 200 | 5 | 200 | Yes |
| `Retailer_Preferences` | 100 | 8 | 100 | Yes |
| `Call_Scenarios` | 19 | 5 | 19 | Yes |

The six expected business sheets all match the stakeholder-supplied counts. The additional `README` sheet is workbook documentation, not a business data table, and should not be imported as records.

### 2.3 Structural data quality

For the six data sheets:

- No null or blank cells were found.
- No full-row duplicates were found.
- All candidate business keys are unique:
  - `Retailer_Master.Retailer_ID`
  - `Product_Master.SKU_ID`
  - `Purchase_History.Transaction_ID`
  - `Retailer_Preferences.Retailer_ID`
  - `Call_Scenarios.Scenario_ID`
  - `Distributor_Inventory.(Distributor_ID, SKU_ID)`
- No formulas were found.
- No hidden rows or hidden columns were found.
- No macros, external links, pivots, charts or query tables were found in the workbook package.
- The only merged range is the README title (`A1:B1`).
- Dates are stored as ISO text (`YYYY-MM-DD`), not as Excel date serials.
- Quantities, prices and money values are numeric cells and are integers in this workbook.
- Retailer names repeat across different retailer IDs; names are not a unique business key.

### 2.4 Referential integrity

All relationships present in the workbook are valid:

| Relationship | Result |
|---|---|
| `Retailer_Preferences.Retailer_ID -> Retailer_Master` | 100 of 100 valid, no orphans |
| `Purchase_History.Retailer_ID -> Retailer_Master` | 1,000 of 1,000 valid, no orphans |
| `Purchase_History.SKU_ID -> Product_Master` | 1,000 of 1,000 valid, no orphans |
| `Distributor_Inventory.SKU_ID -> Product_Master` | 200 of 200 valid, no orphans |
| `Retailer_Master.Distributor_ID -> Distributor_Inventory` | All 10 distributor codes exist in inventory |
| `Retailer_Master.Distributor_ID -> Distributor_Inventory` | No inventory-only distributor codes |
| `Retailer_Master.Synthetic_Contact_ID` | 100 distinct values, no nulls |

Observed distribution:

- 100 retailers.
- 20 SKUs.
- 10 distributor codes (`D001` through `D010`).
- 10 retailers per distributor.
- 20 inventory rows per distributor (10 x 20 = 200).
- 10 purchase-history transactions per retailer (100 x 10 = 1,000).
- No `Distributor_Master` sheet exists. Distributor records can only be derived from the codes used in the other two sheets.

### 2.5 Business-relevant distributions

**Languages**

The workbook contains 10 language labels:

| Language | Retailers |
|---|---:|
| Hindi | 30 |
| Tamil | 15 |
| Gujarati | 10 |
| Marathi | 10 |
| Telugu | 10 |
| Kannada | 5 |
| Malayalam | 5 |
| Bengali | 5 |
| Odia | 5 |
| Assamese | 5 |

`Retailer_Master.Preferred_Language` and `Retailer_Preferences.Preferred_Language` match for all 100 retailers.

**Do not call**

`Retailer_Preferences.Do_Not_Call_Flag`:

- `No`: 97
- `Yes`: 3

There is no DNC effective date, no phone-level suppression, and no separate consent record. The flag is retailer-level only.

**Inventory**

- Snapshot date: `2026-11-20` for all 200 rows.
- Stock range: 0 to 180 units.
- Status distribution:
  - Available: 141 rows, minimum 16 units.
  - Low stock: 43 rows, range 1 to 15 units.
  - Out of stock: 16 rows, all exactly 0 units.
- All zero-stock rows are marked `Out of stock`; no out-of-stock row has non-zero stock.
- The relationship between status and quantity suggests an implicit threshold (1-15 low, 16+ available), but the threshold is not documented.
- The snapshot is 19 days old relative to the current review date (2026-12-09). It is not live inventory.

**Purchase history**

- Transactions: 1,000.
- Retailers covered: 100, exactly 10 transactions each.
- SKUs covered: 20.
- Order dates: `2026-10-06` through `2026-11-13`.
- `Days_Since_Last_Order` exactly matches the difference from `2026-11-20` for all 1,000 rows; zero mismatches.
- Quantity fields are positive integers (1 to 45).
- Purchase history contains quantities only, not actual shelf stock and not order value.

**Products and packs**

- SKUs: 20.
- Distinct product names: 14.
- Brands: 5 (Saffola, Parachute, Livon, Set Wet, Nihar).
- Categories: 4.
- Pack-size labels: 13 distinct values, including `200 ml`, `500 ml`, `1 litre`, `5 litre`, `500 g`, `1 kg`, `40 g` and others.
- Selling units: `piece` (16), `1-litre pack` (2), `5-litre pack` (1), `sachet` (1).
- `MOQ_Units` is 1 for all 20 SKUs.
- MRP and distributor billing price are positive integers.
- Distributor billing price is exactly 80% of MRP for every SKU. This is a property of the synthetic dataset, not a rule that a discount may be invented.
- There is no GST, tax, or tax-inclusion column.
- There is no box/case conversion column and no explicit pack-to-piece conversion table.
- Saffola Gold has two SKUs: 1 litre (`P006`) and 5 litre (`P007`). The README unit rule says Saffola Gold is represented as 1-litre packs and that 10 litres equals 10 units. The meaning of one unit for the 5-litre pack is not explicit.

**Retailer preferences**

- 100 rows, one per retailer.
- Calling windows: four ranges (`10:00-12:00`, `12:00-14:00`, `15:00-17:00`, `17:00-19:00`).
- Preferred brand tokens: all 5 tokens are known brand names.
- Cross-sell opportunity: a free-text field with 5 distinct values.
- Typical order value: positive integer values from 1,212 to 17,615 INR.
- Purchase frequency: positive integer days.

**Call scenarios**

- 19 scenarios, covering interested, busy, out-of-stock, quantity changed, language switch, complaint, unit ambiguity, discount request, refusal, human request, ambiguous quantity, SKU ambiguity, stock constraint, cross-sell, wrong retailer, DNC, summary correction, unclear speech and no-order demand signal.
- Two expected-behaviour cells (CS08 and CS18) end with a semicolon and appear potentially truncated. This should be reviewed but does not block structural ingestion.

### 2.6 Discrepancies found

| ID | Area | Documented / expected | Actual | Impact |
|---|---|---|---|---|
| D-101 | Workbook sheet count | Six business sheets | Seven sheets: six business sheets plus `README` | README is documentation; do not import as data |
| D-102 | Inventory row count in workbook README | `README` says 100 distributor-SKU inventory rows | 200 rows | Workbook README is internally stale; actual count matches stakeholder expectation |
| D-103 | Scenario count in workbook README | `README` says 20 test scenarios | 19 rows | Workbook README is internally stale; actual count matches stakeholder expectation |
| D-104 | Phone numbers | Workbook README says phone numbers are synthetic placeholders | No phone-number column or phone-like values; only `Synthetic_Contact_ID` (`TEST-xxxx`) | No dialable numbers exist in the dataset |
| D-105 | Distributor master | No expected distributor sheet in the brief | No `Distributor_Master` sheet | Distributor identity is code-only; name and attributes are missing |
| D-106 | Tax | Business decision says GST treatment is unresolved | No GST or tax column | Order totals cannot be tax-complete without a rule |
| D-107 | Pack conversion | Business rule says do not invent conversions | No conversion table or box/case field | Quantity interpretation must be clarified for multi-pack units |
| D-108 | Shelf stock | Business rule says ask about shelf stock | No shelf-stock sheet | Shelf stock must be captured from retailer during a call, not imported |
| D-109 | Project documentation | Several docs say the workbook is missing | Workbook is present | Documentation is stale and should be updated at Phase 3 start |
| D-110 | Project documentation encoding | Some decision/data docs contain corrupted characters | Visible `�?"` sequences in existing files | Documentation repair needed; not a data issue |

The workbook README also states that all names, phone numbers, prices, purchase records and inventory levels are fictional. No real contact data is present.

### 2.7 Dataset conclusion

The workbook is structurally clean and the six business sheets reconcile exactly with the stakeholder-supplied expected counts. The main readiness issue is not row quality; it is **missing business metadata and unresolved semantic rules**: distributor master data, dialable contacts, pack/unit conversion, GST, inventory freshness, shelf stock, DNC effective dating, and the stale workbook README counts.

The workbook must be treated as an immutable synthetic snapshot. Ingestion should preserve it, not normalize it in place.

---

## 3. Data-source requirements

### 3.1 Observed source schema

These are the actual columns observed, not assumptions:

| Sheet | Columns | Inferred types |
|---|---|---|
| `Retailer_Master` | `Retailer_ID`, `Retailer_Name`, `City`, `State`, `Preferred_Language`, `Outlet_Type`, `Retailer_Segment`, `Distributor_ID`, `Synthetic_Contact_ID`, `Estimated_Monthly_Sales_INR` | Text; text; text; text; language label; text; text; distributor code; synthetic contact code; integer INR |
| `Product_Master` | `SKU_ID`, `Brand`, `Product_Name`, `Pack_Size`, `Category`, `MRP_INR`, `Distributor_Billing_Price_INR`, `Selling_Unit`, `MOQ_Units` | SKU code; text; text; pack label; text; integer INR; integer INR; unit label; integer |
| `Purchase_History` | `Transaction_ID`, `Retailer_ID`, `SKU_ID`, `Order_Date`, `Last_Order_Quantity_Units`, `Previous_Order_Quantity_Units`, `Average_Monthly_Quantity_Units`, `Days_Since_Last_Order` | Transaction code; retailer code; SKU code; ISO date text; integer; integer; integer; integer |
| `Distributor_Inventory` | `Distributor_ID`, `SKU_ID`, `Available_Stock_Units`, `Stock_Status`, `Last_Updated` | Distributor code; SKU code; integer; status text; ISO date text |
| `Retailer_Preferences` | `Retailer_ID`, `Preferred_Calling_Window`, `Preferred_Language`, `Preferred_Brands`, `Purchase_Frequency_Days`, `Typical_Order_Value_INR`, `Cross_Sell_Opportunity`, `Do_Not_Call_Flag` | Retailer code; time-range text; language label; comma-separated text; integer; integer INR; free text; Yes/No |
| `Call_Scenarios` | `Scenario_ID`, `Scenario_Name`, `Retailer_Statement_or_Setup`, `Expected_Agent_Behaviour`, `Pass_Criteria` | Scenario code; text; text; text; text |

The `README` sheet has no tabular header and is not a data source for business rows.

### 3.2 Required source clarifications and additional data

| Requirement | Status | Why it matters |
|---|---|---|
| Workbook version/owner confirmation | Pending | The file must be the intended synthetic dataset version and remain immutable |
| Distributor master data | Missing | No names, states, contacts, active status or external references exist for `D001`-`D010` |
| Dialable contact source | Missing | Only `Synthetic_Contact_ID` exists; no phone numbers may be used or invented |
| Pack/unit conversion rules | Missing | No box/case/piece conversion; Saffola 5-litre unit semantics are unclear |
| Pricing scope | Ambiguous | Billing price is one value per SKU; no distributor-specific price column |
| Tax treatment | Missing | No GST or tax-inclusion/exclusion field |
| Inventory freshness policy | Missing | Snapshot is `2026-11-20`; no refresh frequency or stale-snapshot rule |
| Stock-status semantics | Undocumented | Low/available thresholds appear implicit and are not stated |
| Shelf-stock capture rules | Missing | No shelf-stock data; must be collected during calls |
| DNC effective date and authority | Missing | Only a Yes/No retailer flag exists; no date, source or phone-level suppression |
| Retailer address | Partial | City and state only; no street address, postal code or geolocation |
| Retailer contact person | Missing | No named contact, role or language per contact |
| Purchase-history unit definition | Partially documented | README says sellable units, but Saffola 5-litre and `Selling_Unit` labels need confirmation |
| Call-scenario authority | Ambiguous | Scenarios are useful evaluation fixtures; two rows appear truncated |
| Workbook README count reconciliation | Pending | README says 100 inventory rows and 20 scenarios; actual is 200 and 19 |

### 3.3 Requirements for future workbook versions

- Same canonical path or a versioned equivalent.
- SHA-256 checksum and file size recorded in an import manifest.
- Sheet names, header names and column order checked exactly.
- Explicit schema/version field or an approved mapping version.
- Row counts recorded and reconciled.
- No silent schema drift; unexpected sheets or columns fail validation unless the mapping version is approved.
- Source file remains read-only and outside application writes.
- Data classification remains synthetic until an approved production dataset exists.
- Excel macros, external links, pivots and hidden rows are rejected or reported according to policy.

---

## 4. Proposed domain model

### 4.1 Design principles

- Preserve source values and provenance before normalization.
- Use UUID primary keys and organisation-scoped external codes.
- Do not invent distributor names, phone numbers, conversions, prices or shelf stock.
- Keep historical purchase data, distributor inventory and retailer shelf stock as separate concepts.
- Keep DNC/suppression separate from ordinary marketing preference.
- Defer tables that have no source data and no approved business rule.

### 4.2 Core tables proposed for Phase 3

| Table | Purpose | Source | Key constraints |
|---|---|---|---|
| `data_import_batches` | One workbook import attempt and file provenance | Workbook file | Unique `(organization_id, file_sha256)` unless forced re-import |
| `data_import_sheet_runs` | Per-sheet counts and validation status | Each sheet | Unique `(batch_id, sheet_name)` |
| `data_import_rows` | Raw row payload and row hash for diagnostics | Each data sheet | Unique `(batch_id, sheet_name, row_number)` |
| `data_import_issues` | Row-level errors and warnings | Validation | FK to import row; severity and issue code |
| `distributors` | Distributor code registry | Derived from `Retailer_Master` and `Distributor_Inventory` | Unique `(organization_id, code)`; name may be null until supplied |
| `retailers` | Retailer master | `Retailer_Master` | Unique `(organization_id, retailer_code)` |
| `retailer_contacts` | Synthetic contact references and future approved numbers | `Retailer_Master` | Unique `(organization_id, synthetic_contact_id)`; phone null in Phase 3 |
| `products` | Product identity without pack variant | `Product_Master` | Unique `(organization_id, brand, product_name)` |
| `product_packs` | SKU/pack variant, prices and unit labels | `Product_Master` | Unique `(organization_id, sku_code)`; FK product |
| `purchase_history` | Historical purchase observations | `Purchase_History` | Unique `(organization_id, transaction_code)`; FK retailer/pack |
| `inventory_snapshots` | Inventory snapshot header | `Distributor_Inventory` | Unique `(organization_id, snapshot_date, source_import_id)` |
| `distributor_inventory` | Snapshot stock lines | `Distributor_Inventory` | Unique `(snapshot_id, distributor_id, product_pack_id)` |
| `retailer_preferences` | One preference row per retailer | `Retailer_Preferences` | Unique `(organization_id, retailer_id)` |
| `suppression_entries` | Operational DNC/opt-out records | `Retailer_Preferences.Do_Not_Call_Flag` | Index `(organization_id, retailer_id, active)` |
| `call_scenarios` | Evaluation scenarios and pass criteria | `Call_Scenarios` | Unique `(organization_id, scenario_code)` |

### 4.3 Recommended but optional tables

| Table | Recommendation | Reason |
|---|---|---|
| `brands` | Recommended reference table | Five known brands; supports product filtering and preference normalization |
| `languages` | Recommended reference table | Maps workbook labels to BCP-47 codes; supports future language configuration |
| `retailer_preferred_brands` | Optional | Normalizes comma-separated brand preferences; raw text can remain in `retailer_preferences` |
| `categories` | Optional | Category is free text with four values; can remain on `products` until filtering needs justify a table |
| `retailer_distributor_assignment_history` | Deferred | The workbook has one current mapping and no effective date; add when manager reassignment workflow begins |
| `product_prices` | Deferred | No distributor-specific price source exists; current SKU price can live on `product_packs` |
| `retailer_addresses` | Deferred | Only city and state exist; do not invent street addresses |
| `distributor_contacts` | Deferred | No distributor master or contact data exists |
| `retailer_shelf_stock_observations` | Deferred to call workflow | No shelf-stock source exists; must be captured during calls |
| `orders` and order lines | Out of Phase 3 scope | Belongs to Phase 7 |

### 4.4 Important model decisions

- **Product vs pack:** `Product_Master` has 20 SKUs but only 14 product names. Model a product identity and a separate pack/SKU variant.
- **Pack size:** store the raw `Pack_Size` label and, where unambiguous, a parsed numeric quantity and unit. Do not convert labels such as `1 litre` and `1000 ml` unless the conversion rule is approved.
- **Selling unit:** store the raw `Selling_Unit` label. Do not treat `1-litre pack`, `5-litre pack`, `piece` and `sachet` as interchangeable without a semantic rule.
- **Price:** store the supplied MRP and distributor billing price on the pack for Phase 3. Record `price_scope = sku_global` until distributor-specific pricing is confirmed.
- **Stock:** store inventory as snapshot lines. Do not create a second "live inventory" table or imply freshness.
- **Purchase history:** store quantities and dates as historical context. Never write purchase history into shelf-stock observations.
- **Shelf stock:** future call-time observation must include retailer, call attempt, product pack, reported quantity, reported unit, observation timestamp and transcript/evidence reference.
- **DNC:** import the three `Yes` rows into `suppression_entries` and keep the raw preference flag for provenance. Do not treat the flag as a real-time phone-level suppression registry.
- **Contacts:** only synthetic contact IDs are available. Store `phone_e164` as nullable and unpopulated. Do not generate numbers.
- **Distributors:** create code-only distributor records if the business accepts this. Names remain null until supplied.

### 4.5 Keys, constraints and indexing

- UUID internal primary keys.
- Unique external business codes per organisation:
  - `(organization_id, retailer_code)`
  - `(organization_id, sku_code)`
  - `(organization_id, transaction_code)`
  - `(organization_id, distributor_code)`
  - `(organization_id, scenario_code)`
- Tenant-aware indexes:
  - `retailers (organization_id, distributor_id)`
  - `retailers (organization_id, city, state)`
  - `retailers (organization_id, language_code)`
  - `product_packs (organization_id, product_id)`
  - `purchase_history (organization_id, retailer_id, order_date)`
  - `purchase_history (organization_id, product_pack_id, order_date)`
  - `distributor_inventory (snapshot_id, distributor_id, product_pack_id)`
  - `retailer_preferences (organization_id, retailer_id)`
  - `suppression_entries (organization_id, retailer_id, active)` with a partial index for active rows
  - `data_import_rows (batch_id, sheet_name, row_number)`
  - `data_import_issues (import_row_id, severity)`
- FKs should reference tenant-owned parent IDs; cross-tenant references are rejected in the loader and covered by tests. Composite tenant FKs can be added if stricter database-level enforcement is required.

### 4.6 Tenant isolation and provenance

- Every imported business table carries `organization_id`.
- `organization_id` comes from the authenticated import actor or import batch, never from workbook content.
- Every normalized row references `import_batch_id`, `source_sheet`, `source_row_number` and `source_row_hash`.
- Raw source rows remain in `data_import_rows` even when normalized ingestion fails.
- The original workbook is never modified.

---

## 5. Proposed ingestion architecture

### 5.1 Pipeline

```text
Workbook file
  -> file checksum and manifest
  -> read-only workbook parser
  -> workbook structure validation
  -> raw row staging in PostgreSQL (JSONB + row hash)
  -> row-level type and required-field validation
  -> relationship and duplicate validation
  -> data-quality report
  -> normalized upsert in one domain transaction
  -> reconciliation report
  -> import batch completion or rollback
```

### 5.2 Validation stages

1. **File validation**
   - file exists, is a valid `.xlsx` package, checksum recorded, no macros/external links.
2. **Workbook structure validation**
   - expected sheet list, exact header names, column order, no unexpected data sheets.
   - `README` is recognized as non-data and skipped.
3. **Row extraction**
   - preserve raw cell values, row number, sheet name, data type hint and formula presence.
4. **Type validation**
   - dates parsed as ISO dates; money and quantities parsed as `Decimal`; integer-required fields reject decimals.
   - no silent coercion of ambiguous strings.
5. **Required-field validation**
   - all business-key and relationship fields are mandatory.
6. **Duplicate detection**
   - full-row duplicates and business-key duplicates are reported.
   - no silent deduplication.
7. **Referential validation**
   - retailer, SKU and distributor references must resolve after the current batch's parent rows are available.
8. **Semantic validation**
   - pack labels, selling units, stock status, DNC values, language labels and time windows.
9. **Reconciliation**
   - source rows, staged rows, accepted rows, rejected rows, inserted rows, updated rows, unchanged rows and per-sheet totals.
10. **Report generation**
    - machine-readable JSON and human-readable Markdown under `data/reports/`.

### 5.3 Transaction boundaries

Recommended two-phase import:

- **Phase A: raw staging commit.** Create the import batch, parse the workbook, insert raw rows and initial structural issues in one transaction. This preserves source evidence even if normalization fails.
- **Phase B: normalized domain transaction.** Validate relationships and upsert normalized tables in a single transaction per import batch. If a mandatory row or relationship fails, roll back all normalized writes, mark the batch failed, and retain raw staging for diagnosis.

For this dataset size, one normalized transaction per batch is practical and protects against partial domain state. If future workbook sizes grow, per-sheet transactions can be introduced only with an explicit partial-import policy.

### 5.4 Idempotency and re-import

- Unique `(organization_id, file_sha256)` on the import batch.
- Re-importing the same file returns the existing completed batch by default.
- An explicit force/new-batch path creates a new import attempt with a new batch ID and a supersedes reference.
- Row hashes detect changed content under the same business key.
- Normalized upserts use external codes, not database UUIDs.
- No source row is deleted.
- Re-import must not create duplicate retailers, products, packs, inventory snapshots or preferences.
- Import batch status transitions should be explicit: `received`, `staging`, `validating`, `normalizing`, `completed`, `failed`, `reconciled`.

### 5.5 Rejected-record handling

- A rejected row is never silently discarded.
- Every issue records sheet, row number, field, severity, issue code and message.
- Mandatory errors fail the batch:
  - missing key
  - duplicate key
  - invalid type
  - unresolved foreign key
  - invalid required relationship
- Warnings do not fail the batch:
  - workbook README count mismatch
  - unusual pack label
  - optional text truncation
- The final report must show the exact accepted/rejected/reconciled counts.

### 5.6 Data-quality report

The report should include:

- workbook checksum and file size
- actual vs expected sheet and row counts
- header hash per sheet
- null counts per column
- duplicate counts by row and key
- orphan counts by relationship
- invalid type counts
- warning/error counts
- accepted/rejected/inserted/updated/unchanged counts
- DNC count
- inventory snapshot date and status distribution
- language distribution
- discrepancies against workbook README and project docs

### 5.7 Parser and dependency choice

Use a streaming or read-only Excel parser. `openpyxl` in read-only mode is a suitable Phase 3 dependency, but it is not installed now and must not be installed during this readiness review. The ingestion code should preserve raw values and not rely on Excel serial-date conversion because this workbook stores dates as text.

### 5.8 File and security handling

- Keep `data/raw` ignored; do not alter `.gitignore`.
- Treat the workbook as a synthetic but restricted data artifact.
- Do not copy contact or personal data into logs or reports.
- Do not expose full rows in API responses or logs.
- Do not dial or transmit any contact data.
- Record checksum and provenance, not credentials.

---

## 6. Business-rule clarification list

These are not silently decided in this report.

| ID | Rule/question | Evidence | Current handling | Blocks |
|---|---|---|---|---|
| BR-01 | Are distributor records valid with code only, or must name/address/contact be supplied? | No `Distributor_Master` sheet; D001-D010 appear only as codes | Code-only distributor records if approved; name nullable | Distributor master design and order handoff |
| BR-02 | What is the authoritative dialing source? | No phone numbers; only `Synthetic_Contact_ID` | Store synthetic contact reference only; no dialing | Telephony and real calls |
| BR-03 | What does one quantity unit mean for each `Selling_Unit`? | `piece`, `1-litre pack`, `5-litre pack`, `sachet`; README says sellable units | Store raw; do not convert | Order quantities and pack validation |
| BR-04 | Is a 5-litre Saffola Gold pack one unit or five 1-litre units? | P007 is `5 litre` with `5-litre pack`; README only resolves 1-litre case | Do not infer; flag for clarification | Order quantity validation |
| BR-05 | Are box/case to piece conversions required? | No conversion column or table; CS07 explicitly says do not guess | No conversion; ask for clarification | Quantity capture and order validation |
| BR-06 | Is `Distributor_Billing_Price_INR` global for all distributors or distributor-specific? | One price per SKU; no distributor column | Store as SKU-level global price with `price_scope=sku_global` | Order pricing |
| BR-07 | Is billing price GST-inclusive or GST-exclusive? | No tax column; decision U-002 unresolved | Do not calculate tax; mark unresolved | Order totals and invoicing |
| BR-08 | What is the acceptable inventory freshness? | Snapshot 2026-11-20, 19 days old at review | Treat as snapshot, not live; no freshness claim | Pre-call stock validation and order acceptance |
| BR-09 | Are `Available`/`Low stock`/`Out of stock` thresholds official? | Observed ranges: available 16-180, low 1-15, out 0 | Preserve raw status; validate quantity against stock only | Stock policy and UI messaging |
| BR-10 | What is the authority and effective date of DNC? | Three `Yes` rows; no date, no phone-level record | Import retailer-level suppression with import timestamp only | Campaign exclusion and callback |
| BR-11 | How is shelf stock captured and in which unit? | No shelf-stock sheet | Capture at call time; separate from purchase history | Phase 6 call workflow |
| BR-12 | Is the workbook mapping the permanent retailer-distributor source? | One `Distributor_ID` per retailer; no effective date | Import as current mapping; no effective-date assumption | Retailer-distributor mapping |
| BR-13 | Are purchase quantities packs, pieces or sellable units? | README says sellable units; SKU labels vary | Preserve raw and document interpretation | Replenishment suggestions |
| BR-14 | Which is authoritative: workbook README counts or actual rows? | README says 100 inventory/20 scenarios; actual is 200/19 | Actual rows match stakeholder counts; treat README as stale | Reconciliation |
| BR-15 | Are the truncated-looking scenario texts intentional? | CS08 and CS18 end with `;` | Import as-is; flag warning; review before evaluation | Phase 8 evaluation |
| BR-16 | Should `Estimated_Monthly_Sales_INR` and `Typical_Order_Value_INR` be treated as estimates? | README says fictional/illustrative; no actual sales feed | Store as synthetic estimates, never actual performance | Analytics and recommendations |
| BR-17 | Which languages need voice support first? | 10 labels; decision prioritizes en-IN and hi-IN | Preserve all labels; voice support later | Voice rollout |
| BR-18 | Is `MOQ_Units` required at order time? | All values are 1, so no current effect | Store raw; enforce only if future values exceed 1 | Order validation |

---

## 7. Phase 3 implementation breakdown

Phase 3 should begin with data foundation, not CRM/campaign/call features.

| Milestone | Deliverable | Depends on |
|---|---|---|
| 3.0 | Data dictionary, mapping freeze and discrepancy update for the actual workbook | Workbook version confirmation, business clarifications |
| 3.1 | Migration and models for import provenance, distributors, retailers, contacts, products, packs | Approved domain model |
| 3.2 | Read-only workbook validator/profiler CLI with structural, type and required-field checks | Approved mapping and validation rules |
| 3.3 | Raw staging, batch/file hash, row hashes, issues and data-quality report | 3.1 and 3.2 |
| 3.4 | Normalized upsert for distributors, retailers, contacts, products and packs | 3.3 plus BR-01/03/05/06 |
| 3.5 | Normalized upsert for purchase history, inventory snapshots, preferences, DNC and scenarios | 3.4 plus BR-08/09/10/13/15 |
| 3.6 | Reconciliation, rollback, repeated-import and tenant-isolation tests | 3.3-3.5 |
| 3.7 | Read-only import-history/reporting surface if required | 3.3 and 3.6 |
| 3.8 | Documentation update and Phase 3 acceptance review | All above |
| 3.9 | Stop; no Phase 4 CRM/campaign/call work | Explicit approval |

### Work classification

**Can be designed now**

- Final domain model and table constraints.
- Sheet-to-table mapping.
- Validation rules and issue codes.
- Import transaction and idempotency design.
- Test matrix.
- Data dictionary and discrepancy policy.

**Can be implemented without the workbook**

- Import provenance and core model migration.
- Workbook validator skeleton and structural tests.
- Raw staging and batch idempotency.
- Import report formatting.
- Fixture-based tests that do not replace the real dataset.

**Requires the actual workbook**

- Full ingestion run.
- Actual count reconciliation.
- Real relationship/data-quality acceptance.
- Final discrepancy report against the workbook README.

The workbook is now available locally, so this dependency can be met once the version is confirmed.

**Requires business clarification**

- Distributor master data and assignment authority.
- Contact and dialing source.
- Pack/unit conversion and Saffola 5-litre semantics.
- GST and price scope.
- Inventory freshness and stock-status policy.
- DNC authority and effective dating.
- Shelf-stock capture rules.
- Purchase-history interpretation.
- Workbook README count reconciliation.

**Requires external integrations or credentials**

- None for Phase 3.
- Telephony, voice, LLM and OMS remain unselected and disabled.
- No real calls, recordings or external provider calls are authorized.

---

## 8. Testing strategy

No test should modify the source workbook. Structural fixtures may be used for invalid-workbook tests; they are not replacements for the real dataset.

| Test case | Expected result |
|---|---|
| Valid workbook ingestion | Six business sheets import; counts reconcile to 100/20/1,000/200/100/19 |
| Invalid workbook structure | Missing sheet, wrong header, extra data sheet or invalid package fails with a structural issue report |
| Missing mandatory fields | Row rejected; batch fails; issue records sheet, row, field and reason |
| Duplicate records | Duplicate business key or full-row duplicate is reported; no silent dedupe |
| Invalid relationships | Orphan retailer/SKU/distributor/preference rows reject the batch |
| Partial import failure | Normalized writes roll back; raw staging remains; batch status failed |
| Repeated identical import | No duplicate rows; existing completed batch returned or no-op |
| Changed row under same key | Upsert updates the normalized row and records the new row hash |
| Tenant isolation | Import batch and normalized rows are visible only in the owning organisation |
| Data reconciliation | Per-sheet source/accepted/rejected/inserted/updated/unchanged counts match the source |
| DNC import | Three `Yes` rows create active retailer-level suppression entries |
| Inventory import | 200 snapshot lines, 10 distributors x 20 SKUs; zero stock only Out of stock |
| Purchase history import | 1,000 rows; 10 per retailer; days-since-last matches 2026-11-20 |
| Pack/unit validation | Ambiguous or unsupported units produce warnings/errors; no conversion is invented |
| Call-scenario import | 19 scenarios stored; CS08/CS18 warnings recorded |
| Workbook README mismatch | 100 vs 200 inventory rows and 20 vs 19 scenarios reported, not applied silently |
| Reconciliation report | Machine-readable and human-readable report generated under `data/reports/` |
| No-call safety | Ingestion never emits a phone number, places a call or contacts a provider |

The reported Phase 2 test suite already covers authentication, RBAC, tenant isolation, audit, idempotency and outbox. Phase 3 tests should add dataset-specific integration tests without altering Phase 2 tests.

---

## 9. Risks and dependencies

| Risk | Severity | Mitigation |
|---|---|---|
| No dialable phone numbers in the workbook | High | Store synthetic contact IDs only; no live calls; obtain an approved contact source later |
| No distributor master | High | Approve code-only distributor records or supply master data before order handoff |
| Pack/unit ambiguity | High | Freeze unit semantics before order ingestion; never infer conversions |
| Stale inventory snapshot | High | Treat as 2026-11-20 snapshot; define freshness and revalidation policy |
| Missing GST rule | High | Keep tax unresolved; do not calculate or display tax as final |
| Workbook README count mismatch | Medium | Reconcile against actual rows; update README/docs with approval |
| DNC authority/effective date missing | High | Import retailer-level flag with provenance; require real DNC policy before campaigns |
| No shelf-stock source | Medium | Create call-time observation model; do not use purchase history as shelf stock |
| Docs say workbook missing | Medium | Update source profile, discrepancy log and decision log at Phase 3 start |
| Documentation encoding corruption | Low | Repair affected docs without changing data |
| Workbook ignored by Git | Medium | Keep ignored; define secure artifact delivery for CI/other environments |
| No source version field | Medium | Use file checksum and approved mapping version |
| Call scenario text truncation | Low | Record warnings; confirm intended text before evaluation |
| Future data volume/format change | Medium | Version the mapping and validate schema drift |
| Live provider scope pressure | High | Keep telephony/voice/LLM/OMS disabled; no real calls |
| Outbox worker not wired | Medium | Track as Phase 3/4 integration work; do not claim external event delivery |

### Dependencies

- Business owner confirmation of workbook version and authority.
- Distributor master or approval of code-only distributor records.
- Contact/dialing source and explicit no-call policy.
- Unit and pack conversion rules.
- GST/price scope.
- Inventory freshness and stock-status policy.
- DNC authority and effective dates.
- Shelf-stock capture rules.
- Approved data dictionary and mapping.
- Secure workbook delivery for CI/other environments.
- Explicit Phase 3 implementation approval.

No external telephony, voice, LLM or OMS credentials are needed for Phase 3.

---

## 10. Explicit entry criteria for Phase 3

| ID | Criterion | Status |
|---|---|---|
| E1 | Phase 2 accepted from reported results and read-only verification | Satisfied for acceptance |
| E2 | Workbook exists at `data/raw/Marico_Synthetic_Data.xlsx` | Satisfied |
| E3 | Workbook checksum and size recorded | Satisfied (`AE0C07...`, 83,316 bytes) |
| E4 | Workbook owner confirms the intended version and immutable source | Pending |
| E5 | Data dictionary and sheet/column mapping approved | Pending |
| E6 | Distributor master/assignment authority clarified | Pending |
| E7 | Pack/unit and Saffola 5-litre semantics clarified | Pending |
| E8 | GST and price scope clarified | Pending |
| E9 | Inventory freshness and stock-status policy clarified | Pending |
| E10 | DNC authority/effective date clarified | Pending |
| E11 | Shelf-stock capture and contact/dialing policy clarified | Pending |
| E12 | Workbook README count discrepancies resolved | Pending |
| E13 | Two-phase ingestion, provenance and idempotency design approved | Pending |
| E14 | Synthetic-data, no-call and tenant-isolation rules confirmed | Satisfied by existing policy; must be preserved |
| E15 | Explicit authorization to implement Phase 3 | Pending |

Phase 3 may proceed with **design and documentation** once E4-E13 are addressed. Phase 3 **implementation** should not start until E15 is granted.

---

## Appendix A: Read-only commands executed

```text
backend\.venv\Scripts\python.exe -m ruff check app tests scripts alembic
backend\.venv\Scripts\python.exe -m ruff format --check app tests scripts alembic
backend\.venv\Scripts\python.exe -m mypy app
backend\.venv\Scripts\python.exe -m pytest --collect-only -q
backend\.venv\Scripts\alembic.exe history
backend\.venv\Scripts\alembic.exe check
docker compose ps
docker compose config --quiet
```

No mutating integration tests, migrations, schema changes, dependency installations, Docker changes or source-data changes were performed.

## Appendix B: Changes made

Only this report was created:

```text
docs/reports/phase-3-readiness.md
```

No application code, database schema, migration, package, Docker, `.gitignore` or source-workbook changes were made. No real calls or external provider calls were initiated.

## Appendix C: Verdict

**Phase 2:** Verified for acceptance based on reported results plus read-only code, schema, migration and service checks. The implementation matches the documented Phase 2 scope. Tracked gaps are documented and non-contradictory.

**Dataset:** Present, structurally clean, and reconciled to the expected business counts. The workbook README has stale counts, and the dataset lacks distributor master data, phone numbers, pack conversions, GST, shelf stock and freshness policy.

**Phase 3:** Conditionally ready for design. Not ready for unconstrained implementation until the business clarifications and entry criteria above are resolved. No Phase 3 code was written.
