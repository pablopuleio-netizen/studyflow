"""Identidad canónica en histórico: etiqueta Alpha, protocolo_id y alias locales.

Revision ID: 20261208_0050
Revises: 20261208_0049
"""

from alembic import op
import sqlalchemy as sa

revision = "20261208_0050"
down_revision = "20261208_0049"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("medicion_historica", sa.Column("protocolo_etiqueta_alpha", sa.String(80), nullable=True))
    op.add_column("medicion_historica", sa.Column("protocolo_id", sa.Integer(), sa.ForeignKey("protocolo.id"), nullable=True))
    op.execute(
        "UPDATE medicion_historica SET protocolo_etiqueta_alpha = protocolo "
        "WHERE protocolo_etiqueta_alpha IS NULL"
    )
    # Alias locales del piloto GZVA (centro del protocolo J2A-MC-GZVA): no globales.
    op.execute(
        """
        INSERT INTO referencia_externa (centro_id, protocolo_id, sistema, tipo, id_externo, alcance, entidad, entidad_id, creado_en)
        SELECT p.centro_id, p.id, 'alpha', 'alias_codigo', alias.id_externo, 'historico', 'protocolo', p.id, NOW()
        FROM protocolo p
        CROSS JOIN (VALUES ('02'), ('GZVA')) AS alias(id_externo)
        WHERE p.codigo = 'J2A-MC-GZVA' AND p.referencia_origen = '28'
          AND NOT EXISTS (
            SELECT 1 FROM referencia_externa r
            WHERE r.centro_id = p.centro_id
              AND r.sistema = 'alpha'
              AND r.tipo = 'alias_codigo'
              AND r.id_externo = alias.id_externo
              AND r.entidad = 'protocolo'
              AND r.entidad_id = p.id
          )
        """
    )
    op.execute(
        """
        UPDATE medicion_historica m
        SET protocolo_id = p.id
        FROM protocolo p
        WHERE p.centro_id = m.centro_id
          AND (
            m.protocolo = p.codigo
            OR (p.codigo = 'J2A-MC-GZVA' AND p.referencia_origen = '28' AND m.protocolo IN ('02', 'GZVA', '28'))
          )
          AND m.protocolo_id IS NULL
        """
    )


def downgrade() -> None:
    op.execute(
        "DELETE FROM referencia_externa WHERE sistema='alpha' AND tipo='alias_codigo' "
        "AND id_externo IN ('02','GZVA') AND alcance='historico'"
    )
    op.drop_column("medicion_historica", "protocolo_id")
    op.drop_column("medicion_historica", "protocolo_etiqueta_alpha")
