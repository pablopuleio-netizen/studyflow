"""Conteos antes/después de identidad canónica (solo lectura)."""

from collections import defaultdict

from sqlalchemy import create_engine, select, text
from sqlalchemy.orm import Session

from app.clinical.models import Centro, MedicionHistorica
from app.clinical.protocolo_identidad import (
    aliases_por_centro,
    dedupe_mediciones_lectura,
    resolver_protocolo,
)


def main() -> None:
    # Superusuario de migración: lectura de verificación sin RLS.
    engine = create_engine(
        "postgresql+psycopg://studyflow:studyflow@clinical-db:5432/studyflow_clinical"
    )
    with Session(engine) as session:
        centros = list(session.scalars(select(Centro)))
        print("centros", [(c.id, c.codigo) for c in centros])
        for centro in centros:
            session.execute(
                text("SELECT set_config('app.centro_id', :centro, true)"),
                {"centro": str(centro.id)},
            )
            filas = list(
                session.scalars(
                    select(MedicionHistorica).where(MedicionHistorica.centro_id == centro.id)
                )
            )
            if not filas:
                continue

            def canon(f: MedicionHistorica) -> str:
                return resolver_protocolo(session, centro.id, f.protocolo).codigo_canonico

            antes_proto = len({f.protocolo for f in filas})
            antes_part = len({(f.protocolo, f.participante) for f in filas})
            antes_vis = len({(f.protocolo, f.participante, f.visita_origen) for f in filas})
            antes_med = len(filas)

            elegidas, conflictos = dedupe_mediciones_lectura(filas, canon="J2A-MC-GZVA")
            despues_proto = len({canon(f) for f in elegidas})
            despues_part = len({(canon(f), f.participante) for f in elegidas})
            despues_vis = len({(canon(f), f.participante, f.visita_origen) for f in elegidas})

            grupos: dict[tuple, list] = defaultdict(list)
            for f in filas:
                grupos[(canon(f), f.participante, f.visita_origen, f.variable, f.toma)].append(f)
            unicas = 0
            confl = 0
            for items in grupos.values():
                vals = {str(i.valor) for i in items}
                if len(vals) > 1:
                    confl += 1
                    unicas += len(items)
                else:
                    unicas += 1

            print(f"centro={centro.codigo} id={centro.id}")
            print("  aliases_j2a", aliases_por_centro(session, centro.id).get("J2A-MC-GZVA"))
            print(
                "  ANTES  protocolos=",
                antes_proto,
                "participantes=",
                antes_part,
                "visitas=",
                antes_vis,
                "mediciones=",
                antes_med,
            )
            print(
                "  DESPUES protocolos=",
                despues_proto,
                "participantes=",
                despues_part,
                "visitas=",
                despues_vis,
                "mediciones_unicas=",
                unicas,
                "conflictos=",
                confl,
            )
            print(
                "  filas_fisicas=",
                len(filas),
                "elegidas_lectura=",
                len(elegidas),
                "conflictos_dedupe=",
                len(conflictos),
            )
            con_id = sum(1 for f in filas if f.protocolo_id is not None)
            print("  con_protocolo_id=", con_id, "sin=", len(filas) - con_id)
            print(
                "  con_etiqueta_alpha=",
                sum(1 for f in filas if f.protocolo_etiqueta_alpha),
            )


if __name__ == "__main__":
    main()
