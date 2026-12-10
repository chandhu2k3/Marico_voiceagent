# Phase 3 Import Design

- **Status:** Design only
- **Date:** 2026-12-09
- **Implementation note:** The prototype stages raw rows and imports normalized data, but when distributor names are missing it creates code-only distributors with `name_status='pending_authoritative_source'` instead of blocking the whole batch. This keeps the synthetic dataset usable while never inventing a name. `import_sheet_runs`/`import_issues` were folded into the batch JSON report. See `docs/reports/phase-3-implementation.md` §4.
- **Related:** `docs/architecture/phase-3-domain-model.md`, `docs/architecture/phase-3-erd.md`, `docs/architecture/phase-3-open-decisions.md`
- **Source workbook:** `data/raw/Marico_Synthetic_Data.xlsx` (read-only, SHA-256 `AE0C07A92988E2AE51C3E1792F7B5ED82DC6B5B965EC9FF8FAB3A63274E167B7`)

This document defines the ingestion lifecycle for the Phase 3 data foundation. It is design only; no import code, migration or schema is created here.

---

## 1. Import goals and invariants

Goals:

- Preserve the workbook as immutable source evidence.
- Validate structure, types, required fields, duplicates and relationships.
- Stage raw rows before normalizing.
- Make imports idempotent by file checksum and import version.
- Produce a complete data-quality and reconciliation report.
- Never partially commit normalized business data.
- Never accept organization identity from workbook content.
- Never invent distributor names, phone numbers, pack conversions, tax rates or shelf stock.
- Keep DNC removal and reactivation under an authorized, audited process.
- Keep historical inventory as snapshots, never live availability.

Invariants:

1. `organization_id` comes from the authenticated importer or import batch owner.
2. The workbook is read-only; no source cell is changed.
3. Raw rows remain even when normalization fails.
4. A mandatory validation error blocks normalized writes.
5. A missing actual distributor name blocks distribution-dependent normalization.
6. DNC `Yes` may create a suppression; `No` never auto-removes an active suppression.
7. Re-import never hard-deletes records absent from the newer workbook.
8. No telephony, voice, LLM or OMS call is made during import.

---

## 2. Import batch state machine

```text
received
  -> staging
  -> validating
  -> blocked              (missing distributor names, unresolved mandatory input)
  -> normalizing
  -> completed            (with reconciliation report)
  -> failed               (mandatory validation or normalization failure)
```

Rules:

- `received` is created with organization, actor, file checksum and import version.
- `staging` writes raw rows and sheet runs in one transaction.
- `validating` performs structural, type, required-field, duplicate and relationship checks.
- `blocked` retains raw rows and issues; no normalized writes.
- `normalizing` writes normalized data in one transaction.
- `completed` means normalized transaction committed and reconciliation report written.
- `failed` means the normalized transaction was rolled back; raw rows and issues remain.
- `completed` and `failed` are terminal for that import version.
- `force_reimport` creates a new import version; it does not mutate the previous batch.

---

## 3. File validation

Before reading rows:

- File exists at the canonical path or an approved upload location.
- File is a valid `.xlsx` package.
- File size is recorded.
- SHA-256 is computed and stored.
- ZIP package is checked for macros, external links, pivot caches and query tables.
- Workbook has the expected sheet count and sheet names.
- The `README` sheet is recognized as non-data documentation.
- Unexpected data sheets fail validation.
- Missing required sheets fail validation.
- Hidden rows, hidden columns and formulas are reported. A formula in a data cell is an error unless a future mapping version explicitly supports it.
- Merged ranges outside the README title are reported.

The workbook README is not a control source. Its stale counts must not override actual row counts. The import report records the mismatch but imports the actual rows.

---

## 4. Sheet mapping

Expected data sheets:

