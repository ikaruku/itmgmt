"""Asset Inventory tables (all prefixed `inv_`).

Master data: departments, categories (+ dynamic fields), models, VLANs.
Baseline: transactions (+ attachments). Asset List: assets. IP Usage: manual IP entries.
"""

from datetime import date, datetime

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin

# Transaction type codes stored in the database (UI labels live in the frontend).
TX_TYPES = ('purchase', 'transfer', 'return')
# All three transaction types accept file attachments.
TX_TYPES_WITH_FILES = ('purchase', 'transfer', 'return')
# Field types allowed for dynamic category fields.
FIELD_TYPES = ('text', 'number', 'select', 'date')


class InvDepartment(Base):
    __tablename__ = 'inv_departments'

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(160), unique=True, index=True)
    # True = system stock location ("Stock in IT"). It cannot be deleted.
    is_stock: Mapped[bool] = mapped_column(default=False)


class InvCategory(Base):
    __tablename__ = 'inv_categories'

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100), unique=True, index=True)

    fields: Mapped[list['InvCategoryField']] = relationship(
        back_populates='category',
        cascade='all, delete-orphan',
        order_by='(InvCategoryField.sort_order, InvCategoryField.id)',
    )


class InvCategoryField(Base):
    """One dynamic column of a category (e.g. Computer -> CPU, RAM). Values live in `inv_assets.attributes`."""

    __tablename__ = 'inv_category_fields'
    __table_args__ = (UniqueConstraint('category_id', 'key', name='uq_inv_category_field_key'),)

    id: Mapped[int] = mapped_column(primary_key=True)
    category_id: Mapped[int] = mapped_column(ForeignKey('inv_categories.id', ondelete='CASCADE'), index=True)
    key: Mapped[str] = mapped_column(String(40))  # immutable JSON key, like menu.code
    label: Mapped[str] = mapped_column(String(80))
    field_type: Mapped[str] = mapped_column(String(20), default='text')
    unit: Mapped[str | None] = mapped_column(String(20))
    options: Mapped[list[str] | None] = mapped_column(JSONB)  # choices for `select`
    default_value: Mapped[str | None] = mapped_column(String(255))  # optional auto-fill when created via Transfer
    is_required: Mapped[bool] = mapped_column(default=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    is_active: Mapped[bool] = mapped_column(default=True)

    category: Mapped['InvCategory'] = relationship(back_populates='fields')


class InvModel(Base):
    __tablename__ = 'inv_models'

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(240), unique=True, index=True)
    category_id: Mapped[int | None] = mapped_column(ForeignKey('inv_categories.id', ondelete='RESTRICT'), index=True)

    category: Mapped['InvCategory | None'] = relationship()


class InvVlan(Base):
    """A VLAN = a network segment = one /24 subnet (prefix = first 3 octets, e.g. 10.37.16)."""

    __tablename__ = 'inv_vlans'

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(80), unique=True, index=True)
    vlan_no: Mapped[str | None] = mapped_column(String(20))
    prefix: Mapped[str | None] = mapped_column(String(20), unique=True)
    note: Mapped[str | None] = mapped_column(Text)


