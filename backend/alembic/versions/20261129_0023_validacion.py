"""Observaciones de validación. No aprueban la carátula.

Revision ID: 20261129_0023
Revises: 20261129_0022
"""

from alembic import op
import sqlalchemy as sa

revision = "20261129_0023"
down_revision = "20261129_0022"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "validacion_observacion",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("centro_id", sa.Integer, sa.ForeignKey("centro.id"), nullable=False),
        sa.Column("config_id", sa.Integer, sa.ForeignKey("caratula_config.id"), nullable=False),
        sa.Column("codigo", sa.String(40), nullable=False),
        sa.Column("grupo", sa.String(32), nullable=False),
        sa.Column("texto", sa.String(300), nullable=False),
        sa.Column("detalle", sa.Text, nullable=False),
        sa.Column("estado", sa.String(16), nullable=False),
        sa.Column("revisor_id", sa.Integer, sa.ForeignKey("usuario.id"), nullable=True),
        sa.Column("revisado_en", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("config_id", "codigo"),
    )
    op.execute("ALTER TABLE validacion_observacion ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE validacion_observacion FORCE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY centro_actual ON validacion_observacion USING (centro_id = centro_de_sesion()) WITH CHECK (centro_id = centro_de_sesion())"
    )
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON validacion_observacion TO studyflow_app")
    op.execute("GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO studyflow_app")


def downgrade() -> None:
    op.drop_table("validacion_observacion")
