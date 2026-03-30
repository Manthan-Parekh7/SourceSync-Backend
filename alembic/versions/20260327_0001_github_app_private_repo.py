"""Add GitHub App installation support and repository integration metadata.

Revision ID: 20260327_0001
Revises:
Create Date: 2026-03-27
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = "20260327_0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "github_installations",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("user_id", sa.String(length=255), nullable=False),
        sa.Column("installation_id", sa.Integer(), nullable=False),
        sa.Column("account_login", sa.String(length=255), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("installation_id"),
    )
    op.create_index("ix_github_installations_installation_id", "github_installations", ["installation_id"], unique=True)
    op.create_index("ix_github_installations_user_id", "github_installations", ["user_id"], unique=False)

    op.add_column("repositories", sa.Column("integration_type", sa.String(length=32), nullable=True))
    op.add_column("repositories", sa.Column("connected_by_user_id", sa.String(length=255), nullable=True))
    op.execute("UPDATE repositories SET integration_type = 'public' WHERE integration_type IS NULL")
    op.alter_column("repositories", "integration_type", nullable=False)

    op.create_index("ix_repositories_integration_type", "repositories", ["integration_type"], unique=False)
    op.create_index("ix_repositories_connected_by_user_id", "repositories", ["connected_by_user_id"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_repositories_connected_by_user_id", table_name="repositories")
    op.drop_index("ix_repositories_integration_type", table_name="repositories")
    op.drop_column("repositories", "connected_by_user_id")
    op.drop_column("repositories", "integration_type")

    op.drop_index("ix_github_installations_user_id", table_name="github_installations")
    op.drop_index("ix_github_installations_installation_id", table_name="github_installations")
    op.drop_table("github_installations")
