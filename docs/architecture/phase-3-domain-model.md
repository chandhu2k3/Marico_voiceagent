# Phase 3 Domain Model and Database Design

- **Status:** Design only. No implementation authorized.
- **Date:** 2026-12-09
- **Implementation note (2026-12-09):** The prototype has since implemented this design with recorded deviations: `distributors.name` is nullable with `name_status='pending_authoritative_source'`; `retailer_distributor_assignments` is represented by a direct `retailers.distributor_id` for the single workbook mapping; import issues live in the batch JSON report rather than a separate table; orders/call sessions were implemented early. See `docs/reports/phase-3-implementation.md` §4.
- **Scope:** Data foundation for the Marico Sales Operations platform
- **Related documents:** `docs/reports/phase-3-readiness.md`, `docs/architecture/phase-3-erd.md`, `docs/architecture/phase-3-import-design.md`, `docs/architecture/phase-3-open-decisions.md`
- **Workbook inspected read-only:** `data/raw/Marico_Synthetic_Data.xlsx` (SHA-256 `AE0C07A92988E2AE51C3E1792F7B5ED82DC6B5B965EC9FF8FAB3A63274E167B7`)

---

## 1. Scope and non-goals

This document defines the Phase 3 domain model and database design for:

- Import provenance and idempotency.
- Distributors and distributor-retailer assignment.
- Retailers, contacts and preferences.
- Brand/product identity and sellable pack/SKU variants.
- Purchase-history context.
- Inventory snapshots and distributor inventory lines.
- DNC/suppression.
- Call scenarios used for later evaluation.

It does not implement:

- CRM APIs or UI.
- Campaigns, calling, voice, LLM orchestration or OMS.
- Orders, confirmations, reservations or order-time pricing.
- Tax calculation implementation.
- Shelf-stock capture during calls.
- Real telephony or provider integration.

This is a modular-monolith design. Modules own their tables and services; there are no new microservices.

---

## 2. Confirmed business rules used in this design

These are treated as requirements:

1. **Distributors:** store the distributor code and actual business name. Do not invent names. Uniqueness is organization-scoped.
2. **Products and packs:** product identity is separate from a sellable SKU/pack variant. Quantity means the number of sellable packs.
3. **5-litre packs:** one 5-litre pack has quantity 1, not five 1-litre packs. No implicit pack conversion is allowed.
4. **GST:** define a dedicated tax-calculation service boundary with configurable strategies. Do not invent rates or assume listed prices include GST.
5. **Inventory:** workbook inventory is historical development/test data. Store dated snapshots. Never treat historical stock as live availability. Design for a future refreshed source.
6. **DNC:** suppress DNC-marked retailers by default. Removal requires an authorized, audited process. Campaign execution must not bypass suppression.
7. **Multi-tenancy:** every business record is organization-scoped. Organization context comes from authentication, never from imported workbook rows.

---

## 3. Bounded domain modules

| Module | Owns | Responsibility |
|---|---|---|
| `identity` | users, roles, permissions, refresh tokens | Existing Phase 2 authentication and RBAC |
| `platform` | idempotency, outbox | Existing Phase 2 platform primitives |
| `audit` | audit events | Existing Phase 2 audit recording |
| `ingestion` | import batches, sheet runs, raw rows, issues | Workbook validation, staging, normalization orchestration and provenance |
| `distribution` | distributors, retailer-distributor assignments | Distributor registry and assignment lifecycle |
| `catalog` | brands, products, product packs | Product master and sellable SKU/pack variants |
| `retailers` | retailers, contacts, preferences | Retailer master, synthetic contacts and retailer preferences |
| `inventory` | inventory snapshots, distributor inventory lines | Dated inventory facts and future source adapters |
| `suppression` | suppression entries | DNC/opt-out enforcement and audited removal |
| `scenarios` | call scenarios | Evaluation fixtures for later AI evaluation |
| `billing` | tax-calculation boundary | Tax strategy interface; no tax rates or tax tables in Phase 3 |
| Deferred: `orders` | orders, revisions, confirmations | Phase 7 |
| Deferred: `campaigns` | campaigns, audiences, approvals | Phase 5 |
| Deferred: `calls` | call attempts, events, queues | Phase 6/8 |
| Deferred: `ai_eval` | sessions, turns, tool calls, evaluations | Phase 6/8 |
| Deferred: `oms` | simulated/production OMS boundary | Phase 7 |

### Module dependency direction

```text
ingestion -> distribution, catalog, retailers, inventory, suppression, scenarios
retailers -> distribution
inventory -> distribution, catalog
suppression -> retailers
scenarios -> catalog, retailers (read-only references where needed)
billing -> catalog/orders (Phase 7); no Phase 3 persistence
orders (future) -> catalog, distribution, retailers, inventory, suppression, billing
campaigns (future) -> retailers, suppression, catalog
calls (future) -> campaigns, retailers, suppression, billing via order workflow
```

No module reads another module's tables directly for writes. Normalization uses module service interfaces. This preserves business invariants if the ingestion process changes later.

---

## 4. Phase 2 conventions reused

Phase 3 reuses:

