"""add default_value column to inv_category_fields

Revision ID: 0013
Revises: 0012
Create Date: 2026-12-04 16:40:00.000000
"""

from alembic import op
import sqlalchemy as sa

revision = '0013'
down_revision = '0012'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('inv_category_fields', sa.Column('default_value', sa.String(255), nullable=True))


def downgrade() -> None:
    op.drop_column('inv_category_fields', 'default_value')