from __future__ import annotations

from datetime import date, datetime, time
from decimal import Decimal
from uuid import UUID

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    Time,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.db.mixins import TenantMixin, TimestampMixin, UUIDPrimaryKeyMixin


class ImportBatch(Base, UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin):
    """One workbook import attempt.

    The prototype keeps normalized provenance and the raw staged rows. Import
    issues are written into the JSON report to keep the schema small.
    """

    __tablename__ = "import_batches"
    __table_args__ = (
        UniqueConstraint(
            "organization_id",
            "file_sha256",
            "import_version",
            name="uq_import_batches_org_sha_version",
        ),
        Index("ix_import_batches_org_status", "organization_id", "status", "created_at"),
    )

    source_file_name: Mapped[str] = mapped_column(String(255), nullable=False)
    source_relative_path: Mapped[str] = mapped_column(String(500), nullable=False)
    file_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    import_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    source_kind: Mapped[str] = mapped_column(String(40), nullable=False, default="workbook_upload")
    data_classification: Mapped[str] = mapped_column(
        String(40), nullable=False, default="synthetic_test"
    )
    status: Mapped[str] = mapped_column(String(40), nullable=False, default="received")
    blocked_reason: Mapped[str | None] = mapped_column(String(200))
    report: Mapped[dict[str, object] | None] = mapped_column(JSONB)
    error_summary: Mapped[str | None] = mapped_column(Text)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_by_user_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )


class ImportRow(Base, UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin):
    __tablename__ = "import_rows"
    __table_args__ = (
        UniqueConstraint(
            "import_batch_id",
            "sheet_name",
            "row_number",
            name="uq_import_rows_batch_sheet_row",
        ),
        Index("ix_import_rows_batch_sheet", "import_batch_id", "sheet_name"),
    )

    import_batch_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("import_batches.id", ondelete="RESTRICT"),
        nullable=False,
    )
    sheet_name: Mapped[str] = mapped_column(String(100), nullable=False)
    row_number: Mapped[int] = mapped_column(Integer, nullable=False)
    row_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    raw_payload: Mapped[dict[str, object]] = mapped_column(JSONB, nullable=False)
    record_status: Mapped[str] = mapped_column(String(30), nullable=False, default="staged")


class Distributor(Base, UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin):
    """Distributor registry.

    The supplied workbook has only codes D001-D010 and no authoritative names.
    The prototype therefore stores a null name and an explicit name_status
    instead of inventing a business name.
    """

    __tablename__ = "distributors"
    __table_args__ = (UniqueConstraint("organization_id", "code", name="uq_distributors_org_code"),)

    code: Mapped[str] = mapped_column(String(40), nullable=False)
    name: Mapped[str | None] = mapped_column(String(200))
    name_source: Mapped[str | None] = mapped_column(String(200))
    name_status: Mapped[str] = mapped_column(
        String(40), nullable=False, default="pending_authoritative_source"
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("true")
    )
    deactivated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    deactivation_reason: Mapped[str | None] = mapped_column(String(500))
    source_import_batch_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("import_batches.id", ondelete="SET NULL")
    )

    retailers: Mapped[list[Retailer]] = relationship(back_populates="distributor")


class Retailer(Base, UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin):
    __tablename__ = "retailers"
    __table_args__ = (
        UniqueConstraint("organization_id", "code", name="uq_retailers_org_code"),
        Index("ix_retailers_org_distributor", "organization_id", "distributor_id"),
        Index("ix_retailers_org_location", "organization_id", "city", "state"),
    )

    code: Mapped[str] = mapped_column(String(40), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    city: Mapped[str] = mapped_column(String(100), nullable=False)
    state: Mapped[str] = mapped_column(String(100), nullable=False)
    language_label: Mapped[str] = mapped_column(String(50), nullable=False)
    language_code: Mapped[str | None] = mapped_column(String(20))
    outlet_type: Mapped[str] = mapped_column(String(80), nullable=False)
    segment: Mapped[str] = mapped_column(String(80), nullable=False)
    verification_status: Mapped[str] = mapped_column(
        String(30), nullable=False, default="verified", server_default=text("'verified'")
    )
    estimated_monthly_sales_inr: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    distributor_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("distributors.id", ondelete="RESTRICT")
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("true")
    )
    source_import_batch_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("import_batches.id", ondelete="SET NULL")
    )

    distributor: Mapped[Distributor | None] = relationship(back_populates="retailers")
    contacts: Mapped[list[RetailerContact]] = relationship(back_populates="retailer")
    preference: Mapped[RetailerPreference | None] = relationship(
        back_populates="retailer", uselist=False
    )