- PostgreSQL 16.
- UUID primary keys generated in the application (`uuid4`, as in Phase 2 mixins).
- `timestamp with time zone` for timestamps.
- `organization_id` on tenant-owned tables.
- SQLAlchemy 2.x async and Alembic naming conventions.
- Pydantic validation for request/row boundaries.
- Append-only audit events for critical actions.
- Outbox for side effects that must not be lost.
- Soft deletion/status flags for mutable master data rather than hard deletes.

Deliberate Phase 3 extensions:

- New business-history tables use `ON DELETE RESTRICT` for organization and parent references, rather than cascading deletes. History must not disappear because a master row is archived.
- Composite tenant foreign keys are recommended for new Phase 3 business tables: parent tables expose `UNIQUE (organization_id, id)`, and child tables reference `(organization_id, parent_id)`. This prevents cross-tenant links at the database level.
- Immutable history tables are append-only by policy: `import_rows`, `import_issues`, `purchase_history`, `inventory_snapshots`, `distributor_inventory` and audit events.

---

## 5. Standard columns

Unless stated otherwise, each organization-owned table has:

| Column | Type | Notes |
|---|---|---|
| `id` | `uuid` | Primary key, application-generated UUID |
| `organization_id` | `uuid` | NOT NULL, FK `organizations.id`, indexed |
| `created_at` | `timestamptz` | NOT NULL, default `now()` |
| `updated_at` | `timestamptz` | NOT NULL, default `now()`, mutable tables only |
| `source_import_batch_id` | `uuid` | Nullable FK `import_batches.id` for normalized imported rows |
| `source_sheet` | `text` | Nullable source sheet name |
| `source_row_number` | `integer` | Nullable source row number |
| `source_row_hash` | `char(64)` | Nullable SHA-256 of the normalized source row |

For hand-entered or future API-created records, provenance columns may be null and `source_*` fields are not used as authorization evidence.

`organization_id` is always derived from the authenticated import actor or application principal. It is never accepted from workbook content.

---

## 6. Entity definitions

### 6.1 Ingestion module

#### `import_batches`

One workbook import attempt.

| Column | Type | Constraints / notes |
|---|---|---|
| `source_file_name` | `text` | NOT NULL |
| `source_relative_path` | `text` | NOT NULL; path relative to the repository data root |
| `file_sha256` | `char(64)` | NOT NULL |
| `file_size_bytes` | `bigint` | NOT NULL, CHECK >= 0 |
| `import_version` | `integer` | NOT NULL, default 1, CHECK >= 1 |
| `source_kind` | `text` | NOT NULL, CHECK in (`workbook_upload`, `api_upload`) |
| `data_classification` | `text` | NOT NULL, CHECK in (`synthetic_test`, `production`) |
| `status` | `text` | NOT NULL, CHECK in (`received`, `staging`, `validating`, `blocked`, `normalizing`, `completed`, `failed`) |
| `blocked_reason` | `text` | Nullable; required when status = `blocked` |
| `force_reimport` | `boolean` | NOT NULL, default false |
| `supersedes_import_batch_id` | `uuid` | Nullable self-FK |
| `created_by_user_id` | `uuid` | NOT NULL FK `users.id` |
| `started_at` | `timestamptz` | Nullable |
| `completed_at` | `timestamptz` | Nullable |
| `report` | `jsonb` | Nullable; final data-quality/reconciliation report |
| `error_summary` | `text` | Nullable |

Constraints:

- `UNIQUE (organization_id, file_sha256, import_version)`.
- `CHECK (status <> 'blocked' OR blocked_reason IS NOT NULL)`.
- Index `(organization_id, status, created_at DESC)`.
- `supersedes_import_batch_id` must belong to the same organization and be earlier.

#### `import_sheet_runs`

Per-sheet validation/normalization summary.

| Column | Type | Constraints / notes |
|---|---|---|
| `import_batch_id` | `uuid` | NOT NULL FK `import_batches.id` |
| `sheet_name` | `text` | NOT NULL |
| `header_hash` | `char(64)` | Nullable SHA-256 of the header row |
| `source_row_count` | `integer` | NOT NULL, CHECK >= 0 |
| `staged_row_count` | `integer` | NOT NULL, CHECK >= 0 |
| `accepted_row_count` | `integer` | NOT NULL, default 0, CHECK >= 0 |
| `rejected_row_count` | `integer` | NOT NULL, default 0, CHECK >= 0 |
| `inserted_row_count` | `integer` | NOT NULL, default 0, CHECK >= 0 |
| `updated_row_count` | `integer` | NOT NULL, default 0, CHECK >= 0 |
| `unchanged_row_count` | `integer` | NOT NULL, default 0, CHECK >= 0 |
| `warning_count` | `integer` | NOT NULL, default 0, CHECK >= 0 |
| `error_count` | `integer` | NOT NULL, default 0, CHECK >= 0 |
| `status` | `text` | NOT NULL, CHECK in (`pending`, `staged`, `validated`, `blocked`, `normalized`, `failed`) |
| `started_at` | `timestamptz` | Nullable |
| `completed_at` | `timestamptz` | Nullable |
| `report` | `jsonb` | Nullable |

