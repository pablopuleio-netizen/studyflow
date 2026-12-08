"""Procedencia explícita en medicion_historica (alpha/demo/test/desconocido).

Revision ID: 20261208_0051
Revises: 20261208_0050
"""

from alembic import op
import sqlalchemy as sa

revision = "20261208_0051"
down_revision = "20261208_0050"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "medicion_historica",
        sa.Column("fuente", sa.String(16), nullable=False, server_default="desconocido"),
    )
    # Semillas demo conocidas (código + visitas seed), no solo prefijo.
    op.execute(
        """
        UPDATE medicion_historica
        SET fuente = 'demo'
        WHERE participante IN ('DEMO-360', 'DEMO-PARCIAL', 'DEMO-TEL', 'DEMO-UNO')
           OR visita_origen IN ('3601','3602','3603','3604','3605','p1','t1','u1')
           OR participante ~* '^DEMO([_-]|$)'
        """
    )
    op.execute(
        """
        UPDATE medicion_historica
        SET fuente = 'test'
        WHERE fuente = 'desconocido'
          AND (
            participante ~* '^(FICTICIO|TEST|QA)([_-]|$)'
            OR protocolo ~* '^(FICTICIO|TEST|QA)([_-]|$)'
          )
        """
    )
    # Formato Alpha tipico CODIGO-CENTRO-ID: solo si aún desconocido.
    op.execute(
        """
        UPDATE medicion_historica
        SET fuente = 'alpha'
        WHERE fuente = 'desconocido'
          AND participante ~* '^[A-Z0-9]+(-[A-Z0-9]+)+-[0-9]{4,}-[0-9]{3,}$'
        """
    )


def downgrade() -> None:
    op.drop_column("medicion_historica", "fuente")
