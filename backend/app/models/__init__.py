"""Import every model here so Alembic can see all tables."""

from app.models.activity import Activity, ActivityCategory
from app.models.auth import AuditLog, RefreshToken
from app.models.enums import ACTIVITY_CLOSED_STATUSES, CLOSED_STATUSES, ActivityStatus, Priority, WorkStatus
from app.models.inventory import (
    InvAsset,
    InvCategory,
    InvCategoryField,
    InvDepartment,
    InvIpEntry,
    InvModel,
    InvSetting,
    InvTransaction,
    InvTransactionFile,
    InvVlan,
)
from app.models.menu import AccessLevel, Menu, UserMenuPermission
from app.models.project import Project, ProjectFile, ProjectMember, ProjectTask
from app.models.user import User

__all__ = [
    'ACTIVITY_CLOSED_STATUSES',
    'AccessLevel',
    'Activity',
    'ActivityCategory',
    'ActivityStatus',
    'AuditLog',
    'CLOSED_STATUSES',
    'InvAsset',
    'InvCategory',
    'InvCategoryField',
    'InvDepartment',
    'InvIpEntry',
    'InvModel',
    'InvSetting',
    'InvTransaction',
    'InvTransactionFile',
    'InvVlan',
    'Menu',
    'Priority',
    'Project',
    'ProjectFile',
    'ProjectMember',
    'ProjectTask',
    'RefreshToken',
    'User',
    'UserMenuPermission',
    'WorkStatus',
]
