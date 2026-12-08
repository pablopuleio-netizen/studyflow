# Etapa 3 — Auditoría Clínica Inteligente (QA)

## Alcance
- Solo datos sintéticos (`fuente` ∈ `demo` / `test`). Alpha no se evalúa ni se sincroniza.
- Sync masiva Alpha suspendida (no rearranque automático).
- Sin despliegue a producción / Etapa 4.

## Catálogo: 13 reglas activas (v1)
El motor y la UI operan sobre **13 reglas** versionadas. Se retiró `ea_sin_cierre`.  
El número “12” que apareció en resúmenes internos era un redondeo del docstring; el catálogo aprobado y `REGLAS_META` tienen estas 13:

| # | Código | Categoría | Umbrales orientativos QA |
|---|--------|-----------|--------------------------|
| 1 | clin.peso_delta | antropometria | ≥5 kg o ≥5% |
| 2 | clin.talla_delta | antropometria | ≥2 cm |
| 3 | clin.cintura_delta | antropometria | ≥8 cm |
| 4 | clin.pa_variacion | signos_vitales | PAS ≥30 / PAD ≥20 mmHg |
| 5 | clin.pa_incompatible | signos_vitales | PAS ≤ PAD |
| 6 | clin.fc_inusual | signos_vitales | <40 o >130 lpm |
| 7 | clin.unidad_inconsistente | unidades | unidad vs canónica |
| 8 | clin.medicion_duplicada | duplicidad | mismos campos, valores distintos |
| 9 | clin.repeticion_multiparametro | duplicidad | ≥4 parámetros idénticos entre visitas |
| 10 | clin.discrepancia_fuentes | transcripcion | fixture `seccion=fuente_comparable` |
| 11 | clin.horario_inconsistente | horarios | vitales antes de FCI (horas presentes) |
| 12 | clin.cambio_historico | historial | cambio con magnitud > umbral (no mera edición) |
| 13 | clin.dato_faltante_esperado | completitud | solo con variable `expectativa` |

Umbrales orientativos de calidad de datos — no requisitos clínicos ni diagnósticos.  
No modificar reglas ni umbrales sin aprobación explícita.

## API
- `GET /api/clinical/auditoria-clinica/catalogo`
- `POST /api/clinical/auditoria-clinica/evaluar`
- `GET /api/clinical/auditoria-clinica/hallazgos`
- `GET /api/clinical/auditoria-clinica/hallazgos/{id}`
- `POST /api/clinical/auditoria-clinica/hallazgos/{id}/revision`

## Conjuntos sintéticos
| Protocolo | Fuente | Rol |
|-----------|--------|-----|
| `QA-AUDIT` | demo | Legado (seed masivo anterior) |
| `QA-AUDIT-V2` | test | Generador fisiológico + casos ± (semilla `20261208`) |

Filtro rápido en UI Auditoría → Clínica → atajos de conjunto.

## Validación QA V2
Ver documento dedicado: [etapa3-validacion-qa-v2.md](etapa3-validacion-qa-v2.md).

## Conteos de mediciones (solo lectura local)
Al cancelar la sync #4 se informaron **15 680** mediciones históricas (total de `medicion_historica` en ese momento).  
El conteo reciente **15 582** es solo `fuente='alpha'`.

Diferencia **98** = filas `demo`/`test` ya presentes al cierre de la sync #4 (61 demo + 37 test).  
No corresponde a eliminación física de Alpha ni a reclasificación de participantes Alpha.

## Scripts
- `backend/scripts/seed_auditoria_qa.py` (legado QA-AUDIT)
- `backend/scripts/eval_auditoria_qa.py`
- `backend/scripts/seed_auditoria_qa_v2.py` / `eval_auditoria_qa_v2.py` / `qa_auditoria_v2_esperado.json`
- `backend/scripts/verify_etapa3_cierre.py`

## Limitaciones pendientes
- Capturas UI requieren sesión StudyFlow (login).
- Discrepancia entre fuentes exige fixtures marcados.
- Gráfico longitudinal en detalle es spark comparativo (2 puntos).
- UI de edición de umbrales no incluida.
- Operativa embebida sin cambios funcionales; deep-link 360 desde hallazgo abre Estadísticas.
