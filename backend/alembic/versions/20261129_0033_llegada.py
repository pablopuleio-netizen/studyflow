"""Llegada compartida por paciente y día.

Revision ID: 20261129_0033
Revises: 20261129_0032
"""

from alembic import op
import sqlalchemy as sa

revision = "20261129_0033"
down_revision = "20261129_0032"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "llegada",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("centro_id", sa.Integer(), sa.ForeignKey("centro.id"), nullable=False),
        sa.Column("fecha", sa.Date(), nullable=False),
        sa.Column("paciente", sa.String(160), nullable=False),
        sa.Column("nombre", sa.String(160), nullable=False),
        sa.Column("hora", sa.String(5), nullable=False),
        sa.Column("registrada_en", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("centro_id", "fecha", "paciente"),
    )
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON llegada TO studyflow_app")
    op.execute("GRANT USAGE, SELECT ON SEQUENCE llegada_id_seq TO studyflow_app")
    op.execute("ALTER TABLE llegada ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE llegada FORCE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY centro_actual ON llegada "
        "USING (centro_id = centro_de_sesion()) WITH CHECK (centro_id = centro_de_sesion())"
    )


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS centro_actual ON llegada")
    op.drop_table("llegada")
