from alembic import op

revision = "003"
down_revision = "002"


def upgrade():
    op.get_bind().exec_driver_sql("""
    ALTER TABLE versions ADD COLUMN training_data jsonb, ADD COLUMN registry_version int,
      ADD COLUMN retry_at timestamptz NOT NULL DEFAULT now();
    ALTER TABLE models ADD COLUMN registry_active int;
    CREATE INDEX registry_backlog ON versions(retry_at) WHERE registry_version IS NULL;
    """)


def downgrade():
    op.get_bind().exec_driver_sql("""
    DROP INDEX registry_backlog;
    ALTER TABLE models DROP COLUMN registry_active;
    ALTER TABLE versions DROP COLUMN training_data,DROP COLUMN registry_version,DROP COLUMN retry_at;
    """)
