"""Catálogo Alpha por protocolo + índice de búsqueda del histórico.

Revision ID: 20261216_0055
Revises: 20261208_0054
"""

from alembic import op
import sqlalchemy as sa

revision = "20261216_0055"
down_revision = "20261208_0054"
branch_labels = None
depends_on = None


def _rls(tabla: str) -> None:
    op.execute(f"ALTER TABLE {tabla} ENABLE ROW LEVEL SECURITY")
    op.execute(
        f"CREATE POLICY centro_actual ON {tabla} "
        f"USING (centro_id = centro_de_sesion()) WITH CHECK (centro_id = centro_de_sesion())"
    )
    op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {tabla} TO studyflow_app")
    op.execute(f"GRANT USAGE, SELECT ON SEQUENCE {tabla}_id_seq TO studyflow_app")


def upgrade() -> None:
    op.create_table(
        "catalogo_alpha_protocolo",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("centro_id", sa.Integer(), sa.ForeignKey("centro.id"), nullable=False),
        sa.Column("codigo", sa.String(80), nullable=False),
        sa.Column("alpha_id", sa.String(64), nullable=False),
        sa.Column("etiqueta", sa.String(120), nullable=False, server_default=""),
        sa.Column("participantes", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("visitas", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("actualizado_en", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("centro_id", "codigo", name="uq_catalogo_alpha_codigo"),
        sa.UniqueConstraint("centro_id", "alpha_id", name="uq_catalogo_alpha_id"),
    )
    op.create_index(
        "ix_catalogo_alpha_centro",
        "catalogo_alpha_protocolo",
        ["centro_id", "codigo"],
    )
    op.create_index(
        "ix_medicion_historica_centro_proto_part",
        "medicion_historica",
        ["centro_id", "protocolo", "participante"],
    )
    _rls("catalogo_alpha_protocolo")


def downgrade() -> None:
    op.drop_index("ix_medicion_historica_centro_proto_part", table_name="medicion_historica")
    op.drop_index("ix_catalogo_alpha_centro", table_name="catalogo_alpha_protocolo")
    op.drop_table("catalogo_alpha_protocolo")
