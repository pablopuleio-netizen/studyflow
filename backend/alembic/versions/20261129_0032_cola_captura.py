"""Captura colaborativa del histórico.

Revision ID: 20261129_0032
Revises: 20261129_0031
"""

from alembic import op
import sqlalchemy as sa

revision = "20261129_0032"
down_revision = "20261129_0031"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("medicion_historica", sa.Column("seccion", sa.String(80), nullable=True))
    op.add_column("medicion_historica", sa.Column("capturado_por", sa.Integer(), nullable=True))
    op.add_column("medicion_historica", sa.Column("observado_en", sa.DateTime(timezone=True), nullable=True))
    op.create_table(
        "cola_captura",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("centro_id", sa.Integer(), sa.ForeignKey("centro.id"), nullable=False),
        sa.Column("protocolo", sa.String(80), nullable=False),
        sa.Column("participante", sa.String(64), nullable=False),
        sa.Column("visita", sa.String(40), nullable=False),
        sa.Column("visita_origen", sa.String(64), nullable=False),
        sa.Column("fecha", sa.Date(), nullable=True),
        sa.Column("modificado", sa.DateTime(timezone=True), nullable=True),
        sa.Column("estado", sa.String(16), nullable=False),
        sa.Column("ultimo_error", sa.String(200), nullable=True),
        sa.Column("actualizado_en", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("centro_id", "protocolo", "participante", "visita_origen"),
    )
    for tabla in ("medicion_historica", "cola_captura"):
        op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {tabla} TO studyflow_app")
    op.execute("GRANT USAGE, SELECT ON SEQUENCE cola_captura_id_seq TO studyflow_app")
    op.execute("ALTER TABLE cola_captura ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE cola_captura FORCE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY centro_actual ON cola_captura "
        "USING (centro_id = centro_de_sesion()) WITH CHECK (centro_id = centro_de_sesion())"
    )


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS centro_actual ON cola_captura")
    op.drop_table("cola_captura")
    op.drop_column("medicion_historica", "observado_en")
    op.drop_column("medicion_historica", "capturado_por")
    op.drop_column("medicion_historica", "seccion")
