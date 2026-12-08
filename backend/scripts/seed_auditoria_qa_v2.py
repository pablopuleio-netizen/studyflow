"""Generador sintético QA v2 — aislado de QA-AUDIT / demo legado.

- Protocolo: QA-AUDIT-V2
- Fuente: test
- Semilla reproducible: SEED
- No borra mediciones ni hallazgos previos (QA-AUDIT demo intacto).
- Registra hallazgos esperados en qa_auditoria_v2_esperado.json
"""

from __future__ import annotations

import json
import os
import random
import sys
from dataclasses import asdict, dataclass
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from sqlalchemy import select, text

from app.clinical.auditoria_motor import evaluar_y_materializar
from app.clinical.database import SessionLocal, fijar_centro
from app.clinical.models import Centro, MedicionHistorica, MedicionHistoricaRevision, Protocolo

SEED = 20261208
PROTO = "QA-AUDIT-V2"
FUENTE = "test"
N_VISITAS = 6
AHORA = datetime.now(timezone.utc)
OUT_ESPERADO = Path(__file__).with_name("qa_auditoria_v2_esperado.json")


@dataclass
class Esperado:
    caso_id: str
    regla: str
    polaridad: str  # "positivo" | "negativo"
    participante: str
    visita: str | None
    nota: str


def _oid(part: str, vo: str, var: str, toma: int | None, suf: str = "") -> str:
    t = 0 if toma in (None, 0) else int(toma)
    return f"{PROTO}|{part}|{vo}|{var}|{t}|{FUENTE}{suf}"[:200]


def _med(
    *,
    centro_id: int,
    part: str,
    visita: str,
    vo: str,
    var: str,
    valor,
    unidad: str | None,
    unidad_canonica: str | None = None,
    fecha: date,
    basal: bool = False,
    toma: int | None = None,
    hora: str | None = None,
    posicion: str | None = None,
    seccion: str | None = None,
    fuente: str = FUENTE,
    suf_oid: str = "",
) -> MedicionHistorica:
    if var in {"pa_sistolica", "pa_diastolica", "fc"}:
        toma = 1 if toma is None else toma
        posicion = posicion or "sentado"
        hora = hora or "09:15"
        unidad = unidad or ("lpm" if var == "fc" else "mmHg")
        unidad_canonica = unidad_canonica or unidad
    elif var in {"peso", "talla", "cintura"}:
        unidad = unidad or {"peso": "kg", "talla": "cm", "cintura": "cm"}[var]
        unidad_canonica = unidad_canonica if unidad_canonica is not None else unidad
    return MedicionHistorica(
        centro_id=centro_id,
        origen_id=_oid(part, vo, var, toma, suf_oid),
        protocolo=PROTO,
        participante=part,
        visita=visita,
        visita_origen=vo,
        fecha=fecha,
        fecha_clinica=fecha,
        es_basal=basal,
        rol_visita="basal" if basal or visita == "V1" else "seguimiento",
        variable=var,
        toma=toma,
        valor=str(valor),
        unidad=unidad,
        unidad_canonica=unidad_canonica,
        hora=hora,
        posicion=posicion,
        disponibilidad="si",
        referencia_alpha=f"v2-{var}",
        fuente=fuente,
        seccion=seccion,
        importado_en=AHORA,
    )


def _serie_fechas(inicio: date = date(2025, 2, 1)) -> list[date]:
    return [inicio + timedelta(days=28 * i) for i in range(N_VISITAS)]


def _clamp(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, v))


