"""Rename user to employee and superuser to administrator

Revision ID: a5f2c7e9d014
Revises: c4e8a1d97b35
Create Date: 2026-12-10 00:00:02.000000

"""
from alembic import op


# revision identifiers, used by Alembic.
revision = 'a5f2c7e9d014'
down_revision = 'c4e8a1d97b35'
branch_labels = None
depends_on = None


def upgrade():
    # Renames keep every row, so existing accounts and their sessions stay valid.
    op.rename_table('user', 'employee')
    op.alter_column('employee', 'is_superuser', new_column_name='is_administrator')
    op.execute('ALTER INDEX ix_user_email RENAME TO ix_employee_email')
    op.execute('ALTER TABLE employee RENAME CONSTRAINT user_pkey TO employee_pkey')


def downgrade():
    op.execute('ALTER TABLE employee RENAME CONSTRAINT employee_pkey TO user_pkey')
    op.execute('ALTER INDEX ix_employee_email RENAME TO ix_user_email')
    op.alter_column('employee', 'is_administrator', new_column_name='is_superuser')
    op.rename_table('employee', 'user')
