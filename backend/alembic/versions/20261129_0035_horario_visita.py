"""Horas manuales de los procedimientos de la visita.

Revision ID: 20261129_0035
Revises: 20261129_0034
"""

from alembic import op
import sqlalchemy as sa

revision = "20261129_0035"
down_revision = "20261129_0034"
branch_labels = None
depends_on = None


def _tabla(nombre: str, momento: str) -> None:
    op.create_table(
        nombre,
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("centro_id", sa.Integer(), sa.ForeignKey("centro.id"), nullable=False),
        sa.Column("fecha", sa.Date(), nullable=False),
        sa.Column("cita_id", sa.String(180), nullable=False),
        sa.Column("procedimiento", sa.String(160), nullable=False),
        sa.Column("hora", sa.String(5), nullable=False),
        sa.Column("usuario_id", sa.Integer(), nullable=False),
        sa.Column(momento, sa.DateTime(timezone=True), nullable=False),
    )
    op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {nombre} TO studyflow_app")
    op.execute(f"GRANT USAGE, SELECT ON SEQUENCE {nombre}_id_seq TO studyflow_app")
    op.execute(f"ALTER TABLE {nombre} ENABLE ROW LEVEL SECURITY")
    op.execute(f"ALTER TABLE {nombre} FORCE ROW LEVEL SECURITY")
    op.execute(
        f"CREATE POLICY centro_actual ON {nombre} "
        "USING (centro_id = centro_de_sesion()) WITH CHECK (centro_id = centro_de_sesion())"
    )


def upgrade() -> None:
    _tabla("horario_visita", "actualizado_en")
    op.create_unique_constraint("horario_visita_cita_procedimiento", "horario_visita", ["centro_id", "fecha", "cita_id", "procedimiento"])
    _tabla("horario_cambio", "cambiado_en")


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS centro_actual ON horario_cambio")
    op.execute("DROP POLICY IF EXISTS centro_actual ON horario_visita")
    op.drop_table("horario_cambio")
    op.drop_table("horario_visita")
