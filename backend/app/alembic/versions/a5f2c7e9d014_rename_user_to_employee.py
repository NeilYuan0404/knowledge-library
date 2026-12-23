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


def rename_constraints(old_prefix, new_prefix, old_column, new_column):
    """Rename the primary key and, from Postgres 18, the named NOT NULL constraints."""
    op.execute(f"""
        DO $$
        DECLARE
            old_name text;
        BEGIN
            FOR old_name IN
                SELECT conname FROM pg_constraint
                WHERE conrelid = 'employee'::regclass
                AND starts_with(conname, '{old_prefix}_')
            LOOP
                EXECUTE format(
                    'ALTER TABLE employee RENAME CONSTRAINT %I TO %I',
                    old_name,
                    replace(
                        regexp_replace(old_name, '^{old_prefix}_', '{new_prefix}_'),
                        '{old_column}',
                        '{new_column}'
                    )
                );
            END LOOP;
        END $$
    """)


def upgrade():
    # Renames keep every row, so existing accounts and their sessions stay valid.
    op.rename_table('user', 'employee')
    op.alter_column('employee', 'is_superuser', new_column_name='is_administrator')
    op.execute('ALTER INDEX ix_user_email RENAME TO ix_employee_email')
    rename_constraints('user', 'employee', 'is_superuser', 'is_administrator')


def downgrade():
    rename_constraints('employee', 'user', 'is_administrator', 'is_superuser')
    op.execute('ALTER INDEX ix_employee_email RENAME TO ix_user_email')
    op.alter_column('employee', 'is_administrator', new_column_name='is_superuser')
    op.rename_table('employee', 'user')