| Sheet | Required | Destination |
|---|---|---|
| `Retailer_Master` | Yes | `distributors`, `retailers`, `retailer_contacts`, `retailer_distributor_assignments` |
| `Product_Master` | Yes | `brands`, `products`, `product_packs` |
| `Purchase_History` | Yes | `purchase_history` |
| `Distributor_Inventory` | Yes | `inventory_snapshots`, `distributor_inventory` |
| `Retailer_Preferences` | Yes | `retailer_preferences`, `suppression_entries` |
| `Call_Scenarios` | Yes | `call_scenarios` |
| `README` | Recognized | Import report only; no business rows |

Header handling:

- Match columns by exact header name.
- Missing headers are errors.
- Extra headers in a data sheet are errors unless an approved mapping version declares them as ignored warnings.
- Record a header hash per sheet.
- Record column order for diagnostics; do not depend on fixed positions except to identify the README title/notes.
- Reject duplicate header names.

Expected row counts are reconciliation targets:

- `Retailer_Master`: 100
- `Product_Master`: 20
- `Purchase_History`: 1,000
- `Distributor_Inventory`: 200
- `Retailer_Preferences`: 100
- `Call_Scenarios`: 19

---

## 5. Raw staging

Raw staging happens before any normalized domain write.

For each data row, store in `import_rows`:

- `import_batch_id`
- `sheet_name`
- `row_number`
- canonical `row_hash`
- complete `raw_payload` containing header-to-value mapping
- `record_status`
- `issue_count`

The raw payload preserves:

- original strings
- numeric values as source strings or typed values
- empty cells
- source row number
- header names

Row hash canonicalization:

- Stable JSON with sorted header keys.
- No locale-dependent formatting.
- No whitespace normalization that changes source meaning.
- A row hash change means source content changed for that sheet/row.

Raw staging is committed separately from normalization so that a failed import can still be diagnosed.

---

## 6. Validation stages

### 6.1 Structure validation

- Expected sheets and data row ranges.
- Required headers.
- No unexpected data sheets.
- No duplicate headers.
- No blank data rows inside the used range.
- No formulas in data cells.
- No unexpected merged ranges.
- No hidden data rows/columns.

### 6.2 Type validation

- IDs and codes are text.
- ISO date fields use `YYYY-MM-DD`; invalid dates fail.
- Numeric fields parse with `Decimal`; integer-required fields reject decimals.
- Yes/No fields map to boolean; other values fail or warn according to mapping.
- Time-window labels are validated as `HH:MM-HH:MM`; invalid values fail.
- No implicit Excel serial-date conversion.

### 6.3 Required-field validation

Mandatory field groups:

- Retailer: `Retailer_ID`, `Retailer_Name`, `City`, `State`, `Preferred_Language`, `Distributor_ID`, `Synthetic_Contact_ID`.
- Product: `SKU_ID`, `Brand`, `Product_Name`, `Pack_Size`, `Selling_Unit`, `MRP_INR`, `Distributor_Billing_Price_INR`, `MOQ_Units`.
- Purchase: `Transaction_ID`, `Retailer_ID`, `SKU_ID`, `Order_Date`, quantity fields, `Days_Since_Last_Order`.
- Inventory: `Distributor_ID`, `SKU_ID`, `Available_Stock_Units`, `Stock_Status`, `Last_Updated`.
- Preferences: `Retailer_ID`, `Preferred_Calling_Window`, `Preferred_Language`, `Preferred_Brands`, `Purchase_Frequency_Days`, `Typical_Order_Value_INR`, `Do_Not_Call_Flag`.
- Scenarios: all five columns.

A missing mandatory value is an error. An optional or ambiguous value may be a warning only if the mapping explicitly treats it as optional.

### 6.4 Duplicate detection

- Full-row duplicate detection per sheet.
- Business-key duplicate detection:
  - `Retailer_ID`
  - `SKU_ID`
  - `Transaction_ID`
  - `(Distributor_ID, SKU_ID)` in inventory
  - `Retailer_ID` in preferences
  - `Scenario_ID`
