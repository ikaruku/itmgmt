"""daily activity status enum: started, in_progress, solved

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-02 11:10:00.000000
"""

from alembic import op
from sqlalchemy.dialects import postgresql

revision = '0005'
down_revision = '0004'
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    postgresql.ENUM('started', 'in_progress', 'solved', name='activity_status').create(bind, checkfirst=True)

    op.execute('ALTER TABLE activities ALTER COLUMN status DROP DEFAULT')
    op.execute(
        """
        ALTER TABLE activities
        ALTER COLUMN status TYPE activity_status
        USING (
            CASE status::text
                WHEN 'started' THEN 'started'::activity_status
                WHEN 'in_progress' THEN 'in_progress'::activity_status
                WHEN 'completed' THEN 'solved'::activity_status
                WHEN 'cancelled' THEN 'solved'::activity_status
                ELSE 'started'::activity_status
            END
        )
        """
    )
    op.execute("ALTER TABLE activities ALTER COLUMN status SET DEFAULT 'started'")


def downgrade() -> None:
    op.execute('ALTER TABLE activities ALTER COLUMN status DROP DEFAULT')
    op.execute(
        """
        ALTER TABLE activities
        ALTER COLUMN status TYPE work_status
        USING (
            CASE status::text
                WHEN 'started' THEN 'started'::work_status
                WHEN 'in_progress' THEN 'in_progress'::work_status
                WHEN 'solved' THEN 'completed'::work_status
                ELSE 'accepted'::work_status
            END
        )
        """
    )
    op.execute("ALTER TABLE activities ALTER COLUMN status SET DEFAULT 'accepted'")
    bind = op.get_bind()
    postgresql.ENUM(name='activity_status').drop(bind, checkfirst=True)
