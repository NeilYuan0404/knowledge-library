"""Rename employee to user

Revision ID: c8e1a4b7d930
Revises: 5e9a3c7b1d28
Create Date: 2026-12-21 00:00:00.000000

"""

from alembic import op

# revision identifiers, used by Alembic.
revision = "c8e1a4b7d930"
down_revision = "5e9a3c7b1d28"
branch_labels = None
depends_on = None


def rename_table_constraints(table: str, old_prefix: str, new_prefix: str) -> None:
    """Rename primary-key and named NOT NULL constraints after a table rename."""
    op.execute(
        f"""
        DO $$
        DECLARE
            old_name text;
        BEGIN
            FOR old_name IN
                SELECT conname FROM pg_constraint
                WHERE conrelid = '"{table}"'::regclass
                AND starts_with(conname, '{old_prefix}_')
            LOOP
                EXECUTE format(
                    'ALTER TABLE "{table}" RENAME CONSTRAINT %I TO %I',
                    old_name,
                    regexp_replace(old_name, '^{old_prefix}_', '{new_prefix}_')
                );
            END LOOP;
        END $$
        """
    )


def rename_referencing_constraints(old: str, new: str) -> None:
    # After the table rename, FK definitions no longer contain the old table
    # name, so match leftover names such as conversation_employee_id_fkey.
    op.execute(
        f"""
        DO $$
        DECLARE
            rec record;
        BEGIN
            FOR rec IN
                SELECT conrelid::regclass AS table_name, conname
                FROM pg_constraint
                WHERE contype = 'f'
                AND conname LIKE '%{old}%'
            LOOP
                EXECUTE format(
                    'ALTER TABLE %s RENAME CONSTRAINT %I TO %I',
                    rec.table_name,
                    rec.conname,
                    replace(rec.conname, '{old}', '{new}')
                );
            END LOOP;
        END $$
        """
    )


def upgrade() -> None:
    # Keep every account, membership, Document, and Conversation.
    # "user" is reserved in Postgres, so later SQL quotes the table name.
    op.rename_table("employee", "user")
    op.execute("ALTER INDEX ix_employee_email RENAME TO ix_user_email")
    rename_table_constraints("user", "employee", "user")
    op.alter_column("workspacemembership", "employee_id", new_column_name="user_id")
    op.execute(
        "ALTER INDEX ix_workspacemembership_employee_id RENAME TO ix_workspacemembership_user_id"
    )
    op.alter_column("conversation", "employee_id", new_column_name="user_id")
    op.execute(
        "ALTER INDEX ix_conversation_employee_id RENAME TO ix_conversation_user_id"
    )
    rename_referencing_constraints("employee", "user")


def downgrade() -> None:
    rename_referencing_constraints("user", "employee")
    op.execute(
        "ALTER INDEX ix_conversation_user_id RENAME TO ix_conversation_employee_id"
    )
    op.alter_column("conversation", "user_id", new_column_name="employee_id")
    op.execute(
        "ALTER INDEX ix_workspacemembership_user_id RENAME TO ix_workspacemembership_employee_id"
    )
    op.alter_column("workspacemembership", "user_id", new_column_name="employee_id")
    rename_table_constraints("user", "user", "employee")
    op.execute("ALTER INDEX ix_user_email RENAME TO ix_employee_email")
    op.rename_table("user", "employee")
