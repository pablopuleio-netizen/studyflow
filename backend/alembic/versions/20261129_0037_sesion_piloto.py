"""Cuenta y sesión del piloto.

Revision ID: 20261129_0037
Revises: 20261129_0036
"""

from alembic import op
import sqlalchemy as sa

revision = "20261129_0037"
down_revision = "20261129_0036"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("usuario", sa.Column("cuenta", sa.String(80), nullable=True))
    op.add_column("usuario", sa.Column("clave_hash", sa.String(200), nullable=True))
    op.create_index("usuario_cuenta", "usuario", ["cuenta"], unique=True)
    op.create_table(
        "sesion_acceso",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("token_hash", sa.String(64), nullable=False, unique=True),
        sa.Column("usuario_id", sa.Integer(), sa.ForeignKey("usuario.id"), nullable=False),
        sa.Column("vence_en", sa.DateTime(timezone=True), nullable=False),
    )
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON sesion_acceso TO studyflow_app")
    op.execute("GRANT USAGE, SELECT ON SEQUENCE sesion_acceso_id_seq TO studyflow_app")


def downgrade() -> None:
    op.drop_table("sesion_acceso")
    op.drop_index("usuario_cuenta", table_name="usuario")
    op.drop_column("usuario", "clave_hash")
    op.drop_column("usuario", "cuenta")
