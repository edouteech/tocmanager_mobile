from typing import Dict, List, Optional

PLATFORM_ROLE_SUPERADMIN = "superadmin"
TENANT_ROLES = ("owner", "store_admin", "manager", "cashier")
ASSIGNABLE_TENANT_ROLES = ("store_admin", "manager", "cashier")

ROLE_PERMISSIONS: Dict[str, List[str]] = {
    "superadmin": ["platform.*"],
    "owner": ["*"],
    "merchant": ["*"],
    "store_admin": ["*"],
    "manager": [
        "sales.*",
        "products.*",
        "categories.*",
        "clients.*",
        "suppliers.*",
        "reports.view",
        "surveillance.alerts",
        "surveillance.cameras",
    ],
    "cashier": [
        "sales.create",
        "sales.view_own",
        "products.view_price",
        "clients.create",
        "clients.view",
    ],
}


OPTIONAL_MANAGER_PERMISSIONS = ("surveillance.live",)


def normalize_tenant_role(role: Optional[str]) -> str:
    """Map legacy boutique roles ('admin', 'merchant') to canonical tenant roles."""
    if not role:
        return "cashier"
    if role == "admin":
        return "store_admin"
    if role == "merchant":
        return "owner"
    return role


def get_permissions_for_role(
    role: Optional[str], custom_permissions: Optional[List[str]] = None
) -> List[str]:
    """Return effective permissions list for a platform or boutique role."""
    if role == PLATFORM_ROLE_SUPERADMIN:
        return list(ROLE_PERMISSIONS[PLATFORM_ROLE_SUPERADMIN])
    normalized = normalize_tenant_role(role)
    if normalized == "manager":
        base = list(ROLE_PERMISSIONS["manager"])
        if custom_permissions:
            for opt in OPTIONAL_MANAGER_PERMISSIONS:
                if opt in custom_permissions and opt not in base:
                    base.append(opt)
        return base
    if normalized in ROLE_PERMISSIONS:
        return list(ROLE_PERMISSIONS[normalized])
    return list(custom_permissions or [])


def resolve_user_permissions(
    role: Optional[str],
    current_permissions: Optional[List[str]] = None,
    can_view_surveillance_live: Optional[bool] = None,
) -> List[str]:
    """Build persisted permissions for a role, toggling optional manager live access safely."""
    perms = get_permissions_for_role(role, current_permissions)
    normalized = normalize_tenant_role(role)
    if normalized == "manager" and can_view_surveillance_live is not None:
        perms = [p for p in perms if p != "surveillance.live"]
        if can_view_surveillance_live:
            perms.append("surveillance.live")
    return perms


def has_surveillance_live_access(
    role: Optional[str], custom_permissions: Optional[List[str]] = None
) -> bool:
    """Return True when the boutique role or custom grants allow live camera viewing."""
    normalized = normalize_tenant_role(role)
    if normalized in ("owner", "store_admin"):
        return True
    effective = get_permissions_for_role(role, custom_permissions)
    if "*" in effective or "surveillance.live" in effective:
        return True
    return bool(custom_permissions and "surveillance.live" in custom_permissions)
