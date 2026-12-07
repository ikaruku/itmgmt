"""Seed: default menus and the first admin account. Safe to run many times.

Run from the backend folder:  python -m app.seed
"""

from sqlalchemy import delete, select

from app.core.config import settings
from app.core.security import hash_password
from app.db.session import SessionLocal
from app.models import ActivityCategory, Menu, User
from app.services.inventory.common import get_stock_dept

DEFAULT_ACTIVITY_CATEGORIES = (
    ('Support User', 'green'),
    ('Monthly', 'blue'),
    ('Troubleshooting', 'amber'),
)

# Core default menus. Admins can manage all menus via Menus in the UI.
# Never change an existing `code` because permissions are keyed by `menu.code`.
MENUS = [
    {'code': 'it_tools', 'name': 'IT Tools', 'path': '/it-tools', 'icon': 'wrench', 'group_name': 'Main Menu'},
    {
        'code': 'domain',
        'name': 'Domain',
        'path': '/it-tools/domain',
        'icon': 'globe',
        'group_name': 'Main Menu',
        'parent_code': 'it_tools',
    },
    {'code': 'activity', 'name': 'Activity', 'path': '/activity', 'icon': 'calendar', 'group_name': 'Main Menu'},
    {
        'code': 'daily_activities',
        'name': 'Daily Activities',
        'path': '/activity/daily',
        'icon': 'check',
        'group_name': 'Main Menu',
        'parent_code': 'activity',
    },
    {
        'code': 'projects',
        'name': 'Projects',
        'path': '/activity/projects',
        'icon': 'layers',
        'group_name': 'Main Menu',
        'parent_code': 'activity',
    },
    {
        'code': 'asset_inventory',
        'name': 'Asset Inventory',
        'path': '/asset-inventory',
        'icon': 'grid',
        'group_name': 'Main Menu',
    },
    {
        'code': 'inventory_master',
        'name': 'Master Data',
        'path': '/asset-inventory/master-data',
        'icon': 'layers',
        'group_name': 'Main Menu',
        'parent_code': 'asset_inventory',
    },
    {
        'code': 'inventory_baseline',
        'name': 'Asset Baseline',
        'path': '/asset-inventory/baseline',
        'icon': 'refresh',
        'group_name': 'Main Menu',
        'parent_code': 'asset_inventory',
    },
    {
        'code': 'inventory_assets',
        'name': 'Asset List',
        'path': '/asset-inventory/assets',
        'icon': 'package',
        'group_name': 'Main Menu',
        'parent_code': 'asset_inventory',
    },
    {
        'code': 'inventory_ip',
        'name': 'IP Usage',
        'path': '/asset-inventory/ip-usage',
        'icon': 'globe',
        'group_name': 'Main Menu',
        'parent_code': 'asset_inventory',
    },
    {'code': 'users', 'name': 'Users', 'path': '/users', 'icon': 'users', 'group_name': 'Administration'},
    {'code': 'menus', 'name': 'Menus', 'path': '/menus', 'icon': 'layers', 'group_name': 'Administration'},
]

LEGACY_MENU_CODES = ('settings', 'dashboard', 'reports', 'inventory', 'customers')


def seed_menus(session) -> None:
    # Remove retired legacy starter menus if present in an existing database
    session.execute(delete(Menu).where(Menu.code.in_(LEGACY_MENU_CODES)))
    session.flush()

    by_code: dict[str, Menu] = {}
    for order, raw in enumerate(MENUS, start=1):
        data = dict(raw)
        parent_code = data.pop('parent_code', None)
        parent = by_code.get(parent_code) if parent_code else None
        if parent_code and parent is None:
            parent = session.scalar(select(Menu).where(Menu.code == parent_code))
        parent_id = parent.id if parent else None

        menu = session.scalar(select(Menu).where(Menu.code == data['code']))
        if menu is None:
            menu = Menu(sort_order=order, parent_id=parent_id, **data)
            session.add(menu)
        else:  # keep `code`, refresh default display fields
            for key, value in data.items():
                setattr(menu, key, value)
            menu.parent_id = parent_id
            menu.sort_order = order
        session.flush()
        by_code[menu.code] = menu


def seed_admin(session) -> bool:
    """Create the first admin only if it does not exist. Returns True when created."""
    exists = session.scalar(select(User).where(User.username == settings.admin_username))
    if exists:
        return False
    session.add(
        User(
            username=settings.admin_username,
            full_name=settings.admin_full_name,
            email=settings.admin_email or None,
            password_hash=hash_password(settings.admin_default_password),
            is_active=True,
            is_superadmin=True,
            must_change_password=False,
        )
    )
    return True


def seed_activity_categories(session) -> None:
    """Create the 3 default activity categories if the table is empty."""
    has_any = session.scalar(select(ActivityCategory.id).limit(1))
    if has_any is None:
        for name, color in DEFAULT_ACTIVITY_CATEGORIES:
            session.add(ActivityCategory(name=name, color=color))
        session.flush()


def main() -> None:
    with SessionLocal() as session:
        seed_menus(session)
        created = seed_admin(session)
        seed_activity_categories(session)
        get_stock_dept(session)
        session.commit()
    print('Menus seeded.')
    print('Admin account created (password is in backend/.env).' if created else 'Admin account already exists.')


if __name__ == '__main__':
    main()