class RetailerContact(Base, UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin):
    __tablename__ = "retailer_contacts"
    __table_args__ = (
        UniqueConstraint(
            "organization_id",
            "synthetic_contact_id",
            name="uq_retailer_contacts_org_synthetic_id",
        ),
        Index("ix_retailer_contacts_org_retailer", "organization_id", "retailer_id"),
    )

    retailer_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("retailers.id", ondelete="RESTRICT"), nullable=False
    )
    synthetic_contact_id: Mapped[str] = mapped_column(String(40), nullable=False)
    phone_e164: Mapped[str | None] = mapped_column(String(20))
    is_primary: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("true")
    )
    is_synthetic: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("true")
    )

    retailer: Mapped[Retailer] = relationship(back_populates="contacts")


class RetailerPreference(Base, UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin):
    __tablename__ = "retailer_preferences"
    __table_args__ = (
        UniqueConstraint(
            "organization_id", "retailer_id", name="uq_retailer_preferences_org_retailer"
        ),
        CheckConstraint(
            "calling_window_start IS NULL OR calling_window_end IS NULL "
            "OR calling_window_end > calling_window_start",
            name="ck_retailer_preferences_window_order",
        ),
    )

    retailer_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("retailers.id", ondelete="RESTRICT"), nullable=False
    )
    calling_window_label: Mapped[str] = mapped_column(String(40), nullable=False)
    calling_window_start: Mapped[time | None] = mapped_column(Time)
    calling_window_end: Mapped[time | None] = mapped_column(Time)
    preferred_brands_text: Mapped[str] = mapped_column(Text, nullable=False)
    purchase_frequency_days: Mapped[int] = mapped_column(Integer, nullable=False)
    typical_order_value_inr: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    cross_sell_opportunity: Mapped[str] = mapped_column(Text, nullable=False)
    do_not_call_flag: Mapped[bool] = mapped_column(Boolean, nullable=False)
    source_import_batch_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("import_batches.id", ondelete="SET NULL")
    )

    retailer: Mapped[Retailer] = relationship(back_populates="preference")


class Brand(Base, UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin):
    __tablename__ = "brands"
    __table_args__ = (UniqueConstraint("organization_id", "name", name="uq_brands_org_name"),)

    name: Mapped[str] = mapped_column(String(100), nullable=False)
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("true")
    )

    products: Mapped[list[Product]] = relationship(back_populates="brand")


class Product(Base, UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin):
    __tablename__ = "products"
    __table_args__ = (
        UniqueConstraint("organization_id", "brand_id", "name", name="uq_products_org_brand_name"),
    )

    brand_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("brands.id", ondelete="RESTRICT"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    category_name: Mapped[str] = mapped_column(String(100), nullable=False)
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("true")
    )
    source_import_batch_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("import_batches.id", ondelete="SET NULL")
    )

    brand: Mapped[Brand] = relationship(back_populates="products")
    packs: Mapped[list[ProductPack]] = relationship(back_populates="product")


