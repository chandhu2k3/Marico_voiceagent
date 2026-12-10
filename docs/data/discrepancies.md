# Dataset Discrepancy Log

- **Status:** Open — workbook missing
- **Last updated:** 2026-12-09

This log records differences between documented expectations and the actual workbook. Records are never modified or silently discarded to make counts match.

## Current discrepancies

| ID | Area | Expected / documented | Actual | Status |
|---|---|---|---|---|
| D-001 | Workbook location | `data/raw/Marico_Synthetic_Data.xlsx` | File not present in the workspace or nearby user folders | Open — awaiting file |
| D-002 | README row counts | The project brief references README-described row counts | `README.md` contains only `# Marico_voiceagent`; no row counts are documented | Open — README has no counts to compare |
| D-003 | Sheet inspection | Six sheets: `Retailer_Master`, `Product_Master`, `Purchase_History`, `Distributor_Inventory`, `Retailer_Preferences`, `Call_Scenarios` | No workbook available to inspect | Open — blocked by D-001 |
| D-004 | Record counts | Stakeholder-supplied expected counts: 100 / 20 / 1,000 / 200 / 100 / 19 | Not measurable until the workbook is inspected | Open — blocked by D-001 |

## Rules for resolving discrepancies

1. Inspect the actual workbook before designing ingestion.
2. Record exact sheet dimensions and row counts.
3. Distinguish header rows, blank rows, formula rows and genuine records.
4. Never delete, rewrite or alter source records to force an expected count.
5. Report rejected records with row numbers and reasons.
6. Keep the original workbook immutable; all cleaning happens in staging.
7. Require a documented decision before applying any business-key deduplication.

## Pending outputs

- Workbook checksum
- Per-sheet dimensions
- Header and column inventory
- Null/duplicate counts
- Relationship coverage
- Source row count vs imported row count vs rejected row count
- Explicit reconciliation of each expected count
