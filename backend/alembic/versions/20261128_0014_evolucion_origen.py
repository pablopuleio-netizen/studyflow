"""Autoría de evoluciones de Alpha y correspondencia manual.

Revision ID: 20261128_0014
Revises: 20261128_0013
"""

from alembic import op
import sqlalchemy as sa

revision = "20261128_0014"
down_revision = "20261128_0013"
branch_labels = None
depends_on = None

TABLAS = ("evolucion_origen", "correspondencia_usuario")


def upgrade() -> None:
    op.create_table(
        "evolucion_origen",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("centro_id", sa.Integer, sa.ForeignKey("centro.id"), nullable=False),
        sa.Column("protocolo_id", sa.Integer, sa.ForeignKey("protocolo.id"), nullable=False),
        sa.Column("participante_id", sa.Integer, sa.ForeignKey("participante.id"), nullable=False),
        sa.Column("sistema", sa.String(32), nullable=False),
        sa.Column("id_externo", sa.String(64), nullable=False),
        sa.Column("visita_externa", sa.String(64), nullable=False),
        sa.Column("creado_en", sa.DateTime(timezone=True), nullable=False),
        sa.Column("autor_origen", sa.String(64), nullable=False),
        sa.Column("modificado_en", sa.DateTime(timezone=True), nullable=True),
        sa.Column("modificado_por_origen", sa.String(64), nullable=True),
        sa.UniqueConstraint("centro_id", "sistema", "id_externo"),
    )
    op.create_table(
        "correspondencia_usuario",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("centro_id", sa.Integer, sa.ForeignKey("centro.id"), nullable=False),
        sa.Column("sistema", sa.String(32), nullable=False),
        sa.Column("id_externo", sa.String(64), nullable=False),
        sa.Column("usuario_id", sa.Integer, sa.ForeignKey("usuario.id"), nullable=True),
        sa.Column("creado_en", sa.DateTime(timezone=True), nullable=False),
        sa.Column("actualizado_en", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("centro_id", "sistema", "id_externo"),
    )
    for tabla in TABLAS:
        op.execute(f"ALTER TABLE {tabla} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {tabla} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY centro_actual ON {tabla} USING (centro_id = centro_de_sesion()) WITH CHECK (centro_id = centro_de_sesion())"
        )
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO studyflow_app")
    op.execute("GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO studyflow_app")


def downgrade() -> None:
    for tabla in reversed(TABLAS):
        op.execute(f"DROP POLICY IF EXISTS centro_actual ON {tabla}")
        op.drop_table(tabla)
