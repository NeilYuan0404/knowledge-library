"""Add document

Revision ID: 6b1e4c9a2d57
Revises: f3b9d2e6a871
Create Date: 2026-12-15 00:00:00.000000

"""
from alembic import op
import sqlalchemy as sa
import sqlmodel.sql.sqltypes


# revision identifiers, used by Alembic.
revision = '6b1e4c9a2d57'
down_revision = 'f3b9d2e6a871'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'document',
        sa.Column('id', sa.UUID(), nullable=False),
        sa.Column('workspace_id', sa.UUID(), nullable=False),
        sa.Column('publisher_id', sa.UUID(), nullable=False),
        sa.Column('title', sqlmodel.sql.sqltypes.AutoString(length=255), nullable=False),
        sa.Column('body', sa.Text(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=True),
        # A Workspace that still contains a Document cannot be deleted
        sa.ForeignKeyConstraint(
            ['workspace_id'],
            ['workspace.id'],
            name='document_workspace_id_fkey',
            ondelete='RESTRICT',
        ),
        sa.ForeignKeyConstraint(['publisher_id'], ['employee.id']),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_document_workspace_id'), 'document', ['workspace_id'], unique=False)
    op.create_index(op.f('ix_document_publisher_id'), 'document', ['publisher_id'], unique=False)


def downgrade():
    # The table is new in this revision, so dropping it loses only what it added.
    op.drop_index(op.f('ix_document_publisher_id'), table_name='document')
    op.drop_index(op.f('ix_document_workspace_id'), table_name='document')
    op.drop_table('document')
