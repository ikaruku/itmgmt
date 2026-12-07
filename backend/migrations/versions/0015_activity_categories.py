"""add activity_categories table, category_id on activities, and default categories

Revision ID: 0015
Revises: 0014
Create Date: 2026-12-05 20:45:00.000000
"""

from alembic import op
import sqlalchemy as sa

revision = '0015'
down_revision = '0014'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'activity_categories',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('name', sa.String(80), nullable=False),
    )
    op.create_index('ix_activity_categories_name', 'activity_categories', ['name'], unique=True)

    op.add_column(
        'activities',
        sa.Column('category_id', sa.Integer(), sa.ForeignKey('activity_categories.id', ondelete='RESTRICT'), nullable=True),
    )
    op.create_index('ix_activities_category_id', 'activities', ['category_id'])

    for name in ('Support User', 'Monthly', 'Troubleshooting'):
        op.execute(
            f"INSERT INTO activity_categories (name) SELECT '{name}' "
            f"WHERE NOT EXISTS (SELECT 1 FROM activity_categories WHERE LOWER(name) = LOWER('{name}'))"
        )


def downgrade() -> None:
    op.drop_index('ix_activities_category_id', table_name='activities')
    op.drop_column('activities', 'category_id')
    op.drop_table('activity_categories')