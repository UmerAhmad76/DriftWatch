"""Add scoped producer credentials and bind each installation to its tenant."""

import os

from alembic import op
from sqlalchemy import text

revision = "004"
down_revision = "003"


def upgrade():
    db = op.get_bind()
    db.exec_driver_sql("""
    CREATE TABLE workspace_identity(singleton boolean PRIMARY KEY DEFAULT true CHECK(singleton), tenant text NOT NULL);
    ALTER TABLE users DROP CONSTRAINT users_role_check;
    ALTER TABLE users ADD CONSTRAINT users_role_check CHECK(role IN ('admin','viewer','engineer','operator','reviewer','auditor'));
    ALTER TABLE api_keys ADD COLUMN scopes text[] NOT NULL DEFAULT ARRAY['predict','events','labels'],
        ADD COLUMN expires timestamptz, ADD COLUMN last_used timestamptz,
        ADD CONSTRAINT key_scopes CHECK(cardinality(scopes)>0 AND scopes <@ ARRAY['predict','events','labels']);
    CREATE UNIQUE INDEX api_keys_prefix ON api_keys(prefix);
    CREATE INDEX audit_time ON audit(at DESC);
    """)
    db.execute(
        text("INSERT INTO workspace_identity(tenant) VALUES(:name)"),
        {"name": os.getenv("DW_TENANT", "")},
    )


def downgrade():
    op.get_bind().exec_driver_sql("""
    DROP INDEX audit_time;
    DROP INDEX api_keys_prefix;
    ALTER TABLE api_keys DROP COLUMN scopes, DROP COLUMN expires, DROP COLUMN last_used;
    ALTER TABLE users DROP CONSTRAINT users_role_check;
    ALTER TABLE users ADD CONSTRAINT users_role_check CHECK(role IN ('admin','viewer','engineer'));
    DROP TABLE workspace_identity;
    """)
