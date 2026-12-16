"""Add uploaded Documents: their files, and Documents without Markdown

Revision ID: 2f7c9e1b4d60
Revises: 8d4f1b6e3a92
Create Date: 2026-12-16 00:00:00.000000

"""
from alembic import op
import sqlalchemy as sa
import sqlmodel.sql.sqltypes


# revision identifiers, used by Alembic.
revision = '2f7c9e1b4d60'
down_revision = '8d4f1b6e3a92'
branch_labels = None
depends_on = None


def upgrade():
    # Relaxing NOT NULL leaves every existing Markdown Document as it was
    op.alter_column('document', 'body', existing_type=sa.Text(), nullable=True)
    op.create_table(
        'documentupload',
        sa.Column('document_id', sa.UUID(), nullable=False),
        sa.Column('filename', sqlmodel.sql.sqltypes.AutoString(length=255), nullable=False),
        sa.Column('content_type', sqlmodel.sql.sqltypes.AutoString(length=255), nullable=False),
        sa.Column('size', sa.Integer(), nullable=False),
        sa.Column('content', sa.LargeBinary(), nullable=False),
        sa.ForeignKeyConstraint(['document_id'], ['document.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('document_id'),
    )


def downgrade():
    # Before this revision a Document could only be Markdown, so uploaded
    # Documents are deleted with their files: this loses them
    op.execute('DELETE FROM document WHERE body IS NULL')
    op.drop_table('documentupload')
    op.alter_column('document', 'body', existing_type=sa.Text(), nullable=False)
