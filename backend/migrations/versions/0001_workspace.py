"""Initial workflow storage. Accept databases bootstrapped by the local app."""

import sqlalchemy as sa
from alembic import op

revision = "0001_workspace"
down_revision = None


def upgrade():
    if sa.inspect(op.get_bind()).has_table("workflow_records"):
        return
    op.create_table(
        "workflow_records",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("dataset", sa.String(), index=True, nullable=False),
        sa.Column("owner", sa.String(), index=True, nullable=False),
        sa.Column("kind", sa.String(), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("data", sa.JSON(), nullable=False),
        sa.Column("created", sa.Float()),
    )


def downgrade():
    op.drop_table("workflow_records")
