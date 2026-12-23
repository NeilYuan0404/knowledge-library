"""Add workspace and workspace membership

Revision ID: f3b9d2e6a871
Revises: a5f2c7e9d014
Create Date: 2026-12-13 00:00:00.000000

"""
from alembic import op
import sqlalchemy as sa
import sqlmodel.sql.sqltypes


# revision identifiers, used by Alembic.
revision = 'f3b9d2e6a871'
down_revision = 'a5f2c7e9d014'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'workspace',
        sa.Column('name', sqlmodel.sql.sqltypes.AutoString(length=255), nullable=False),
        sa.Column('id', sa.UUID(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint('id'),
    )
    # No two Workspaces share a name, whatever its letter case
    op.create_index(
        'ix_workspace_name_lower',
        'workspace',
        [sa.text('lower(name)')],
        unique=True,
    )
    op.create_table(
        'workspacemembership',
        sa.Column('workspace_id', sa.UUID(), nullable=False),
        sa.Column('employee_id', sa.UUID(), nullable=False),
        sa.ForeignKeyConstraint(['workspace_id'], ['workspace.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['employee_id'], ['employee.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('workspace_id', 'employee_id'),
    )
    op.create_index(
        op.f('ix_workspacemembership_employee_id'),
        'workspacemembership',
        ['employee_id'],
        unique=False,
    )


def downgrade():
    # Both tables are new in this revision, so dropping them loses only what it added.
    op.drop_index(op.f('ix_workspacemembership_employee_id'), table_name='workspacemembership')
    op.drop_table('workspacemembership')
    op.drop_index('ix_workspace_name_lower', table_name='workspace')
    op.drop_table('workspace')
