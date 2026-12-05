"""add inv_settings table for inventory preferences (VLAN prefix base)

Revision ID: 0012
Revises: 0011
Create Date: 2026-12-03 15:52:00.000000
"""

from alembic import op
import sqlalchemy as sa

revision = '0012'
down_revision = '0011'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'inv_settings',
        sa.Column('key', sa.String(80), primary_key=True),
        sa.Column('value', sa.String(255), nullable=False),
    )


def downgrade() -> None:
    op.drop_table('inv_settings')