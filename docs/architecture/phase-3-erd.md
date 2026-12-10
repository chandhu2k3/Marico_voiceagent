# Phase 3 ERD

- **Status:** Design only
- **Date:** 2026-12-09
- **Implementation note:** The implemented prototype uses a direct `retailers.distributor_id` instead of the assignment-history table because the workbook has one current mapping and no effective date. See `docs/reports/phase-3-implementation.md` §4.
- **Related:** `docs/architecture/phase-3-domain-model.md`, `docs/architecture/phase-3-import-design.md`
- **Scope:** Phase 3 data foundation

This ERD shows the Phase 3 core entities and their cardinalities. It omits Phase 2 tables (`users`, `roles`, `permissions`, `refresh_tokens`, `audit_events`, `idempotency_keys`, `outbox_events`) except for the owning `organizations` entity, and it omits deferred Phase 4-8 tables.

## Mermaid ER diagram

```mermaid
erDiagram
    ORGANIZATION ||--o{ IMPORT_BATCH : owns
    IMPORT_BATCH ||--o{ IMPORT_SHEET_RUN : contains
    IMPORT_BATCH ||--o{ IMPORT_ROW : stages
    IMPORT_BATCH ||--o{ IMPORT_ISSUE : reports
    IMPORT_ROW ||--o{ IMPORT_ISSUE : raises

    ORGANIZATION ||--o{ DISTRIBUTOR : owns
    ORGANIZATION ||--o{ RETAILER : owns
    ORGANIZATION ||--o{ BRAND : owns
    ORGANIZATION ||--o{ INVENTORY_SNAPSHOT : owns
    ORGANIZATION ||--o{ SUPPRESSION_ENTRY : owns
    ORGANIZATION ||--o{ CALL_SCENARIO : owns

    DISTRIBUTOR ||--o{ RETAILER_DISTRIBUTOR_ASSIGNMENT : assigned_to
    RETAILER ||--o{ RETAILER_DISTRIBUTOR_ASSIGNMENT : assigned
    RETAILER ||--o{ RETAILER_CONTACT : has
    RETAILER ||--o| RETAILER_PREFERENCE : has
    RETAILER ||--o{ PURCHASE_HISTORY : has
    RETAILER ||--o{ SUPPRESSION_ENTRY : subject_to

    BRAND ||--o{ PRODUCT : brands
    PRODUCT ||--o{ PRODUCT_PACK : variants
    PRODUCT_PACK ||--o{ PURCHASE_HISTORY : purchased_as
    PRODUCT_PACK ||--o{ DISTRIBUTOR_INVENTORY : stocked_as

    INVENTORY_SNAPSHOT ||--o{ DISTRIBUTOR_INVENTORY : contains
    DISTRIBUTOR ||--o{ DISTRIBUTOR_INVENTORY : holds
    IMPORT_BATCH ||--o{ INVENTORY_SNAPSHOT : sources

    ORGANIZATION {
        uuid id PK
        text name
        text slug
    }

    IMPORT_BATCH {
        uuid id PK
        uuid organization_id FK
        text source_file_name
        text file_sha256
        integer import_version
        text status
        uuid created_by_user_id FK
        timestamptz created_at
        jsonb report
    }

    IMPORT_SHEET_RUN {
        uuid id PK
        uuid organization_id FK
        uuid import_batch_id FK
        text sheet_name
        integer source_row_count
        integer accepted_row_count
        integer rejected_row_count
        text status
    }

    IMPORT_ROW {
        uuid id PK
        uuid organization_id FK
        uuid import_batch_id FK
        text sheet_name
        integer row_number
        text row_hash
        jsonb raw_payload
        text record_status
    }

    IMPORT_ISSUE {
        uuid id PK
        uuid organization_id FK
        uuid import_batch_id FK
        uuid import_row_id FK
        text severity
        text issue_code
        text field_name
        text message
    }

    DISTRIBUTOR {
        uuid id PK
        uuid organization_id FK
        text code
        text name
        boolean is_active
        timestamptz deactivated_at
    }

    RETAILER {
        uuid id PK
        uuid organization_id FK
        text retailer_code
        text name
        text city
        text state
        text preferred_language_label
        text preferred_language_code
        text outlet_type
        text retailer_segment
        numeric estimated_monthly_sales_inr
        text data_classification
        boolean is_active
    }

    RETAILER_CONTACT {
        uuid id PK
        uuid organization_id FK
        uuid retailer_id FK
        text synthetic_contact_id
        text phone_e164
        text phone_hash
        boolean is_primary
        text data_classification
    }

    RETAILER_PREFERENCE {
        uuid id PK
        uuid organization_id FK
        uuid retailer_id FK
        text calling_window_label
        time calling_window_start
        time calling_window_end
        text preferred_brands_text
        integer purchase_frequency_days
        numeric typical_order_value_inr
        text cross_sell_opportunity
        boolean do_not_call_flag
        text data_classification
    }

    RETAILER_DISTRIBUTOR_ASSIGNMENT {
        uuid id PK
        uuid organization_id FK
        uuid retailer_id FK
        uuid distributor_id FK
        boolean is_current
        timestamptz recorded_at
        date effective_from
        timestamptz ended_at
        text assignment_source
    }

    BRAND {
        uuid id PK
        uuid organization_id FK
        text name
        boolean is_active
        text data_classification
    }

    PRODUCT {
        uuid id PK
        uuid organization_id FK
        uuid brand_id FK
        text name
        text category_name
        boolean is_active
    }

    PRODUCT_PACK {
        uuid id PK
        uuid organization_id FK
        uuid product_id FK
        text sku_code
        text pack_size_label
        numeric pack_size_value
        text pack_size_unit
        text selling_unit_label
        integer moq_packs
        numeric mrp_inr
        numeric distributor_billing_price_inr
        text price_scope
    }

    PURCHASE_HISTORY {
        uuid id PK
        uuid organization_id FK
        text transaction_code
        uuid retailer_id FK
        uuid product_pack_id FK
        date order_date
        integer last_order_packs
        integer previous_order_packs
        numeric average_monthly_packs
        integer reported_days_since_last_order
        date snapshot_reference_date
    }

    INVENTORY_SNAPSHOT {
        uuid id PK
        uuid organization_id FK
        date snapshot_date
        timestamptz observed_at
        text source_kind
        text source_system
        text data_classification
        uuid import_batch_id FK
    }

    DISTRIBUTOR_INVENTORY {
        uuid id PK
        uuid organization_id FK
        uuid snapshot_id FK
        uuid distributor_id FK
        uuid product_pack_id FK
        integer available_packs
        text stock_status
        text data_classification
    }

    SUPPRESSION_ENTRY {
        uuid id PK
        uuid organization_id FK
        text scope
        uuid target_retailer_id FK
        text target_phone_hash
        text reason
        text source
        boolean is_active
        date effective_from
        date effective_to
        uuid removed_by_user_id FK
        timestamptz removed_at
        text removal_reason
        text data_classification
    }

    CALL_SCENARIO {
        uuid id PK
        uuid organization_id FK
        text scenario_code
        text name
        text setup_text
        text expected_behavior
        text pass_criteria
        boolean is_active
    }
```

