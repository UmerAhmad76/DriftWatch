from alembic import op

revision = "002"
down_revision = "001"


def upgrade():
    op.get_bind().exec_driver_sql("""
    ALTER TABLE users ADD COLUMN otp text, ADD COLUMN pending_otp text, ADD COLUMN otp_step bigint, ADD COLUMN verified boolean NOT NULL DEFAULT false;
    ALTER TABLE sessions ADD COLUMN id bigserial UNIQUE, ADD COLUMN started timestamptz DEFAULT now(), ADD COLUMN generation int NOT NULL DEFAULT 0;
    CREATE INDEX sessions_owner ON sessions(uid,expires);
    CREATE TABLE challenges(uid int REFERENCES users ON DELETE CASCADE, purpose text, digest text UNIQUE, expires timestamptz NOT NULL, PRIMARY KEY(uid,purpose));
    CREATE TABLE limits(bucket text PRIMARY KEY, hits int NOT NULL, until_at timestamptz NOT NULL);
    CREATE INDEX runs_time ON runs(at DESC);
    CREATE INDEX jobs_due ON outbound(due,id) WHERE NOT sent AND tries<5;
    ALTER TABLE models ADD COLUMN algorithm text NOT NULL DEFAULT 'linear', ADD COLUMN categorical text[] NOT NULL DEFAULT '{}';
    ALTER TABLE versions ADD COLUMN dataset text;
    CREATE TABLE releases(model int PRIMARY KEY REFERENCES models, candidate int NOT NULL, traffic int NOT NULL CHECK(traffic BETWEEN 0 AND 50), started timestamptz DEFAULT clock_timestamp(), FOREIGN KEY(model,candidate) REFERENCES versions);
    ALTER TABLE predictions ADD COLUMN shadow float, ADD COLUMN candidate int;
    """)


def downgrade():
    op.get_bind().exec_driver_sql("""
    ALTER TABLE predictions DROP COLUMN shadow, DROP COLUMN candidate;
    DROP TABLE releases;
    ALTER TABLE versions DROP COLUMN dataset;
    ALTER TABLE models DROP COLUMN algorithm, DROP COLUMN categorical;
    DROP INDEX jobs_due;
    DROP INDEX runs_time;
    DROP TABLE limits, challenges;
    DROP INDEX sessions_owner;
    ALTER TABLE sessions DROP COLUMN generation, DROP COLUMN started, DROP COLUMN id;
    ALTER TABLE users DROP COLUMN verified, DROP COLUMN otp_step, DROP COLUMN pending_otp, DROP COLUMN otp;
    """)
