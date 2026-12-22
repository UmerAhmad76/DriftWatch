import os

from alembic import context
from sqlalchemy import create_engine
from sqlalchemy.pool import NullPool

from backend.tenancy import tenant

url = os.environ["DATABASE_URL"].replace("postgresql://", "postgresql+psycopg://", 1)
with create_engine(url, poolclass=NullPool).connect() as conn:
    context.configure(connection=conn)
    with context.begin_transaction():
        conn.exec_driver_sql("SELECT pg_advisory_xact_lock(117118)")
        if conn.exec_driver_sql("SELECT to_regclass('workspace_identity')").scalar():
            actual = conn.exec_driver_sql(
                "SELECT tenant FROM workspace_identity"
            ).scalar_one()
            if actual != tenant:
                raise RuntimeError("Database belongs to another DriftWatch tenant")
        context.run_migrations()
