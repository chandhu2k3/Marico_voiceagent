# Dataset Source Profile

- **Status:** Inspection pending
- **Canonical path:** `data/raw/Marico_Synthetic_Data.xlsx`
- **Expected sheets:** 6

## 1. Current state

The workbook was **not present in the repository** when Phase 1 was implemented. No `.xlsx`, `.xls` or `.csv` file was found in the workspace or nearby user folders. Therefore this document records the inspection plan and the stakeholder-supplied expected counts, not actual workbook facts.

No field names, data types or relationships have been assumed beyond the six sheet names and the example field `Distributor_Billing_Price_INR` supplied in the decision record.

## 2. Expected record counts

These counts come from the stakeholder's previous inspection. They are reconciliation targets, not permission to drop or modify records.

| Sheet | Expected records |
|---|---:|
| `Retailer_Master` | 100 |
| `Product_Master` | 20 |
| `Purchase_History` | 1,000 |
| `Distributor_Inventory` | 200 |
| `Retailer_Preferences` | 100 |
| `Call_Scenarios` | 19 |

## 3. Required inspection checklist

For each sheet:

- Exact sheet name and dimensions.
- Header row and column names.
- Inferred and observed data types.
- Null counts and blank-cell patterns.
- Duplicate rows and duplicate business keys.
- Primary-key candidates.
- Foreign-key candidates and relationship coverage.
- Phone-number formats and country/area codes.
- Currency, quantity and unit formats.
- Product, pack and unit ambiguity.
- Distributor mapping completeness and invalid mappings.
- Billing price, MRP and tax-related columns.
- Language values and code-switching examples.
- DNC or opt-out indicators.
- Scenario structure and expected outcomes.
- Formula cells, merged cells and hidden rows/columns.
- Encoding and whitespace anomalies.
- Any discrepancy against README or stakeholder counts.

## 4. Inspection outputs

Phase 3 will produce:

- `docs/data/data-dictionary.md`
- `docs/data/discrepancies.md`
- A machine-readable profile report in `data/reports/`
- An import manifest with file checksum and row counts
- A reconciliation report: source rows vs imported rows vs rejected rows

## 5. Safety classification

All contacts in this workbook are treated as synthetic. They must not be dialed through a live telephony provider. The importer will mark records with a data-classification flag, and live dialing will refuse them.

## 6. Open questions

- Are the expected counts exact or approximate?
- Does the workbook contain a retailer-to-distributor mapping, or does it need to be derived from another sheet?
- Are phone numbers present as text, numeric cells or mixed formats?
- Are quantities expressed in packs, cases, pieces or mixed units?
- Does the workbook contain multiple languages, and in which columns?
- Are there existing DNC/opt-out markers?
- Is `Distributor_Billing_Price_INR` inclusive or exclusive of GST?
- Does `Call_Scenarios` describe expected AI behaviour, scripted dialogue, or both?