def trayectoria_paciente(rng: random.Random, perfil: str) -> list[dict]:
    """Genera N_VISITAS de signos fisiológicos coherentes (sin inconsistencias)."""
    peso0 = rng.uniform(58, 95)
    talla = round(rng.uniform(155, 185), 1)
    cintura0 = round(peso0 * 0.9 + rng.uniform(-4, 4), 1)
    pas0 = rng.randint(108, 128)
    pad0 = rng.randint(68, 82)
    fc0 = rng.randint(62, 78)

    if perfil == "estable":
        dw, dpas = 0.15, 2
    elif perfil == "aumento_gradual":
        dw, dpas = 0.45, 1.5
    elif perfil == "descenso_gradual":
        dw, dpas = -0.35, -1.2
    elif perfil == "oscilante":
        dw, dpas = 0.1, 4
    else:
        dw, dpas = 0.2, 2

    out = []
    peso = peso0
    cintura = cintura0
    pas, pad, fc = float(pas0), float(pad0), float(fc0)
    for i in range(N_VISITAS):
        if perfil == "oscilante":
            peso += rng.uniform(-0.6, 0.7)
            pas += rng.choice([-1, 0, 1, 2]) * rng.uniform(0, dpas)
        else:
            peso += dw + rng.uniform(-0.25, 0.25)
            pas += dpas * 0.15 + rng.uniform(-2.5, 2.5)
        pad += (pas - pad - 40) * 0.05 + rng.uniform(-1.5, 1.5)
        fc += rng.uniform(-3, 3)
        # Cintura acompaña al peso (~0.7 cm por kg), con ruido menor al umbral de 8 cm.
        cintura += (peso - peso0) * 0.7 - (cintura - cintura0) * 0.2 + rng.uniform(-0.4, 0.4)
        # Talla predominantemente estable (ruido << 2 cm).
        talla_i = round(talla + rng.uniform(-0.2, 0.2), 1)
        peso = _clamp(peso, 45, 140)
        pas = _clamp(pas, 95, 145)
        pad = _clamp(pad, 55, min(pas - 15, 95))
        fc = _clamp(fc, 52, 110)
        cintura = _clamp(cintura, 60, 130)
        out.append(
            {
                "peso": round(peso, 1),
                "talla": talla_i,
                "cintura": round(cintura, 1),
                "pas": int(round(pas)),
                "pad": int(round(pad)),
                "fc": int(round(fc)),
            }
        )
        peso0 = peso
        cintura0 = cintura
    return out


