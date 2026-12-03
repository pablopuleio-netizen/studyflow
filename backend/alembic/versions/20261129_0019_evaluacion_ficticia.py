"""Juicios sobre casos ficticios. Sin texto clínico.

Revision ID: 20261129_0019
Revises: 20261129_0018
"""

from alembic import op
import sqlalchemy as sa

revision = "20261129_0019"
down_revision = "20261129_0018"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "evaluacion_ficticia",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("centro_id", sa.Integer, sa.ForeignKey("centro.id"), nullable=False),
        sa.Column("usuario_id", sa.Integer, sa.ForeignKey("usuario.id"), nullable=False),
        sa.Column("caso_id", sa.String(16), nullable=False),
        sa.Column("juicio", sa.String(32), nullable=False),
        sa.Column("creado_en", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("centro_id", "usuario_id", "caso_id"),
    )
    op.execute("ALTER TABLE evaluacion_ficticia ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE evaluacion_ficticia FORCE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY centro_actual ON evaluacion_ficticia USING (centro_id = centro_de_sesion()) WITH CHECK (centro_id = centro_de_sesion())"
    )
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO studyflow_app")
    op.execute("GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO studyflow_app")


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS centro_actual ON evaluacion_ficticia")
    op.drop_table("evaluacion_ficticia")
