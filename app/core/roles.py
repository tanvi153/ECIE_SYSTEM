"""
Canonical Three-Role RBAC Definitions for E-CIE.

Unified roles across authentication, API authorization, and portal routing:
    - ADMIN:    Platform administrator (all 25 monitored brands, no merchant AI tools)
    - MERCHANT: Storefront manager (locked to own assigned store_id)
    - CUSTOMER: Individual shopper (product discovery, review analysis, Hero alternatives)
"""

from enum import Enum


class UserRole(str, Enum):
    ADMIN = "ADMIN"
    MERCHANT = "MERCHANT"
    CUSTOMER = "CUSTOMER"


VALID_ROLES = frozenset(role.value for role in UserRole)

# Current landing pages (updated to /admin/dashboard, /merchant/dashboard, /customer/home
# as each portal UI is introduced in Phases D–F).
ROLE_HOME_MAP = {
    UserRole.ADMIN.value: "/admin/dashboard",
    UserRole.MERCHANT.value: "/merchant/dashboard",
    UserRole.CUSTOMER.value: "/customer/home",
}


def normalize_role(raw_role: str | UserRole) -> str:
    """Normalizes role string to canonical uppercase value."""
    value = raw_role.value if isinstance(raw_role, UserRole) else str(raw_role)
    normalized = value.strip().upper()
    if normalized not in VALID_ROLES:
        raise ValueError(f"Invalid role '{raw_role}'. Expected one of: {sorted(VALID_ROLES)}")
    return normalized


def home_path_for_role(role: str | UserRole) -> str:
    """Returns the default post-login landing path for the given role."""
    normalized = normalize_role(role)
    return ROLE_HOME_MAP[normalized]
