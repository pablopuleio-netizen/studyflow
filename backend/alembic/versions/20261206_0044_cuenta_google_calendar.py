"""Cuenta Google de escritura Calendar vinculada al SC.

Revision ID: 20261206_0044
Revises: 20261206_0043
"""

from alembic import op
import sqlalchemy as sa

revision = "20261206_0044"
down_revision = "20261206_0043"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("usuario", sa.Column("cuenta_google_calendar", sa.String(200), nullable=False, server_default=""))


def downgrade() -> None:
    op.drop_column("usuario", "cuenta_google_calendar")
