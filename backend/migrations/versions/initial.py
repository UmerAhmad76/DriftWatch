from pathlib import Path

from alembic import op

revision = "001"
down_revision = None


def upgrade():
    op.get_bind().exec_driver_sql(
        Path(__file__).parents[2].joinpath("schema.sql").read_text()
    )


def downgrade():
    raise RuntimeError(
        "The original schema may predate Alembic. Restore a backup instead."
    )
