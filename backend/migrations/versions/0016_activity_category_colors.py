"""add color to activity_categories

Revision ID: 0016
Revises: 0015
Create Date: 2026-12-05 21:00:00.000000
"""

from alembic import op
import sqlalchemy as sa

revision = '0016'
down_revision = '0015'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        'activity_categories',
        sa.Column('color', sa.String(20), nullable=False, server_default='green'),
    )
    for name, color in (('Support User', 'green'), ('Monthly', 'blue'), ('Troubleshooting', 'amber')):
        op.execute(f"UPDATE activity_categories SET color = '{color}' WHERE LOWER(name) = LOWER('{name}')")


def downgrade() -> None:
    op.drop_column('activity_categories', 'color')
