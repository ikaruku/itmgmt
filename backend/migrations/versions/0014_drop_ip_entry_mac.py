"""drop unused mac column from inv_ip_entries

Revision ID: 0014
Revises: 0013
Create Date: 2026-12-04 17:25:00.000000
"""

from alembic import op
import sqlalchemy as sa

revision = '0014'
down_revision = '0013'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_column('inv_ip_entries', 'mac')


def downgrade() -> None:
    op.add_column('inv_ip_entries', sa.Column('mac', sa.String(60), nullable=True))