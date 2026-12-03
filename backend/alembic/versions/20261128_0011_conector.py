"""Estado de la consulta periódica al origen. No guarda secretos.

Revision ID: 20261128_0011
Revises: 20261128_0010
"""

from alembic import op
import sqlalchemy as sa

revision = "20261128_0011"
down_revision = "20261128_0010"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "consulta_conector",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("centro_id", sa.Integer, sa.ForeignKey("centro.id"), nullable=False),
        sa.Column("sistema", sa.String(32), nullable=False),
        sa.Column("estado", sa.String(32), nullable=False, server_default="sin_credencial"),
        sa.Column("pagina", sa.Integer, nullable=False, server_default="1"),
        sa.Column("ultima_consulta", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ultimo_error", sa.String(300), nullable=True),
        sa.UniqueConstraint("centro_id", "sistema"),
    )
    op.execute("ALTER TABLE consulta_conector ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE consulta_conector FORCE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY centro_actual ON consulta_conector USING (centro_id = centro_de_sesion()) WITH CHECK (centro_id = centro_de_sesion())"
    )
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO studyflow_app")
    op.execute("GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO studyflow_app")


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS centro_actual ON consulta_conector")
    op.drop_table("consulta_conector")
