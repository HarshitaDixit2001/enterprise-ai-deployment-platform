
"""backfill completed experiment progress

Revision ID: 26ebbbcec77d
Revises: 410515668756
"""

from alembic import op
import sqlalchemy as sa


revision = "26ebbbcec77d"
down_revision = "410515668756"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()

    experiments = sa.table(
        "evaluation_experiments",
        sa.column("experiment_id", sa.String(36)),
        sa.column("status", sa.String(20)),
        sa.column("metrics", sa.JSON()),
        sa.column("total_cases", sa.Integer()),
        sa.column("completed_cases", sa.Integer()),
    )

    rows = bind.execute(
        sa.select(
            experiments.c.experiment_id,
            experiments.c.metrics,
        )
        .where(experiments.c.status == "completed")
        .where(experiments.c.metrics.is_not(None))
    ).mappings()

    for row in rows:
        metrics = row["metrics"]

        if not isinstance(metrics, dict):
            continue

        total_cases = metrics.get("total_cases")

        if (
            isinstance(total_cases, int)
            and not isinstance(total_cases, bool)
            and total_cases > 0
        ):
            bind.execute(
                sa.update(experiments)
                .where(
                    experiments.c.experiment_id == row["experiment_id"]
                )
                .values(
                    total_cases=total_cases,
                    completed_cases=total_cases,
                )
            )


def downgrade() -> None:
    # Preserve populated progress counters when this data migration is reversed.
    pass
