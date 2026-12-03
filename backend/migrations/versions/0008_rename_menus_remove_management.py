"""rename menus and codes to remove the word Management

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-03 12:00:00.000000
"""

from alembic import op

revision = '0008'
down_revision = '0007'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "UPDATE menus SET code = 'domain', name = 'Domain', path = '/it-tools/domain' "
        "WHERE code = 'domain_management'"
    )
    op.execute("UPDATE menus SET code = 'activity', name = 'Activity' WHERE code = 'activity_management'")
    op.execute("UPDATE menus SET code = 'users', name = 'Users' WHERE code = 'user_management'")
    op.execute("UPDATE menus SET code = 'menus', name = 'Menus' WHERE code = 'menu_management'")


def downgrade() -> None:
    op.execute(
        "UPDATE menus SET code = 'domain_management', name = 'Domain Management', path = '/it-tools/domain-management' "
        "WHERE code = 'domain'"
    )
    op.execute("UPDATE menus SET code = 'activity_management', name = 'Activity Management' WHERE code = 'activity'")
    op.execute("UPDATE menus SET code = 'user_management', name = 'User Management' WHERE code = 'users'")
    op.execute("UPDATE menus SET code = 'menu_management', name = 'Menu Management' WHERE code = 'menus'")