Constraints:

- `UNIQUE (import_batch_id, sheet_name)`.
- Index `(import_batch_id, status)`.

#### `import_rows`

Immutable raw row payload.

| Column | Type | Constraints / notes |
|---|---|---|
| `import_batch_id` | `uuid` | NOT NULL FK `import_batches.id` |
| `sheet_name` | `text` | NOT NULL |
| `row_number` | `integer` | NOT NULL, CHECK >= 2 for data rows |
| `row_hash` | `char(64)` | NOT NULL, SHA-256 of the canonical raw row |
| `raw_payload` | `jsonb` | NOT NULL, complete source row with headers |
| `record_status` | `text` | NOT NULL, CHECK in (`staged`, `valid`, `warning`, `rejected`, `imported`) |
| `issue_count` | `integer` | NOT NULL, default 0, CHECK >= 0 |
| `created_at` | `timestamptz` | NOT NULL, default `now()` |

Constraints:

- `UNIQUE (import_batch_id, sheet_name, row_number)`.
- Index `(import_batch_id, sheet_name, record_status)`.
- No update or delete in normal operation. Raw rows are diagnostic/audit evidence.

#### `import_issues`

Row-level and structural issues.

| Column | Type | Constraints / notes |
|---|---|---|
| `import_batch_id` | `uuid` | NOT NULL FK `import_batches.id` |
| `import_row_id` | `uuid` | Nullable FK `import_rows.id`; structural issues may have no row |
| `sheet_name` | `text` | NOT NULL |
| `row_number` | `integer` | Nullable |
| `severity` | `text` | NOT NULL, CHECK in (`info`, `warning`, `error`) |
| `issue_code` | `text` | NOT NULL, stable machine-readable code |
| `field_name` | `text` | Nullable |
| `message` | `text` | NOT NULL |
| `created_at` | `timestamptz` | NOT NULL, default `now()` |

Constraints:

- Index `(import_batch_id, severity, created_at)`.
- Index `(import_row_id)`.
- Issues are immutable evidence.

---

### 6.2 Distribution module

#### `distributors`

| Column | Type | Constraints / notes |
|---|---|---|
| `code` | `text` | NOT NULL, e.g. `D001` |
| `name` | `text` | NOT NULL; actual business name only |
| `is_active` | `boolean` | NOT NULL, default true |
| `deactivated_at` | `timestamptz` | Nullable |
| `deactivation_reason` | `text` | Nullable |
| `data_classification` | `text` | NOT NULL, CHECK in (`synthetic_test`, `production`) |

Constraints:

- `UNIQUE (organization_id, code)`.
- `UNIQUE (organization_id, id)` for composite tenant FKs.
- Do not derive `name` from `code`. If the actual name is unavailable, the import must block distributor creation rather than invent a name.
- No hard delete; deactivate with an audited reason.

#### `retailer_distributor_assignments`

| Column | Type | Constraints / notes |
|---|---|---|
| `retailer_id` | `uuid` | NOT NULL |
| `distributor_id` | `uuid` | NOT NULL |
| `is_current` | `boolean` | NOT NULL, default true |
| `recorded_at` | `timestamptz` | NOT NULL; when this assignment was recorded |
| `effective_from` | `date` | Nullable; business-effective date if known |
| `ended_at` | `timestamptz` | Nullable |
| `assignment_source` | `text` | NOT NULL, e.g. `workbook_phase3`, `manager`, `api` |
| `source_import_batch_id` | `uuid` | Nullable FK `import_batches.id` |

Constraints:

- Composite FKs to `(organization_id, retailer_id)` and `(organization_id, distributor_id)`.
- Partial unique index `(organization_id, retailer_id) WHERE is_current = true`.
- `CHECK (is_current = false OR ended_at IS NULL)`.
- `CHECK (is_current = true OR ended_at IS NOT NULL)`.
- No business-effective date is invented for the workbook. `effective_from` remains null until supplied.

The workbook provides one current mapping per retailer. The table is still assignment-based because distributor changes, manager workflows and historical orders require knowing which distributor applied at the time.

---

### 6.3 Retailers module

#### `retailers`

| Column | Type | Constraints / notes |
|---|---|---|
| `retailer_code` | `text` | NOT NULL, e.g. `R001` |
| `name` | `text` | NOT NULL |
| `city` | `text` | NOT NULL |
| `state` | `text` | NOT NULL |
| `preferred_language_label` | `text` | NOT NULL raw workbook label |
| `preferred_language_code` | `text` | Nullable until approved label-to-BCP-47 mapping is approved |
| `outlet_type` | `text` | NOT NULL |
| `retailer_segment` | `text` | NOT NULL |
| `estimated_monthly_sales_inr` | `numeric(14,2)` | NOT NULL, CHECK >= 0 |
| `data_classification` | `text` | NOT NULL, CHECK in (`synthetic_test`, `production`) |
| `is_active` | `boolean` | NOT NULL, default true |
| `deactivated_at` | `timestamptz` | Nullable |
| `deactivation_reason` | `text` | Nullable |

Constraints:

