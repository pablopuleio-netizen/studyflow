# Etapa 4A — Laboratorio (QA sintético)

**Estado:** implementada localmente · pendiente de validación antes de 4B  
**Restauración Etapa 3:** tag `etapa3-qa-estable` (no modificar)  
**Alcance:** solo datos sintéticos (`fuente=demo|test`). Sin Alpha, sin sync, sin módulos operativos, sin producción.

## Modelo

Tablas nuevas (migración `20261208_0054`):

- `resultado_laboratorio` — determinación vigente
- `resultado_laboratorio_revision` — snapshots append-only

Campos contemplados: centro, protocolo, participante, visita, parámetro original/código, tipo (numérico/categórico/operador), valor + valor_numerico + operador, unidades original/normalizada (sin conversión automática), ref_min/ref_max/ref_texto, laboratorio central|local, tipo de muestra, extracción, fecha resultado, anormal_informado, cs_ncs (solo si documentado), es_basal, identidad lógica, origen_id, fuente, revisiones.

**RLS** por `centro_id` (misma política `centro_actual`).

## Catálogo extensible

`backend/config/laboratorio_analitos.json`

Agregar un analito = editar JSON. El núcleo de series/360°/auditoría usa `parametro_codigo` opaco. Prioritarios iniciales: creatinina, TFGe, potasio, sodio, urea, glucemia, HbA1c, hemoglobina, hematocrito, plaquetas, GOT, GPT, bilirrubina.

## API

Prefijo `/api/clinical/laboratorio-historico` (separado del lab operativo de archivos `/api/clinical/laboratorio`).

- `GET /catalogo`
- `GET|POST /resultados`
- `GET /series`
- `GET /paciente-360`
- `GET /resultados/{id}/revisiones`

Paciente 360° (`estadisticas`) incluye sección `laboratorio`.

## Auditoría clínica (calidad de datos)

Reglas nuevas (categoría `laboratorio`):

| Código | Qué detecta |
|--------|-------------|
| `lab.unidad_incompatible` | Unidad no listada en catálogo del analito |
| `lab.duplicado` | Misma identidad lógica, orígenes distintos |
| `lab.resultado_contradictorio` | Misma determinación, valores distintos |
| `lab.fecha_inconsistente` | Extracción/resultado/importación incoherentes |
| `lab.rango_incoherente` | ref_min > ref_max |
| `lab.cambio_llamativo` | Δ abs/% vs anterior comparable (umbrales del catálogo) |

**Fuera de rango de referencia ≠ inconsistencia de datos.** Se muestra en 360° como flag informativo; no genera hallazgo `lab.*` por sí solo.

No se generan diagnósticos, decisiones terapéuticas, retests ni interrupciones de IP.

## Seed

```bash
docker compose exec -e PYTHONPATH=/app backend \
  python scripts/seed_laboratorio_qa_v1.py \
  --db "postgresql+psycopg://studyflow:studyflow@clinical-db:5432/studyflow_clinical" \
  --centro 82687
```

Seed id: `20261208-lab-v1` · participante `LAB-QA-001` · protocolo `GZVA-LAB-QA`.  
Overlay UI: `seed_laboratorio_qa_v1_overlay.py` sobre `DEMO-360` (fuente demo).

Resultado local del seed principal: **60** resultados, **13** tarjetas, **8** hallazgos `lab.*` materializados.

## Pruebas

```bash
docker compose exec -e PYTHONPATH=/app backend pytest tests/test_laboratorio_etapa4a.py -q
```

**Resultado:** 6 passed.

## Rendimiento (local, centro 82687)

| Operación | Tiempo |
|-----------|--------|
| Seed import (60 filas) | 0.236 s |
| Evaluar + materializar lab QA | 0.143 s |
| `paciente_laboratorio(DEMO-360)` | 0.040 s |
| `paciente_360` con sección lab | 0.100 s |
| `listado_pacientes(q=DEMO-360)` | ~60 s (coste preexistente: carga amplia + `evaluar_todas` QA en listado; no atribuible al modelo lab en sí) |

## Capturas Paciente 360° · Laboratorio

En `docs/screenshots-etapa4a/`:

- `paciente-360-laboratorio-creatinina.png`
- `paciente-360-laboratorio-glucemia.png`
- `preview-laboratorio-360.html` + `_lab360_demo.json` (mismo payload que la sección Laboratorio del 360°)

La sección vive en `Estadísticas → Paciente 360°` (`frontend/src/Estadisticas.tsx`).

## Limitaciones documentadas

1. Solo fuentes QA sintéticas; no hay puente a Alpha ni a archivos de lab operativo.
2. No hay conversión de unidades (requiere equivalencia validada por analito).
3. No se infieren valores, rangos ni CS/NCS; ausente (ND) ≠ normal.
4. Reglas de protocolo clínico (umbrales de elegibilidad/IP) quedan pendientes de validación documental (4A solo calidad de datos).
5. CS/NCS solo si el payload lo documenta explícitamente.
6. Umbrales de `lab.cambio_llamativo` son orientativos de QA, no criterios protocolares.
7. Módulo operativo de seguimiento de archivos de laboratorio no se modifica.
8. Etapas 4B–4F no implementadas.
9. No desplegado a producción.
10. Punto de restauración Etapa 3 (`etapa3-qa-estable`) conservado; no se reanudó sync ni se consultó Alpha.
11. El listado de Estadísticas sigue filtrando por fuentes clínicas (alpha) por defecto: participantes solo-demo (p. ej. `DEMO-360`) abren 360 por API directa / overlay, no siempre aparecen en el listado sin filtro de no clínicos.

## Archivos principales

- `backend/alembic/versions/20261208_0054_resultado_laboratorio.py`
- `backend/app/clinical/models.py` (`ResultadoLaboratorio*`)
- `backend/app/clinical/laboratorio_catalogo.py`
- `backend/app/clinical/laboratorio_resultados.py`
- `backend/app/clinical/laboratorio_historico_api.py`
- `backend/app/clinical/auditoria_motor/reglas_lab.py`
- `backend/config/laboratorio_analitos.json`
- `frontend/src/Estadisticas.tsx` (sección Laboratorio)
- `backend/tests/test_laboratorio_etapa4a.py`
- `backend/scripts/seed_laboratorio_qa_v1.py`
