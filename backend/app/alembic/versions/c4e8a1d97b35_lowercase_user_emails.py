"""Lowercase user emails

Revision ID: c4e8a1d97b35
Revises: b7d3f0a4c2e1
Create Date: 2026-12-10 00:00:01.000000

"""
from alembic import op


# revision identifiers, used by Alembic.
revision = 'c4e8a1d97b35'
down_revision = 'b7d3f0a4c2e1'
branch_labels = None
depends_on = None


def upgrade():
    # Accounts are looked up by lowercase email, so one stored with capitals could
    # no longer sign in. If two accounts differ only in letter case, the unique index
    # stops the migration and names the email: change one of them, then run it again.
    op.execute('UPDATE "user" SET email = lower(email) WHERE email <> lower(email)')


def downgrade():
    # The original letter case is not kept, and the older code accepts lowercase.
    pass