- `UNIQUE (organization_id, retailer_code)`.
- `UNIQUE (organization_id, id)` for composite tenant FKs.
- Index `(organization_id, city, state)`.
- Index `(organization_id, preferred_language_code)`.
- `estimated_monthly_sales_inr` is a synthetic estimate, not actual performance.

#### `retailer_contacts`

| Column | Type | Constraints / notes |
|---|---|---|
| `retailer_id` | `uuid` | NOT NULL |
| `synthetic_contact_id` | `text` | NOT NULL, e.g. `TEST-0001` |
| `phone_e164` | `text` | Nullable; no phone numbers exist in Phase 3 workbook |
| `phone_hash` | `char(64)` | Nullable; HMAC/SHA-256 for future suppression matching |
| `contact_type` | `text` | NOT NULL, default `primary` |
| `is_primary` | `boolean` | NOT NULL, default true |
| `data_classification` | `text` | NOT NULL, CHECK in (`synthetic_test`, `production`) |
| `is_active` | `boolean` | NOT NULL, default true |

Constraints:

- `UNIQUE (organization_id, synthetic_contact_id)`.
- Partial unique index `(organization_id, phone_hash) WHERE phone_hash IS NOT NULL`.
- Composite FK to `(organization_id, retailer_id)`.
- No phone number is generated from `synthetic_contact_id`.

#### `retailer_preferences`

| Column | Type | Constraints / notes |
|---|---|---|
| `retailer_id` | `uuid` | NOT NULL |
| `calling_window_label` | `text` | NOT NULL raw value |
| `calling_window_start` | `time` | Nullable parsed value |
| `calling_window_end` | `time` | Nullable parsed value |
| `preferred_brands_text` | `text` | NOT NULL raw comma-separated value |
| `purchase_frequency_days` | `integer` | NOT NULL, CHECK > 0 |
| `typical_order_value_inr` | `numeric(14,2)` | NOT NULL, CHECK >= 0 |
| `cross_sell_opportunity` | `text` | NOT NULL |
| `do_not_call_flag` | `boolean` | NOT NULL; raw source preference flag |
| `data_classification` | `text` | NOT NULL, CHECK in (`synthetic_test`, `production`) |
| `source_import_batch_id` | `uuid` | Nullable FK `import_batches.id` |

Constraints:

- `UNIQUE (organization_id, retailer_id)`.
- `CHECK (calling_window_start IS NULL OR calling_window_end IS NULL OR calling_window_end > calling_window_start)`.
- `do_not_call_flag` is provenance/raw preference. Operational suppression is in `suppression_entries`; the raw flag must not be used as the only campaign check.
- Language is canonical on `retailers`; the preference sheet language is validated against it and reported if different.

---

### 6.4 Catalog module

#### `brands`

| Column | Type | Constraints / notes |
|---|---|---|
| `name` | `text` | NOT NULL |
| `is_active` | `boolean` | NOT NULL, default true |
| `data_classification` | `text` | NOT NULL, CHECK in (`synthetic_test`, `production`) |

Constraint: `UNIQUE (organization_id, name)` and `UNIQUE (organization_id, id)`.

#### `products`

Product identity, independent of pack size.

| Column | Type | Constraints / notes |
|---|---|---|
| `brand_id` | `uuid` | NOT NULL |
| `name` | `text` | NOT NULL, e.g. `Parachute Coconut Oil` |
| `category_name` | `text` | NOT NULL |
| `is_active` | `boolean` | NOT NULL, default true |
| `data_classification` | `text` | NOT NULL, CHECK in (`synthetic_test`, `production`) |

Constraints:

- `UNIQUE (organization_id, brand_id, name)`.
- `UNIQUE (organization_id, id)`.
- Composite FK to `(organization_id, brand_id)`.
- Category is text for Phase 3. A category reference table is deferred until filtering or reporting requires it.

#### `product_packs`

Sellable SKU/pack variant.

| Column | Type | Constraints / notes |
|---|---|---|
| `product_id` | `uuid` | NOT NULL |
| `sku_code` | `text` | NOT NULL, e.g. `P001` |
| `pack_size_label` | `text` | NOT NULL raw label, e.g. `500 ml`, `5 litre` |
| `pack_size_value` | `numeric(12,3)` | Nullable parsed value |
| `pack_size_unit` | `text` | Nullable CHECK in (`ml`, `l`, `g`, `kg`) |
| `selling_unit_label` | `text` | NOT NULL raw label, e.g. `piece`, `1-litre pack`, `5-litre pack`, `sachet` |
| `moq_packs` | `integer` | NOT NULL default 1, CHECK >= 1 |
| `mrp_inr` | `numeric(12,2)` | NOT NULL, CHECK >= 0 |
| `distributor_billing_price_inr` | `numeric(12,2)` | NOT NULL, CHECK >= 0 |
| `price_scope` | `text` | NOT NULL default `sku_global`, CHECK `= 'sku_global'` in Phase 3; future distributor-specific prices require a separate price ledger |
| `price_observed_at` | `timestamptz` | NOT NULL; import time, not a business effective date |
| `is_active` | `boolean` | NOT NULL, default true |
| `data_classification` | `text` | NOT NULL, CHECK in (`synthetic_test`, `production`) |

