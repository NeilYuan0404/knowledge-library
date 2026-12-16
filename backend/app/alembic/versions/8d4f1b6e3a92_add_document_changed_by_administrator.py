"""Add the Administrator who last changed a Document

Revision ID: 8d4f1b6e3a92
Revises: 6b1e4c9a2d57
Create Date: 2026-12-16 00:00:00.000000

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '8d4f1b6e3a92'
down_revision = '6b1e4c9a2d57'
branch_labels = None
depends_on = None


def upgrade():
    # Nullable, so existing Documents need no backfill: none has been changed
    # by an Administrator yet
    op.add_column(
        'document',
        sa.Column('changed_by_administrator_id', sa.UUID(), nullable=True),
    )
    op.create_foreign_key(
        'document_changed_by_administrator_id_fkey',
        'document',
        'employee',
        ['changed_by_administrator_id'],
        ['id'],
    )


def downgrade():
    # Forgets which Administrator changed each Document; the Documents stay
    op.drop_constraint(
        'document_changed_by_administrator_id_fkey', 'document', type_='foreignkey'
    )
    op.drop_column('document', 'changed_by_administrator_id')
