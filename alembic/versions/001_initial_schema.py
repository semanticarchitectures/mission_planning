"""Initial schema migration.

Revision ID: 001
Revises: 
Create Date: 2026-03-08

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers
revision = '001'
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    """Create initial schema tables."""
    op.create_table(
        'planning_sessions',
        sa.Column('id', sa.String(), nullable=False),
        sa.Column('classification', sa.String(), nullable=False),
        sa.Column('pip_id', sa.String(), nullable=False),
        sa.Column('pip_json', sa.Text(), nullable=False),
        sa.Column('status', sa.String(), nullable=False),
        sa.Column('mission_analysis_json', sa.Text(), nullable=True),
        sa.Column('guidance_json', sa.Text(), nullable=True),
        sa.Column('courses_of_action_json', sa.Text(), nullable=False, server_default='[]'),
        sa.Column('selected_coa_id', sa.String(), nullable=True),
        sa.Column('approved_opord_json', sa.Text(), nullable=True),
        sa.Column('fragords_json', sa.Text(), nullable=False, server_default='[]'),
        sa.Column('approval_chain_json', sa.Text(), nullable=False, server_default='[]'),
        sa.Column('nl_context_json', sa.Text(), nullable=True),
        sa.Column('pending_action_json', sa.Text(), nullable=True),
        sa.Column('created_by', sa.String(), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
    )

    op.create_table(
        'api_keys',
        sa.Column('id', sa.String(), nullable=False),
        sa.Column('key_hash', sa.String(), nullable=False),
        sa.Column('client_name', sa.String(), nullable=False),
        sa.Column('active', sa.Boolean(), nullable=False, server_default='1'),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('last_used_at', sa.DateTime(), nullable=True),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('key_hash'),
    )

    op.create_table(
        'audit_logs',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('table_name', sa.String(), nullable=False),
        sa.Column('record_id', sa.String(), nullable=False),
        sa.Column('operation', sa.String(), nullable=False),
        sa.Column('changed_fields', sa.Text(), nullable=False),
        sa.Column('actor_id', sa.String(), nullable=False),
        sa.Column('timestamp', sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
    )

    op.create_table(
        'course_of_actions',
        sa.Column('id', sa.String(36), nullable=False),
        sa.Column('session_id', sa.String(36), nullable=True),
        sa.Column('coa_json', sa.String(), nullable=False),
        sa.Column('designator', sa.String(10), nullable=False),
        sa.Column('status', sa.String(20), nullable=False, server_default='DRAFT'),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['session_id'], ['planning_sessions.id']),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_course_of_actions_session_id', 'course_of_actions', ['session_id'])

    op.create_table(
        'fragords',
        sa.Column('id', sa.String(), nullable=False),
        sa.Column('session_id', sa.String(), nullable=False),
        sa.Column('fragord_json', sa.Text(), nullable=False),
        sa.Column('issued_by', sa.String(), nullable=False),
        sa.Column('effective_time', sa.DateTime(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['session_id'], ['planning_sessions.id']),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_fragords_session_id', 'fragords', ['session_id'])


def downgrade():
    """Drop all tables."""
    op.drop_table('fragords')
    op.drop_table('course_of_actions')
    op.drop_table('audit_logs')
    op.drop_table('api_keys')
    op.drop_table('planning_sessions')