Constraints:

- `UNIQUE (organization_id, sku_code)`.
- `UNIQUE (organization_id, id)`.
- Composite FK to `(organization_id, product_id)`.
- `CHECK (pack_size_value IS NULL OR pack_size_value > 0)`.
- `CHECK (pack_size_value IS NULL OR pack_size_unit IS NOT NULL)`.
- `CHECK (moq_packs >= 1)`.
- `CHECK (mrp_inr >= 0 AND distributor_billing_price_inr >= 0)`.
- Index `(organization_id, product_id)`.

Confirmed quantity semantics:

- `available_packs`, purchase quantities and future order quantities are counts of sellable packs.
- A 5-litre pack is one pack and quantity 1.
- No conversion to 1-litre units is stored or implied.
- `selling_unit_label` is descriptive; it is not a conversion factor.

Price ownership in Phase 3:

- `product_packs.mrp_inr` is reference only.
- `product_packs.distributor_billing_price_inr` is the current workbook catalog price for the SKU.
- It is global per SKU in this dataset because no distributor-specific price column exists.
- It is not an order-time price. Phase 7 order items must snapshot the price used.
- A future effective-dated `product_prices` ledger is deferred until price scope, effective dates and distributor-specific pricing are confirmed.

---

### 6.5 Purchase history

#### `purchase_history`

Historical purchase context, never current stock.

| Column | Type | Constraints / notes |
|---|---|---|
| `transaction_code` | `text` | NOT NULL, e.g. `T00001` |
| `retailer_id` | `uuid` | NOT NULL |
| `product_pack_id` | `uuid` | NOT NULL |
| `order_date` | `date` | NOT NULL |
| `last_order_packs` | `integer` | NOT NULL, CHECK >= 0 |
| `previous_order_packs` | `integer` | NOT NULL, CHECK >= 0 |
| `average_monthly_packs` | `numeric(12,3)` | NOT NULL, CHECK >= 0 |
| `reported_days_since_last_order` | `integer` | NOT NULL, CHECK >= 0 |
| `snapshot_reference_date` | `date` | NOT NULL; `2026-11-20` for the workbook |
| `data_classification` | `text` | NOT NULL, CHECK in (`synthetic_test`, `production`) |

Constraints:

- `UNIQUE (organization_id, transaction_code)`.
- Composite FKs to retailer and product pack.
- Index `(organization_id, retailer_id, order_date)`.
- Index `(organization_id, product_pack_id, order_date)`.
- No update/delete in normal operation; this is historical evidence.
- `reported_days_since_last_order` is validated against `order_date` and `snapshot_reference_date`; it is not used as live stock.

---

### 6.6 Inventory module

#### `inventory_snapshots`

Immutable snapshot header.

| Column | Type | Constraints / notes |
|---|---|---|
| `snapshot_date` | `date` | NOT NULL; workbook value `2026-11-20` |
| `observed_at` | `timestamptz` | NOT NULL; when the snapshot was ingested |
| `source_kind` | `text` | NOT NULL, CHECK in (`workbook_test`, `live_feed`, `manual`) |
| `source_system` | `text` | NOT NULL, e.g. `marico_synthetic_workbook` |
| `data_classification` | `text` | NOT NULL, CHECK in (`synthetic_test`, `production`) |
| `import_batch_id` | `uuid` | NOT NULL FK `import_batches.id` |
| `status` | `text` | NOT NULL, CHECK in (`completed`, `failed`) |
| `notes` | `text` | Nullable |

Constraints:

- `UNIQUE (organization_id, import_batch_id)`.
- Index `(organization_id, snapshot_date DESC, observed_at DESC)`.
- Workbook snapshots use `source_kind='workbook_test'` and `data_classification='synthetic_test'`.
- A future live source creates a new snapshot. No row is updated to pretend historical inventory became live.

#### `distributor_inventory`

Immutable snapshot line.

| Column | Type | Constraints / notes |
|---|---|---|
| `snapshot_id` | `uuid` | NOT NULL |
| `distributor_id` | `uuid` | NOT NULL |
| `product_pack_id` | `uuid` | NOT NULL |
| `available_packs` | `integer` | NOT NULL, CHECK >= 0 |
| `stock_status` | `text` | NOT NULL, CHECK in (`available`, `low_stock`, `out_of_stock`) |
| `data_classification` | `text` | NOT NULL, CHECK in (`synthetic_test`, `production`) |

Constraints:

- `UNIQUE (snapshot_id, distributor_id, product_pack_id)`.
- Composite FKs to snapshot, distributor and product pack.
- Index `(snapshot_id, distributor_id)`.
- Index `(snapshot_id, product_pack_id)`.
- No update/delete in normal operation.
- `available_packs` is a count of sellable packs. A 5-litre pack is one pack.
- `stock_status` is the source-reported status. Do not derive hidden thresholds as business rules. `available_packs` is the quantity constraint.

---

### 6.7 Suppression module

#### `suppression_entries`

Operational DNC/opt-out record. This is the source of truth for campaign/call suppression, not the raw preference flag.