class ProductPack(Base, UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin):
    """Sellable SKU/pack variant.

    Quantity everywhere is a count of sellable packs. No pack conversion is
    stored or inferred.
    """

    __tablename__ = "product_packs"
    __table_args__ = (
        UniqueConstraint("organization_id", "sku_code", name="uq_product_packs_org_sku"),
        Index("ix_product_packs_org_product", "organization_id", "product_id"),
        CheckConstraint("moq_packs >= 1", name="ck_product_packs_moq_positive"),
        CheckConstraint("mrp_inr >= 0", name="ck_product_packs_mrp_non_negative"),
        CheckConstraint(
            "distributor_billing_price_inr >= 0",
            name="ck_product_packs_billing_non_negative",
        ),
    )

    product_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("products.id", ondelete="RESTRICT"), nullable=False
    )
    sku_code: Mapped[str] = mapped_column(String(40), nullable=False)
    pack_size_label: Mapped[str] = mapped_column(String(60), nullable=False)
    pack_size_value: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    pack_size_unit: Mapped[str | None] = mapped_column(String(10))
    selling_unit_label: Mapped[str] = mapped_column(String(60), nullable=False)
    moq_packs: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    mrp_inr: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    distributor_billing_price_inr: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    price_scope: Mapped[str] = mapped_column(String(40), nullable=False, default="sku_global")
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("true")
    )
    source_import_batch_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("import_batches.id", ondelete="SET NULL")
    )

    product: Mapped[Product] = relationship(back_populates="packs")


class PurchaseHistory(Base, UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin):
    __tablename__ = "purchase_history"
    __table_args__ = (
        UniqueConstraint("organization_id", "transaction_code", name="uq_purchase_history_org_txn"),
        Index(
            "ix_purchase_history_org_retailer_date",
            "organization_id",
            "retailer_id",
            "order_date",
        ),
        Index(
            "ix_purchase_history_org_pack_date",
            "organization_id",
            "product_pack_id",
            "order_date",
        ),
    )

    transaction_code: Mapped[str] = mapped_column(String(40), nullable=False)
    retailer_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("retailers.id", ondelete="RESTRICT"), nullable=False
    )
    product_pack_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("product_packs.id", ondelete="RESTRICT"), nullable=False
    )
    order_date: Mapped[date] = mapped_column(Date, nullable=False)
    last_order_packs: Mapped[int] = mapped_column(Integer, nullable=False)
    previous_order_packs: Mapped[int] = mapped_column(Integer, nullable=False)
    average_monthly_packs: Mapped[Decimal] = mapped_column(Numeric(12, 3), nullable=False)
    reported_days_since_last_order: Mapped[int] = mapped_column(Integer, nullable=False)
    snapshot_reference_date: Mapped[date] = mapped_column(Date, nullable=False)
    source_import_batch_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("import_batches.id", ondelete="SET NULL")
    )


class InventorySnapshot(Base, UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin):
    __tablename__ = "inventory_snapshots"
    __table_args__ = (
        UniqueConstraint(
            "organization_id", "import_batch_id", name="uq_inventory_snapshots_org_import"
        ),
        Index(
            "ix_inventory_snapshots_org_date",
            "organization_id",
            "snapshot_date",
            "observed_at",
        ),
    )

    snapshot_date: Mapped[date] = mapped_column(Date, nullable=False)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    source_kind: Mapped[str] = mapped_column(String(40), nullable=False, default="workbook_test")
    source_system: Mapped[str] = mapped_column(String(120), nullable=False)
    data_classification: Mapped[str] = mapped_column(
        String(40), nullable=False, default="synthetic_test"
    )
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="completed")
    notes: Mapped[str | None] = mapped_column(Text)
    import_batch_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("import_batches.id", ondelete="RESTRICT"),
        nullable=False,
    )

    lines: Mapped[list[DistributorInventory]] = relationship(back_populates="snapshot")


class DistributorInventory(Base, UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin):
    __tablename__ = "distributor_inventory"
    __table_args__ = (
        UniqueConstraint(
            "snapshot_id",
            "distributor_id",
            "product_pack_id",
            name="uq_distributor_inventory_snapshot_distributor_pack",
        ),
        Index(
            "ix_distributor_inventory_snapshot_distributor",
            "snapshot_id",
            "distributor_id",
        ),
        Index(
            "ix_distributor_inventory_snapshot_pack",
            "snapshot_id",
            "product_pack_id",
        ),
        CheckConstraint("available_packs >= 0", name="ck_distributor_inventory_packs_non_negative"),
    )

    snapshot_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("inventory_snapshots.id", ondelete="RESTRICT"),
        nullable=False,
    )
    distributor_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("distributors.id", ondelete="RESTRICT"), nullable=False
    )
    product_pack_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("product_packs.id", ondelete="RESTRICT"), nullable=False
    )
    available_packs: Mapped[int] = mapped_column(Integer, nullable=False)
    stock_status: Mapped[str] = mapped_column(String(30), nullable=False)

    snapshot: Mapped[InventorySnapshot] = relationship(back_populates="lines")


