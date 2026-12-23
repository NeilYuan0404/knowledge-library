"""Add the current Conversation each User keeps on their account

Revision ID: d2b6f8c1a740
Revises: c8e1a4b7d930
Create Date: 2026-12-23 08:30:00.000000

"""
from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = 'd2b6f8c1a740'
down_revision = 'c8e1a4b7d930'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('currentconversation',
    sa.Column('user_id', sa.Uuid(), nullable=False),
    sa.Column('conversation_id', sa.Uuid(), nullable=False),
    sa.ForeignKeyConstraint(['conversation_id'], ['conversation.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['user_id'], ['user.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('user_id')
    )
    op.create_index(op.f('ix_currentconversation_conversation_id'), 'currentconversation', ['conversation_id'], unique=False)


def downgrade():
    # Forgets only which Conversation is current; the Conversations stay
    op.drop_index(op.f('ix_currentconversation_conversation_id'), table_name='currentconversation')
    op.drop_table('currentconversation')