| Column | Type | Constraints / notes |
|---|---|---|
| `scope` | `text` | NOT NULL, CHECK in (`global`, `retailer`, `phone`) |
| `target_retailer_id` | `uuid` | Nullable |
| `target_phone_hash` | `char(64)` | Nullable; never plaintext phone |
| `reason` | `text` | NOT NULL, CHECK in (`dnc_retailer`, `dnc_phone`, `opt_out`, `complaint`, `legal`, `manual`) |
| `source` | `text` | NOT NULL, e.g. `workbook_phase3`, `manager`, `complaint` |
| `is_active` | `boolean` | NOT NULL, default true |
| `effective_from` | `date` | Nullable; no business effective date is invented for workbook rows |
| `effective_to` | `date` | Nullable |
| `created_by_user_id` | `uuid` | Nullable; null for system import |
| `removed_by_user_id` | `uuid` | Nullable |
| `removed_at` | `timestamptz` | Nullable |
| `removal_reason` | `text` | Nullable; required when deactivated by an authorized process |
| `data_classification` | `text` | NOT NULL, CHECK in (`synthetic_test`, `production`) |
| `source_import_batch_id` | `uuid` | Nullable FK `import_batches.id` |

Constraints:

- Check by scope:
  - `retailer`: `target_retailer_id IS NOT NULL AND target_phone_hash IS NULL`
  - `phone`: `target_retailer_id IS NULL AND target_phone_hash IS NOT NULL`
  - `global`: both target fields are null.
- `CHECK (is_active = true OR (removed_at IS NOT NULL AND removed_by_user_id IS NOT NULL AND removal_reason IS NOT NULL))`.
- Partial unique indexes:
  - One active retailer-scope row per `(organization_id, target_retailer_id, reason)`.
  - One active phone-scope row per `(organization_id, target_phone_hash, reason)`.
  - One active global row per `(organization_id, reason)`.
- `effective_to` must be null or greater than/equal to `effective_from`.
- No hard delete. Removal is deactivation plus audit event.

Enforcement:

- `SuppressionService.is_suppressed(organization_id, retailer_id, phone_hash, at)` is the mandatory check for campaign eligibility and pre-call validation.
- Ordinary campaign execution must not bypass this check.
- Removal requires an authorized permission (for example `suppression.remove`), a reason, actor identity and an audit event with before/after evidence.
- Import of a DNC `Yes` may create an active suppression. Import of a later `No` must not automatically remove an active suppression; it creates a review issue. Likewise, re-import must not reactivate a previously removed suppression automatically.

---

### 6.8 Scenarios module

#### `call_scenarios`

| Column | Type | Constraints / notes |
|---|---|---|
| `scenario_code` | `text` | NOT NULL, e.g. `CS01` |
| `name` | `text` | NOT NULL |
| `setup_text` | `text` | NOT NULL |
| `expected_behavior` | `text` | NOT NULL |
| `pass_criteria` | `text` | NOT NULL |
| `is_active` | `boolean` | NOT NULL, default true |
| `data_classification` | `text` | NOT NULL, CHECK in (`synthetic_test`, `production`) |

Constraints:

- `UNIQUE (organization_id, scenario_code)`.
- Index `(organization_id, is_active)`.
- Scenarios are evaluation fixtures, not runtime scripts. They do not grant products, prices or inventory to the LLM.

---

## 7. Important modelling decisions and trade-offs

### 7.1 Product versus SKU/pack

`Product_Master` contains 20 SKUs but only 14 distinct product names. The design separates:

- `products`: stable identity (brand + product name + category).
- `product_packs`: sellable SKU and pack variant, including pack label, SKU code and prices.

Trade-off: an extra table and join, but it avoids duplicating product identity across pack sizes and prevents packages from becoming the product identity. Quantity semantics remain pack-count based.

### 7.2 No implicit pack conversion

The confirmed rule resolves the 5-litre case: one 5-litre pack is quantity 1. The schema stores pack size and selling unit as descriptive fields, not conversion factors. There is no `units_per_case` or `litres_per_pack` field in Phase 3.

Trade-off: some future order flows may need explicit conversions. When that need is confirmed, add an approved conversion reference table or a pack-conversion service; do not infer conversions from labels.

### 7.3 Distributor names are required and blocked until supplied

The workbook has distributor codes but no distributor master and no actual names. The schema requires `distributors.name NOT NULL`. The importer must not derive names from `D001` etc.

Trade-off: Phase 3 normalization is blocked until the business supplies an approved distributor registry. This is safer than inventing names or creating unnamed distributors that later contaminate orders.

### 7.4 Assignment history versus a retailer column

A `retailers.distributor_id` column would be simpler for the single workbook snapshot, but it cannot represent reassignment history or the mapping that applied to a historical order. `retailer_distributor_assignments` preserves history in one table.

Trade-off: an extra join and a partial unique current-assignment constraint. This is justified because distributor assignment affects stock, pricing and order handoff.

### 7.5 Inventory snapshots versus live stock

The workbook inventory is a historical test snapshot. Storing it in a current-stock table would imply live availability. The design stores immutable snapshot headers and lines. A future live source creates new snapshots.

