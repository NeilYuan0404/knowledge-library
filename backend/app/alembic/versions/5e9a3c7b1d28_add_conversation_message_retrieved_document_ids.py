"""Keep which Documents an answer was given from, cited or not

Revision ID: 5e9a3c7b1d28
Revises: 7690809cb859
Create Date: 2026-12-17 07:40:00.000000

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = '5e9a3c7b1d28'
down_revision = '7690809cb859'
branch_labels = None
depends_on = None


def upgrade():
    # Answers stored before this have none; their citations stand in for them
    op.add_column('conversationmessage', sa.Column('retrieved_document_ids', postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'[]'::jsonb"), nullable=False))


def downgrade():
    op.drop_column('conversationmessage', 'retrieved_document_ids')
