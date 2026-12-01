
"""add experiment provenance to deployment records

Revision ID: c7d4a91e2b60
Revises: 8fbe4ec791ea
Create Date: 2026-12-01
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "c7d4a91e2b60"
down_revision: Union[str, Sequence[str], None] = "8fbe4ec791ea"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("deployment_records") as batch_op:
        batch_op.add_column(
            sa.Column("experiment_id", sa.String(length=36), nullable=True)
        )
        batch_op.create_foreign_key(
            "fk_deployment_records_experiment_id",
            "evaluation_experiments",
            ["experiment_id"],
            ["experiment_id"],
            ondelete="RESTRICT",
        )
        batch_op.create_index(
            "ix_deployment_records_experiment_id",
            ["experiment_id"],
            unique=False,
        )


def downgrade() -> None:
    with op.batch_alter_table("deployment_records") as batch_op:
        batch_op.drop_index("ix_deployment_records_experiment_id")
        batch_op.drop_constraint(
            "fk_deployment_records_experiment_id",
            type_="foreignkey",
        )
        batch_op.drop_column("experiment_id")
