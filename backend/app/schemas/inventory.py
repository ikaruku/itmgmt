"""Pydantic schemas for Asset Inventory requests (responses are plain dicts built in services)."""

from datetime import date
from typing import Literal

from pydantic import BaseModel, Field, field_validator

TxType = Literal['purchase', 'transfer', 'return']
FieldType = Literal['text', 'number', 'select', 'date']


class MasterIn(BaseModel):
    """One payload for all master kinds. Unused keys are ignored per kind."""

    name: str = Field(min_length=1, max_length=240)
    category_id: int | None = None  # models
    vlan_no: str | None = Field(default=None, max_length=20)  # vlans
    prefix: str | None = Field(default=None, max_length=20)  # vlans
    note: str | None = Field(default=None, max_length=2000)  # vlans


class CategoryFieldCreate(BaseModel):
    label: str = Field(min_length=1, max_length=80)
    field_type: FieldType = 'text'
    unit: str | None = Field(default=None, max_length=20)
    options: list[str] | None = None
    default_value: str | int | float | None = None
    is_required: bool = False
    sort_order: int | None = None


class CategoryFieldUpdate(BaseModel):
    """`key` and `field_type` are immutable after creation."""

    label: str = Field(min_length=1, max_length=80)
    unit: str | None = Field(default=None, max_length=20)
    options: list[str] | None = None
    default_value: str | int | float | None = None
    is_required: bool = False
    sort_order: int = 0
    is_active: bool = True


class TransactionIn(BaseModel):
    tx_date: date | None = None
    tx_type: TxType
    from_dept_id: int | None = None
    to_dept_id: int | None = None
    source_name: str | None = Field(default=None, max_length=160)
    model_id: int
    qty: int = Field(default=1, ge=1, le=100000)
    reference: str | None = Field(default=None, max_length=120)
    notes: str | None = Field(default=None, max_length=5000)


class AssetUpdateIn(BaseModel):
    """Assets are created/moved by Baseline Transfer/Return; Asset List only edits device & user details."""

    asset_code: str | None = Field(default=None, max_length=40)
    area: str | None = Field(default=None, max_length=120)
    vlan_id: int | None = None
    user_name: str | None = Field(default=None, max_length=160)
    ad_user: str | None = Field(default=None, max_length=160)
    ip_address: str | None = Field(default=None, max_length=20)
    attributes: dict = Field(default_factory=dict)


class IpEntryIn(BaseModel):
    ip: str = Field(min_length=1, max_length=20)
    department: str | None = Field(default=None, max_length=160)
    description: str | None = Field(default=None, max_length=2000)
    ip_type: str | None = Field(default=None, max_length=80)
    ad_user: str | None = Field(default=None, max_length=160)
    remark: str | None = Field(default=None, max_length=2000)

    @field_validator('ip')
    @classmethod
    def strip_ip(cls, value: str) -> str:
        return value.strip()


class IpBulkReserveIn(BaseModel):
    start_ip: str = Field(min_length=1, max_length=20)
    end_ip: str | None = Field(default=None, max_length=20)
    skip_existing: bool = True
    department: str | None = Field(default=None, max_length=160)
    description: str | None = Field(default=None, max_length=2000)
    ip_type: str | None = Field(default=None, max_length=80)
    ad_user: str | None = Field(default=None, max_length=160)
    remark: str | None = Field(default=None, max_length=2000)


class VlanPrefixIn(BaseModel):
    prefix_base: str = Field(min_length=3, max_length=15)
