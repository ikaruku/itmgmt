"""drop ad_config table (AD settings moved entirely to backend/.env)

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-02 07:50:00.000000
"""

from alembic import op
import sqlalchemy as sa

revision = '0003'
down_revision = '0002'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_table('ad_config')


def downgrade() -> None:
    op.create_table(
        'ad_config',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('data', sa.Text(), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.PrimaryKeyConstraint('id'),
    )