class SuppressionEntry(Base, UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin):
    __tablename__ = "suppression_entries"
    __table_args__ = (
        Index(
            "ix_suppression_entries_org_retailer_active",
            "organization_id",
            "retailer_id",
            "is_active",
        ),
        CheckConstraint(
            "is_active = false OR removed_at IS NULL",
            name="ck_suppression_entries_active_not_removed",
        ),
        CheckConstraint(
            "is_active = true OR (removed_at IS NOT NULL AND removal_reason IS NOT NULL)",
            name="ck_suppression_entries_removed_has_evidence",
        ),
    )

    scope: Mapped[str] = mapped_column(String(20), nullable=False, default="retailer")
    retailer_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("retailers.id", ondelete="RESTRICT")
    )
    phone_hash: Mapped[str | None] = mapped_column(String(64))
    reason: Mapped[str] = mapped_column(String(40), nullable=False)
    source: Mapped[str] = mapped_column(String(80), nullable=False)
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("true")
    )
    effective_from: Mapped[date | None] = mapped_column(Date)
    effective_to: Mapped[date | None] = mapped_column(Date)
    removed_by_user_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    removed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    removal_reason: Mapped[str | None] = mapped_column(String(500))
    source_import_batch_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("import_batches.id", ondelete="SET NULL")
    )


class CallScenario(Base, UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin):
    __tablename__ = "call_scenarios"
    __table_args__ = (
        UniqueConstraint("organization_id", "code", name="uq_call_scenarios_org_code"),
    )

    code: Mapped[str] = mapped_column(String(40), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    setup_text: Mapped[str] = mapped_column(Text, nullable=False)
    expected_behavior: Mapped[str] = mapped_column(Text, nullable=False)
    pass_criteria: Mapped[str] = mapped_column(Text, nullable=False)
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("true")
    )
    source_import_batch_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("import_batches.id", ondelete="SET NULL")
    )


class CallSession(Base, UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin):
    __tablename__ = "call_sessions"
    __table_args__ = (
        Index("ix_call_sessions_org_retailer", "organization_id", "retailer_id", "started_at"),
        Index("ix_call_sessions_provider_call_sid", "provider_call_sid", unique=True),
    )

    retailer_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("retailers.id", ondelete="RESTRICT"), nullable=False
    )
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="active")
    channel: Mapped[str] = mapped_column(String(40), nullable=False, default="browser_voice")
    language_code: Mapped[str] = mapped_column(String(20), nullable=False)
    greeting_text: Mapped[str | None] = mapped_column(Text)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    outcome: Mapped[str | None] = mapped_column(String(60))
    transcript: Mapped[list[dict[str, object]]] = mapped_column(
        JSONB, nullable=False, default=list, server_default=text("'[]'::jsonb")
    )
    metrics: Mapped[dict[str, object]] = mapped_column(
        JSONB, nullable=False, default=dict, server_default=text("'{}'::jsonb")
    )
    created_by_user_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    agent_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("agents.id", ondelete="SET NULL")
    )
    provider_call_sid: Mapped[str | None] = mapped_column(String(64))
    direction: Mapped[str] = mapped_column(
        String(20), nullable=False, default="inbound", server_default=text("'inbound'")
    )
    consent_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("call_consents.id", ondelete="SET NULL")
    )
    test_call: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )


