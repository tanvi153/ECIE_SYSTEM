#!/usr/bin/env python3
"""
CLI Seeder for E-CIE Merchant & Admin Accounts.

Reads passwords exclusively from environment variables (`SEED_ADMIN_PASSWORD`,
`SEED_MERCHANT_PASSWORD`) or interactive `getpass` prompts — never hardcoded.

Usage:
    # Seed 1 admin + 25 flagship merchant accounts (interactive prompt or env vars)
    SEED_ADMIN_PASSWORD='...' SEED_MERCHANT_PASSWORD='...' python scripts/seed_merchants.py --all-stores
"""

import argparse
import csv
import getpass
import os
import re
import sys
from pathlib import Path
from typing import List, Tuple

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.core.security import hash_password
from app.db.models import MerchantAccount, Store
from app.db.session import session_scope

SELLER_CATALOG_CSV = PROJECT_ROOT / "data" / "seller_catalog_performance.csv"


def _slugify(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", name.strip().lower()).strip("_")


def _load_flagship_stores() -> List[Tuple[int, str]]:
    if not SELLER_CATALOG_CSV.exists():
        raise FileNotFoundError(f"Catalog snapshot not found at {SELLER_CATALOG_CSV}")
    stores = set()
    with open(SELLER_CATALOG_CSV, "r", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            stores.add((int(row["store_id"]), row["store_name"].strip()))
    return sorted(stores, key=lambda item: item[0])


def _get_password(env_var: str, prompt_label: str) -> str:
    val = os.getenv(env_var, "")
    if not val:
        val = getpass.getpass(f"{prompt_label}: ")
    if len(val) < 8:
        raise ValueError(f"{env_var} must be at least 8 characters.")
    return val


def upsert_account(
    session,
    *,
    username: str,
    email: str,
    full_name: str,
    password: str,
    role: str,
    store_id: int | None,
) -> str:
    existing = session.query(MerchantAccount).filter_by(username=username).first()
    if existing:
        return "skipped"
    session.add(
        MerchantAccount(
            username=username,
            email=email,
            full_name=full_name,
            password_hash=hash_password(password),
            role=role,
            store_id=store_id,
            is_active=True,
        )
    )
    return "created"


def main() -> int:
    parser = argparse.ArgumentParser(description="Seed E-CIE merchant/admin accounts safely.")
    parser.add_argument("--admin-only", action="store_true", help="Seed only the platform admin account.")
    parser.add_argument("--all-stores", action="store_true", help="Seed accounts for all 25 flagship stores.")
    parser.add_argument("--admin-username", default="admin", help="Admin username (default: admin).")
    parser.add_argument("--admin-email", default="admin@ecie.local", help="Admin email.")
    args = parser.parse_args()

    admin_pwd = _get_password("SEED_ADMIN_PASSWORD", "Enter password for admin account")
    merchant_pwd = None
    if not args.admin_only:
        merchant_pwd = _get_password("SEED_MERCHANT_PASSWORD", "Enter initial password for merchant accounts")

    stores = _load_flagship_stores() if args.all_stores else _load_flagship_stores()[:1]

    created = 0
    skipped = 0
    with session_scope() as session:
        # Ensure admin
        status = upsert_account(
            session,
            username=args.admin_username.lower(),
            email=args.admin_email.lower(),
            full_name="Platform Administrator",
            password=admin_pwd,
            role="ADMIN",
            store_id=None,
        )
        created += status == "created"
        skipped += status == "skipped"

        if not args.admin_only and merchant_pwd is not None:
            for store_id, store_name in stores:
                store_exists = session.query(Store.store_id).filter_by(store_id=store_id).first()
                if not store_exists:
                    print(f"[!] Skipping store_id={store_id} ({store_name}): not present in `stores` table.")
                    continue
                slug = _slugify(store_name)
                status = upsert_account(
                    session,
                    username=slug,
                    email=f"{slug}@merchant.ecie.local",
                    full_name=f"{store_name} Manager",
                    password=merchant_pwd,
                    role="MERCHANT",
                    store_id=store_id,
                )
                created += status == "created"
                skipped += status == "skipped"

    print(f"Seed complete: created={created}, skipped={skipped} (existing accounts preserved).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
