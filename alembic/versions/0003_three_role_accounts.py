"""Evolve merchant_accounts to unified three-role accounts table (ADMIN/MERCHANT/CUSTOMER).

Non-destructive rename preserving all 26 existing seeded accounts and all
3.1M warehouse review records.

Revision ID: 0003_three_role_accounts
Revises: 0002_merchant_auth
Create Date: 2026-12-24
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0003_three_role_accounts"
down_revision: Union[str, Sequence[str], None] = "0002_merchant_auth"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. Rename table preserving all existing rows
    op.rename_table("merchant_accounts", "accounts")

    # 2. Align PostgreSQL sequence/constraint/index names cleanly
    op.execute("ALTER TABLE accounts RENAME CONSTRAINT merchant_accounts_pkey TO accounts_pkey;")
    op.execute("ALTER TABLE accounts RENAME CONSTRAINT uq_merchant_accounts_username TO uq_accounts_username;")
    op.execute("ALTER TABLE accounts RENAME CONSTRAINT uq_merchant_accounts_email TO uq_accounts_email;")
    op.execute("ALTER TABLE accounts RENAME CONSTRAINT fk_merchant_accounts_store_id_stores TO fk_accounts_store_id_stores;")
    op.execute("ALTER INDEX ix_merchant_accounts_store_id RENAME TO ix_accounts_store_id;")
    op.execute(
        "ALTER TABLE auth_sessions RENAME CONSTRAINT fk_auth_sessions_account_id_merchant_accounts "
        "TO fk_auth_sessions_account_id_accounts;"
    )

    # 3. Normalize existing role values to uppercase canonical values
    op.execute("UPDATE accounts SET role = UPPER(role);")

    # 4. Default new registrations to CUSTOMER
    op.alter_column(
        "accounts",
        "role",
        existing_type=sa.String(length=32),
        server_default="CUSTOMER",
        existing_nullable=False,
    )

    # 5. Enforce valid role enum and strict role-to-store scope invariants
    op.create_check_constraint(
        "valid_role",
        "accounts",
        "role IN ('ADMIN', 'MERCHANT', 'CUSTOMER')",
    )
    op.create_check_constraint(
        "role_store_scope",
        "accounts",
        "(role = 'MERCHANT' AND store_id IS NOT NULL) "
        "OR (role IN ('ADMIN', 'CUSTOMER') AND store_id IS NULL)",
    )
    op.create_index("ix_accounts_role", "accounts", ["role"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_accounts_role", table_name="accounts")
    op.drop_constraint(op.f("ck_accounts_role_store_scope"), "accounts", type_="check")
    op.drop_constraint(op.f("ck_accounts_valid_role"), "accounts", type_="check")

    op.execute("DELETE FROM accounts WHERE role = 'CUSTOMER';")
    op.execute("UPDATE accounts SET role = LOWER(role);")

    op.alter_column(
        "accounts",
        "role",
        existing_type=sa.String(length=32),
        server_default="merchant",
        existing_nullable=False,
    )

    op.execute(
        "ALTER TABLE auth_sessions RENAME CONSTRAINT fk_auth_sessions_account_id_accounts "
        "TO fk_auth_sessions_account_id_merchant_accounts;"
    )
    op.execute("ALTER INDEX ix_accounts_store_id RENAME TO ix_merchant_accounts_store_id;")
    op.execute("ALTER TABLE accounts RENAME CONSTRAINT fk_accounts_store_id_stores TO fk_merchant_accounts_store_id_stores;")
    op.execute("ALTER TABLE accounts RENAME CONSTRAINT uq_accounts_email TO uq_merchant_accounts_email;")
    op.execute("ALTER TABLE accounts RENAME CONSTRAINT uq_accounts_username TO uq_merchant_accounts_username;")
    op.execute("ALTER TABLE accounts RENAME CONSTRAINT accounts_pkey TO merchant_accounts_pkey;")
    op.rename_table("accounts", "merchant_accounts")