def main() -> None:
    rng = random.Random(SEED)
    session = SessionLocal()
    esperados: list[Esperado] = []
    batch: list[MedicionHistorica] = []
    revisiones_pendientes: list[tuple[str, str, str, str, str]] = []  # part, vo, var, valor_prev, valor_actual_hint

    try:
        session.execute(text("SELECT set_config('app.centro_id', '7', true)"))
        centro = session.scalar(select(Centro).where(Centro.id == 7)) or session.scalar(select(Centro).limit(1))
        if centro is None:
            raise SystemExit("sin centro")
        fijar_centro(session, centro.id)
        session.execute(text(f"SELECT set_config('app.centro_id', '{centro.id}', true)"))

        proto = session.scalar(select(Protocolo).where(Protocolo.centro_id == centro.id, Protocolo.codigo == PROTO))
        if proto is None:
            session.add(
                Protocolo(
                    centro_id=centro.id,
                    codigo=PROTO,
                    titulo="Protocolo QA Auditoría V2 (sintético aislado)",
                    estado="activo",
                    creado_en=AHORA,
                )
            )
            session.flush()

        existentes = {
            oid
            for (oid,) in session.execute(
                text("SELECT origen_id FROM medicion_historica WHERE centro_id=:c AND protocolo=:p"),
                {"c": centro.id, "p": PROTO},
            )
        }

        def add(m: MedicionHistorica) -> MedicionHistorica | None:
            if m.origen_id in existentes:
                return None
            existentes.add(m.origen_id)
            batch.append(m)
            return m

        def flush() -> None:
            if not batch:
                return
            session.add_all(batch)
            session.flush()
            batch.clear()

        def emit_visita(part: str, idx: int, vals: dict, fecha: date, *, basal_peso: bool = False, extra: list | None = None):
            visita = f"V{idx + 1}"
            vo = f"v2-{part}-{idx}"
            add(_med(centro_id=centro.id, part=part, visita=visita, vo=vo, var="peso", valor=vals["peso"], unidad="kg", fecha=fecha, basal=basal_peso or idx == 0))
            add(_med(centro_id=centro.id, part=part, visita=visita, vo=vo, var="talla", valor=vals["talla"], unidad="cm", fecha=fecha))
            add(_med(centro_id=centro.id, part=part, visita=visita, vo=vo, var="cintura", valor=vals["cintura"], unidad="cm", fecha=fecha))
            add(_med(centro_id=centro.id, part=part, visita=visita, vo=vo, var="pa_sistolica", valor=vals["pas"], unidad="mmHg", fecha=fecha))
            add(_med(centro_id=centro.id, part=part, visita=visita, vo=vo, var="pa_diastolica", valor=vals["pad"], unidad="mmHg", fecha=fecha))
            add(_med(centro_id=centro.id, part=part, visita=visita, vo=vo, var="fc", valor=vals["fc"], unidad="lpm", fecha=fecha))
            for m in extra or []:
                add(m)

        fechas = _serie_fechas()

        # --- Cohorte limpia: distintas trayectorias, sin inconsistencias ---
        perfiles = ["estable", "aumento_gradual", "descenso_gradual", "oscilante"]
        for i in range(80):
            part = f"SYN-V2-OK-{i:03d}"
            perfil = perfiles[i % len(perfiles)]
            serie = trayectoria_paciente(rng, perfil)
            for vi, vals in enumerate(serie):
                emit_visita(part, vi, vals, fechas[vi], basal_peso=(vi == 0))
            # Fondo longitudinal (no entra en métricas ± por regla).
            esperados.append(
                Esperado(
                    caso_id=f"FONDO-{i:03d}",
                    regla="fondo",
                    polaridad="fondo",
                    participante=part,
                    visita=None,
                    nota=f"Trayectoria {perfil}: cohorte limpia para volumen/realismo.",
                )
            )
            if len(batch) >= 400:
                flush()

        # --- Casos conocidos por regla ---
        def caso_base(part: str) -> list[dict]:
            # Serie limpia corta como fondo; el caso pisa visitas concretas después.
            return trayectoria_paciente(rng, "estable")

        # 1) peso_delta POS / NEG
        part = "SYN-V2-POS-PESO"
        serie = caso_base(part)
        serie[3]["peso"] = round(serie[2]["peso"] + 7.5, 1)  # >5 kg y >5%
        serie[3]["cintura"] = round(serie[3]["cintura"] + 4.0, 1)  # coherente, <8 cm
        for vi, vals in enumerate(serie):
            emit_visita(part, vi, vals, fechas[vi], basal_peso=(vi == 0))
        esperados.append(Esperado("POS-PESO", "clin.peso_delta", "positivo", part, "V4", "Salto de peso >5 kg / >5%."))

        part = "SYN-V2-NEG-PESO"
        serie = caso_base(part)
        for vi in range(1, N_VISITAS):
            serie[vi]["peso"] = round(serie[vi - 1]["peso"] + rng.uniform(0.2, 0.8), 1)
            serie[vi]["cintura"] = round(serie[vi - 1]["cintura"] + rng.uniform(0.1, 0.5), 1)
        for vi, vals in enumerate(serie):
            emit_visita(part, vi, vals, fechas[vi], basal_peso=(vi == 0))
        esperados.append(Esperado("NEG-PESO", "clin.peso_delta", "negativo", part, None, "Evolución gradual < umbral."))

        # 2) talla_delta POS / NEG
        part = "SYN-V2-POS-TALLA"
        serie = caso_base(part)
        serie[2]["talla"] = round(serie[1]["talla"] - 3.5, 1)  # error de transcripción / >2 cm
        for vi, vals in enumerate(serie):
            emit_visita(part, vi, vals, fechas[vi], basal_peso=(vi == 0))
        esperados.append(Esperado("POS-TALLA", "clin.talla_delta", "positivo", part, "V3", "Talla cae >2 cm (transcripción)."))

        part = "SYN-V2-NEG-TALLA"
        serie = caso_base(part)
        for vi, vals in enumerate(serie):
            vals["talla"] = round(serie[0]["talla"] + rng.uniform(-0.3, 0.3), 1)
            emit_visita(part, vi, vals, fechas[vi], basal_peso=(vi == 0))
        esperados.append(Esperado("NEG-TALLA", "clin.talla_delta", "negativo", part, None, "Talla estable."))

        # 3) cintura_delta POS / NEG
        part = "SYN-V2-POS-CINTURA"
        serie = caso_base(part)
        serie[4]["cintura"] = round(serie[3]["cintura"] + 10.0, 1)
        for vi, vals in enumerate(serie):
            emit_visita(part, vi, vals, fechas[vi], basal_peso=(vi == 0))
        esperados.append(Esperado("POS-CINTURA", "clin.cintura_delta", "positivo", part, "V5", "Δ cintura ≥8 cm."))

        part = "SYN-V2-NEG-CINTURA"
        serie = caso_base(part)
        for vi in range(1, N_VISITAS):
            serie[vi]["cintura"] = round(serie[vi - 1]["cintura"] + rng.uniform(-0.8, 0.8), 1)
        for vi, vals in enumerate(serie):
            emit_visita(part, vi, vals, fechas[vi], basal_peso=(vi == 0))
        esperados.append(Esperado("NEG-CINTURA", "clin.cintura_delta", "negativo", part, None, "Cintura con ruido menor a 8 cm."))

        # 4) pa_variacion POS / NEG
        part = "SYN-V2-POS-PAVAR"
        serie = caso_base(part)
        serie[3]["pas"] = serie[2]["pas"] + 35
        serie[3]["pad"] = min(serie[3]["pas"] - 20, serie[2]["pad"] + 10)
        for vi, vals in enumerate(serie):
            emit_visita(part, vi, vals, fechas[vi], basal_peso=(vi == 0))
        esperados.append(Esperado("POS-PAVAR", "clin.pa_variacion", "positivo", part, "V4", "Δ PAS ≥30 mmHg."))

        part = "SYN-V2-NEG-PAVAR"
        serie = caso_base(part)
        for vi in range(1, N_VISITAS):
            serie[vi]["pas"] = serie[vi - 1]["pas"] + rng.choice([-2, -1, 0, 1, 2])
            serie[vi]["pad"] = serie[vi - 1]["pad"] + rng.choice([-1, 0, 1])
            serie[vi]["pad"] = min(serie[vi]["pas"] - 15, serie[vi]["pad"])
        for vi, vals in enumerate(serie):
            emit_visita(part, vi, vals, fechas[vi], basal_peso=(vi == 0))
        esperados.append(Esperado("NEG-PAVAR", "clin.pa_variacion", "negativo", part, None, "Variación fisiológica de PA."))

        # 5) pa_incompatible POS / NEG
        part = "SYN-V2-POS-PAINC"
        serie = caso_base(part)
        serie[2]["pas"], serie[2]["pad"] = 110, 120  # PAS ≤ PAD
        for vi, vals in enumerate(serie):
            emit_visita(part, vi, vals, fechas[vi], basal_peso=(vi == 0))
        esperados.append(Esperado("POS-PAINC", "clin.pa_incompatible", "positivo", part, "V3", "PAS ≤ PAD (transcripción)."))

        part = "SYN-V2-NEG-PAINC"
        serie = caso_base(part)
        for vi, vals in enumerate(serie):
            if vals["pas"] <= vals["pad"]:
                vals["pas"] = vals["pad"] + 20
            emit_visita(part, vi, vals, fechas[vi], basal_peso=(vi == 0))
        esperados.append(Esperado("NEG-PAINC", "clin.pa_incompatible", "negativo", part, None, "PA compatible."))

        # 6) fc_inusual POS / NEG
        part = "SYN-V2-POS-FC"
        serie = caso_base(part)
        serie[4]["fc"] = 148
        for vi, vals in enumerate(serie):
            emit_visita(part, vi, vals, fechas[vi], basal_peso=(vi == 0))
        esperados.append(Esperado("POS-FC", "clin.fc_inusual", "positivo", part, "V5", "FC >130."))

        part = "SYN-V2-NEG-FC"
        serie = caso_base(part)
        for vi, vals in enumerate(serie):
            vals["fc"] = int(_clamp(vals["fc"], 55, 100))
            emit_visita(part, vi, vals, fechas[vi], basal_peso=(vi == 0))
        esperados.append(Esperado("NEG-FC", "clin.fc_inusual", "negativo", part, None, "FC en rango."))

        # 7) unidad_inconsistente POS / NEG
        part = "SYN-V2-POS-UNIDAD"
        serie = caso_base(part)
        for vi, vals in enumerate(serie):
            extra = []
            if vi == 1:
                # Peso con unidad incorrecta (y canónica también incorrecta) → dispara regla.
                extra = [
                    _med(
                        centro_id=centro.id,
                        part=part,
                        visita=f"V{vi+1}",
                        vo=f"v2-{part}-{vi}",
                        var="peso",
                        valor=vals["peso"],
                        unidad="lb",
                        unidad_canonica="lb",
                        fecha=fechas[vi],
                        suf_oid="|badunit",
                    )
                ]
                # No emitir peso normal en V2 para no ocultar; emitimos resto sin peso.
                visita = f"V{vi + 1}"
                vo = f"v2-{part}-{vi}"
                add(_med(centro_id=centro.id, part=part, visita=visita, vo=vo, var="talla", valor=vals["talla"], unidad="cm", fecha=fechas[vi]))
                add(_med(centro_id=centro.id, part=part, visita=visita, vo=vo, var="cintura", valor=vals["cintura"], unidad="cm", fecha=fechas[vi]))
                add(_med(centro_id=centro.id, part=part, visita=visita, vo=vo, var="pa_sistolica", valor=vals["pas"], unidad="mmHg", fecha=fechas[vi]))
                add(_med(centro_id=centro.id, part=part, visita=visita, vo=vo, var="pa_diastolica", valor=vals["pad"], unidad="mmHg", fecha=fechas[vi]))
                add(_med(centro_id=centro.id, part=part, visita=visita, vo=vo, var="fc", valor=vals["fc"], unidad="lpm", fecha=fechas[vi]))
                for m in extra:
                    add(m)
            else:
                emit_visita(part, vi, vals, fechas[vi], basal_peso=(vi == 0))
        esperados.append(Esperado("POS-UNIDAD", "clin.unidad_inconsistente", "positivo", part, "V2", "Unidad lb en peso."))

        part = "SYN-V2-NEG-UNIDAD"
        serie = caso_base(part)
        for vi, vals in enumerate(serie):
            emit_visita(part, vi, vals, fechas[vi], basal_peso=(vi == 0))
        esperados.append(Esperado("NEG-UNIDAD", "clin.unidad_inconsistente", "negativo", part, None, "Unidades canónicas OK."))

        # 8) medicion_duplicada POS / NEG
        part = "SYN-V2-POS-DUP"
        serie = caso_base(part)
        for vi, vals in enumerate(serie):
            extra = []
            if vi == 2:
                extra = [
                    _med(
                        centro_id=centro.id,
                        part=part,
                        visita=f"V{vi+1}",
                        vo=f"v2-{part}-{vi}",
                        var="peso",
                        valor=round(vals["peso"] + 3.2, 1),
                        unidad="kg",
                        fecha=fechas[vi],
                        suf_oid="|dup",
                    )
                ]
            emit_visita(part, vi, vals, fechas[vi], basal_peso=(vi == 0), extra=extra)
        esperados.append(Esperado("POS-DUP", "clin.medicion_duplicada", "positivo", part, "V3", "Dos pesos vigentes distintos."))

        part = "SYN-V2-NEG-DUP"
        serie = caso_base(part)
        for vi, vals in enumerate(serie):
            emit_visita(part, vi, vals, fechas[vi], basal_peso=(vi == 0))
        esperados.append(Esperado("NEG-DUP", "clin.medicion_duplicada", "negativo", part, None, "Sin duplicados conflictivos."))

        # 9) repeticion_multiparametro POS / NEG
        part = "SYN-V2-POS-REP"
        serie = caso_base(part)
        # V3 copia exacta de todos los parámetros de V2 (≥4).
        serie[2] = dict(serie[1])
        for vi, vals in enumerate(serie):
            emit_visita(part, vi, vals, fechas[vi], basal_peso=(vi == 0))
        esperados.append(Esperado("POS-REP", "clin.repeticion_multiparametro", "positivo", part, "V3", "Copia exacta multiparamétrica intencional."))

        part = "SYN-V2-NEG-REP"
        serie = caso_base(part)
        for vi in range(1, N_VISITAS):
            # Forzar al menos 3 parámetros distintos vs visita previa
            serie[vi]["peso"] = round(serie[vi - 1]["peso"] + rng.uniform(0.4, 1.1), 1)
            serie[vi]["cintura"] = round(serie[vi - 1]["cintura"] + rng.uniform(0.3, 0.9), 1)
            serie[vi]["pas"] = serie[vi - 1]["pas"] + rng.choice([-3, -2, 2, 3])
            serie[vi]["fc"] = serie[vi - 1]["fc"] + rng.choice([-4, -3, 3, 4])
            serie[vi]["pad"] = min(serie[vi]["pas"] - 18, serie[vi - 1]["pad"] + rng.choice([-1, 0, 1]))
        for vi, vals in enumerate(serie):
            emit_visita(part, vi, vals, fechas[vi], basal_peso=(vi == 0))
        esperados.append(Esperado("NEG-REP", "clin.repeticion_multiparametro", "negativo", part, None, "Sin repetición ≥4 parámetros."))

        # 10) discrepancia_fuentes POS / NEG
        part = "SYN-V2-POS-DISC"
        serie = caso_base(part)
        for vi, vals in enumerate(serie):
            extra = []
            if vi == 1:
                extra = [
                    _med(
                        centro_id=centro.id,
                        part=part,
                        visita=f"V{vi+1}",
                        vo=f"v2-{part}-{vi}",
                        var="peso",
                        valor=round(vals["peso"] + 5.0, 1),
                        unidad="kg",
                        fecha=fechas[vi],
                        fuente="demo",
                        seccion="fuente_comparable",
                        suf_oid="|src-demo",
                    ),
                    _med(
                        centro_id=centro.id,
                        part=part,
                        visita=f"V{vi+1}",
                        vo=f"v2-{part}-{vi}",
                        var="peso",
                        valor=vals["peso"],
                        unidad="kg",
                        fecha=fechas[vi],
                        fuente="test",
                        seccion="fuente_comparable",
                        suf_oid="|src-test",
                    ),
                ]
                # Visita sin peso “normal” para no confundir; emitimos resto.
                visita = f"V{vi + 1}"
                vo = f"v2-{part}-{vi}"
                add(_med(centro_id=centro.id, part=part, visita=visita, vo=vo, var="talla", valor=vals["talla"], unidad="cm", fecha=fechas[vi]))
                add(_med(centro_id=centro.id, part=part, visita=visita, vo=vo, var="cintura", valor=vals["cintura"], unidad="cm", fecha=fechas[vi]))
                add(_med(centro_id=centro.id, part=part, visita=visita, vo=vo, var="pa_sistolica", valor=vals["pas"], unidad="mmHg", fecha=fechas[vi]))
                add(_med(centro_id=centro.id, part=part, visita=visita, vo=vo, var="pa_diastolica", valor=vals["pad"], unidad="mmHg", fecha=fechas[vi]))
                add(_med(centro_id=centro.id, part=part, visita=visita, vo=vo, var="fc", valor=vals["fc"], unidad="lpm", fecha=fechas[vi]))
                for m in extra:
                    add(m)
            else:
                emit_visita(part, vi, vals, fechas[vi], basal_peso=(vi == 0))
        esperados.append(Esperado("POS-DISC", "clin.discrepancia_fuentes", "positivo", part, "V2", "Fixture fuente_comparable demo≠test."))

        part = "SYN-V2-NEG-DISC"
        serie = caso_base(part)
        for vi, vals in enumerate(serie):
            emit_visita(part, vi, vals, fechas[vi], basal_peso=(vi == 0))
        esperados.append(Esperado("NEG-DISC", "clin.discrepancia_fuentes", "negativo", part, None, "Sin fixture multi-fuente."))

        # 11) horario_inconsistente POS / NEG
        part = "SYN-V2-POS-HORA"
        serie = caso_base(part)
        for vi, vals in enumerate(serie):
            extra = []
            if vi == 2:
                visita = f"V{vi + 1}"
                vo = f"v2-{part}-{vi}"
                # Vitales a las 08:00, FCI inicia 09:00
                add(_med(centro_id=centro.id, part=part, visita=visita, vo=vo, var="peso", valor=vals["peso"], unidad="kg", fecha=fechas[vi], basal=False))
                add(_med(centro_id=centro.id, part=part, visita=visita, vo=vo, var="talla", valor=vals["talla"], unidad="cm", fecha=fechas[vi]))
                add(_med(centro_id=centro.id, part=part, visita=visita, vo=vo, var="cintura", valor=vals["cintura"], unidad="cm", fecha=fechas[vi]))
                add(_med(centro_id=centro.id, part=part, visita=visita, vo=vo, var="pa_sistolica", valor=vals["pas"], unidad="mmHg", fecha=fechas[vi], hora="08:00"))
                add(_med(centro_id=centro.id, part=part, visita=visita, vo=vo, var="pa_diastolica", valor=vals["pad"], unidad="mmHg", fecha=fechas[vi], hora="08:00"))
                add(_med(centro_id=centro.id, part=part, visita=visita, vo=vo, var="fc", valor=vals["fc"], unidad="lpm", fecha=fechas[vi], hora="08:05"))
                add(
                    _med(
                        centro_id=centro.id,
                        part=part,
                        visita=visita,
                        vo=vo,
                        var="consentimiento_inicio",
                        valor="09:00",
                        unidad=None,
                        unidad_canonica=None,
                        fecha=fechas[vi],
                        hora="09:00",
                        toma=None,
                        posicion=None,
                    )
                )
            else:
                emit_visita(part, vi, vals, fechas[vi], basal_peso=(vi == 0))
        esperados.append(Esperado("POS-HORA", "clin.horario_inconsistente", "positivo", part, "V3", "Vitales antes de FCI."))

        part = "SYN-V2-NEG-HORA"
        serie = caso_base(part)
        for vi, vals in enumerate(serie):
            visita = f"V{vi + 1}"
            vo = f"v2-{part}-{vi}"
            emit_visita(part, vi, vals, fechas[vi], basal_peso=(vi == 0))
            if vi == 1:
                add(
                    _med(
                        centro_id=centro.id,
                        part=part,
                        visita=visita,
                        vo=vo,
                        var="consentimiento_inicio",
                        valor="08:00",
                        unidad=None,
                        unidad_canonica=None,
                        fecha=fechas[vi],
                        hora="08:00",
                        toma=None,
                        posicion=None,
                    )
                )
        esperados.append(Esperado("NEG-HORA", "clin.horario_inconsistente", "negativo", part, None, "FCI antes o sin conflicto."))

        # 12) cambio_historico POS / NEG (revisiones se crean tras flush)
        part = "SYN-V2-POS-HIST"
        serie = caso_base(part)
        for vi, vals in enumerate(serie):
            emit_visita(part, vi, vals, fechas[vi], basal_peso=(vi == 0))
        revisiones_pendientes.append((part, f"v2-{part}-2", "peso", str(serie[2]["peso"] - 8), str(serie[2]["peso"])))
        esperados.append(Esperado("POS-HIST", "clin.cambio_historico", "positivo", part, "V3", "Corrección histórica de peso ≥5 kg."))

        part = "SYN-V2-NEG-HIST"
        serie = caso_base(part)
        for vi, vals in enumerate(serie):
            emit_visita(part, vi, vals, fechas[vi], basal_peso=(vi == 0))
        revisiones_pendientes.append((part, f"v2-{part}-2", "peso", str(round(serie[2]["peso"] - 0.4, 1)), str(serie[2]["peso"])))
        esperados.append(Esperado("NEG-HIST", "clin.cambio_historico", "negativo", part, None, "Edición leve < umbral."))

        # 13) dato_faltante_esperado POS / NEG
        part = "SYN-V2-POS-FALT"
        serie = caso_base(part)
        for vi, vals in enumerate(serie):
            if vi == 3:
                visita = f"V{vi + 1}"
                vo = f"v2-{part}-{vi}"
                # Sin cintura + expectativa
                add(_med(centro_id=centro.id, part=part, visita=visita, vo=vo, var="peso", valor=vals["peso"], unidad="kg", fecha=fechas[vi]))
                add(_med(centro_id=centro.id, part=part, visita=visita, vo=vo, var="talla", valor=vals["talla"], unidad="cm", fecha=fechas[vi]))
                add(_med(centro_id=centro.id, part=part, visita=visita, vo=vo, var="pa_sistolica", valor=vals["pas"], unidad="mmHg", fecha=fechas[vi]))
                add(_med(centro_id=centro.id, part=part, visita=visita, vo=vo, var="pa_diastolica", valor=vals["pad"], unidad="mmHg", fecha=fechas[vi]))
                add(_med(centro_id=centro.id, part=part, visita=visita, vo=vo, var="fc", valor=vals["fc"], unidad="lpm", fecha=fechas[vi]))
                add(
                    _med(
                        centro_id=centro.id,
                        part=part,
                        visita=visita,
                        vo=vo,
                        var="expectativa",
                        valor="cintura",
                        unidad=None,
                        unidad_canonica=None,
                        fecha=fechas[vi],
                        toma=None,
                        posicion=None,
                        hora=None,
                    )
                )
            else:
                emit_visita(part, vi, vals, fechas[vi], basal_peso=(vi == 0))
        esperados.append(Esperado("POS-FALT", "clin.dato_faltante_esperado", "positivo", part, "V4", "Expectativa cintura sin valor."))

        part = "SYN-V2-NEG-FALT"
        serie = caso_base(part)
        for vi, vals in enumerate(serie):
            extra = []
            if vi == 2:
                extra = [
                    _med(
                        centro_id=centro.id,
                        part=part,
                        visita=f"V{vi+1}",
                        vo=f"v2-{part}-{vi}",
                        var="expectativa",
                        valor="cintura",
                        unidad=None,
                        unidad_canonica=None,
                        fecha=fechas[vi],
                        toma=None,
                        posicion=None,
                        hora=None,
                    )
                ]
            emit_visita(part, vi, vals, fechas[vi], basal_peso=(vi == 0), extra=extra)
        esperados.append(Esperado("NEG-FALT", "clin.dato_faltante_esperado", "negativo", part, None, "Expectativa cumplida (cintura presente)."))

        # Casos llamativos pero clínicamente posibles (peso grande documentado)
        part = "SYN-V2-POS-LLAMATIVO"
        serie = caso_base(part)
        serie[4]["peso"] = round(serie[3]["peso"] + 9.0, 1)
        serie[4]["cintura"] = round(serie[3]["cintura"] + 6.0, 1)
        for vi, vals in enumerate(serie):
            emit_visita(part, vi, vals, fechas[vi], basal_peso=(vi == 0))
        esperados.append(Esperado("POS-LLAMATIVO-PESO", "clin.peso_delta", "positivo", part, "V5", "Cambio llamativo posible (p.ej. edema/descompensación) — debe detectar."))

        flush()

        # Revisiones históricas
        for part, vo, var, valor_prev, _actual in revisiones_pendientes:
            m = session.scalar(
                select(MedicionHistorica).where(
                    MedicionHistorica.centro_id == centro.id,
                    MedicionHistorica.protocolo == PROTO,
                    MedicionHistorica.participante == part,
                    MedicionHistorica.visita_origen == vo,
                    MedicionHistorica.variable == var,
                )
            )
            if m is None:
                continue
            session.add(
                MedicionHistoricaRevision(
                    centro_id=centro.id,
                    medicion_id=m.id,
                    origen_id=m.origen_id,
                    protocolo=m.protocolo,
                    participante=m.participante,
                    visita=m.visita,
                    visita_origen=m.visita_origen,
                    variable=m.variable,
                    toma=m.toma,
                    valor=str(valor_prev),
                    unidad=m.unidad,
                    unidad_canonica=m.unidad_canonica,
                    disponibilidad="si",
                    referencia_alpha=m.referencia_alpha,
                    seccion=m.seccion,
                    fecha_clinica=m.fecha_clinica,
                    importado_en=AHORA,
                    reemplazado_en=AHORA,
                )
            )
        session.flush()
        session.commit()

        payload = {
            "seed": SEED,
            "protocolo": PROTO,
            "fuente": FUENTE,
            "generado_en": AHORA.isoformat(),
            "casos": [asdict(e) for e in esperados],
            "nota": "Comparar solo hallazgos del protocolo QA-AUDIT-V2. No modifica reglas ni umbrales.",
        }
        OUT_ESPERADO.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

        session.execute(text(f"SELECT set_config('app.centro_id', '{centro.id}', true)"))
        fijar_centro(session, centro.id)
        n_med = session.execute(
            text("SELECT count(*) FROM medicion_historica WHERE centro_id=:c AND protocolo=:p"),
            {"c": centro.id, "p": PROTO},
        ).scalar()
        print(f"seed_v2 ok centro={centro.id} protocolo={PROTO} seed={SEED} mediciones={n_med} casos_esperados={len(esperados)}")
        print(f"esperado_json={OUT_ESPERADO}")

        t0 = datetime.now(timezone.utc)
        res = evaluar_y_materializar(session, centro.id, protocolo=PROTO)
        session.commit()
        ms = (datetime.now(timezone.utc) - t0).total_seconds() * 1000
        print(f"evaluar_v2 {ms:.0f}ms {res}")
    finally:
        session.close()


if __name__ == "__main__":
    main()
