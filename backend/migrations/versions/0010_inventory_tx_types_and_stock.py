"""restrict baseline tx_type to purchase/transfer/return and ensure Stock in IT exists

Revision ID: 0010
Revises: 0009
Create Date: 2026-12-03 14:35:00.000000
"""

from alembic import op

revision = '0010'
down_revision = '0009'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_constraint('ck_inv_transactions_type', 'inv_transactions', type_='check')
    op.create_check_constraint(
        'ck_inv_transactions_type',
        'inv_transactions',
        "tx_type IN ('purchase','transfer','return')",
    )
    op.execute(
        """
        INSERT INTO inv_departments (name, is_stock)
        SELECT 'Stock in IT', TRUE
        WHERE NOT EXISTS (
            SELECT 1 FROM inv_departments WHERE is_stock = TRUE OR LOWER(name) = 'stock in it'
        )
        """
    )


def downgrade() -> None:
    op.drop_constraint('ck_inv_transactions_type', 'inv_transactions', type_='check')
    op.create_check_constraint(
        'ck_inv_transactions_type',
        'inv_transactions',
        "tx_type IN ('opening','purchase','delivery','transfer','return','write_off')",
    )
