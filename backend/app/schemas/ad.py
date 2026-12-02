"""Pydantic schemas for Active Directory / Domain Management routes."""

from pydantic import BaseModel, Field


class AdConfigIn(BaseModel):
    dc_host: str = ''
    dc_backup: str = ''
    port: int = Field(636, ge=1, le=65535)
    security: str = Field('ldaps', pattern='^(ldaps|starttls|none)$')
    verify_cert: bool = False
    ca_cert: str = ''
    timeout: int = Field(10, ge=2, le=120)
    domain: str = ''
    netbios: str = ''
    managed_ous: list[str] = []
    bind_user: str = ''
    upn_suffix: str = ''
    default_ou: str = ''
    logon_format: str = '{first}.{last}'
    password_min_length: int = Field(8, ge=1, le=64)
    must_change: bool = True
    enable_new: bool = True
    bind_password: str | None = None


class AdTestIn(AdConfigIn):
    pass


class AdUserCreate(BaseModel):
    ou: str
    logon: str = ''
    first: str = ''
    last: str = ''
    display: str = ''
    description: str = ''
    office: str = ''
    phone: str = ''
    email: str = ''
    title: str = ''
    department: str = ''
    group_id: str = ''
    password: str = ''
    must_change: bool = True
    enabled: bool = True


class AdUserUpdate(BaseModel):
    dn: str
    ou: str = ''
    first: str = ''
    last: str = ''
    display: str = ''
    description: str = ''
    office: str = ''
    phone: str = ''
    email: str = ''
    title: str = ''
    department: str = ''
    group_id: str = ''


class AdDnList(BaseModel):
    dns: list[str] = Field(min_length=1, max_length=200)


class AdResetPassword(BaseModel):
    dn: str
    password: str
    must_change: bool = True
    unlock: bool = False


class AdGroupCreate(BaseModel):
    ou: str
    name: str
    sam: str = ''
    scope: str = 'Global'
    group_type: str = 'Security'
    description: str = ''
    email: str = ''


class AdGroupUpdate(BaseModel):
    dn: str
    ou: str = ''
    name: str = ''
    sam: str = ''
    description: str = ''
    email: str = ''


class AdGroupMembersUpdate(BaseModel):
    dn: str
    add_dns: list[str] = []
    remove_dns: list[str] = []
