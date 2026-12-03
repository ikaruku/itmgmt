"""activity management: projects, project_members, activities

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-02 10:10:00.000000
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '0004'
down_revision = '0003'
branch_labels = None
depends_on = None

# create_type=False: the types are created explicitly below, once, and shared by both tables.
work_status = postgresql.ENUM(
    'accepted', 'started', 'in_progress', 'completed', 'cancelled', name='work_status', create_type=False
)
priority_level = postgresql.ENUM('low', 'medium', 'high', name='priority_level', create_type=False)


def upgrade() -> None:
    bind = op.get_bind()
    postgresql.ENUM('accepted', 'started', 'in_progress', 'completed', 'cancelled', name='work_status').create(
        bind, checkfirst=True
    )
    postgresql.ENUM('low', 'medium', 'high', name='priority_level').create(bind, checkfirst=True)

    op.create_table(
        'projects',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('code', sa.String(20), nullable=False),
        sa.Column('name', sa.String(150), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('start_date', sa.Date(), nullable=False),
        sa.Column('due_date', sa.Date(), nullable=False),
        sa.Column('status', work_status, nullable=False),
        sa.Column('priority', priority_level, nullable=False),
        sa.Column('owner_id', sa.Integer(), nullable=True),
        sa.Column('color', sa.String(20), nullable=True),
        sa.Column('created_by', sa.Integer(), nullable=True),
        sa.Column('closed_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['owner_id'], ['users.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['created_by'], ['users.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_projects_code', 'projects', ['code'], unique=True)
    op.create_index('ix_projects_status', 'projects', ['status'])
    op.create_index('ix_projects_owner_id', 'projects', ['owner_id'])
    op.create_index('ix_projects_dates', 'projects', ['start_date', 'due_date'])

    op.create_table(
        'project_members',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('project_id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(['project_id'], ['projects.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('project_id', 'user_id', name='uq_project_member'),
    )
    op.create_index('ix_project_members_project_id', 'project_members', ['project_id'])
    op.create_index('ix_project_members_user_id', 'project_members', ['user_id'])

    op.create_table(
        'activities',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('title', sa.String(150), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('activity_date', sa.Date(), nullable=False),
        sa.Column('start_time', sa.Time(), nullable=True),
        sa.Column('end_time', sa.Time(), nullable=True),
        sa.Column('status', work_status, nullable=False),
        sa.Column('priority', priority_level, nullable=False),
        sa.Column('assignee_id', sa.Integer(), nullable=True),
        sa.Column('project_id', sa.Integer(), nullable=True),
        sa.Column('created_by', sa.Integer(), nullable=True),
        sa.Column('closed_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['assignee_id'], ['users.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['project_id'], ['projects.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['created_by'], ['users.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_activities_activity_date', 'activities', ['activity_date'])
    op.create_index('ix_activities_status', 'activities', ['status'])
    op.create_index('ix_activities_assignee_id', 'activities', ['assignee_id'])
    op.create_index('ix_activities_project_id', 'activities', ['project_id'])


def downgrade() -> None:
    op.drop_table('activities')
    op.drop_table('project_members')
    op.drop_table('projects')
    bind = op.get_bind()
    postgresql.ENUM(name='priority_level').drop(bind, checkfirst=True)
    postgresql.ENUM(name='work_status').drop(bind, checkfirst=True)
