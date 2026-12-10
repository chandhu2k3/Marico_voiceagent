"""Import the synthetic Marico workbook into the sales data foundation.

The workbook is read-only. Raw rows are staged first, then normalized rows are
written in one transaction. The import is idempotent by file SHA-256 and import
version.

Usage (from backend/):
    .venv\\Scripts\\python.exe scripts\\import_workbook.py
    .venv\\Scripts\\python.exe scripts\\import_workbook.py --force
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import re
import sys
from datetime import date, datetime, time
from decimal import Decimal
from pathlib import Path
from typing import Any

BACKEND_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = BACKEND_ROOT.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from openpyxl import load_workbook  # noqa: E402
from sqlalchemy import select  # noqa: E402
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker  # noqa: E402

from app.core.config import get_settings  # noqa: E402
from app.core.db import create_engine  # noqa: E402
from app.modules.identity.models import Organization  # noqa: E402
from app.modules.sales.models import (  # noqa: E402
    Brand,
    CallScenario,
    Distributor,
    DistributorInventory,
    ImportBatch,
    ImportRow,
    InventorySnapshot,
    Product,
    ProductPack,
    PurchaseHistory,
    Retailer,
    RetailerContact,
    RetailerPreference,
    SuppressionEntry,
)

WORKBOOK_PATH = REPO_ROOT / "data" / "raw" / "Marico_Synthetic_Data.xlsx"

SHEETS: dict[str, list[str]] = {
    "Retailer_Master": [
        "Retailer_ID",
        "Retailer_Name",
        "City",
        "State",
        "Preferred_Language",
        "Outlet_Type",
        "Retailer_Segment",
        "Distributor_ID",
        "Synthetic_Contact_ID",
        "Estimated_Monthly_Sales_INR",
    ],
    "Product_Master": [
        "SKU_ID",
        "Brand",
        "Product_Name",
        "Pack_Size",
        "Category",
        "MRP_INR",
        "Distributor_Billing_Price_INR",
        "Selling_Unit",
        "MOQ_Units",
    ],
    "Purchase_History": [
        "Transaction_ID",
        "Retailer_ID",
        "SKU_ID",
        "Order_Date",
        "Last_Order_Quantity_Units",
        "Previous_Order_Quantity_Units",
        "Average_Monthly_Quantity_Units",
        "Days_Since_Last_Order",
    ],
    "Distributor_Inventory": [
        "Distributor_ID",
        "SKU_ID",
        "Available_Stock_Units",
        "Stock_Status",
        "Last_Updated",
    ],
    "Retailer_Preferences": [
        "Retailer_ID",
        "Preferred_Calling_Window",
        "Preferred_Language",
        "Preferred_Brands",
        "Purchase_Frequency_Days",
        "Typical_Order_Value_INR",
        "Cross_Sell_Opportunity",
        "Do_Not_Call_Flag",
    ],
    "Call_Scenarios": [
        "Scenario_ID",
        "Scenario_Name",
        "Retailer_Statement_or_Setup",
        "Expected_Agent_Behaviour",
        "Pass_Criteria",
    ],
}

LANGUAGE_CODES = {
    "English": "en-IN",
    "Hindi": "hi-IN",
    "Bengali": "bn-IN",
    "Kannada": "kn-IN",
    "Malayalam": "ml-IN",
    "Marathi": "mr-IN",
    "Odia": "od-IN",
    "Punjabi": "pa-IN",
    "Tamil": "ta-IN",
    "Telugu": "te-IN",
    "Gujarati": "gu-IN",
    "Assamese": "as-IN",
}

PACK_RE = re.compile(
    r"^\s*(\d+(?:\.\d+)?)\s*(ml|millilitre|milliliter|l|litre|liter|g|gram|kg|kilogram)\s*$", re.I
)
UNIT_MAP = {
    "ml": "ml",
    "millilitre": "ml",
    "milliliter": "ml",
    "l": "l",
    "litre": "l",
    "liter": "l",
    "g": "g",
    "gram": "g",
    "kg": "kg",
    "kilogram": "kg",
}


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_json(payload: dict[str, Any]) -> str:
    canonical = json.dumps(payload, sort_keys=True, ensure_ascii=False, default=str)
    return sha256_bytes(canonical.encode("utf-8"))


def decimal(value: Any) -> Decimal:
    return Decimal(str(value).strip())


def parse_pack_size(label: str) -> tuple[Decimal | None, str | None]:
    match = PACK_RE.match(label)
    if not match:
        return None, None
    return Decimal(match.group(1)), UNIT_MAP[match.group(2).lower()]


def parse_window(label: str) -> tuple[time | None, time | None]:
    match = re.match(r"^\s*(\d{2}):(\d{2})\s*-\s*(\d{2}):(\d{2})\s*$", label)
    if not match:
        return None, None
    start = time(int(match.group(1)), int(match.group(2)))
    end = time(int(match.group(3)), int(match.group(4)))
    return start, end


def parse_date(value: Any) -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value).strip())


def read_sheet(workbook_path: Path) -> tuple[dict[str, list[dict[str, Any]]], dict[str, list[str]]]:
    workbook = load_workbook(workbook_path, read_only=True, data_only=True)
    try:
        if "README" not in workbook.sheetnames:
            raise ValueError("Workbook README sheet is missing")
        missing = [name for name in SHEETS if name not in workbook.sheetnames]
        if missing:
            raise ValueError(f"Missing sheets: {missing}")

        data: dict[str, list[dict[str, Any]]] = {}
        headers_by_sheet: dict[str, list[str]] = {}
        for sheet_name, expected_headers in SHEETS.items():
            sheet = workbook[sheet_name]
            rows = sheet.iter_rows(values_only=True)
            header_row = next(rows, None)
            if header_row is None:
                raise ValueError(f"{sheet_name} has no header row")
            headers = [str(value).strip() if value is not None else "" for value in header_row]
            if headers != expected_headers:
                raise ValueError(
                    f"{sheet_name} headers do not match. Expected {expected_headers}, got {headers}"
                )
            headers_by_sheet[sheet_name] = headers
            records: list[dict[str, Any]] = []
            for row in rows:
                if row is None or all(value is None or str(value).strip() == "" for value in row):
                    continue
                records.append({header: value for header, value in zip(headers, row, strict=False)})
            data[sheet_name] = records
        return data, headers_by_sheet
    finally:
        workbook.close()


async def get_or_create_distributor(
    session: AsyncSession, org_id: Any, code: str, batch_id: Any
) -> Distributor:
    existing = await session.scalar(
        select(Distributor).where(
            Distributor.organization_id == org_id,
            Distributor.code == code,
        )
    )
    if existing is not None:
        return existing
    distributor = Distributor(
        organization_id=org_id,
        code=code,
        name=None,
        name_status="pending_authoritative_source",
        source_import_batch_id=batch_id,
    )
    session.add(distributor)
    await session.flush()
    return distributor


async def get_or_create_retailer(
    session: AsyncSession,
    org_id: Any,
    code: str,
    batch_id: Any,
    values: dict[str, Any],
) -> Retailer:
    existing = await session.scalar(
        select(Retailer).where(Retailer.organization_id == org_id, Retailer.code == code)
    )
    if existing is None:
        existing = Retailer(organization_id=org_id, code=code, **values)
        session.add(existing)
    else:
        for key, value in values.items():
            setattr(existing, key, value)
    await session.flush()
    return existing


async def get_or_create_brand(session: AsyncSession, org_id: Any, name: str) -> Brand:
    brand = await session.scalar(
        select(Brand).where(Brand.organization_id == org_id, Brand.name == name)
    )
    if brand is None:
        brand = Brand(organization_id=org_id, name=name)
        session.add(brand)
        await session.flush()
    return brand


async def get_or_create_product(
    session: AsyncSession, org_id: Any, brand_id: Any, name: str, category: str, batch_id: Any
) -> Product:
    product = await session.scalar(
        select(Product).where(
            Product.organization_id == org_id,
            Product.brand_id == brand_id,
            Product.name == name,
        )
    )
    if product is None:
        product = Product(
            organization_id=org_id,
            brand_id=brand_id,
            name=name,
            category_name=category,
            source_import_batch_id=batch_id,
        )
        session.add(product)
        await session.flush()
    else:
        product.category_name = category
    return product


async def get_or_create_pack(
    session: AsyncSession, org_id: Any, sku: str, batch_id: Any, values: dict[str, Any]
) -> ProductPack:
    pack = await session.scalar(
        select(ProductPack).where(
            ProductPack.organization_id == org_id, ProductPack.sku_code == sku
        )
    )
    if pack is None:
        pack = ProductPack(organization_id=org_id, sku_code=sku, **values)
        session.add(pack)
    else:
        for key, value in values.items():
            setattr(pack, key, value)
    await session.flush()
    return pack


async def normalize(
    session: AsyncSession,
    org_id: Any,
    batch_id: Any,
    data: dict[str, list[dict[str, Any]]],
) -> dict[str, Any]:
    warnings: list[str] = []
    counts: dict[str, int] = {}

    # Distributors (codes only; authoritative names are not in the workbook).
    distributor_codes = {str(row["Distributor_ID"]).strip() for row in data["Retailer_Master"]} | {
        str(row["Distributor_ID"]).strip() for row in data["Distributor_Inventory"]
    }
    distributors: dict[str, Distributor] = {}
    for code in sorted(distributor_codes):
        distributors[code] = await get_or_create_distributor(session, org_id, code, batch_id)
    counts["distributors"] = len(distributors)
    warnings.append(
        "DISTRIBUTOR_NAME_MISSING: the workbook has no distributor master. "
        f"{len(distributors)} distributor codes were created with name=NULL; "
        "no business name was invented."
    )

    # Brands, products, packs.
    brands: dict[str, Brand] = {}
    packs: dict[str, ProductPack] = {}
    products: dict[tuple[str, str], Product] = {}
    for row in data["Product_Master"]:
        brand_name = str(row["Brand"]).strip()
        product_name = str(row["Product_Name"]).strip()
        category = str(row["Category"]).strip()
        brand = brands.get(brand_name)
        if brand is None:
            brand = await get_or_create_brand(session, org_id, brand_name)
            brands[brand_name] = brand
        product_key = (brand_name, product_name)
        product = products.get(product_key)
        if product is None:
            product = await get_or_create_product(
                session, org_id, brand.id, product_name, category, batch_id
            )
            products[product_key] = product

        sku = str(row["SKU_ID"]).strip()
        pack_label = str(row["Pack_Size"]).strip()
        pack_value, pack_unit = parse_pack_size(pack_label)
        if pack_value is None or pack_unit is None:
            warnings.append(f"PACK_UNIT_UNRESOLVED: {sku} pack label {pack_label!r} kept as text.")
        packs[sku] = await get_or_create_pack(
            session,
            org_id,
            sku,
            batch_id,
            {
                "product_id": product.id,
                "pack_size_label": pack_label,
                "pack_size_value": pack_value,
                "pack_size_unit": pack_unit,
                "selling_unit_label": str(row["Selling_Unit"]).strip(),
                "moq_packs": int(row["MOQ_Units"]),
                "mrp_inr": decimal(row["MRP_INR"]),
                "distributor_billing_price_inr": decimal(row["Distributor_Billing_Price_INR"]),
                "price_scope": "sku_global",
                "source_import_batch_id": batch_id,
            },
        )
    counts["brands"] = len(brands)
    counts["products"] = len(products)
    counts["product_packs"] = len(packs)

    # Retailers, contacts.
    retailers: dict[str, Retailer] = {}
    for row in data["Retailer_Master"]:
        code = str(row["Retailer_ID"]).strip()
        language_label = str(row["Preferred_Language"]).strip()
        language_code = LANGUAGE_CODES.get(language_label)
        if language_code is None:
            warnings.append(f"LANGUAGE_UNMAPPED: {language_label!r} for retailer {code}.")
        distributor_code = str(row["Distributor_ID"]).strip()
        retailer = await get_or_create_retailer(
            session,
            org_id,
            code,
            batch_id,
            {
                "name": str(row["Retailer_Name"]).strip(),
                "city": str(row["City"]).strip(),
                "state": str(row["State"]).strip(),
                "language_label": language_label,
                "language_code": language_code,
                "outlet_type": str(row["Outlet_Type"]).strip(),
                "segment": str(row["Retailer_Segment"]).strip(),
                "estimated_monthly_sales_inr": decimal(row["Estimated_Monthly_Sales_INR"]),
                "distributor_id": distributors[distributor_code].id,
                "source_import_batch_id": batch_id,
            },
        )
        retailers[code] = retailer
        contact_id = str(row["Synthetic_Contact_ID"]).strip()
        contact = await session.scalar(
            select(RetailerContact).where(
                RetailerContact.organization_id == org_id,
                RetailerContact.synthetic_contact_id == contact_id,
            )
        )
        if contact is None:
            session.add(
                RetailerContact(
                    organization_id=org_id,
                    retailer_id=retailer.id,
                    synthetic_contact_id=contact_id,
                    phone_e164=None,
                    is_primary=True,
                    is_synthetic=True,
                )
            )
        else:
            contact.retailer_id = retailer.id
    await session.flush()
    counts["retailers"] = len(retailers)
    counts["retailer_contacts"] = len(retailers)

    # Preferences + suppression.
    dnc_created = 0
    for row in data["Retailer_Preferences"]:
        code = str(row["Retailer_ID"]).strip()
        retailer = retailers.get(code)
        if retailer is None:
            raise ValueError(f"ORPHAN_RETAILER: preferences reference {code}")
        window_label = str(row["Preferred_Calling_Window"]).strip()
        start, end = parse_window(window_label)
        if start is None:
            warnings.append(f"CALLING_WINDOW_UNPARSED: {code} {window_label!r}")
        preference = await session.scalar(
            select(RetailerPreference).where(
                RetailerPreference.organization_id == org_id,
                RetailerPreference.retailer_id == retailer.id,
            )
        )
        values = {
            "calling_window_label": window_label,
            "calling_window_start": start,
            "calling_window_end": end,
            "preferred_brands_text": str(row["Preferred_Brands"]).strip(),
            "purchase_frequency_days": int(row["Purchase_Frequency_Days"]),
            "typical_order_value_inr": decimal(row["Typical_Order_Value_INR"]),
            "cross_sell_opportunity": str(row["Cross_Sell_Opportunity"]).strip(),
            "do_not_call_flag": str(row["Do_Not_Call_Flag"]).strip().lower() == "yes",
            "source_import_batch_id": batch_id,
        }
        if preference is None:
            session.add(
                RetailerPreference(organization_id=org_id, retailer_id=retailer.id, **values)
            )
        else:
            for key, value in values.items():
                setattr(preference, key, value)

        if values["do_not_call_flag"]:
            active = await session.scalar(
                select(SuppressionEntry).where(
                    SuppressionEntry.organization_id == org_id,
                    SuppressionEntry.retailer_id == retailer.id,
                    SuppressionEntry.reason == "dnc_retailer",
                    SuppressionEntry.is_active.is_(True),
                )
            )
            if active is None:
                session.add(
                    SuppressionEntry(
                        organization_id=org_id,
                        scope="retailer",
                        retailer_id=retailer.id,
                        reason="dnc_retailer",
                        source="workbook_phase3",
                        is_active=True,
                        source_import_batch_id=batch_id,
                    )
                )
                dnc_created += 1
    await session.flush()
    counts["retailer_preferences"] = len(retailers)
    counts["suppression_created"] = dnc_created

    # Purchase history.
    purchase_count = 0
    for row in data["Purchase_History"]:
        retailer = retailers[str(row["Retailer_ID"]).strip()]
        pack = packs[str(row["SKU_ID"]).strip()]
        txn = str(row["Transaction_ID"]).strip()
        existing = await session.scalar(
            select(PurchaseHistory).where(
                PurchaseHistory.organization_id == org_id,
                PurchaseHistory.transaction_code == txn,
            )
        )
        values = {
            "retailer_id": retailer.id,
            "product_pack_id": pack.id,
            "order_date": parse_date(row["Order_Date"]),
            "last_order_packs": int(row["Last_Order_Quantity_Units"]),
            "previous_order_packs": int(row["Previous_Order_Quantity_Units"]),
            "average_monthly_packs": decimal(row["Average_Monthly_Quantity_Units"]),
            "reported_days_since_last_order": int(row["Days_Since_Last_Order"]),
            "snapshot_reference_date": date(2026, 11, 20),
            "source_import_batch_id": batch_id,
        }
        if existing is None:
            session.add(PurchaseHistory(organization_id=org_id, transaction_code=txn, **values))
        else:
            for key, value in values.items():
                setattr(existing, key, value)
        purchase_count += 1
    counts["purchase_history"] = purchase_count

    # Inventory snapshot and lines.
    snapshot_date = parse_date(data["Distributor_Inventory"][0]["Last_Updated"])
    snapshot = InventorySnapshot(
        organization_id=org_id,
        snapshot_date=snapshot_date,
        observed_at=datetime.now().astimezone(),
        source_kind="workbook_test",
        source_system="marico_synthetic_workbook",
        data_classification="synthetic_test",
        status="completed",
        import_batch_id=batch_id,
        notes="Historical synthetic snapshot. Not live availability.",
    )
    session.add(snapshot)
    await session.flush()
    for row in data["Distributor_Inventory"]:
        session.add(
            DistributorInventory(
                organization_id=org_id,
                snapshot_id=snapshot.id,
                distributor_id=distributors[str(row["Distributor_ID"]).strip()].id,
                product_pack_id=packs[str(row["SKU_ID"]).strip()].id,
                available_packs=int(row["Available_Stock_Units"]),
                stock_status=str(row["Stock_Status"]).strip(),
            )
        )
    counts["distributor_inventory"] = len(data["Distributor_Inventory"])

    # Call scenarios.
    for row in data["Call_Scenarios"]:
        code = str(row["Scenario_ID"]).strip()
        existing = await session.scalar(
            select(CallScenario).where(
                CallScenario.organization_id == org_id, CallScenario.code == code
            )
        )
        values = {
            "name": str(row["Scenario_Name"]).strip(),
            "setup_text": str(row["Retailer_Statement_or_Setup"]).strip(),
            "expected_behavior": str(row["Expected_Agent_Behaviour"]).strip(),
            "pass_criteria": str(row["Pass_Criteria"]).strip(),
            "source_import_batch_id": batch_id,
        }
        if existing is None:
            session.add(CallScenario(organization_id=org_id, code=code, **values))
        else:
            for key, value in values.items():
                setattr(existing, key, value)
        if values["expected_behavior"].rstrip().endswith(";"):
            warnings.append(f"SCENARIO_TEXT_TRUNCATED: {code} expected behaviour ends with ';'.")
    counts["call_scenarios"] = len(data["Call_Scenarios"])

    await session.flush()
    return {"counts": counts, "warnings": warnings}


async def run(args: argparse.Namespace) -> int:
    settings = get_settings()
    workbook_path = Path(args.workbook).resolve()
    if not workbook_path.exists():
        print(f"Workbook not found: {workbook_path}", file=sys.stderr)
        return 2

    raw_bytes = workbook_path.read_bytes()
    file_sha = sha256_bytes(raw_bytes)
    data, headers_by_sheet = read_sheet(workbook_path)

    engine = create_engine(settings)
    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    try:
        async with session_factory() as session:
            if args.org_slug:
                organization = await session.scalar(
                    select(Organization).where(Organization.slug == args.org_slug)
                )
            else:
                organization = await session.scalar(select(Organization).limit(1))
            if organization is None:
                print(
                    "No organisation exists. Run scripts/seed_admin.py first.",
                    file=sys.stderr,
                )
                return 2

            existing_batches = (
                await session.scalars(
                    select(ImportBatch).where(
                        ImportBatch.organization_id == organization.id,
                        ImportBatch.file_sha256 == file_sha,
                    )
                )
            ).all()
            completed = next(
                (batch for batch in existing_batches if batch.status == "completed"), None
            )
            if completed is not None and not args.force:
                print(
                    f"Workbook already imported as batch {completed.id} "
                    f"(version {completed.import_version}). Use --force for a new version."
                )
                return 0
            version = max((batch.import_version for batch in existing_batches), default=0) + 1

            batch = ImportBatch(
                organization_id=organization.id,
                source_file_name=workbook_path.name,
                source_relative_path=str(workbook_path.relative_to(REPO_ROOT)),
                file_sha256=file_sha,
                file_size_bytes=len(raw_bytes),
                import_version=version,
                source_kind="workbook_upload",
                data_classification="synthetic_test",
                status="staging",
                started_at=datetime.now().astimezone(),
            )
            session.add(batch)
            await session.flush()

            for sheet_name, records in data.items():
                for index, record in enumerate(records, start=2):
                    session.add(
                        ImportRow(
                            organization_id=organization.id,
                            import_batch_id=batch.id,
                            sheet_name=sheet_name,
                            row_number=index,
                            row_hash=sha256_json(record),
                            raw_payload=json.loads(
                                json.dumps(record, ensure_ascii=False, default=str)
                            ),
                            record_status="imported",
                        )
                    )
            batch.status = "validating"
            await session.commit()
            batch_id = batch.id
            org_id = organization.id

        async with session_factory() as session:
            batch = await session.get(ImportBatch, batch_id)
            assert batch is not None
            try:
                result = await normalize(session, org_id, batch_id, data)
                report = {
                    "file_sha256": file_sha,
                    "file_size_bytes": len(raw_bytes),
                    "import_version": version,
                    "headers_by_sheet": headers_by_sheet,
                    "expected_counts": {name: len(rows) for name, rows in data.items()},
                    "counts": result["counts"],
                    "warnings": result["warnings"],
                    "workbook_readme_discrepancy": (
                        "Workbook README states 100 inventory rows and 20 scenarios; "
                        "actual rows are 200 and 19. Actual rows were imported."
                    ),
                    "distributor_names": "missing_from_source",
                    "inventory_snapshot_date": data["Distributor_Inventory"][0]["Last_Updated"],
                    "dnc_policy": "Yes rows create active retailer suppression; no auto-removal.",
                }
                batch.status = "completed"
                batch.completed_at = datetime.now().astimezone()
                batch.report = report
                await session.commit()
            except Exception as exc:
                await session.rollback()
                batch = await session.get(ImportBatch, batch_id)
                if batch is not None:
                    batch.status = "failed"
                    batch.error_summary = str(exc)[:2000]
                    await session.commit()
                raise

        print(json.dumps({"batch_id": str(batch_id), **result}, indent=2, default=str))
        print(f"Imported {workbook_path.name} (sha256 {file_sha}) as version {version}.")
        return 0
    finally:
        await engine.dispose()


def main() -> None:
    parser = argparse.ArgumentParser(description="Import the Marico synthetic workbook")
    parser.add_argument("--workbook", default=str(WORKBOOK_PATH))
    parser.add_argument("--org-slug", default=None)
    parser.add_argument("--force", action="store_true")
    asyncio.run(run(parser.parse_args()))


if __name__ == "__main__":
    main()