## Cardinality notes

| Relationship | Cardinality | Notes |
|---|---|---|
| Organization to import batches | 1:N | Every import batch belongs to one organization |
| Import batch to sheet runs | 1:N | One run per sheet per batch |
| Import batch to raw rows | 1:N | Raw rows are immutable source evidence |
| Import row to issues | 1:N | One row can have multiple diagnostics |
| Organization to distributors | 1:N | Organization-scoped distributor registry |
| Organization to retailers | 1:N | Organization-scoped retailer master |
| Distributor to assignments | 1:N | A distributor can be assigned to many retailers over time |
| Retailer to assignments | 1:N | Assignment history; exactly one current assignment when assigned |
| Retailer to contacts | 1:N | Synthetic contact references; future approved phone contacts |
| Retailer to preferences | 1:0..1 | One current preference row per retailer |
| Retailer to purchase history | 1:N | Historical purchase observations |
| Retailer to suppression entries | 1:N | DNC/opt-out records; multiple reasons may exist |
| Brand to products | 1:N | Brand-owned product identities |
| Product to packs | 1:N | Product identity to sellable SKU/pack variants |
| Product pack to purchase history | 1:N | Historical purchases are per sellable pack |
| Product pack to inventory lines | 1:N | Same pack can appear in many snapshots |
| Inventory snapshot to lines | 1:N | One immutable snapshot has many distributor/pack lines |
| Distributor to inventory lines | 1:N | Distributor stock per snapshot |
| Import batch to inventory snapshot | 1:0..1 | A workbook import creates at most one inventory snapshot |

## Deliberately omitted from the main ERD

- Phase 2 `users`, `roles`, `permissions`, `user_roles`, `role_permissions`, `refresh_tokens`, `audit_events`, `idempotency_keys`, `outbox_events`.
- Deferred `orders`, `order_items`, `order_revisions`, `order_confirmations`, `order_submissions`, `order_acknowledgements`, `inventory_reservations`.
- Deferred `product_prices`, `tax_rates`, `tax_profiles`.
- Deferred `retailer_shelf_stock_observations`.
- Deferred `campaigns`, `campaign_audiences`, `campaign_approvals`, `call_attempts`, `call_events`, `callbacks`, `complaints`.
- Deferred `ai_sessions`, `ai_turns`, `ai_tool_invocations`, `prompt_versions`, `ai_evaluations`.
- Optional `languages`, `categories`, `retailer_preferred_brands`, `retailer_addresses`, `distributor_contacts`.

## Visual interpretation

- `PRODUCT_PACK` is the sellable SKU. Quantity fields elsewhere mean **number of packs**, not a converted base unit.
- `INVENTORY_SNAPSHOT` is historical/test by default (`source_kind=workbook_test`). It is not live stock.
- `RETAILER_DISTRIBUTOR_ASSIGNMENT` is effective-dated when the business supplies dates; the workbook import records a current assignment without inventing an effective date.
- `SUPPRESSION_ENTRY` is the operational DNC source. `RETAILER_PREFERENCE.do_not_call_flag` is source provenance only.
- `PRODUCT_PACK` holds current catalog reference prices in Phase 3. Order-time price snapshots and any effective-dated price ledger belong to Phase 7.
- Tax has a service boundary, not a table in this ERD.
