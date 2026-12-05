"""asset inventory: master data, category fields, baseline transactions + files, assets, manual IP entries

Revision ID: 0009
Revises: 0008
Create Date: 2026-12-03 14:00:00.000000
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '0009'
down_revision = '0008'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'inv_departments',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('name', sa.String(160), nullable=False),
        sa.Column('is_stock', sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.create_index('ix_inv_departments_name', 'inv_departments', ['name'], unique=True)

    op.create_table(
        'inv_categories',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('name', sa.String(100), nullable=False),
    )
    op.create_index('ix_inv_categories_name', 'inv_categories', ['name'], unique=True)

    op.create_table(
        'inv_category_fields',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('category_id', sa.Integer(), sa.ForeignKey('inv_categories.id', ondelete='CASCADE'), nullable=False),
        sa.Column('key', sa.String(40), nullable=False),
        sa.Column('label', sa.String(80), nullable=False),
        sa.Column('field_type', sa.String(20), nullable=False, server_default='text'),
        sa.Column('unit', sa.String(20), nullable=True),
        sa.Column('options', postgresql.JSONB(), nullable=True),
        sa.Column('is_required', sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column('sort_order', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('is_active', sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.UniqueConstraint('category_id', 'key', name='uq_inv_category_field_key'),
        sa.CheckConstraint("field_type IN ('text','number','select','date')", name='ck_inv_category_fields_type'),
    )
    op.create_index('ix_inv_category_fields_category_id', 'inv_category_fields', ['category_id'])

    op.create_table(
        'inv_models',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('name', sa.String(240), nullable=False),
        sa.Column('category_id', sa.Integer(), sa.ForeignKey('inv_categories.id', ondelete='RESTRICT'), nullable=True),
    )
    op.create_index('ix_inv_models_name', 'inv_models', ['name'], unique=True)
    op.create_index('ix_inv_models_category_id', 'inv_models', ['category_id'])

    op.create_table(
        'inv_vlans',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('name', sa.String(80), nullable=False),
        sa.Column('vlan_no', sa.String(20), nullable=True),
        sa.Column('prefix', sa.String(20), nullable=True, unique=True),
        sa.Column('note', sa.Text(), nullable=True),
    )
    op.create_index('ix_inv_vlans_name', 'inv_vlans', ['name'], unique=True)

    op.create_table(
        'inv_transactions',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('tx_date', sa.Date(), nullable=False),
        sa.Column('tx_type', sa.String(20), nullable=False, server_default='transfer'),
        sa.Column('from_dept_id', sa.Integer(), sa.ForeignKey('inv_departments.id', ondelete='RESTRICT'), nullable=True),
        sa.Column('to_dept_id', sa.Integer(), sa.ForeignKey('inv_departments.id', ondelete='RESTRICT'), nullable=True),
        sa.Column('model_id', sa.Integer(), sa.ForeignKey('inv_models.id', ondelete='RESTRICT'), nullable=False),
        sa.Column('qty', sa.Integer(), nullable=False, server_default='1'),
        sa.Column('reference', sa.String(120), nullable=True),
        sa.Column('notes', sa.Text(), nullable=True),
        sa.Column('created_by', sa.Integer(), sa.ForeignKey('users.id', ondelete='SET NULL'), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.CheckConstraint('qty > 0', name='ck_inv_transactions_qty_positive'),
        sa.CheckConstraint(
            "tx_type IN ('opening','purchase','delivery','transfer','return','write_off')",
            name='ck_inv_transactions_type',
        ),
    )
    op.create_index('ix_inv_transactions_date_model', 'inv_transactions', ['tx_date', 'model_id'])
    op.create_index('ix_inv_transactions_tx_type', 'inv_transactions', ['tx_type'])
    op.create_index('ix_inv_transactions_from_dept_id', 'inv_transactions', ['from_dept_id'])
    op.create_index('ix_inv_transactions_to_dept_id', 'inv_transactions', ['to_dept_id'])
    op.create_index('ix_inv_transactions_model_id', 'inv_transactions', ['model_id'])

    op.create_table(
        'inv_transaction_files',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('transaction_id', sa.Integer(), sa.ForeignKey('inv_transactions.id', ondelete='CASCADE'), nullable=False),
        sa.Column('original_name', sa.String(255), nullable=False),
        sa.Column('stored_name', sa.String(255), nullable=False),
        sa.Column('content_type', sa.String(120), nullable=False, server_default='application/octet-stream'),
        sa.Column('size_bytes', sa.Integer(), nullable=False),
        sa.Column('uploaded_by', sa.Integer(), sa.ForeignKey('users.id', ondelete='SET NULL'), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    )
    op.create_index('ix_inv_transaction_files_transaction_id', 'inv_transaction_files', ['transaction_id'])
    op.create_index('ix_inv_transaction_files_uploaded_by', 'inv_transaction_files', ['uploaded_by'])

    op.create_table(
        'inv_assets',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('asset_code', sa.String(40), nullable=False),
        sa.Column('area', sa.String(120), nullable=True),
        sa.Column('department_id', sa.Integer(), sa.ForeignKey('inv_departments.id', ondelete='RESTRICT'), nullable=True),
        sa.Column('vlan_id', sa.Integer(), sa.ForeignKey('inv_vlans.id', ondelete='RESTRICT'), nullable=True),
        sa.Column('model_id', sa.Integer(), sa.ForeignKey('inv_models.id', ondelete='RESTRICT'), nullable=True),
        sa.Column('user_name', sa.String(160), nullable=True),
        sa.Column('ad_user', sa.String(160), nullable=True),
        sa.Column('ip_address', sa.String(20), nullable=True),
        sa.Column('attributes', postgresql.JSONB(), nullable=False, server_default='{}'),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    )
    op.create_index('ix_inv_assets_asset_code', 'inv_assets', ['asset_code'], unique=True)
    op.create_index('ix_inv_assets_dept_model', 'inv_assets', ['department_id', 'model_id'])
    op.create_index('ix_inv_assets_vlan_id', 'inv_assets', ['vlan_id'])
    op.create_index('ix_inv_assets_model_id', 'inv_assets', ['model_id'])
    op.create_index('ix_inv_assets_ad_user', 'inv_assets', ['ad_user'])
    op.create_index('ix_inv_assets_ip_address', 'inv_assets', ['ip_address'])
    op.create_index('ix_inv_assets_attributes', 'inv_assets', ['attributes'], postgresql_using='gin')

    op.create_table(
        'inv_ip_entries',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('ip', sa.String(20), nullable=False),
        sa.Column('mac', sa.String(60), nullable=True),
        sa.Column('department', sa.String(160), nullable=True),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('ip_type', sa.String(80), nullable=True),
        sa.Column('ad_user', sa.String(160), nullable=True),
        sa.Column('remark', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    )
    op.create_index('ix_inv_ip_entries_ip', 'inv_ip_entries', ['ip'], unique=True)


def downgrade() -> None:
    op.drop_table('inv_ip_entries')
    op.drop_table('inv_assets')
    op.drop_table('inv_transaction_files')
    op.drop_table('inv_transactions')
    op.drop_table('inv_vlans')
    op.drop_table('inv_models')
    op.drop_table('inv_category_fields')
    op.drop_table('inv_categories')
    op.drop_table('inv_departments')