class Order(Base, UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin):
    __tablename__ = "orders"
    __table_args__ = (
        UniqueConstraint("organization_id", "order_number", name="uq_orders_org_number"),
        Index("ix_orders_org_retailer", "organization_id", "retailer_id", "created_at"),
        CheckConstraint("subtotal_inr >= 0", name="ck_orders_subtotal_non_negative"),
    )

    order_number: Mapped[str] = mapped_column(String(40), nullable=False)
    retailer_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("retailers.id", ondelete="RESTRICT"), nullable=False
    )
    distributor_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("distributors.id", ondelete="RESTRICT"), nullable=False
    )
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="draft")
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="INR")
    subtotal_inr: Mapped[Decimal] = mapped_column(
        Numeric(14, 2), nullable=False, default=Decimal("0")
    )
    tax_status: Mapped[str] = mapped_column(String(30), nullable=False, default="unresolved")
    tax_amount_inr: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    total_inr: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False, default=Decimal("0"))
    confirmation_text: Mapped[str | None] = mapped_column(Text)
    summary_hash: Mapped[str | None] = mapped_column(String(64))
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    source: Mapped[str] = mapped_column(String(40), nullable=False, default="voice_browser")
    call_session_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("call_sessions.id", ondelete="SET NULL")
    )
    created_by_user_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )

    items: Mapped[list[OrderItem]] = relationship(
        back_populates="order", cascade="all, delete-orphan", lazy="selectin"
    )
    retailer: Mapped[Retailer] = relationship()
    distributor: Mapped[Distributor] = relationship()


class OrderItem(Base, UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin):
    __tablename__ = "order_items"
    __table_args__ = (
        UniqueConstraint("order_id", "product_pack_id", name="uq_order_items_order_pack"),
        CheckConstraint("quantity_packs >= 1", name="ck_order_items_quantity_positive"),
        CheckConstraint("unit_price_inr >= 0", name="ck_order_items_price_non_negative"),
    )

    order_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("orders.id", ondelete="CASCADE"), nullable=False
    )
    product_pack_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("product_packs.id", ondelete="RESTRICT"), nullable=False
    )
    quantity_packs: Mapped[int] = mapped_column(Integer, nullable=False)
    unit_price_inr: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    line_total_inr: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)

    order: Mapped[Order] = relationship(back_populates="items")


class Callback(Base, UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin):
    __tablename__ = "callbacks"
    __table_args__ = (
        Index("ix_callbacks_org_status", "organization_id", "status", "created_at"),
        Index("ix_callbacks_org_due", "organization_id", "status", "due_at"),
    )

    retailer_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("retailers.id", ondelete="RESTRICT"), nullable=False
    )
    call_session_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("call_sessions.id", ondelete="SET NULL")
    )
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    requested_for: Mapped[str | None] = mapped_column(String(120))
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="open")
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    priority: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    assigned_agent_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("agents.id", ondelete="SET NULL")
    )
    last_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Complaint(Base, UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin):
    __tablename__ = "complaints"

    retailer_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("retailers.id", ondelete="RESTRICT"), nullable=False
    )
    call_session_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("call_sessions.id", ondelete="SET NULL")
    )
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="open")


class Campaign(Base, UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin):
    """A named browser-dialer queue.

    A campaign is an audience and progress tracker, not a PSTN autodialer. A
    call session is still started explicitly from the operator console.
    """

    __tablename__ = "campaigns"
    __table_args__ = (Index("ix_campaigns_org_status", "organization_id", "status"),)

    name: Mapped[str] = mapped_column(String(120), nullable=False)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="draft", server_default=text("'draft'")
    )
    channel: Mapped[str] = mapped_column(
        String(30), nullable=False, default="browser_voice", server_default=text("'browser_voice'")
    )
    notes: Mapped[str | None] = mapped_column(Text)
    created_by_user_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    members: Mapped[list[CampaignMember]] = relationship(
        back_populates="campaign", cascade="all, delete-orphan"
    )


class CampaignMember(Base, UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin):
    __tablename__ = "campaign_members"
    __table_args__ = (
        UniqueConstraint(
            "campaign_id", "retailer_id", name="uq_campaign_members_campaign_retailer"
        ),
        Index("ix_campaign_members_campaign_status", "campaign_id", "status", "position"),
    )

    campaign_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("campaigns.id", ondelete="CASCADE"), nullable=False
    )
    retailer_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("retailers.id", ondelete="RESTRICT"), nullable=False
    )
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="queued", server_default=text("'queued'")
    )
    call_session_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("call_sessions.id", ondelete="SET NULL")
    )
    called_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    outcome: Mapped[str | None] = mapped_column(String(40))

    campaign: Mapped[Campaign] = relationship(back_populates="members")
    retailer: Mapped[Retailer] = relationship()