- No silent deduplication. A duplicate key is an error. A duplicate full row without a duplicate key is a warning or error per mapping version.

### 6.5 Relationship validation

- `Retailer_Preferences.Retailer_ID -> Retailer_Master`
- `Purchase_History.Retailer_ID -> Retailer_Master`
- `Purchase_History.SKU_ID -> Product_Master`
- `Distributor_Inventory.SKU_ID -> Product_Master`
- `Retailer_Master.Distributor_ID -> Distributor inventory/registry`
- `Distributor_Inventory.Distributor_ID -> Distributor inventory/registry`
- `Retailer_Master.Synthetic_Contact_ID` unique.
- `Retailer_Preferences.Preferred_Language` must match the retailer language or produce a warning/error per approved rule.
- `Purchase_History.Days_Since_Last_Order` must match `snapshot_reference_date - Order_Date` when both are available.

### 6.6 Semantic validation

- Pack size label is non-empty and parseable or explicitly marked unresolved.
- `Selling_Unit` is preserved; no conversion is inferred.
- 5-litre pack is quantity 1; no expansion to 1-litre units.
- `Stock_Status` is one of the approved values.
- DNC values are Yes/No.
- Calling windows have valid start/end times.
- Prices are non-negative.
- Quantities are non-negative.
- Product billing price is stored as supplied; no discount percentage is inferred from MRP.
- `MRP_INR` is reference only.

---

## 7. Normalization order and dependencies

The normalized transaction must follow dependency order:

```text
1. distributors
2. brands
3. products
4. product_packs
5. retailers
6. retailer_contacts
7. retailer_distributor_assignments
8. purchase_history
9. inventory_snapshots
10. distributor_inventory
11. retailer_preferences
12. suppression_entries
13. call_scenarios
```

Rules:

- Distributor normalization requires actual names. If names are missing, the batch is `blocked` and no normalized writes occur.
- Retailer normalization does not accept a distributor ID from the workbook as a trusted value until the distributor code validates against the organization-scoped distributor registry.
- Missing or invalid retailer-distributor mapping can be a warning or a blocking error per the approved business rule. A retailer with no current assignment may be stored, but it is not eligible for order/campaign workflows until assigned.
- Product and pack normalization must preserve source labels and not infer conversions.
- Inventory normalization creates a new snapshot for the batch. It never updates an older snapshot.
- Preferences normalization updates the current retailer preference row. Raw history remains in import rows and audit events.
- DNC normalization creates active suppression entries for `Yes` and never automatically removes/reactivates an existing suppression.
- Scenario normalization is independent but still part of the atomic normalized batch.

---

## 8. Distributor name gate

The workbook contains distributor codes but no distributor master and no actual business names. The domain model requires `distributors.name NOT NULL`.

Therefore:

- The importer may stage and validate all rows without creating normalized distributor rows.
- If actual names are unavailable from an approved source, the import batch becomes `blocked` with `blocked_reason = 'missing_distributor_names'`.
- No normalized distributor, retailer, assignment or inventory rows are written in blocked state.
- Raw rows and validation issues remain for diagnosis.
- Once an approved distributor registry is available, the import can be retried as a new version.
- The importer must never derive a distributor name from a code such as `D001`.

This is a deliberate data-quality gate, not a placeholder name.

---

## 9. DNC import rules

`Retailer_Preferences.Do_Not_Call_Flag` is imported as a raw preference and used to derive operational suppression.

Rules:

1. `Yes`:
   - If no active retailer suppression exists for that retailer/reason, create one with `reason='dnc_retailer'`, `source='workbook_phase3'`, `is_active=true`.
   - If an active suppression already exists, do nothing; record an informational issue if desired.
2. `No`:
   - Do not create a suppression.
   - If an active suppression exists from a previous import, do **not** automatically remove it. Record `DNC_REMOVAL_REQUIRES_REVIEW` and leave it active.
   - If a prior suppression was already removed through the authorized process, do **not** reactivate it. Record `DNC_REACTIVATION_BLOCKED` for review.
