"""La carátula admite un procedimiento de la planilla sin formulario de Alpha.

Revision ID: 20261129_0021
Revises: 20261129_0020
"""

from alembic import op
import sqlalchemy as sa

revision = "20261129_0021"
down_revision = "20261129_0020"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column("caratula_procedimiento", "formulario_id", existing_type=sa.Integer(), nullable=True)
    op.add_column("caratula_procedimiento", sa.Column("fuente", sa.String(16), nullable=False, server_default="alpha"))
    op.add_column("caratula_procedimiento", sa.Column("categoria", sa.String(16), nullable=False, server_default="coincide"))


def downgrade() -> None:
    op.drop_column("caratula_procedimiento", "categoria")
    op.drop_column("caratula_procedimiento", "fuente")
    op.alter_column("caratula_procedimiento", "formulario_id", existing_type=sa.Integer(), nullable=False)
