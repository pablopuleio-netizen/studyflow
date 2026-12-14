#!/usr/bin/env python3
"""Diagnóstico solo lectura: FC con valores bajos (~14) en medicion_historica.

No modifica datos. No consulta Alpha remoto. No inicia sync.
"""

from __future__ import annotations

import json
from collections import Counter, defaultdict

from sqlalchemy import create_engine, select, text
from sqlalchemy.orm import Session

from app.clinical.models import Campo, MedicionHistorica, MedicionHistoricaRevision

DB = "postgresql+psycopg://studyflow:studyflow@clinical-db:5432/studyflow_clinical"


def num(v):
    try:
        return float(str(v or "").replace(",", "."))
    except ValueError:
        return None


def main() -> None:
    engine = create_engine(DB)
    out: dict = {}
    with Session(engine) as s:
        s.execute(text("SELECT set_config('app.centro_id', '7', true)"))

        filas = list(
            s.scalars(
                select(MedicionHistorica).where(
                    MedicionHistorica.centro_id == 7,
                    MedicionHistorica.variable == "fc",
                )
            )
        )
        out["total_fc"] = len(filas)

        bajos = [f for f in filas if (n := num(f.valor)) is not None and n <= 30]
        muy_bajos = [f for f in filas if (n := num(f.valor)) is not None and 10 <= n <= 20]
        exactamente_14 = [f for f in filas if num(f.valor) == 14.0]
        hist = Counter()
        for f in filas:
            n = num(f.valor)
            if n is None:
                continue
            if n < 10:
                hist["<10"] += 1
            elif n <= 20:
                hist["10-20"] += 1
            elif n < 40:
                hist["21-39"] += 1
            elif n <= 130:
                hist["40-130"] += 1
            else:
                hist[">130"] += 1
        out["histograma_fc"] = dict(hist)
        out["fc_le_30"] = len(bajos)
        out["fc_10_a_20"] = len(muy_bajos)
        out["fc_eq_14"] = len(exactamente_14)
        out["fuentes_fc_10_20"] = dict(Counter(f.fuente for f in muy_bajos))
        out["fuentes_fc_eq_14"] = dict(Counter(f.fuente for f in exactamente_14))

        parts_14 = sorted({(f.protocolo, f.participante) for f in exactamente_14})
        out["participantes_eq_14"] = len(parts_14)
        out["muestra_participantes_eq_14"] = [
            {
                "protocolo": p,
                "participante": part,
                "n": sum(1 for f in exactamente_14 if f.protocolo == p and f.participante == part),
            }
            for p, part in parts_14[:20]
        ]

        muestra = sorted(
            exactamente_14,
            key=lambda f: (f.participante, f.fecha_clinica or f.fecha or "", f.toma or 0),
        )[:30]
        out["muestra_registros_fc_14"] = [
            {
                "id": f.id,
                "protocolo": f.protocolo,
                "participante": f.participante,
                "visita": f.visita,
                "visita_origen": f.visita_origen,
                "fecha": (f.fecha_clinica or f.fecha).isoformat() if (f.fecha_clinica or f.fecha) else None,
                "valor": f.valor,
                "valor_original": f.valor_original,
                "unidad": f.unidad,
                "unidad_original": f.unidad_original,
                "toma": f.toma,
                "posicion": f.posicion,
                "hora": f.hora,
                "seccion": f.seccion,
                "referencia_alpha": f.referencia_alpha,
                "formulario_alpha_id": f.formulario_alpha_id,
                "origen_id": f.origen_id,
                "fuente": f.fuente,
            }
            for f in muestra
        ]

        out["toma_en_fc_14"] = dict(Counter(str(f.toma) for f in exactamente_14))
        out["posicion_en_fc_14"] = dict(Counter(str(f.posicion) for f in exactamente_14))
        out["unidad_en_fc_14"] = dict(Counter(str(f.unidad) for f in exactamente_14))
        out["seccion_top_fc_14"] = Counter(str(f.seccion) for f in exactamente_14).most_common(15)
        out["refs_alpha_distintas_fc_14"] = len({f.referencia_alpha for f in exactamente_14 if f.referencia_alpha})
        out["refs_alpha_top_fc_14"] = Counter(f.referencia_alpha for f in exactamente_14 if f.referencia_alpha).most_common(15)

        # Etiquetas locales en Campo (estructura importada), si la clave coincide con referencia_alpha
        refs = {f.referencia_alpha for f in exactamente_14 if f.referencia_alpha}
        campos = list(s.scalars(select(Campo).where(Campo.clave_estable.in_(list(refs)[:500])))) if refs else []
        out["campos_local_matched"] = [
            {"clave_estable": c.clave_estable, "etiqueta": c.etiqueta, "tipo": getattr(c, "tipo", None), "nombre": getattr(c, "nombre", None)}
            for c in campos[:50]
        ]
        # Búsqueda amplia de etiquetas con frecuencia/respirat en Campo local (no Alpha live)
        campos_freq = list(
            s.scalars(
                select(Campo).where(
                    text(
                        "(lower(etiqueta) LIKE '%frecuencia%' OR lower(etiqueta) LIKE '%respirat%' "
                        "OR lower(etiqueta) LIKE '% fc%' OR lower(etiqueta) = 'fc' OR lower(etiqueta) = 'fr')"
                    )
                ).limit(200)
            )
        )
        out["campos_local_frecuencia_o_fr"] = [
            {"clave_estable": c.clave_estable, "etiqueta": c.etiqueta, "tipo": getattr(c, "tipo", None)}
            for c in campos_freq[:80]
        ]
        # ¿Alguna clave de FC=14 aparece entre campos etiquetados FR/respiratoria?
        fr_keys = {
            c.clave_estable
            for c in campos_freq
            if "respirat" in (c.etiqueta or "").casefold()
            or (c.etiqueta or "").casefold().strip() in {"fr", "frecuencia respiratoria"}
            or "respiratoria" in (c.etiqueta or "").casefold()
        }
        out["refs_fc14_que_coinciden_etiqueta_fr"] = sorted(refs & fr_keys)[:40]
        out["n_refs_fc14_vs_etiqueta_fr"] = len(refs & fr_keys)

        fc_label_keys = {
            c.clave_estable
            for c in campos_freq
            if (
                (c.etiqueta or "").casefold().strip() == "fc"
                or (c.etiqueta or "").casefold().startswith("fc ")
                or "frecuencia cardi" in (c.etiqueta or "").casefold()
                or "cardiaca" in (c.etiqueta or "").casefold()
                or "cardíaca" in (c.etiqueta or "").casefold()
            )
        }
        out["n_refs_fc14_vs_etiqueta_fc"] = len(refs & fc_label_keys)
        out["muestra_refs_fc14_con_etiqueta_fc"] = sorted(refs & fc_label_keys)[:20]

        # Patrón longitudinal bajo+alto
        por_part: dict[tuple, list] = defaultdict(list)
        for f in filas:
            if num(f.valor) is None:
                continue
            por_part[(f.protocolo, f.participante)].append(f)

        patrones = []
        for key, grupo in por_part.items():
            vals = [num(f.valor) for f in grupo]
            vals = [v for v in vals if v is not None]
            if not (any(10 <= v <= 20 for v in vals) and any(v >= 50 for v in vals)):
                continue
            orden = sorted(
                grupo,
                key=lambda f: (
                    (f.fecha_clinica or f.fecha).isoformat() if (f.fecha_clinica or f.fecha) else "",
                    f.toma or 0,
                    f.id,
                ),
            )
            patrones.append({
                "protocolo": key[0],
                "participante": key[1],
                "n_fc": len(grupo),
                "min": min(vals),
                "max": max(vals),
                "n_bajos_10_20": sum(1 for v in vals if 10 <= v <= 20),
                "serie": [
                    {
                        "visita": f.visita,
                        "fecha": (f.fecha_clinica or f.fecha).isoformat() if (f.fecha_clinica or f.fecha) else None,
                        "valor": f.valor,
                        "toma": f.toma,
                        "posicion": f.posicion,
                        "hora": f.hora,
                        "referencia_alpha": f.referencia_alpha,
                        "seccion": f.seccion,
                    }
                    for f in orden[:50]
                ],
            })
        patrones.sort(key=lambda x: (-x["n_bajos_10_20"], -x["n_fc"]))
        out["participantes_patron_bajo_y_alto"] = len(patrones)
        out["muestra_patrones"] = patrones[:6]

        # Coexistencia bajo+alto misma visita/toma
        misma = 0
        ejemplos = []
        for key, grupo in por_part.items():
            by_vt: dict[tuple, list] = defaultdict(list)
            for f in grupo:
                by_vt[(f.visita_origen, f.toma)].append(f)
            for (vo, toma), gs in by_vt.items():
                ns = [(f, num(f.valor)) for f in gs]
                if any(n is not None and 10 <= n <= 20 for _, n in ns) and any(n is not None and n >= 50 for _, n in ns):
                    misma += 1
                    if len(ejemplos) < 8:
                        ejemplos.append({
                            "protocolo": key[0],
                            "participante": key[1],
                            "visita_origen": vo,
                            "toma": toma,
                            "valores": [{"valor": f.valor, "ref": f.referencia_alpha, "pos": f.posicion, "id": f.id} for f in gs],
                        })
        out["misma_visita_toma_bajo_y_alto"] = misma
        out["ejemplos_coexistencia"] = ejemplos

        # Revisiones de una muestra de FC=14 (¿vino de otro valor?)
        ids_muestra = [f.id for f in muestra[:15]]
        revs = list(
            s.scalars(
                select(MedicionHistoricaRevision).where(MedicionHistoricaRevision.medicion_id.in_(ids_muestra))
            )
        ) if ids_muestra else []
        out["revisiones_muestra_fc14"] = [
            {
                "medicion_id": r.medicion_id,
                "valor_previo": r.valor,
                "valor_original_previo": r.valor_original,
                "variable": r.variable,
                "toma": r.toma,
                "reemplazado_en": r.reemplazado_en.isoformat() if r.reemplazado_en else None,
            }
            for r in revs[:40]
        ]

        # Criterio 360: último punto = sort fecha, visita_id, toma → [-1]
        out["criterio_ultimo_360"] = {
            "orden": ["fecha_clinica|fecha", "visita_id", "toma"],
            "seleccion": "puntos[-1] tras orden ascendente (última toma cronológica)",
            "codigo": "estadisticas._puntos_variable + _tarjeta_desde_puntos",
        }

        # Mapeo código (evidencia estática)
        out["mapeo_codigo"] = {
            "historico._clave_vital": "plano=='fc' OR startswith 'fc ' OR 'frecuencia' IN plano → fc",
            "mapa_claves.clasificar_campo": "fc | fc (…) | 'frecuencia cardi' (más estricto; exige signos_vitales)",
            "extractor.js VITAL_ORDER": ["hora", "pa sistolica", "pa diastolica", "fc"],
            "atencion VARIABLES": {"fc": "lpm", "fr": "rpm"},
            "riesgo": "heurística historico._clave_vital usa 'frecuencia' genérico; mapa oficial exige 'frecuencia cardi'",
        }

    print(json.dumps(out, ensure_ascii=False, indent=2, default=str))


if __name__ == "__main__":
    main()