3. Re-import:
   - Removed suppression remains removed; import does not override removal.
   - Active suppression remains active; import does not duplicate it.
4. Import never bypasses the authorized removal workflow.
5. Phone-level suppression is not populated because the workbook has no phone numbers.

---

## 10. Inventory import rules

- One `inventory_snapshots` row is created per completed import batch.
- Snapshot date comes from `Distributor_Inventory.Last_Updated` (`2026-11-20`).
- `observed_at` is the time the import is processed.
- `source_kind='workbook_test'` and `data_classification='synthetic_test'`.
- Create 200 `distributor_inventory` lines: 10 distributors x 20 packs.
- `available_packs` is the source `Available_Stock_Units`.
- `stock_status` is preserved as reported (`available`, `low_stock`, `out_of_stock`).
- Do not treat the snapshot as live stock.
- Do not derive a production freshness policy from the 19-day-old date.
- Re-import creates a new snapshot version; old snapshots remain immutable.
- No reservations or soft holds are created in Phase 3.

---

## 11. Purchase history import rules

- One row per transaction; `transaction_code` unique per organization.
- Quantity fields are counts of sellable packs.
- `snapshot_reference_date` is `2026-11-20`.
- Validate `reported_days_since_last_order` against `order_date` and `snapshot_reference_date`.
- Purchase history is context, never shelf stock and never live availability.
- Do not derive current retailer stock from purchase quantities.
- Re-import upserts by transaction code; absent transactions remain and are reported for stewardship.

---

## 12. Preferences import rules

- One current preference row per retailer.
- Store raw `Preferred_Brands`, `Cross_Sell_Opportunity`, `Preferred_Calling_Window` and `Do_Not_Call_Flag`.
- Parse calling window start/end only when the format is valid; otherwise leave parsed values null and record a warning.
- `Preferred_Language` is validated against the retailer master language.
- DNC flag creates suppression under the DNC rules above.
- Updates to preferences do not bypass suppression.

---

## 13. Scenario import rules

- One row per scenario; `scenario_code` unique per organization.
- Store setup, expected behavior and pass criteria as text.
- Preserve truncated-looking text and record a warning where the source ends with a semicolon or is suspiciously incomplete.
- Scenarios are evaluation fixtures; they do not drive runtime product/price/inventory decisions.
- Re-import upserts by scenario code.

---

## 14. Transaction boundaries

### Phase A - Raw staging transaction

- Create `import_batches` row.
- Create `import_sheet_runs` rows.
- Insert all `import_rows` with raw payloads and row hashes.
- Insert structural issues that can be determined without normalization.
- Commit.
- Batch status: `staged`/`validating`.

### Phase B - Validation transaction

- Validate rows, duplicates, types and relationships against staged data.
- Write `import_issues`.
- Update sheet run counts.
- If mandatory errors or missing distributor names are found:
  - Set batch status `failed` or `blocked`.
  - Commit validation evidence.
  - Do not open a normalized domain transaction.
- If validation passes, proceed.

### Phase C - Normalized domain transaction

- Normalize in dependency order in one transaction.
- Upsert by external business codes.
- Create inventory snapshot and lines.
- Create suppression entries under DNC rules.
- Record audit events for import completion/failure and suppression creation.
- Emit `data.import.completed` outbox event if configured.
- Write final counts/reconciliation report.
- Commit.

If Phase C fails:

- Roll back the entire normalized transaction.
- Set batch status `failed`.
- Keep raw rows and issues.
- Do not leave partial normalized business data.

---

## 15. Idempotency and re-import

### Idempotency key

- Primary: `(organization_id, file_sha256, import_version)`.
- Default import version is 1.
- Uploading the same file with the same version returns the existing batch and does not re-run normalization.
- `force_reimport` creates the next import version and sets `supersedes_import_batch_id` to the previous version.
- If an API surface uses `Idempotency-Key`, it wraps the same behavior; the file hash remains the durable identity.