class Agent(Base, UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin):
    __tablename__ = "agents"
    __table_args__ = (
        UniqueConstraint("organization_id", "code", name="uq_agents_org_code"),
        Index("ix_agents_org_status", "organization_id", "status"),
    )

    code: Mapped[str] = mapped_column(String(40), nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    language_codes: Mapped[str] = mapped_column(String(200), nullable=False, default="hi-IN,en-IN")
    max_concurrent_calls: Mapped[int] = mapped_column(Integer, nullable=False, default=10)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="active", server_default=text("'active'")
    )
    last_assigned_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class TelephonyNumber(Base, UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin):
    """A DID the organisation already owns, linked to an agent profile.

    Registering a number does not purchase it. The provider webhook routes an
    inbound call on this number to the media bridge.
    """

    __tablename__ = "telephony_numbers"
    __table_args__ = (
        UniqueConstraint("provider", "phone_e164", name="uq_telephony_numbers_provider_phone"),
        Index("ix_telephony_numbers_org_status", "organization_id", "status"),
    )

    provider: Mapped[str] = mapped_column(String(30), nullable=False, default="twilio")
    phone_e164: Mapped[str] = mapped_column(String(24), nullable=False)
    label: Mapped[str] = mapped_column(String(120), nullable=False)
    agent_name: Mapped[str] = mapped_column(String(120), nullable=False, default="Riya")
    language_code: Mapped[str] = mapped_column(String(20), nullable=False, default="hi-IN")
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="active", server_default=text("'active'")
    )
    inbound_enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("true")
    )
    provider_number_sid: Mapped[str | None] = mapped_column(String(64))
    notes: Mapped[str | None] = mapped_column(Text)
    agent_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("agents.id", ondelete="SET NULL")
    )
    outbound_enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("true")
    )


class CallConsent(Base, UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin):
    """Explicit consent to call one retailer phone number.

    A callback request is consent for that callback, not a blanket campaign
    opt-in. The source and evidence fields make the difference auditable.
    """

    __tablename__ = "call_consents"
    __table_args__ = (
        UniqueConstraint(
            "organization_id",
            "retailer_id",
            "phone_e164",
            name="uq_call_consents_org_retailer_phone",
        ),
        Index("ix_call_consents_org_status", "organization_id", "status"),
    )

    retailer_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("retailers.id", ondelete="RESTRICT"), nullable=False
    )
    phone_e164: Mapped[str] = mapped_column(String(20), nullable=False)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="granted", server_default=text("'granted'")
    )
    source: Mapped[str] = mapped_column(String(40), nullable=False)
    evidence: Mapped[str | None] = mapped_column(Text)
    granted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_by_user_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )


class OutboundAttempt(Base, UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin):
    __tablename__ = "outbound_attempts"
    __table_args__ = (
        Index("ix_outbound_attempts_org_created", "organization_id", "created_at"),
        Index("ix_outbound_attempts_session", "call_session_id"),
    )

    retailer_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("retailers.id", ondelete="RESTRICT"), nullable=False
    )
    call_session_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("call_sessions.id", ondelete="SET NULL")
    )
    callback_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("callbacks.id", ondelete="SET NULL")
    )
    campaign_member_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("campaign_members.id", ondelete="SET NULL")
    )
    phone_e164: Mapped[str] = mapped_column(String(20), nullable=False)
    provider_call_sid: Mapped[str | None] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="queued", server_default=text("'queued'")
    )
    error_code: Mapped[str | None] = mapped_column(String(20))
    error_message: Mapped[str | None] = mapped_column(Text)
    attempt_number: Mapped[int] = mapped_column(
        Integer, nullable=False, default=1, server_default=text("1")
    )
