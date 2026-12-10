from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class RoleDefinition:
    code: str
    name: str
    description: str
    permissions: tuple[str, ...]


ORGANIZATION_READ = "organization.read"
USERS_READ = "users.read"
USERS_CREATE = "users.create"
AUDIT_READ = "audit.read"
OUTBOX_READ = "outbox.read"
SALES_READ = "sales.read"
SALES_WRITE = "sales.write"
ORDERS_WRITE = "orders.write"
ORDERS_CONFIRM = "orders.confirm"
VOICE_CALL = "voice.call"
SUPPRESSION_REMOVE = "suppression.remove"

PERMISSIONS: dict[str, str] = {
    ORGANIZATION_READ: "Read the current organisation",
    USERS_READ: "Read users in the current organisation",
    USERS_CREATE: "Create users in the current organisation",
    AUDIT_READ: "Read audit events in the current organisation",
    OUTBOX_READ: "Read outbox events in the current organisation",
    SALES_READ: "Read retailers, catalogue, inventory and orders",
    SALES_WRITE: "Manage sales master data and callbacks",
    ORDERS_WRITE: "Create and edit draft orders",
    ORDERS_CONFIRM: "Confirm an order on behalf of a retailer",
    VOICE_CALL: "Start a live browser voice session",
    SUPPRESSION_REMOVE: "Remove a DNC suppression with audit evidence",
}

ROLE_DEFINITIONS: dict[str, RoleDefinition] = {
    "admin": RoleDefinition(
        code="admin",
        name="Admin",
        description="Organisation administrator",
        permissions=tuple(PERMISSIONS),
    ),
    "sales_manager": RoleDefinition(
        code="sales_manager",
        name="Sales Manager",
        description="Sales management and user visibility",
        permissions=(
            ORGANIZATION_READ,
            USERS_READ,
            SALES_READ,
            SALES_WRITE,
            ORDERS_WRITE,
            ORDERS_CONFIRM,
            VOICE_CALL,
            AUDIT_READ,
        ),
    ),
    "sales_operator": RoleDefinition(
        code="sales_operator",
        name="Sales Operator",
        description="Sales operations user",
        permissions=(
            ORGANIZATION_READ,
            SALES_READ,
            ORDERS_WRITE,
            ORDERS_CONFIRM,
            VOICE_CALL,
        ),
    ),
    "distributor": RoleDefinition(
        code="distributor",
        name="Distributor",
        description="Distributor-facing user",
        permissions=(ORGANIZATION_READ, SALES_READ),
    ),
}