Trade-off: queries must select a snapshot and apply freshness policy. There is no single mutable stock row. This is deliberate: it prevents a historical test snapshot from being treated as live availability.

### 7.6 Price ownership and tax boundary

Phase 3 stores source catalog prices on `product_packs`. It does not create an effective-dated price ledger or tax tables yet. Phase 7 order items must snapshot the actual price used. Tax is a service boundary with configurable strategies, not a column or a hardcoded rate.

Trade-off: Phase 3 cannot answer distributor-specific or historical price questions. That is preferable to inventing price scope or tax rates. Add `product_prices` and tax configuration only after the business rules are confirmed.

### 7.7 DNC is separate from preferences

`Retailer_Preferences.Do_Not_Call_Flag` is imported for provenance, but `suppression_entries` is the operational source of truth. This prevents ordinary preference updates from silently re-enabling calls and provides an audited removal path.

Trade-off: two related records and a mandatory suppression check. That is required by the business rule.

### 7.8 Raw staging plus normalized tables

Raw workbook rows are stored in JSONB before normalization. This adds storage and a second representation, but preserves source evidence, supports rejected-row diagnosis and enables reconciliation without reading the workbook again.

Trade-off: ingestion is two-phase; normalized writes can fail while raw evidence remains. That is intentional.

### 7.9 Composite tenant foreign keys

Phase 2 uses tenant columns plus application scoping. Phase 3 new business tables can add composite tenant FKs for stronger database-level isolation.

Trade-off: more constraints and indexes, but cross-tenant parent links become impossible rather than merely discouraged.

### 7.10 Soft deletion versus immutable history

Master data (retailers, distributors, products, packs, contacts) is mutable with `is_active`/`deactivated_at`; it is not hard-deleted. Import rows, purchase history, inventory snapshots/lines and audit events are immutable. Suppression removal is a soft deactivation with audit evidence.

Trade-off: tables retain more data, but history and safety evidence are preserved.

---

## 8. Constraints, indexes and tenancy

### 8.1 Organization-scoped uniqueness

At minimum:

- `distributors (organization_id, code)`
- `retailers (organization_id, retailer_code)`
- `retailer_contacts (organization_id, synthetic_contact_id)`
- `retailer_preferences (organization_id, retailer_id)`
- `brands (organization_id, name)`
- `products (organization_id, brand_id, name)`
- `product_packs (organization_id, sku_code)`
- `purchase_history (organization_id, transaction_code)`
- `inventory_snapshots (organization_id, import_batch_id)`
- `distributor_inventory (snapshot_id, distributor_id, product_pack_id)`
- `call_scenarios (organization_id, scenario_code)`
- `import_batches (organization_id, file_sha256, import_version)`
- `import_sheet_runs (import_batch_id, sheet_name)`
- `import_rows (import_batch_id, sheet_name, row_number)`

### 8.2 Foreign keys

Use composite tenant FKs for Phase 3 business relations:

- `retailers (organization_id, id)` referenced by contacts/preferences/assignments/purchase/suppression.
- `distributors (organization_id, id)` referenced by assignments/inventory.
- `product_packs (organization_id, id)` referenced by purchase/inventory.
- `inventory_snapshots (organization_id, id)` referenced by inventory lines.
- `import_batches (organization_id, id)` referenced by import rows/sheet runs/normalized provenance.

Simple FKs are acceptable for non-tenant references or Phase 2 consistency, but new tenant-critical links should not permit cross-tenant rows.

### 8.3 Check constraints

- Non-negative money and counts.
- Positive pack size and MOQ.
- Inventory `available_packs >= 0`.
- Purchase quantity fields `>= 0`.
- `days_since_last_order >= 0`.
- Suppression target fields consistent with `scope`.
- Active suppression removal metadata present.
- Current assignment has no `ended_at`; non-current assignment has an end time.
- `effective_to >= effective_from` where both are present.
- Import counts non-negative.
- `import_batches.status = 'blocked'` requires a blocked reason.

### 8.4 Query-oriented indexes

- `retailers (organization_id, retailer_code)` unique.
- `retailers (organization_id, city, state)`.
- `retailers (organization_id, preferred_language_code)`.
- `retailer_assignments (organization_id, retailer_id) WHERE is_current`.
- `retailer_assignments (organization_id, distributor_id)`.
- `product_packs (organization_id, product_id)`.
- `purchase_history (organization_id, retailer_id, order_date DESC)`.
- `purchase_history (organization_id, product_pack_id, order_date DESC)`.
- `inventory_snapshots (organization_id, snapshot_date DESC, observed_at DESC)`.
- `distributor_inventory (snapshot_id, distributor_id)`.
- `distributor_inventory (snapshot_id, product_pack_id)`.
- `suppression_entries (organization_id, target_retailer_id) WHERE is_active`.
- `suppression_entries (organization_id, target_phone_hash) WHERE is_active`.
- `import_rows (import_batch_id, sheet_name, record_status)`.
- `import_issues (import_batch_id, severity, created_at)`.

### 8.5 Soft deletion

