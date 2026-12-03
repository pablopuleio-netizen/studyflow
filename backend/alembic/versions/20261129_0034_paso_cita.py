"""Pasos de una cita: laboratorio, ECG y atención.

Revision ID: 20261129_0034
Revises: 20261129_0033
"""

from alembic import op
import sqlalchemy as sa

revision = "20261129_0034"
down_revision = "20261129_0033"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "paso_cita",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("centro_id", sa.Integer(), sa.ForeignKey("centro.id"), nullable=False),
        sa.Column("fecha", sa.Date(), nullable=False),
        sa.Column("cita_id", sa.String(180), nullable=False),
        sa.Column("paso", sa.String(20), nullable=False),
        sa.Column("nombre", sa.String(160), nullable=False),
        sa.Column("etiqueta", sa.String(80), nullable=False),
        sa.Column("hora", sa.String(5), nullable=False),
        sa.Column("usuario_id", sa.Integer(), nullable=False),
        sa.Column("registrada_en", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("centro_id", "fecha", "cita_id", "paso"),
    )
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON paso_cita TO studyflow_app")
    op.execute("GRANT USAGE, SELECT ON SEQUENCE paso_cita_id_seq TO studyflow_app")
    op.execute("ALTER TABLE paso_cita ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE paso_cita FORCE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY centro_actual ON paso_cita "
        "USING (centro_id = centro_de_sesion()) WITH CHECK (centro_id = centro_de_sesion())"
    )


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS centro_actual ON paso_cita")
    op.drop_table("paso_cita")
