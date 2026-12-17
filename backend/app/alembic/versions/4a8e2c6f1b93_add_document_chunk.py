"""Add the chunks Markdown Documents are retrieved by, and vector search

Revision ID: 4a8e2c6f1b93
Revises: 2f7c9e1b4d60
Create Date: 2026-12-16 00:00:00.000000

"""
from alembic import op
import sqlalchemy as sa
import sqlmodel.sql.sqltypes
from pgvector.sqlalchemy import VECTOR


# revision identifiers, used by Alembic.
revision = '4a8e2c6f1b93'
down_revision = '2f7c9e1b4d60'
branch_labels = None
depends_on = None


def upgrade():
    op.execute('CREATE EXTENSION IF NOT EXISTS vector')
    # Nullable: every existing Document starts unindexed, for
    # `python -m app.index_documents` to index
    op.add_column(
        'document',
        sa.Column('indexed_with', sqlmodel.sql.sqltypes.AutoString(length=255), nullable=True),
    )
    op.create_table(
        'documentchunk',
        sa.Column('id', sa.UUID(), nullable=False),
        sa.Column('document_id', sa.UUID(), nullable=False),
        sa.Column('workspace_id', sa.UUID(), nullable=False),
        sa.Column('position', sa.Integer(), nullable=False),
        sa.Column('text', sa.Text(), nullable=False),
        # Of no fixed size, so another embedding model can be chosen later
        sa.Column('embedding', VECTOR(), nullable=False),
        sa.ForeignKeyConstraint(['document_id'], ['document.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['workspace_id'], ['workspace.id']),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('document_id', 'position'),
    )
    op.create_index(op.f('ix_documentchunk_document_id'), 'documentchunk', ['document_id'], unique=False)
    op.create_index(op.f('ix_documentchunk_workspace_id'), 'documentchunk', ['workspace_id'], unique=False)


def downgrade():
    # Chunks can be made again from the Markdown, so nothing is lost. The
    # extension stays: something else in the database may use it.
    op.drop_index(op.f('ix_documentchunk_workspace_id'), table_name='documentchunk')
    op.drop_index(op.f('ix_documentchunk_document_id'), table_name='documentchunk')
    op.drop_table('documentchunk')
    op.drop_column('document', 'indexed_with')