- Retire master data with `is_active=false`, `deactivated_at` and `deactivated_reason`; never hard-delete a retailer, distributor, product or pack that has history.
- Do not hard-delete purchase history, inventory snapshots/lines, import rows or audit events.
- Suppression rows are retained after removal and marked inactive with removal evidence.
- Preferences are current-state rows; historical import evidence remains in `import_rows` and audit events. If preference version history is later required, add an explicit versioned table rather than overwriting silently.

---

## 9. Tax-calculation boundary

Phase 3 does not implement tax tables or rates. The design creates a clear service boundary for Phase 7 and any future billing work.

### Interface shape

```text
TaxCalculator.calculate(TaxContext) -> TaxResult
```

`TaxContext` should include:

- organization_id
- transaction_date
- currency (`INR` for now)
- retailer jurisdiction (state; full address/tax registration when available)
- distributor jurisdiction (when available)
- price tax basis (`inclusive`, `exclusive`, `unknown`)
- line items: product_pack_id, quantity (packs), unit price, source price snapshot
- configured tax strategy code/version

`TaxResult` should include:

- taxable base per line
- tax components per line
- total tax
- grand total
- strategy code/version
- warnings or unresolved indicators

Rules:

- No tax rate is hardcoded in the domain model.
- No rate is inferred from MRP, billing price or the 80% relationship observed in the workbook.
- The tax strategy is configurable and versioned.
- An `unknown` price tax basis must produce a blocking validation error before an order is confirmed, not an invented total.
- Business invariants and totals are computed by deterministic services, not by the LLM.

Phase 3 stores no tax columns or rates. Order-time tax snapshots belong in Phase 7.

---

## 10. DNC enforcement and auditability

- `SuppressionService.is_suppressed(...)` is the mandatory read path for campaign eligibility and pre-call checks.
- The raw `do_not_call_flag` is not sufficient; it is provenance.
- The importer may create active retailer suppression entries for workbook `Yes` rows.
- The importer must not automatically remove or reactivate suppression entries. DNC removal is an authorized action with:
  - permission check
  - actor identity
  - reason
  - before/after audit event
  - `removed_at`, `removed_by_user_id`, `removal_reason`
- Ordinary campaign execution has no bypass path.
- Phone-level suppression is supported by schema (`target_phone_hash`) but cannot be populated until a real contact source and hashing policy are approved.
- No plaintext phone numbers are stored in suppression records.

---

## 11. Import provenance and idempotency summary

Detailed lifecycle is in `docs/architecture/phase-3-import-design.md`. Key invariants:

- The workbook is read-only.
- Raw rows are staged before normalization.
- Normalized rows retain source batch/sheet/row/hash.
- File SHA-256 plus import version provides idempotency.
- A mandatory error rolls back normalized writes; raw staging remains.
- Re-import does not delete records absent from a newer workbook; it reports them for stewardship.
- Organization ID comes from the authenticated importer, never the workbook.
- Distributor normalization blocks if actual distributor names are unavailable.
- DNC import never silently removes or reactivates suppression.
- No real calls or provider integrations are involved in Phase 3.

---

## 12. Deferred entities

| Deferred entity | Phase | Reason |
|---|---|---|
| `orders`, `order_items`, `order_revisions` | 7 | Order capture and revisioning not in Phase 3 |
| `order_confirmations`, `order_submissions`, `order_acknowledgements` | 7 | Confirmation/OMS lifecycle later |
| `inventory_reservations` | 7 | Prototype soft reservations later |
| `product_prices` effective-dated ledger | 7 | Price scope/effective dating unresolved |
| `tax_rates`, `tax_profiles` | Later | GST rules and jurisdiction not confirmed |
| `retailer_addresses` | Later | Workbook has city/state only |
| `distributor_contacts` | Later | No distributor contact source |
| `retailer_shelf_stock_observations` | 6 | Captured during calls, not in workbook |
| `campaigns`, `campaign_audiences`, `campaign_approvals` | 5 | Campaign workflows later |
| `call_attempts`, `call_events`, `callbacks`, `complaints` | 6/8 | Calling and queue workflows later |
| `ai_sessions`, `ai_turns`, `ai_tool_invocations`, `prompt_versions`, `ai_evaluations` | 6/8 | AI evaluation later |
| `retailer_preferred_brands` | 4 | Optional normalization of comma-separated brand preferences |
| `categories` | Later | Category text is sufficient for Phase 3 |
| `languages` reference table | Optional | Store raw label plus approved code; reference table can follow |

---

## 13. Assumptions and open decisions

This design distinguishes:

- Confirmed requirements in section 2.
- Design assumptions in `docs/architecture/phase-3-open-decisions.md`.
- Unresolved business questions in the same document.

No distributor names, phone numbers, tax rates, pack conversions, price effective dates or shelf-stock values were invented.

Open decisions that block implementation include:

- Actual distributor names/master source.
- Contact/dialing source.
- Price scope and effective dating.
- GST strategy, rates and price tax basis.
- Inventory freshness and live-source policy.
- DNC effective dating, removal governance and phone-level policy.
- Shelf-stock capture rules.
- Workbook README count authority.
- Language code mapping and voice priority.
- Missing-row/re-import stewardship policy.

The complete list is maintained in `docs/architecture/phase-3-open-decisions.md`.
