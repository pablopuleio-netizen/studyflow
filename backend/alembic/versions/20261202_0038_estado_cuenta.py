"""Estado de aprobación de cuenta.

Revision ID: 20261202_0038
Revises: 20261129_0037
"""

from alembic import op
import sqlalchemy as sa

revision = "20261202_0038"
down_revision = "20261129_0037"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "usuario",
        sa.Column("estado_cuenta", sa.String(20), nullable=False, server_default="aprobado"),
    )
    op.execute("UPDATE usuario SET estado_cuenta = 'aprobado' WHERE estado_cuenta IS NULL OR estado_cuenta = ''")


def downgrade() -> None:
    op.drop_column("usuario", "estado_cuenta")