### Re-import behavior

- Same checksum and same version: no-op, return existing batch.
- New checksum: new import version.
- Same checksum with forced re-run: new import version.
- Upsert master data by external code.
- Upsert purchase history by transaction code.
- Create a new inventory snapshot for each successful import version.
- Update current preferences by retailer.
- Preserve suppression removal decisions and never reactivate automatically.
- Rows present in an older version but absent in the new version are **not deleted**. They are listed as stale/absent in the reconciliation report for explicit stewardship.
- Deactivation or removal of missing records requires a separate authorized action with audit.

### Row level

- `row_hash` detects changed source content.
- A changed row updates the corresponding normalized record or creates a new version where history requires it.
- No silent deduplication.

---

## 16. Partial failures and rejected records

A rejected row is never silently discarded.

Mandatory error examples:

- Missing key.
- Duplicate key.
- Invalid type or date.
- Missing required field.
- Unresolved foreign key.
- Invalid stock status.
- Missing distributor name.
- Ambiguous unit that cannot be preserved safely.

Warning examples:

- Workbook README count mismatch.
- Call-scenario text that looks truncated.
- Preference language mismatch where the canonical retailer language is clear.
- Low-stock threshold observation.
- Unusual optional text.

Policy:

- Any mandatory error fails the batch and rolls back normalized writes.
- Warnings do not block completion; they appear in the report.
- Raw rows and issues remain for diagnosis.
- A failed batch can be retried after correction as a new import version.

---

## 17. Issue codes

| Code | Severity | Meaning |
|---|---|---|
| `FILE_INVALID` | error | Not a valid `.xlsx` package |
| `FILE_MACRO_PRESENT` | error | Macro/external content detected |
| `SHEET_MISSING` | error | Required sheet absent |
| `SHEET_UNEXPECTED` | error | Unexpected data sheet |
| `HEADER_MISSING` | error | Required header absent |
| `HEADER_EXTRA` | error | Unexpected header |
| `HEADER_DUPLICATE` | error | Duplicate header name |
| `ROW_EMPTY` | error | Blank data row inside range |
| `FIELD_REQUIRED` | error | Mandatory field missing |
| `TYPE_INVALID` | error | Value cannot be parsed as required type |
| `DATE_INVALID` | error | Invalid ISO date |
| `NUMBER_INVALID` | error | Invalid numeric value |
| `DUPLICATE_KEY` | error | Business key repeated |
| `DUPLICATE_ROW` | warning/error | Entire row repeated per mapping policy |
| `ORPHAN_RETAILER` | error | Retailer reference not found |
| `ORPHAN_SKU` | error | SKU reference not found |
| `ORPHAN_DISTRIBUTOR` | error | Distributor reference not found |
| `DISTRIBUTOR_NAME_MISSING` | error/blocking | Actual distributor name unavailable |
| `MAPPING_MISSING` | warning | Retailer has no current distributor assignment |
| `PACK_UNIT_UNRESOLVED` | warning | Pack label parses ambiguously; raw label retained |
| `STOCK_STATUS_INVALID` | error | Unknown stock status |
| `PRICE_INVALID` | error | Negative or invalid price |
| `QUANTITY_INVALID` | error | Negative or non-integer pack count |
| `DNC_REMOVAL_REQUIRES_REVIEW` | warning | Source now says No while active suppression remains |
| `DNC_REACTIVATION_BLOCKED` | warning | Source says Yes while suppression was previously removed |
| `PREFERENCE_LANGUAGE_MISMATCH` | warning/error | Preference language differs from retailer master |
| `README_COUNT_MISMATCH` | warning | Workbook README counts differ from actual rows |
| `SCENARIO_TEXT_TRUNCATED` | warning | Scenario text appears incomplete |
| `STALE_RECORD` | warning | Previously imported code absent from newer import |
| `IMPORT_ORGANIZATION_MISMATCH` | error | Tenant context mismatch |

