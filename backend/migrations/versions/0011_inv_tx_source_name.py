"""add source_name column to inv_transactions for manual Purchase source/vendor

Revision ID: 0011
Revises: 0010
Create Date: 2026-12-03 15:45:00.000000
"""

from alembic import op
import sqlalchemy as sa

revision = '0011'
down_revision = '0010'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('inv_transactions', sa.Column('source_name', sa.String(160), nullable=True))


def downgrade() -> None:
    op.drop_column('inv_transactions', 'source_name')
