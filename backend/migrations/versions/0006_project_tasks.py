"""add project_tasks table for project phases and Gantt timeline

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-02 11:25:00.000000
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '0006'
down_revision = '0005'
branch_labels = None
depends_on = None

work_status = postgresql.ENUM(
    'accepted', 'started', 'in_progress', 'completed', 'cancelled', name='work_status', create_type=False
)


def upgrade() -> None:
    op.create_table(
        'project_tasks',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('project_id', sa.Integer(), nullable=False),
        sa.Column('phase', sa.String(60), nullable=False, server_default='Planning'),
        sa.Column('phase_color', sa.String(20), nullable=False, server_default='teal'),
        sa.Column('title', sa.String(150), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('start_date', sa.Date(), nullable=False),
        sa.Column('due_date', sa.Date(), nullable=False),
        sa.Column('status', work_status, nullable=False, server_default='accepted'),
        sa.Column('assignee_id', sa.Integer(), nullable=True),
        sa.Column('sort_order', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('created_by', sa.Integer(), nullable=True),
        sa.Column('closed_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['project_id'], ['projects.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['assignee_id'], ['users.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['created_by'], ['users.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_project_tasks_project_id', 'project_tasks', ['project_id'])
    op.create_index('ix_project_tasks_assignee_id', 'project_tasks', ['assignee_id'])
    op.create_index('ix_project_tasks_status', 'project_tasks', ['status'])
    op.create_index('ix_project_tasks_dates', 'project_tasks', ['start_date', 'due_date'])


def downgrade() -> None:
    op.drop_table('project_tasks')