---

## 18. Data-quality and reconciliation report

The import report must include:

- File name, checksum, size, version.
- Organization ID and actor.
- Sheet list and header hashes.
- Expected vs actual row counts.
- Per-sheet accepted, rejected, inserted, updated, unchanged and warning counts.
- Null counts per column.
- Duplicate counts by row and business key.
- Orphan counts by relationship.
- Type/date/numeric error counts.
- DNC counts and suppression actions (created, left active, removal review, reactivation blocked).
- Inventory snapshot date, source kind, line counts and status distribution.
- Purchase-history date range and days-since-last validation.
- Product/pack counts and any unresolved pack labels.
- Scenario counts and warnings.
- Workbook README discrepancies.
- Stale/absent records from prior imports.
- Final batch status.

Store the report in `import_batches.report` and write a human-readable copy to `data/reports/`.

---

## 19. Permissions and security

Proposed permissions:

- `data.import` - start an import.
- `data.import.read` - read import batches, rows and reports.
- `data.import.force` - force a new import version.
- `suppression.remove` - authorized DNC removal.

Initial Phase 3 assignment: Admin only unless a later operations role is approved.

Security rules:

- Organization ID comes from the authenticated importer.
- Workbook rows cannot supply or override organization ID.
- Raw payloads and reports must not contain secrets.
- Logs must not include full contact data.
- The workbook remains under `data/raw` and gitignored.
- No telephony, voice, LLM or OMS provider is invoked.
- Import does not create phone numbers or call permissions.

---

## 20. Acceptance tests for implementation

Design-level test cases:

1. Valid workbook: all six business sheets import; counts reconcile 100/20/1,000/200/100/19.
2. Missing sheet: batch fails with structural issues.
3. Wrong header: batch fails; no normalized writes.
4. Missing mandatory field: row rejected; batch fails; raw rows remain.
5. Duplicate key: batch fails; no silent dedupe.
6. Orphan retailer/SKU/distributor: batch fails.
7. Missing distributor names: batch blocked; no normalized distribution/inventory data.
8. Partial failure: normalized transaction rolls back; raw staging remains.
9. Repeated identical file: no-op; no duplicate rows.
10. Forced re-import: new version; upserts; inventory new snapshot.
11. Stale records: absent codes reported, not deleted.
12. Tenant isolation: batch and normalized rows are visible only in the owning organization.
13. DNC Yes: suppression created.
14. DNC No with active suppression: remains active with review issue.
15. DNC previously removed: not reactivated.
16. Inventory: 200 lines; snapshot is `workbook_test`; not live.
17. Purchase: 1,000 rows; 10 per retailer; days-since-last matches 2026-11-20.
18. Preferences: 100 rows; language mismatch detection.
19. Scenarios: 19 rows; warning for suspected truncation.
20. Reconciliation report: exact counts and discrepancies.
21. Workbook README mismatch: 100 vs 200 and 20 vs 19 reported.
22. No-call safety: import performs no provider call and creates no phone number.

---

## 21. Open decisions

The import design depends on open business decisions:

- Actual distributor names and registry source.
- Contact/dialing source and policy.
- Price scope and effective dating.
- GST strategy and price tax basis.
- Inventory freshness/live source.
- DNC effective dates, removal authority and phone-level policy.
- Shelf-stock capture.
- Workbook README count authority.
- Missing-row stewardship and deactivation policy.
- Language code mapping.
- Scenario text authority.

See `docs/architecture/phase-3-open-decisions.md`.

---

## 22. Explicit non-goals

- No workbook modification.
- No replacement dataset generation.
- No production live inventory integration.
- No telephony or calls.
- No LLM-driven ingestion decisions.
- No automatic DNC removal.
- No order creation.
- No tax calculation implementation.
- No Phase 4+ feature implementation.