class InvTransaction(Base):
    """Baseline transaction. Balance(department, model) = total in - total out.

    Empty `from_dept_id` = comes from outside (purchase / opening balance).
    Empty `to_dept_id` = leaves the company (write-off).
    """

    __tablename__ = 'inv_transactions'
    __table_args__ = (
        CheckConstraint('qty > 0', name='ck_inv_transactions_qty_positive'),
        Index('ix_inv_transactions_date_model', 'tx_date', 'model_id'),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    tx_date: Mapped[date] = mapped_column(Date)
    tx_type: Mapped[str] = mapped_column(String(20), default='transfer', index=True)
    from_dept_id: Mapped[int | None] = mapped_column(ForeignKey('inv_departments.id', ondelete='RESTRICT'), index=True)
    to_dept_id: Mapped[int | None] = mapped_column(ForeignKey('inv_departments.id', ondelete='RESTRICT'), index=True)
    source_name: Mapped[str | None] = mapped_column(String(160))  # optional free-text vendor/source for Purchase
    model_id: Mapped[int] = mapped_column(ForeignKey('inv_models.id', ondelete='RESTRICT'), index=True)
    qty: Mapped[int] = mapped_column(Integer, default=1)
    reference: Mapped[str | None] = mapped_column(String(120))
    notes: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[int | None] = mapped_column(ForeignKey('users.id', ondelete='SET NULL'))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    from_dept: Mapped['InvDepartment | None'] = relationship(foreign_keys=[from_dept_id])
    to_dept: Mapped['InvDepartment | None'] = relationship(foreign_keys=[to_dept_id])
    model: Mapped['InvModel'] = relationship()
    files: Mapped[list['InvTransactionFile']] = relationship(
        back_populates='transaction',
        cascade='all, delete-orphan',
        order_by='InvTransactionFile.id.desc()',
    )


class InvTransactionFile(Base):
    """Attachment of a baseline transaction (any file type, stored on disk under UPLOAD_DIR)."""

    __tablename__ = 'inv_transaction_files'

    id: Mapped[int] = mapped_column(primary_key=True)
    transaction_id: Mapped[int] = mapped_column(ForeignKey('inv_transactions.id', ondelete='CASCADE'), index=True)
    original_name: Mapped[str] = mapped_column(String(255))
    stored_name: Mapped[str] = mapped_column(String(255))
    content_type: Mapped[str] = mapped_column(String(120), default='application/octet-stream')
    size_bytes: Mapped[int] = mapped_column(Integer)
    uploaded_by: Mapped[int | None] = mapped_column(ForeignKey('users.id', ondelete='SET NULL'), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    transaction: Mapped['InvTransaction'] = relationship(back_populates='files')
    uploader = relationship('User', foreign_keys=[uploaded_by])


class InvAsset(TimestampMixin, Base):
    """One row = one device. `attributes` holds the dynamic columns defined by the model's category."""

    __tablename__ = 'inv_assets'
    __table_args__ = (Index('ix_inv_assets_dept_model', 'department_id', 'model_id'),)

    id: Mapped[int] = mapped_column(primary_key=True)
    asset_code: Mapped[str] = mapped_column(String(40), unique=True, index=True)
    area: Mapped[str | None] = mapped_column(String(120))
    department_id: Mapped[int | None] = mapped_column(ForeignKey('inv_departments.id', ondelete='RESTRICT'))
    vlan_id: Mapped[int | None] = mapped_column(ForeignKey('inv_vlans.id', ondelete='RESTRICT'), index=True)
    model_id: Mapped[int | None] = mapped_column(ForeignKey('inv_models.id', ondelete='RESTRICT'), index=True)
    user_name: Mapped[str | None] = mapped_column(String(160))
    ad_user: Mapped[str | None] = mapped_column(String(160), index=True)
    ip_address: Mapped[str | None] = mapped_column(String(20), index=True)
    attributes: Mapped[dict] = mapped_column(JSONB, default=dict, server_default='{}')

    department: Mapped['InvDepartment | None'] = relationship()
    vlan: Mapped['InvVlan | None'] = relationship()
    model: Mapped['InvModel | None'] = relationship()


class InvIpEntry(TimestampMixin, Base):
    """IP recorded manually (printer, VM, switch, server, ...). IPs of assets come from the Asset List."""

    __tablename__ = 'inv_ip_entries'

    id: Mapped[int] = mapped_column(primary_key=True)
    ip: Mapped[str] = mapped_column(String(20), unique=True, index=True)
    department: Mapped[str | None] = mapped_column(String(160))
    description: Mapped[str | None] = mapped_column(Text)
    ip_type: Mapped[str | None] = mapped_column(String(80))
    ad_user: Mapped[str | None] = mapped_column(String(160))
    remark: Mapped[str | None] = mapped_column(Text)


class InvSetting(Base):
    """Key-value settings for Asset Inventory (e.g. default 2-octet VLAN IP prefix)."""

    __tablename__ = 'inv_settings'

    key: Mapped[str] = mapped_column(String(80), primary_key=True)
    value: Mapped[str] = mapped_column(String(255))
